"""DETERMINISTIC EVAL — the learning loop: results become lessons only after a human says yes.

A fake model client stands in for the cheap model, so these pin the plumbing: lead status
changes are logged by the database itself, nothing is asked of the model without new data,
a failed call is retried on the same data, and only an approved lesson reaches the brain.
"""

import json
from types import SimpleNamespace

import pytest

from tini.db import add_feedback, connect
from tini.memory import lessons
from tini.memory.brain import brain_dir

LESSON = {"kind": "hypothesis", "lesson": "Leads HIGH trên Facebook phản hồi nhiều hơn.",
          "evidence": "4/5 lead HIGH responded", "applies_to": "facebook"}


class FakeClient:
    def __init__(self, reply=None, fail=False):
        self.calls, self.reply, self.fail = [], reply, fail
        self.messages = self

    def create(self, **kw):
        self.calls.append(kw["messages"][0]["content"])
        if self.fail:
            raise RuntimeError("provider down")
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(self.reply))])


@pytest.fixture
def conn(tmp_path):
    c = connect(tmp_path)
    for i in range(5):
        c.execute("INSERT INTO social_leads (channel_id, author_name, content_snippet, intent_level) "
                  "VALUES ('facebook', ?, 'cần khóa học AI', 'HIGH')", (f"lead {i}",))
    c.commit()
    yield c
    c.close()


def move_leads(conn, status="RESPONDED"):
    conn.execute("UPDATE social_leads SET status = ? WHERE author_name LIKE 'lead %'", (status,))
    conn.commit()


def test_the_database_logs_every_status_change_and_only_changes(conn):
    move_leads(conn)
    move_leads(conn)   # same status again: not a change
    assert conn.execute("SELECT COUNT(*) FROM lead_status_log").fetchone()[0] == 5


def test_no_new_data_means_no_model_call(conn):
    client = FakeClient({"lessons": [LESSON]})
    assert lessons.propose_if_due(conn, client, "small").status == "not_due"
    assert client.calls == []


def test_outcomes_become_a_pending_proposal_and_are_read_once(conn):
    move_leads(conn)
    add_feedback(conn, "s", -1, comment="viết ngắn hơn")
    client = FakeClient({"lessons": [LESSON]})
    out = lessons.propose_if_due(conn, client, "small")
    assert out.status == "completed" and out.proposed == 1
    assert "facebook / HIGH -> RESPONDED: 5" in client.calls[0] and "viết ngắn hơn" in client.calls[0]
    assert lessons.list_proposals(conn)[0]["lesson"] == LESSON["lesson"]
    assert lessons.propose_if_due(conn, client, "small").status == "not_due"   # cursor moved
    assert len(client.calls) == 1


def test_a_failed_call_keeps_the_data_for_the_next_run(conn):
    move_leads(conn)
    assert lessons.propose_if_due(conn, FakeClient(fail=True), "small").status == "failed"
    retry = FakeClient({"lessons": [LESSON]})
    assert lessons.propose_if_due(conn, retry, "small").proposed == 1


def test_only_an_approved_lesson_reaches_the_brain(conn, tmp_path):
    move_leads(conn)
    lessons.propose_if_due(conn, FakeClient({"lessons": [LESSON, {**LESSON, "lesson": "Bài thứ hai."}]}), "small")
    second, first = lessons.list_proposals(conn)
    history = brain_dir(tmp_path) / "references" / "history.md"
    lessons.reject(conn, second["id"])
    assert not history.exists()
    lessons.approve(conn, tmp_path, first["id"])
    text = history.read_text(encoding="utf-8")
    assert "Hypothesis: Leads HIGH trên Facebook" in text and "Evidence: 4/5" in text
    assert "Bài thứ hai" not in text and lessons.list_proposals(conn) == []
    with pytest.raises(ValueError):
        lessons.approve(conn, tmp_path, first["id"])   # decided once


def test_demo_leads_are_not_evidence(conn):
    conn.execute("UPDATE social_leads SET is_demo = 1 WHERE author_name LIKE 'lead %'")
    move_leads(conn)
    assert lessons.collect(conn)["events"] == []
