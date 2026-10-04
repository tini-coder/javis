"""The triage graph workflow + its app.py wiring — scripted, zero network.

SCRIPTED-RESPONSE ORDER, read this before adding cases: with graph_workflows
ON, the FIRST scripted response is the triage classifier. A quick turn then
consumes one quick-reply response. A full turn consumes the retrieval gate
next, THEN the loop's responses — i.e. everything test_tool_trigger.py taught
you, shifted one response later.
"""

from __future__ import annotations

import json

import pytest

from evals.helpers import ScriptedClient, make_tini, response, text_block, tool_block
from tini.graph.workflows import triage
from tini.graph.workflows.triage import classify_message, todays_events


def last_meta(app) -> dict:
    """The persisted turn meta, exactly as a reopened thread would read it."""
    row = app.conn.execute(
        "SELECT meta FROM chat_log WHERE role='assistant' ORDER BY id DESC LIMIT 1"
    ).fetchone()
    return json.loads(row["meta"])


class Boom:
    """A client whose every call explodes — for the fail-open cases."""

    def __init__(self):
        from types import SimpleNamespace
        self.messages = SimpleNamespace(create=self._create)

    def _create(self, **kwargs):
        raise RuntimeError("boom")


def classify(reply_text: str):
    return classify_message(ScriptedClient([response([text_block(reply_text)])]),
                            "small-model", "hello")


@pytest.mark.parametrize("route", ["quick", "full"])
def test_jev_classifier_returns_a_valid_route(monkeypatch, route):
    monkeypatch.setattr(
        triage, "evaluate_system_one",
        lambda state, questions: {"answers": {"route": {"type": "choice", "value": route}}},
    )

    result, reason = classify_message(
        ScriptedClient([]), "small-model", "hello", jev_enabled=True
    )

    assert result == route
    assert reason == "JEV"


def test_invalid_jev_answer_falls_back_to_the_current_classifier(monkeypatch):
    monkeypatch.setattr(
        triage, "evaluate_system_one",
        lambda state, questions: {"answers": {"route": {"type": "choice", "value": "maybe"}}},
    )

    result, reason = classify_message(
        ScriptedClient([response([text_block('{"route":"quick"}')])]),
        "small-model", "hello", jev_enabled=True,
    )

    assert result == "quick"
    assert "JEV fallback" in reason


def test_jev_service_failure_falls_back_visibly_without_exposing_error(monkeypatch):
    def fail(state, questions):
        raise triage.JEVError("TYPESAFE_API_KEY=must-not-leak")

    monkeypatch.setattr(triage, "evaluate_system_one", fail)
    result, reason = classify_message(
        ScriptedClient([
            response([text_block('{"route":"full","reason":"needs action"}')])
        ]),
        "small-model", "schedule a swim", jev_enabled=True,
    )

    assert result == "full"
    assert "JEV fallback" in reason
    assert "must-not-leak" not in reason


def test_jev_disabled_uses_the_current_classifier_without_calling_jev(monkeypatch):
    def unused(*args, **kwargs):
        raise AssertionError("JEV must not run when disabled")

    monkeypatch.setattr(triage, "evaluate_system_one", unused)
    result, reason = classify_message(
        ScriptedClient([response([text_block('{"route":"quick"}')])]),
        "small-model", "hello", jev_enabled=False,
    )

    assert (result, reason) == ("quick", "")


def test_classifier_parses_routes_and_fails_open_on_garbage():
    assert classify('{"route": "quick", "reason": "just a greeting"}') == (
        "quick", "just a greeting")
    assert classify('{"route": "full", "reason": "needs calendar"}')[0] == "full"
    # every malformed shape falls open to full — capability over latency
    assert classify("no json here at all")[0] == "full"
    assert classify('{"route": "sideways"}')[0] == "full"
    assert classify_message(Boom(), "small-model", "hi")[0] == "full"


def test_todays_events_reads_the_ics(tmp_path):
    assert todays_events(tmp_path) == "(no calendar)"
    from datetime import datetime
    today = datetime.now().strftime("%Y%m%d")
    (tmp_path / "calendar.ics").write_text(
        "BEGIN:VCALENDAR\nBEGIN:VEVENT\nSUMMARY:swim\n"
        f"DTSTART:{today}T090000\nEND:VEVENT\nEND:VCALENDAR\n", encoding="utf-8")
    assert todays_events(tmp_path) == "swim"


def test_flag_off_is_byte_for_byte_the_old_world(tmp_path):
    gate = response([text_block('{"retrieve": false, "query": "", "reason": "test"}')])
    app = make_tini(tmp_path / "home",
                    client=ScriptedClient([gate, response([text_block("Hi!")])]),
                    graph_workflows=False)
    events = []
    result = app.respond("hello", observer=lambda k, ev: events.append(k))
    assert result.reply == "Hi!"
    assert not any(k in ("graph_start", "route", "graph_end") for k in events)
    meta = last_meta(app)
    assert meta["graph"] is None


