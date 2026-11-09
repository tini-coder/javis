"""JEV vs baseline — paired, state-only evaluation benchmarks.

Unlike the model arena, this never starts the Tini loop: both sides receive the
same text state and question schema, so no memory, tools, or user data can leak
into a result.  JEV is TypeSafe's System One API; the baseline is any configured
Tini provider asked to return the identical answer schema.
"""

from __future__ import annotations

import json
import statistics
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from tini import jev
from tini.config import Settings, load_settings
from tini.graph import run_graph
from tini.graph.workflows.triage import (
    JEV_TRIAGE_QUESTIONS,
    ROUTES,
    build_triage_graph,
    classify_message,
)
from tini.loop.models import get_client
from tini.ops.pricing import price_for

MAX_RUNS = 50
APP_BENCHMARK_SUITE_ID = "synthetic-quick-v1"
APP_BENCHMARK_SCENARIOS = (
    {"id": "hello", "message": "Hello there!", "expected_route": "quick"},
    {"id": "thanks", "message": "Thanks for your help.", "expected_route": "quick"},
    {"id": "good-morning", "message": "Good morning, hope you are well.", "expected_route": "quick"},
)

SUITES = {
    "support-triage": {
        "id": "support-triage", "label": "Support triage", "version": 1,
        "tasks": [{
            "id": "stripe-urgent", "state": "My Stripe integration has failed for 3 days. I am losing sales. Please help ASAP.",
            "questions": {
                "department": {"type": "choice", "instructions": "Which team should handle this?", "criteria": {"billing": "Payment or subscription", "technical": "Bug or integration", "sales": "Pricing or account question"}},
                "is_urgent": {"type": "noul", "instructions": "The message conveys urgency or time sensitivity."},
                "frustration": {"type": "score", "instructions": "How frustrated is the customer?", "criteria": ["Calm", "Frustrated but civil", "Very angry"]},
            },
            "expected": {"department": "technical", "is_urgent": 1, "frustration": 1},
        }],
    },
    "lead-qualification": {
        "id": "lead-qualification", "label": "Lead qualification", "version": 1,
        "tasks": [{
            "id": "crm-buyer", "state": "We have 40 sales reps and need a CRM before next quarter. Can someone send enterprise pricing today?",
            "questions": {
                "intent": {"type": "choice", "instructions": "Classify purchase intent.", "criteria": {"low": "Browsing only", "medium": "Evaluating", "high": "Ready to buy"}},
                "urgent": {"type": "noul", "instructions": "The lead needs an answer urgently."},
            },
            "expected": {"intent": "high", "urgent": 1},
        }],
    },
    "hard-support-triage": {
        "id": "hard-support-triage", "label": "Hard support triage", "version": 1,
        "tasks": [
            {
                "id": "resolved-panic-not-urgent",
                "state": ("Yesterday I was panicking because the OAuth callback kept failing. "
                          "I found a workaround and sales are flowing again, so this is not urgent. "
                          "Could engineering explain why it broke?"),
                "questions": {
                    "department": {"type": "choice", "instructions": "Which team should own the current request?", "criteria": {"billing": "Charge, invoice, refund, or subscription", "technical": "Bug, outage, or integration", "sales": "Pricing, upgrade, or account expansion"}},
                    "is_urgent": {"type": "noul", "instructions": "The current message requires an urgent response."},
                    "frustration": {"type": "score", "instructions": "How frustrated is the customer now?", "criteria": ["Calm or resolved", "Frustrated but civil", "Very angry or abusive"]},
                },
                "expected": {"department": "technical", "is_urgent": 0, "frustration": 0},
            },
            {
                "id": "billing-duplicate-charge",
                "state": ("Do not route this to sales: we are not asking for an upgrade. "
                          "Our card was charged twice for the same annual renewal, and finance needs a refund. "
                          "This is the third time support has bounced us around."),
                "questions": {
                    "department": {"type": "choice", "instructions": "Which team should own the current request?", "criteria": {"billing": "Charge, invoice, refund, or subscription", "technical": "Bug, outage, or integration", "sales": "Pricing, upgrade, or account expansion"}},
                    "is_urgent": {"type": "noul", "instructions": "The message explicitly requires a response today or names an immediate deadline."},
                    "frustration": {"type": "score", "instructions": "How frustrated is the customer now?", "criteria": ["Calm or resolved", "Frustrated but civil", "Very angry or abusive"]},
                },
                "expected": {"department": "billing", "is_urgent": 0, "frustration": 2},
            },
            {
                "id": "sales-context-technical-blocker",
                "state": ("We are ready to sign the enterprise pilot, but SSO provisioning has failed for every tester. "
                          "If it is not fixed before the procurement call at 5pm today, the pilot is blocked. "
                          "Please stop sending pricing links and get an engineer involved."),
                "questions": {
                    "department": {"type": "choice", "instructions": "Which team should own the blocking issue?", "criteria": {"billing": "Charge, invoice, refund, or subscription", "technical": "Bug, outage, or integration", "sales": "Pricing, upgrade, or account expansion"}},
                    "is_urgent": {"type": "noul", "instructions": "The current message requires an urgent response."},
                    "frustration": {"type": "score", "instructions": "How frustrated is the customer now?", "criteria": ["Calm or resolved", "Frustrated but civil", "Very angry or abusive"]},
                },
                "expected": {"department": "technical", "is_urgent": 1, "frustration": 1},
            },
        ],
    },
}


