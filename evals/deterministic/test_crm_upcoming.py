"""DETERMINISTIC EVAL — the CRM overview's "Next 14 days" lists real items.

It used to be five hard-coded tasks ("TIN-102", "Client onboarding call - Alex").
"""

from datetime import UTC, datetime

from tini.db import connect
from tini.ops.upcoming import upcoming
from tini.services import workflows as wf

NOW = datetime(2026, 10, 3, 9, 0, tzinfo=UTC)


def test_calendar_workflows_and_drafts_inside_the_window(tmp_path):
    conn = connect(tmp_path)
    conn.executemany("INSERT INTO calendar_events (title, start) VALUES (?, ?)", [
        ("Demo with An", "2026-10-05T10:00"),     # in the window
        ("Old meeting", "2026-09-01T10:00"),      # past
        ("Far future", "2026-11-30T10:00"),       # beyond 14 days
    ])
    lead_id = conn.execute("INSERT INTO social_leads (channel_id, author_name, content_snippet) "
                           "VALUES ('facebook', 'Lan', 'Cần CRM')").lastrowid
    graph = {"nodes": [{"id": "a", "type": "action", "config": {"message": "Hi {name}"}},
                       {"id": "d", "type": "delay", "config": {"amount": 3, "unit": "days"}},
                       {"id": "t", "type": "mutation", "config": {"tag": "x"}}],
             "edges": [{"from": "a", "to": "d"}, {"from": "d", "to": "t"}]}
    wf.start_runs(conn, wf.save_workflow(conn, None, "Follow up", graph), [lead_id], NOW)

    items = upcoming(conn, None, now=NOW)
    titles = [i["title"] for i in items]
    assert "Demo with An" in titles
    assert "Old meeting" not in titles and "Far future" not in titles
    assert "Follow up continues for Lan" in titles
    assert "Send email message to Lan" in titles
    assert [i["kind"] for i in items] == ["draft", "calendar", "workflow"], "sorted by when"