def test_quick_turn_answers_on_the_small_model_and_skips_the_gate(tmp_path):
    script = [
        response([text_block('{"route": "quick", "reason": "just thanks"}')]),  # triage
        response([text_block("You're welcome!")]),                              # quick reply
    ]
    app = make_tini(tmp_path / "home", client=ScriptedClient(script),
                    graph_workflows=True, small_model="small-model")
    events: list[tuple[str, dict]] = []
    result = app.respond("thanks!", observer=lambda k, ev: events.append((k, ev)))

    assert result.reply == "You're welcome!"
    assert result.iterations == 1 and result.tool_calls == []
    kinds = [k for k, _ in events]
    assert "graph_start" in kinds and "route" in kinds and "graph_end" in kinds
    assert "gate" not in kinds, "quick turns never touch memory retrieval"
    assert "llm" not in kinds, "quick turns never wake the big model's loop"
    meta = last_meta(app)
    assert meta["graph"]["route"] == "quick"
    assert meta["graph"]["reason"] == "just thanks"
    assert meta["gate"] is None
    assert meta["model"] == "small-model"          # honest per-path model


def test_full_turn_runs_the_real_loop_with_both_funnel_stages(tmp_path):
    script = [
        response([text_block('{"route": "full", "reason": "wants an event"}')]),   # triage
        response([text_block('{"retrieve": false, "query": "", "reason": "n"}')]),  # gate
        response([tool_block("create_event", {"title": "Swim", "start": "2026-08-01 09:00",
                                              "end": "2026-08-01 10:00"})], "tool_use"),
        response([text_block("Booked!")]),
    ]
    app = make_tini(tmp_path / "home", client=ScriptedClient(script),
                    graph_workflows=True)
    events: list[str] = []
    result = app.respond("swim saturday 9am", observer=lambda k, ev: events.append(k))

    assert result.reply == "Booked!"
    assert result.tool_calls and result.tool_calls[0]["tool"] == "create_event"
    assert "route" in events and "gate" in events   # both funnel stages recorded
    meta = last_meta(app)
    assert meta["graph"]["route"] == "full"
    assert meta["gate"] is not None
    assert meta["model"] == app.settings.model
    assert "full_agent" in meta["graph"]["path"]


def test_broken_classifier_fails_open_to_the_full_loop(tmp_path):
    script = [
        response([text_block("not json — classifier had a bad day")]),               # triage
        response([text_block('{"retrieve": false, "query": "", "reason": "n"}')]),   # gate
        response([text_block("Still here.")]),                                        # loop
    ]
    app = make_tini(tmp_path / "home", client=ScriptedClient(script),
                    graph_workflows=True)
    assert app.respond("hello?").reply == "Still here."


def test_broken_graph_engine_fails_open_to_the_plain_loop(tmp_path, monkeypatch):
    """Layer two: even if graph construction itself explodes, respond() answers."""
    from tini.graph.workflows import triage

    def explode(**kwargs):
        raise RuntimeError("graph machinery on fire")
    monkeypatch.setattr(triage, "build_triage_graph", explode)
    script = [
        response([text_block('{"retrieve": false, "query": "", "reason": "n"}')]),   # gate
        response([text_block("Saved by the loop.")]),
    ]
    app = make_tini(tmp_path / "home", client=ScriptedClient(script),
                    graph_workflows=True)
    events: list[str] = []
    result = app.respond("hello", observer=lambda k, ev: events.append(k))
    assert result.reply == "Saved by the loop."
    assert "graph_end" in events                     # the failure is on tape
    meta = last_meta(app)
    assert meta["graph"] is None                     # no route happened — honest meta


def test_jev_full_turn_reuses_the_bundled_memory_answer_and_skips_the_gate_call(
        tmp_path, monkeypatch):
    """One JEV request answers route AND memory, so the full path must not spend
    a second small-model call on the retrieval gate. The script has NO gate
    response — a gate call would hand the loop the wrong reply."""
    asked = []

    def fake_jev(state, questions):
        asked.append(set(questions))
        return {"answers": {"route": {"type": "choice", "value": "full"},
                            "memory": {"type": "choice", "value": "skip"}}}

    monkeypatch.setattr(triage, "evaluate_system_one", fake_jev)
    app = make_tini(tmp_path / "home",
                    client=ScriptedClient([response([text_block("Done.")])]),
                    jev_enabled=True)
    events: list[tuple[str, dict]] = []
    result = app.respond("what's 2+2", observer=lambda k, ev: events.append((k, ev)))

    assert result.reply == "Done."
    assert asked == [{"route", "memory"}], "exactly one JEV request for both decisions"
    gate = [(ev["decision"], ev["reason"]) for k, ev in events if k == "gate"]
    assert gate == [("skip", "JEV")]


def test_jev_without_a_memory_answer_falls_back_to_the_normal_gate(tmp_path, monkeypatch):
    monkeypatch.setattr(
        triage, "evaluate_system_one",
        lambda state, questions: {"answers": {"route": {"type": "choice", "value": "full"},
                                              "memory": {"type": "choice", "value": "??"}}},
    )
    from tini.memory import retrieval_gate

    def gate_jev_down(state, questions):
        raise retrieval_gate.JEVError("down")

    monkeypatch.setattr(retrieval_gate, "evaluate_system_one", gate_jev_down)
    script = [
        response([text_block('{"retrieve": false, "query": "", "reason": "llm gate"}')]),
        response([text_block("Fine.")]),
    ]
    app = make_tini(tmp_path / "home", client=ScriptedClient(script), jev_enabled=True)
    events: list[tuple[str, dict]] = []
    assert app.respond("hi there", observer=lambda k, ev: events.append((k, ev))).reply == "Fine."
    gate = [ev for k, ev in events if k == "gate"]
    assert gate and gate[0]["reason"] == "JEV fallback (JEVError); llm gate"