def suites() -> list[dict]:
    """The browser gets labels and editable task data, never API secrets."""
    return [{"id": s["id"], "label": s["label"], "version": s["version"], "tasks": s["tasks"]}
            for s in SUITES.values()]


def _answer_value(answer: dict) -> object:
    typ = answer.get("type")
    if typ == "choice":
        return answer.get("choice")
    if typ == "score":
        return answer.get("score")
    if typ == "noul":
        return answer.get("noul")
    return None


def _normalize_answers(raw: object, questions: dict) -> tuple[dict, str | None]:
    """Accept JEV answer objects or baseline's compact ``{question: value}``."""
    if not isinstance(raw, dict):
        return {}, "answers must be an object"
    answers = {}
    for key, question in questions.items():
        item = raw.get(key)
        if isinstance(item, dict):
            value = _answer_value(item)
            answers[key] = {"type": item.get("type") or question.get("type"), "value": value,
                            "confidence": item.get("confidence"), "probabilities": item.get("probabilities")}
        else:
            answers[key] = {"type": question.get("type"), "value": item,
                            "confidence": None, "probabilities": None}
        if answers[key]["value"] is None:
            return answers, f"missing or invalid answer for '{key}'"
    return answers, None


def _score(answers: dict, expected: dict) -> dict:
    if not expected:
        return {"scored": 0, "passed": 0, "agreement": None}
    total = len(expected)
    passed = sum(answers.get(k, {}).get("value") == value for k, value in expected.items())
    return {"scored": total, "passed": passed, "accuracy": passed / total if total else None}


def _jev(task: dict) -> dict:
    try:
        result = jev.evaluate_system_one(task["state"], task["questions"])
    except jev.JEVError as exc:
        return {"error": str(exc)}
    except Exception as exc:
        return {"error": f"JEV request failed ({type(exc).__name__})"}
    return {"answers": result["answers"], "schema_error": None, "latency_ms": result["latency_ms"],
            "tokens_in": result["tokens_in"], "tokens_out": result["tokens_out"],
            "model": result["model"], "cost_usd": None}


def _baseline(task: dict, spec: str) -> dict:
    provider, _, model = spec.partition(":")
    if not provider or not model:
        return {"error": "baseline model must use provider:model"}
    prompt = ("Evaluate the supplied state using every question. Return only valid JSON: an object "
              "mapping every question id to its answer value. Choice answers must be a criteria key; "
              "noul answers must be 0 or 1; score answers must be a numeric index.\n\n"
              f"State:\n{task['state']}\n\nQuestions:\n{json.dumps(task['questions'])}")
    started = time.perf_counter()
    try:
        settings = Settings(provider=provider, model=model, small_model="")
        client = get_client(settings)
        response = client.messages.create(model=settings.model, max_tokens=800,
                                          messages=[{"role": "user", "content": prompt}],
                                          system="You are a deterministic evaluator. Do not explain your answer.")
        text = "".join(getattr(block, "text", "") for block in response.content if getattr(block, "type", "") == "text")
        raw = json.loads(text)
        answers, schema_error = _normalize_answers(raw, task["questions"])
        usage = response.usage
        pin, pout = price_for(provider, settings.model)
        tin, tout = getattr(usage, "input_tokens", 0), getattr(usage, "output_tokens", 0)
        return {"answers": answers, "schema_error": schema_error, "latency_ms": int((time.perf_counter() - started) * 1000),
                "tokens_in": tin, "tokens_out": tout, "cost_usd": round(tin / 1e6 * pin + tout / 1e6 * pout, 4),
                "model": settings.model}
    except (Exception, SystemExit) as exc:
        return {"error": str(exc)[:240]}


def _path(home: Path) -> Path:
    return home / "jev-arena" / "history.jsonl"


def load_history(home: Path) -> list[dict]:
    path = _path(home)
    if not path.exists():
        return []
    records = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            records.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    return records


def save_history(home: Path, records: list[dict]) -> None:
    path = _path(home)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(json.dumps(record) for record in records[-MAX_RUNS:]) + "\n", encoding="utf-8")


