"""DETERMINISTIC EVAL — JEV arena normalization and isolated history."""

from __future__ import annotations

from tini import jev
from tini.config import Settings
from tini.ops import jev_arena


def test_model_arena_uses_shared_http_helper_and_keeps_usage(monkeypatch):
    task = jev_arena.SUITES["support-triage"]["tasks"][0]
    captured = {}

    def evaluate(state, questions):
        captured.update(state=state, questions=questions)
        return {
            "model": "jev-1",
            "answers": {
                "department": {"type": "choice", "value": "technical", "confidence": .8},
                "is_urgent": {"type": "noul", "value": 1.0},
                "frustration": {"type": "score", "value": 1.0},
            },
            "tokens_in": 12,
            "tokens_out": 3,
            "latency_ms": 17,
        }

    monkeypatch.setattr(jev, "evaluate_system_one", evaluate)

    result = jev_arena._jev(task)

    assert captured == {"state": task["state"], "questions": task["questions"]}
    assert result["answers"]["department"]["value"] == "technical"
    assert result["answers"]["department"]["confidence"] == .8
    assert (result["tokens_in"], result["tokens_out"]) == (12, 3)
    assert result["latency_ms"] == 17
    assert result["schema_error"] is None


def test_baseline_rejects_missing_question_answer():
    answers, error = jev_arena._normalize_answers({"department": "technical"}, {
        "department": {"type": "choice"}, "urgent": {"type": "noul"},
    })

    assert answers["department"]["value"] == "technical"
    assert error == "missing or invalid answer for 'urgent'"


def test_score_only_claims_accuracy_when_ground_truth_exists():
    answers = {"urgent": {"value": 1}, "team": {"value": "technical"}}
    assert jev_arena._score(answers, {}) == {"scored": 0, "passed": 0, "agreement": None}
    assert jev_arena._score(answers, {"urgent": 1, "team": "sales"}) == {
        "scored": 2, "passed": 1, "accuracy": .5,
    }


def test_hard_suite_covers_every_jev_question_type_with_ground_truth():
    suite = jev_arena.SUITES["hard-support-triage"]

    assert len(suite["tasks"]) == 3
    for task in suite["tasks"]:
        assert {question["type"] for question in task["questions"].values()} == {
            "noul", "choice", "score",
        }
        assert set(task["expected"]) == set(task["questions"])


def test_run_history_stays_in_jev_arena_directory(monkeypatch, tmp_path):
    task = {"id": "one", "state": "need this today", "questions": {"urgent": {"type": "noul"}},
            "expected": {"urgent": 1}}
    monkeypatch.setattr(jev_arena, "load_settings", lambda: Settings(home=tmp_path))
    monkeypatch.setattr(jev_arena, "_jev", lambda t: {"answers": {"urgent": {"value": 1}}})
    monkeypatch.setattr(jev_arena, "_baseline", lambda t, spec: {"answers": {"urgent": {"value": 0}}})
    events = []

    jev_arena.run_stream("", "openai:gpt-test", task, lambda kind, event: events.append((kind, event)))

    assert [kind for kind, _ in events] == ["task", "done"]
    assert (tmp_path / "jev-arena" / "history.jsonl").exists()
    assert not (tmp_path / "state.db").exists()
    result = events[0][1]
    assert result["jev"]["score"] == {"scored": 1, "passed": 1, "accuracy": 1.0}
    assert result["baseline"]["score"] == {"scored": 1, "passed": 0, "accuracy": 0.0}


def test_invalid_custom_task_is_a_visible_paired_error(monkeypatch, tmp_path):
    monkeypatch.setattr(jev_arena, "load_settings", lambda: Settings(home=tmp_path))
    events = []

    jev_arena.run_stream("", "openai:gpt-test", ["not", "a", "task"],
                         lambda kind, event: events.append((kind, event)))

    assert events[0][0] == "task"
    assert events[0][1]["jev"]["error"] == "task needs state and questions"
    assert events[0][1]["baseline"]["error"] == "task needs state and questions"
