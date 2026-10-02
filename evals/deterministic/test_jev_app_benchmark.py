"""DETERMINISTIC EVAL — the fixed, app-path JEV benchmark."""

from __future__ import annotations

from types import SimpleNamespace

from tini import jev
from tini.ops import jev_arena


def _run(monkeypatch, tmp_path, classify, evaluate):
    events = []
    full_calls = []
    build = jev_arena.build_triage_graph

    def instrumented_graph(**kwargs):
        full = kwargs["full_fn"]

        def counted_full(state):
            full_calls.append(state)
            return full(state)

        kwargs["full_fn"] = counted_full
        return build(**kwargs)

    monkeypatch.setattr(
        jev_arena,
        "load_settings",
        lambda: SimpleNamespace(home=tmp_path, small_model="small-model"),
    )
    monkeypatch.setattr(jev_arena, "get_client", lambda settings: object())
    monkeypatch.setattr(jev_arena, "classify_message", classify)
    monkeypatch.setattr(jev_arena, "build_triage_graph", instrumented_graph)
    monkeypatch.setattr(jev_arena.jev, "evaluate_system_one", evaluate)

    jev_arena.run_app_benchmark(lambda kind, event: events.append((kind, event)))
    return events, full_calls


def test_app_benchmark_runs_fixed_pairs_through_the_same_quick_graph(monkeypatch, tmp_path):
    current_messages = []
    current_models = []
    jev_messages = []

    def current(_client, model, message):
        current_messages.append(message)
        current_models.append(model)
        route = "full" if message == jev_arena.APP_BENCHMARK_SCENARIOS[0]["message"] else "quick"
        return route, ""

    def jev(state, _questions):
        jev_messages.append(state)
        return {"answers": {"route": {"value": "quick"}}}

    events, invoked_full = _run(monkeypatch, tmp_path, current, jev)
    rows = [event for kind, event in events if kind == "task"]
    report = next(event["report"] for kind, event in events if kind == "done")

    assert len(rows) == len(jev_arena.APP_BENCHMARK_SCENARIOS)
    assert current_messages == jev_messages
    assert current_models == ["small-model"] * len(rows)
    assert all(row["expected_route"] == "quick" for row in rows)
    assert all(row["current"]["turn_latency_ms"] is not None for row in rows)
    assert all(row["jev"]["turn_latency_ms"] is not None for row in rows)
    assert all(row["current"]["reply"] == row["jev"]["reply"] for row in rows)
    assert not invoked_full
    assert report["current"]["accuracy"]["scored"] == len(rows)
    assert report["current"]["accuracy"]["correct"] == len(rows) - 1
    assert report["jev"]["accuracy"]["correct"] == len(rows)
    assert report["valid_pair_count"] == len(rows)
    assert not (tmp_path / "state.db").exists()


def test_invalid_classifier_route_is_not_reported_as_service_or_schema_error(monkeypatch, tmp_path):
    def current(_client, _model, _message):
        return "full", "bad route 'maybe' — failing open"

    def jev_evaluate(_state, _questions):
        return {"answers": {"route": {"value": "quick"}}}

    events, _invoked_full = _run(monkeypatch, tmp_path, current, jev_evaluate)
    rows = [event for kind, event in events if kind == "task"]
    summary = next(event["report"]["current"] for kind, event in events if kind == "done")

    assert all(row["current"]["error_kind"] == "invalid_route" for row in rows)
    assert all(row["current"]["error_kind"] not in ("transport_error", "schema_error") for row in rows)
    assert summary["invalid_route_count"] == len(rows)
    assert summary["transport_error_count"] == 0
    assert summary["schema_error_count"] == 0


def test_app_benchmark_reports_service_errors_without_leaking_keys(monkeypatch, tmp_path):
    monkeypatch.setenv("TYPESAFE_API_KEY", "benchmark-secret")

    def current(_client, _model, _message):
        return "quick", ""

    def jev(_state, _questions):
        raise RuntimeError("request failed with benchmark-secret")

    events, invoked_full = _run(monkeypatch, tmp_path, current, jev)
    rows = [event for kind, event in events if kind == "task"]
    done = next(event for kind, event in events if kind == "done")
    report = done["report"]

    assert all(not row["jev"]["valid"] for row in rows)
    assert all("RuntimeError" in row["jev"]["error"] for row in rows)
    assert report["jev"]["error_count"] == len(rows)
    assert report["valid_pair_count"] == 0
    assert report["error_pair_count"] == len(rows)
    assert report["jev"]["transport_error_count"] == len(rows)
    assert done["error"] == "No valid paired samples."
    assert "benchmark-secret" not in repr(events)
    assert not (tmp_path / "state.db").exists()
    assert not invoked_full


def test_app_benchmark_surfaces_missing_jev_configuration(monkeypatch, tmp_path):
    def current(_client, _model, _message):
        return "quick", ""

    def jev_evaluate(_state, _questions):
        raise jev.JEVError("TYPESAFE_API_KEY is not configured")

    events, _invoked_full = _run(monkeypatch, tmp_path, current, jev_evaluate)
    rows = [event for kind, event in events if kind == "task"]
    done = next(event for kind, event in events if kind == "done")

    assert all(row["jev"]["error"] == "TYPESAFE_API_KEY is not configured" for row in rows)
    assert done["report"]["jev"]["error_count"] == len(rows)
    assert done["report"]["jev"]["transport_error_count"] == len(rows)
    assert done["report"]["latency_delta_percent"] == {"classifier": None, "turn": None}


def test_app_benchmark_reports_jev_schema_errors_separately(monkeypatch, tmp_path):
    def current(_client, _model, _message):
        return "quick", ""

    def jev_evaluate(_state, _questions):
        raise jev.JEVError("JEV response has an invalid choice for 'route'")

    events, _invoked_full = _run(monkeypatch, tmp_path, current, jev_evaluate)
    rows = [event for kind, event in events if kind == "task"]
    summary = next(event["report"]["jev"] for kind, event in events if kind == "done")

    assert all(row["jev"]["error_kind"] == "schema_error" for row in rows)
    assert summary["schema_error_count"] == len(rows)
    assert summary["transport_error_count"] == 0


def test_percentiles_interpolate_and_deltas_use_valid_pairs():
    assert jev_arena._percentile([0, 10, 20, 30], 50) == 15
    assert jev_arena._percentile([0, 10, 20, 30], 95) == 28.5
    assert jev_arena._percentile([12], 95) == 12
    assert jev_arena._paired_delta([10, 30], [20, 30]) == 25
    assert jev_arena._paired_delta([0], [10]) is None
