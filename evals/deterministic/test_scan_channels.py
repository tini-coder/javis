"""DETERMINISTIC EVAL — the Scan page hides Google Maps and switches LinkedIn and TikTok off."""

import json
from pathlib import Path

import pytest

from tini import db
from tini.ops import social_leads
from tini.tools import leads as leads_tool

SRC = Path(__file__).resolve().parents[2] / "tini" / "ops"


def test_summary_hides_google_maps_and_flags_disabled_channels(tmp_path):
    conn = db.connect(tmp_path)
    cards = {c["id"]: c for c in social_leads.get_social_channels_summary(conn)}
    assert "google_maps" not in cards
    assert cards["linkedin"]["disabled"] is True and cards["tiktok"]["disabled"] is True
    assert cards["facebook"]["disabled"] is False and cards["rss"]["disabled"] is False
    # hidden, not deleted: the row and its leads are still in the database
    assert conn.execute("SELECT COUNT(*) FROM social_channels WHERE id = 'google_maps'").fetchone()[0] == 1


def test_a_disabled_channel_cannot_be_scanned_from_the_api_the_agent_or_the_thread(tmp_path):
    conn = db.connect(tmp_path)
    for channel in ("linkedin", "tiktok", "google_maps"):
        assert social_leads.scan_blocked_reason(channel)
        assert social_leads.trigger_scan_job(conn, channel)["status"] == "disabled"
        with pytest.raises(ValueError):
            social_leads.start_scan_job(tmp_path, channel)
    assert conn.execute("SELECT COUNT(*) FROM scan_jobs WHERE channel_id IN ('linkedin','tiktok','google_maps')").fetchone()[0] == 0
    assert social_leads.scan_blocked_reason("facebook") is None and social_leads.scan_blocked_reason("rss") is None
    tool = next(t for t in leads_tool.make_tools(conn) if t.name == "trigger_lead_scan")
    assert json.loads(tool.fn("tiktok"))["status"] == "disabled"


def test_dashboard_refuses_the_scan_request_and_the_card_is_dimmed():
    dashboard = (SRC / "dashboard.py").read_text()
    assert "social_leads.scan_blocked_reason(ch_id)" in dashboard and "409" in dashboard
    views = (SRC / "static" / "js" / "views.js").read_text()
    css = (SRC / "static" / "style.css").read_text()
    assert '" off"' in views and ".social-card.off{opacity:.5}" in css and "ch.disabled" in views
    assert "Number(!!a.disabled) - Number(!!b.disabled)" in views         # switched-off cards sort last
