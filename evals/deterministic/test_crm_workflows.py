"""DETERMINISTIC EVAL — CRM workflows actually run on leads.

The #crm/workflows page used to be a mock: workflows lived in localStorage and
"Run first action" only relabelled a row. These pin the real engine: drafts
(never sends), delays that resume on tick(), branches, CRM updates, safeguards.
"""

from datetime import UTC, datetime, timedelta

import pytest

from tini.db import connect
from tini.services import workflows as wf

T0 = datetime(2026, 10, 3, 9, 0, tzinfo=UTC)


@pytest.fixture
def conn(tmp_path):
    c = connect(tmp_path)
    c.execute("INSERT INTO social_leads (channel_id, author_name, content_snippet, post_url, status) "
              "VALUES ('facebook', 'Lan', 'Cần tìm phần mềm CRM', 'https://fb.com/p/1', 'NEW')")
    c.commit()
    yield c
    c.close()


def lead(conn):
    return conn.execute("SELECT * FROM social_leads WHERE author_name = 'Lan'").fetchone()


def graph(nodes, edges, **opts):
    return {"nodes": [{"id": i, "type": t, "label": i, "config": c} for i, t, c in nodes],
            "edges": [dict(zip(("from", "to", "branch"), e)) for e in edges], **opts}


SEQUENCE = graph(
    [("hello", "action", {"channel": "facebook", "message": "Chào {name}, mình thấy bạn hỏi: {post}"}),
     ("wait", "delay", {"amount": 2, "unit": "days"}),
     ("check", "condition", {"event": "replied"}),
     ("won", "mutation", {"status": "WON", "tag": "closed"}),
     ("nudge", "action", {"channel": "facebook", "message": "Nhắc lại nhé {name}"})],
    [("hello", "wait"), ("wait", "check"), ("check", "won", "yes"), ("check", "nudge", "no")],
    stopOnReply=False)


def run_of(conn):
    return conn.execute("SELECT * FROM crm_workflow_runs").fetchone()


def test_action_drafts_a_personalised_message_and_never_sends(conn):
    wid = wf.save_workflow(conn, None, "Follow up", SEQUENCE)
    wf.start_runs(conn, wid, [lead(conn)["id"]], T0)
    [draft] = wf.list_drafts(conn)
    assert draft["body"] == "Chào Lan, mình thấy bạn hỏi: Cần tìm phần mềm CRM"
    assert draft["status"] == "pending"
    assert lead(conn)["status"] == "NEW", "a draft is not a sent message"


def test_delay_waits_then_tick_resumes_on_the_right_branch(conn):
    wid = wf.save_workflow(conn, None, "Follow up", SEQUENCE)
    wf.start_runs(conn, wid, [lead(conn)["id"]], T0)
    assert run_of(conn)["status"] == "waiting"
    assert wf.tick(conn, T0 + timedelta(days=1)) == 0, "woke up a day early"
    assert wf.tick(conn, T0 + timedelta(days=2)) == 1
    assert run_of(conn)["status"] == "done"
    assert len(wf.list_drafts(conn)) == 2, "no reply -> the 'no' branch drafts a nudge"


def test_yes_branch_updates_the_lead(conn):
    wid = wf.save_workflow(conn, None, "Follow up", SEQUENCE)
    wf.start_runs(conn, wid, [lead(conn)["id"]], T0)
    conn.execute("UPDATE social_leads SET status = 'RESPONDED'")
    wf.tick(conn, T0 + timedelta(days=3))
    assert lead(conn)["status"] == "WON"
    assert lead(conn)["tags"] == '["closed"]'


def test_reply_stops_the_sequence_before_another_message(conn):
    g = {**SEQUENCE, "stopOnReply": True}
    wid = wf.save_workflow(conn, None, "Follow up", g)
    wf.start_runs(conn, wid, [lead(conn)["id"]], T0)
    conn.execute("UPDATE social_leads SET status = 'RESPONDED'")
    wf.tick(conn, T0 + timedelta(days=3))
    assert run_of(conn)["status"] == "stopped"
    assert len(wf.list_drafts(conn)) == 1


def test_applying_twice_does_not_double_message(conn):
    wid = wf.save_workflow(conn, None, "Follow up", SEQUENCE)
    lid = lead(conn)["id"]
    wf.start_runs(conn, wid, [lid], T0)
    out = wf.start_runs(conn, wid, [lid], T0)
    assert out["started"] == [] and out["skipped"][0]["reason"] == "already running this workflow"


def test_marking_a_draft_sent_moves_the_lead_to_contacted(conn):
    wid = wf.save_workflow(conn, None, "Follow up", SEQUENCE)
    wf.start_runs(conn, wid, [lead(conn)["id"]], T0)
    wf.mark_draft(conn, wf.list_drafts(conn)[0]["id"], "sent")
    assert lead(conn)["status"] == "CONTACTED"
    assert wf.list_drafts(conn) == []


def test_invalid_workflows_are_refused_with_reasons(conn):
    bad = graph([("a", "action", {"message": ""}), ("c", "condition", {"event": "opened"})], [("a", "c")])
    errors = wf.validate(bad)
    assert any("needs a message" in e for e in errors)
    assert any("'replied' or 'converted'" in e for e in errors)
    wid = wf.save_workflow(conn, None, "Bad", bad)
    with pytest.raises(ValueError, match="not ready"):
        wf.start_runs(conn, wid, [lead(conn)["id"]], T0)


def test_a_loop_ends_the_run_instead_of_hanging(conn):
    loop = graph([("s", "safeguard", {}), ("m", "mutation", {"tag": "x"}), ("n", "mutation", {"tag": "y"})],
                 [("s", "m"), ("m", "n"), ("n", "m")])
    wid = wf.save_workflow(conn, None, "Loop", loop)
    wf.start_runs(conn, wid, [lead(conn)["id"]], T0)
    assert run_of(conn)["status"] == "failed"
