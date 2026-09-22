"""JEV vs baseline — paired, state-only evaluation benchmarks.

Unlike the model arena, this never starts the Tini loop: both sides receive the
same text state and question schema, so no memory, tools, or user data can leak
into a result.  JEV is TypeSafe's System One API; the baseline is any configured
Tini provider asked to return the identical answer schema.
"""

from __future__ import annotations

import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from tini.config import Settings, load_settings
from tini.loop.models import get_client
from tini.ops.pricing import price_for

MAX_RUNS = 50
JEV_URL = "https://api.typesafe.ai/v1/systemone"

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
    key = os.getenv("TYPESAFE_API_KEY", "").strip()
    if not key:
        return {"error": "TYPESAFE_API_KEY is not configured"}
    body = json.dumps({"state": task["state"], "model": "jev-latest", "questions": task["questions"]}).encode()
    request = Request(JEV_URL, data=body, headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"}, method="POST")
    started = time.perf_counter()
    try:
        with urlopen(request, timeout=60) as response:
            payload = json.loads(response.read())
    except HTTPError as exc:
        return {"error": f"JEV API HTTP {exc.code}"}
    except (URLError, TimeoutError) as exc:
        return {"error": f"JEV API unavailable: {exc.reason if isinstance(exc, URLError) else 'timeout'}"}
    except (ValueError, OSError) as exc:
        return {"error": f"JEV response error: {exc}"}
    answers, schema_error = _normalize_answers(payload.get("answers"), task["questions"])
    usage = payload.get("usage") or {}
    return {"answers": answers, "schema_error": schema_error, "latency_ms": int((time.perf_counter() - started) * 1000),
            "tokens_in": usage.get("input_tokens"), "tokens_out": usage.get("output_tokens"),
            "model": payload.get("model", "jev-latest"), "cost_usd": None}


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