def history_response(home: Path) -> dict:
    runs = load_history(home)
    return {"runs": runs[-20:][::-1]}


def clear_history(home: Path) -> dict:
    _path(home).unlink(missing_ok=True)
    return {"runs": []}


def delete_run(home: Path, ts: str) -> dict:
    save_history(home, [run for run in load_history(home) if run.get("ts") != ts])
    return history_response(home)


def run_stream(suite_id: str, baseline: str, custom_task: object | None, emit) -> None:
    suite = SUITES.get(suite_id)
    tasks = [custom_task] if custom_task else (suite or {}).get("tasks", [])
    if not tasks:
        emit("done", {"error": "choose a suite or provide a task"})
        return
    if not baseline:
        emit("done", {"error": "choose a baseline model"})
        return
    collected = []

    def run_task(task: dict) -> dict:
        if not isinstance(task, dict) or not isinstance(task.get("state"), str) or not isinstance(task.get("questions"), dict):
            error = "task needs state and questions"
            row = {"id": task.get("id", "custom") if isinstance(task, dict) else "custom", "state": "", "expected": {},
                   "jev": {"error": error}, "baseline": {"error": error}}
            emit("task", row)
            return row
        with ThreadPoolExecutor(max_workers=2) as pool:
            jev, base = list(pool.map(lambda fn: fn(task), (_jev, lambda t: _baseline(t, baseline))))
        for result in (jev, base):
            if not result.get("error"):
                result["score"] = _score(result.get("answers", {}), task.get("expected") or {})
        row = {"id": task.get("id", "custom"), "state": task["state"], "expected": task.get("expected") or {},
               "jev": jev, "baseline": base}
        emit("task", row)
        return row

    with ThreadPoolExecutor(max_workers=min(len(tasks), 4)) as pool:
        collected = list(pool.map(run_task, tasks))
    record = {"ts": datetime.now(UTC).isoformat(timespec="seconds"), "suite": suite_id or "custom",
              "baseline": baseline, "results": collected}
    save_history(load_settings().home, [*load_history(load_settings().home), record])
    emit("done", {"record": record})


