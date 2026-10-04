"""DETERMINISTIC EVAL — the CRM overview shows only numbers computed from real leads."""

from pathlib import Path

from tini import db
from tini.ops import social_leads
from tini.tools import leads as leads_tool

STATIC = Path(__file__).resolve().parents[2] / "tini" / "ops" / "static" / "js"


def _add(conn, name, status="NEW", score=50):
    conn.execute("INSERT INTO social_leads (channel_id, author_name, content_snippet, status, intent_score, intent_level)"
                 " VALUES ('facebook', ?, 'need a crm', ?, ?, 'MEDIUM')", (name, status, score))
    conn.commit()


def test_mock_up_leads_are_flagged_and_not_counted(tmp_path):
    conn = db.connect(tmp_path)
    flagged = conn.execute("SELECT COUNT(*) FROM social_leads WHERE is_demo = 1").fetchone()[0]
    assert flagged == len(db.SAMPLE_LEAD_KEYS) == 6
    assert social_leads.get_crm_lead_stats(conn) == {"total": 0, "new": 0, "contacted": 0, "responded": 0, "won": 0}
    _add(conn, "Real Buyer", "WON")
    _add(conn, "Real Two", "NEW")
    assert social_leads.get_crm_lead_stats(conn) == {"total": 2, "new": 1, "contacted": 0, "responded": 0, "won": 1}


def test_flagging_never_touches_a_real_lead_and_is_idempotent(tmp_path):
    conn = db.connect(tmp_path)
    _add(conn, "Nguyễn Minh")            # same author as a sample row, different text
    conn.close()
    conn = db.connect(tmp_path)          # a second connect re-runs the migration
    real = conn.execute("SELECT is_demo FROM social_leads WHERE content_snippet = 'need a crm'").fetchone()
    assert real["is_demo"] == 0
    assert conn.execute("SELECT COUNT(*) FROM social_leads WHERE is_demo = 1").fetchone()[0] == 6


def test_agent_list_leads_hides_mock_up_rows(tmp_path):
    import json
    conn = db.connect(tmp_path)
    _add(conn, "Real Buyer")
    tool = next(t for t in leads_tool.make_tools(conn) if t.name == "list_leads")
    assert [row["author_name"] for row in json.loads(tool.fn())] == ["Real Buyer"]


def test_overview_has_no_invented_numbers_or_default_scores():
    views = (STATIC / "views.js").read_text()
    for invented in ("8.1% this month", "15.3% this month", "20.4% this month", "* 650", "|| 85", "|| 'MEDIUM'"):
        assert invented not in views
    assert "crmIntentBadge" in views and "Chưa chấm" in views