def _percentile(values: list[float], percentile: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    position = (len(ordered) - 1) * percentile / 100
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    weight = position - lower
    return round(ordered[lower] + (ordered[upper] - ordered[lower]) * weight, 3)


def _paired_delta(current: list[float], jev_values: list[float]) -> float | None:
    if not current or len(current) != len(jev_values):
        return None
    baseline = statistics.fmean(current)
    if baseline <= 0:
        return None
    return round((statistics.fmean(jev_values) - baseline) / baseline * 100, 2)


def _safe_classifier_error(mode: str, exc: Exception) -> str:
    if mode == "jev" and isinstance(exc, jev.JEVError):
        return str(exc)
    name = "JEV" if mode == "jev" else "Current"
    return f"{name} classifier failed ({type(exc).__name__})"


def _classifier_error_kind(mode: str, exc: Exception | None = None,
                           reason: str = "") -> str:
    if mode == "current":
        return "invalid_route" if "bad route" in reason.lower() else "classifier_error"
    if isinstance(exc, jev.JEVError):
        message = str(exc).lower()
        if ("not configured" in message or "api http" in message
                or "api unavailable" in message or "timed out" in message):
            return "transport_error"
        return "schema_error"
    return "transport_error" if exc is not None else "classifier_error"


def _run_app_scenario(scenario: dict, mode: str, settings, client) -> dict:
    """Measure a classifier while keeping both runs on the graph's quick path."""
    started = time.perf_counter()
    measured = {"route": None, "latency_ms": None, "error": None, "error_kind": None}

    def classify(message: str) -> tuple[str, str]:
        classifier_started = time.perf_counter()
        try:
            if mode == "jev":
                result = jev.evaluate_system_one(message, JEV_TRIAGE_QUESTIONS)
                route = result["answers"]["route"]["value"]
                reason = "JEV"
            else:
                route, reason = classify_message(client, settings.small_model, message)
            if route not in ROUTES:
                measured["error_kind"] = "invalid_route"
                measured["error"] = f"{mode.title()} classifier returned an invalid route"
            elif mode == "current" and isinstance(reason, str) and "bad route" in reason.lower():
                measured["error_kind"] = "invalid_route"
                measured["error"] = "Current classifier returned an invalid route"
            elif isinstance(reason, str) and any(
                marker in reason.lower() for marker in ("failing open", "failed open", "fallback")
            ):
                measured["error_kind"] = _classifier_error_kind(mode, reason=reason)
                measured["error"] = (
                    "JEV classifier fell back" if mode == "jev"
                    else "Current classifier fell back"
                )
            else:
                measured["route"] = route
        except Exception as exc:
            measured["error_kind"] = _classifier_error_kind(mode, exc)
            measured["error"] = _safe_classifier_error(mode, exc)
        finally:
            elapsed = (time.perf_counter() - classifier_started) * 1000
            measured["latency_ms"] = round(elapsed, 3) if measured["error"] is None else None
        # Record the actual classification above, but force safe synthetic cases
        # through quick_reply so the benchmark cannot invoke tools.
        return "quick", "fixed synthetic quick path"

    def forbidden_full_handler(_state: dict) -> dict:
        raise RuntimeError("full path is disabled in the app benchmark")

    graph = build_triage_graph(
        classify_fn=classify,
        calendar_fn=lambda: "(no calendar)",
        quick_fn=lambda _state: "Synthetic quick reply.",
        full_fn=forbidden_full_handler,
    )
    result = run_graph(graph, {"message": scenario["message"]})
    turn_elapsed = (time.perf_counter() - started) * 1000
    graph_failed = bool(result.get("errors"))
    if graph_failed and measured["error"] is None:
        measured["error"] = "Triage graph failed"
    valid = measured["error"] is None and isinstance(result.get("reply"), str) and bool(result["reply"])
    return {
        "valid": valid,
        "route": measured["route"],
        "classifier_latency_ms": measured["latency_ms"],
        "turn_latency_ms": round(turn_elapsed, 3) if valid else None,
        "correct": measured["route"] == scenario["expected_route"] if valid else None,
        "error": measured["error"] or (None if valid else "Quick path did not return a reply"),
        "error_kind": measured["error_kind"],
        "execution_route": "quick",
        "reply": result.get("reply"),
    }


def _app_side_summary(rows: list[dict], side: str) -> dict:
    valid = [row[side] for row in rows if row[side]["valid"]]
    errors = [
        {"scenario_id": row["scenario_id"], "error": row[side]["error"],
         "error_kind": row[side]["error_kind"]}
        for row in rows if not row[side]["valid"]
    ]
    correct = sum(result["correct"] is True for result in valid)
    classifier = [result["classifier_latency_ms"] for result in valid]
    turns = [result["turn_latency_ms"] for result in valid]
    return {
        "valid_count": len(valid),
        "error_count": len(errors),
        "invalid_route_count": sum(error["error_kind"] == "invalid_route" for error in errors),
        "transport_error_count": sum(error["error_kind"] == "transport_error" for error in errors),
        "schema_error_count": sum(error["error_kind"] == "schema_error" for error in errors),
        "classifier_latency_ms": {
            "p50": _percentile(classifier, 50), "p95": _percentile(classifier, 95),
        },
        "turn_latency_ms": {"p50": _percentile(turns, 50), "p95": _percentile(turns, 95)},
        "accuracy": {
            "correct": correct, "scored": len(valid),
            "value": correct / len(valid) if valid else None,
        },
        "errors": errors,
    }


def run_app_benchmark(emit) -> None:
    """Stream fixed synthetic cases through the same triage graph quick path."""
    settings = load_settings()
    try:
        client = get_client(settings)
        client_error = None
    except Exception as exc:
        client = None
        client_error = f"Current classifier unavailable ({type(exc).__name__})"

    rows = []
    for scenario in APP_BENCHMARK_SCENARIOS:
        if client_error:
            current = {
                "valid": False, "route": None, "classifier_latency_ms": None,
                "turn_latency_ms": None, "correct": None, "error": client_error,
                "error_kind": "classifier_error", "execution_route": "quick",
                "reply": None,
            }
        else:
            current = _run_app_scenario(scenario, "current", settings, client)
        jev_result = _run_app_scenario(scenario, "jev", settings, client)
        row = {
            "scenario_id": scenario["id"], "expected_route": scenario["expected_route"],
            "current": current, "jev": jev_result,
        }
        rows.append(row)
        emit("task", row)

    current_summary = _app_side_summary(rows, "current")
    jev_summary = _app_side_summary(rows, "jev")
    paired = [
        row for row in rows
        if row["current"]["valid"] and row["jev"]["valid"]
    ]
    report = {
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "suite_id": APP_BENCHMARK_SUITE_ID,
        "scenario_count": len(rows),
        "current": current_summary,
        "jev": jev_summary,
        "valid_pair_count": len(paired),
        "error_pair_count": len(rows) - len(paired),
        "latency_delta_percent": {
            "classifier": _paired_delta(
                [row["current"]["classifier_latency_ms"] for row in paired],
                [row["jev"]["classifier_latency_ms"] for row in paired],
            ),
            "turn": _paired_delta(
                [row["current"]["turn_latency_ms"] for row in paired],
                [row["jev"]["turn_latency_ms"] for row in paired],
            ),
        },
    }
    done = {"report": report}
    if not paired:
        done["error"] = "No valid paired samples."
    emit("done", done)
