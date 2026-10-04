"""DETERMINISTIC EVAL — affiliate tracker: terms, links tied to content and leads, per-link EPC/CVR."""

import json
from pathlib import Path

import pytest

from evals.helpers import ScriptedClient, make_tini, response, text_block
from tini import db
from tini.memory.procedural.loader import SkillLoader
from tini.ops import affiliate as aff
from tini.tools import affiliate as tool


@pytest.fixture
def conn(tmp_path):
    return db.connect(tmp_path)


def _setup(conn):
    aff.track_program(conn, "HeyGen", name="HeyGen", reward_type="cps_recurring", reward_value="30%", cookie_days=60)
    aff.add_link(conn, "heygen", "yt-review", "https://x.co/a", content_ref="Video: HeyGen review")
    aff.add_link(conn, "heygen", "post-tips", content_ref="Video: HeyGen review")


def test_report_ratios_and_rollups(conn):
    _setup(conn)
    aff.record_stats(conn, "heygen", "yt-review", "2026-09", clicks=250, conversions=10, earnings=500_000)
    aff.record_stats(conn, "heygen", "post-tips", "2026-09", clicks=50, conversions=0, earnings=0)
    rep = aff.report(conn)
    top = rep["links"][0]
    assert (top["label"], top["cvr"], top["epc"]) == ("yt-review", 0.04, 2000)
    assert rep["by_program"][0]["clicks"] == 300 and rep["by_content"][0]["links"] == 2
    assert rep["links"][1]["epc"] == 0


def test_record_replaces_month_and_report_filters_by_month(conn):
    _setup(conn)
    aff.record_stats(conn, "heygen", "yt-review", "2026-08", 100, 1, 100)
    aff.record_stats(conn, "heygen", "yt-review", "2026-09", 100, 2, 200)
    aff.record_stats(conn, "heygen", "yt-review", "2026-09", 100, 3, 300)
    assert aff.report(conn, "2026-09")["links"][0]["earnings"] == 300
    assert aff.report(conn)["links"][0]["earnings"] == 400


def test_links_tie_to_leads_and_unlinked_joined_programs_surface(conn):
    _setup(conn)
    conn.execute("INSERT INTO social_leads (channel_id, author_name, content_snippet) VALUES ('facebook','a','need a video tool')")
    lead = conn.execute("SELECT id FROM social_leads").fetchone()["id"]
    aff.add_link(conn, "heygen", "dm-lead", lead_id=lead)
    aff.record_stats(conn, "heygen", "dm-lead", "2026-09", 5, 1, 120)
    aff.track_program(conn, "synthesia", status="joined")
    rep = aff.report(conn)
    assert rep["from_leads"] == {"links": 1, "earnings": 120}
    assert rep["programs_without_links"] == [{"slug": "synthesia", "status": "joined"}]
    with pytest.raises(aff.AffiliateError):
        aff.add_link(conn, "heygen", "bad", lead_id=999)


def test_bad_input_is_refused(conn):
    _setup(conn)
    for args in (("heygen", "yt-review", "2026-13", 1, 1, 1), ("heygen", "yt-review", "2026-09", 1, 5, 1),
                 ("heygen", "nope", "2026-09", 1, 1, 1), ("ghost", "x", "2026-09", 1, 1, 1)):
        with pytest.raises(aff.AffiliateError):
            aff.record_stats(conn, *args)
    with pytest.raises(aff.AffiliateError):
        aff.track_program(conn, "heygen", status="maybe")


def test_track_update_keeps_unspecified_fields(conn):
    _setup(conn)
    row = aff.track_program(conn, "heygen", status="joined")
    assert (row["status"], row["reward_value"], row["cookie_days"]) == ("joined", "30%", 60)


def test_tool_wrapper_returns_json_errors(conn, monkeypatch):
    monkeypatch.delenv("PARTNERSTACK_API_KEY", raising=False)
    t = tool.make_tool(conn)
    assert "PARTNERSTACK_API_KEY" in json.loads(t.fn("search", query="ai"))["error"]
    assert json.loads(t.fn("report"))["links"] == []
    assert "not tracked" in json.loads(t.fn("link", program="x", label="y"))["error"]
    assert "unknown action" in json.loads(t.fn("nope"))["error"]


def test_tool_is_opt_in(tmp_path, monkeypatch):
    monkeypatch.delenv("TINI_AFFILIATE", raising=False)
    assert "affiliate" not in make_tini(tmp_path / "a", client=ScriptedClient([response([text_block("ok")])])).tools._tools
    monkeypatch.setenv("TINI_AFFILIATE", "1")
    assert "affiliate" in make_tini(tmp_path / "b", client=ScriptedClient([response([text_block("ok")])])).tools._tools


def test_skill_trigger():
    loader = SkillLoader([Path(__file__).resolve().parents[2] / "skills"])
    assert "affiliate-tracking" in str(loader.match("link affiliate nào hiệu quả nhất, cookie bao nhiêu ngày"))


def _fake_pages(monkeypatch, pages):
    calls = []

    class Page:
        def __init__(self, body):
            self.body = body
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False
        def read(self):
            return json.dumps(self.body).encode()

    def opener(req, timeout=0):
        calls.append(req.full_url)
        return Page(pages[len(calls) - 1])
    monkeypatch.setattr(aff.urllib.request, "urlopen", opener)
    return calls


def _ps(key, name, status, url="", rate=30):
    return {"key": key, "company": {"name": name}, "status": status,
            "offers": [{"base_rate": rate, "currency": "usd", "type": "percentage"}],
            "link": {"url": url} if url else None}


def test_partnerstack_sync_maps_status_terms_links_and_follows_cursor(conn, monkeypatch):
    monkeypatch.setenv("PARTNERSTACK_API_KEY", "k")
    calls = _fake_pages(monkeypatch, [
        {"data": {"items": [_ps("p1", "Hey Gen", "active", "https://hg.co/me")], "has_more": True}},
        {"data": {"items": [_ps("p2", "Zoom", "application-pending")], "has_more": False}}])
    aff.track_program(conn, "hey-gen", notes="mine", cookie_days=60)
    aff.add_link(conn, "hey-gen", "partnerstack", content_ref="Video: review")
    out = aff.sync_partnerstack(conn)
    assert out["programs_synced"] == 2 and out["links_synced"] == 1
    assert "starting_after=p1" in calls[1]
    rows = {r["slug"]: dict(r) for r in conn.execute("SELECT * FROM affiliate_programs")}
    assert (rows["hey-gen"]["status"], rows["hey-gen"]["reward_value"]) == ("joined", "30 usd")
    assert (rows["hey-gen"]["notes"], rows["hey-gen"]["cookie_days"]) == ("mine", 60)
    assert rows["zoom"]["status"] == "watching"
    link = conn.execute("SELECT url, content_ref FROM affiliate_links").fetchone()
    assert (link["url"], link["content_ref"]) == ("https://hg.co/me", "Video: review")


def test_partnerstack_sync_errors_are_plain(conn, monkeypatch):
    monkeypatch.delenv("PARTNERSTACK_API_KEY", raising=False)
    with pytest.raises(aff.AffiliateError, match="not set"):
        aff.sync_partnerstack(conn)
    monkeypatch.setenv("PARTNERSTACK_API_KEY", "bad")

    def denied(req, timeout=0):
        raise aff.urllib.error.HTTPError(req.full_url, 401, "no", {}, None)
    monkeypatch.setattr(aff.urllib.request, "urlopen", denied)
    with pytest.raises(aff.AffiliateError, match="rejected the key"):
        aff.sync_partnerstack(conn)


def test_partnerstack_empty_answer_says_what_it_saw(conn, monkeypatch):
    monkeypatch.setenv("PARTNERSTACK_API_KEY", "k")
    _fake_pages(monkeypatch, [{"status": 200, "data": {"results": [{"x": 1}]}}])
    out = aff.sync_partnerstack(conn)
    assert out["programs_synced"] == 0
    assert "'results'" in out["note"] and "do not assume" in out["note"]


def _listing(key, name, desc, offers, category=()):
    return {"key": key, "name": name, "description": desc, "website": f"{name.lower()}.com",
            "category": list(category), "offers": offers}


PCT30 = {"base_rate": 30, "currency": "USD", "type_": "percent", "description": "30% of every payment, lifetime"}


def test_marketplace_search_matches_whole_words_and_dedupes_offers(monkeypatch):
    monkeypatch.setenv("PARTNERSTACK_API_KEY", "k")
    _fake_pages(monkeypatch, [{"data": {"items": [
        _listing("a", "SoftSync", "AI video CRM, lifetime recurring", [PCT30, PCT30]),
        _listing("b", "Said", "said things about trains", [PCT30]),
        _listing("c", "VideoCo", "AI video editor, one-off $20", [{"base_rate": 20, "currency": "USD", "type_": "flat"}]),
    ], "has_more": False}}])
    out = aff.search_marketplace("AI video")
    assert [p["slug"] for p in out["programs"]] == ["softsync", "videoco"]  # "said" is not the word "ai"
    assert out["programs"][0]["offers"] == ["30 USD (percent)"]
    assert "Cookie days are not published" in out["note"]


def test_marketplace_recurring_filter_and_limit(monkeypatch):
    monkeypatch.setenv("PARTNERSTACK_API_KEY", "k")
    _fake_pages(monkeypatch, [{"data": {"items": [
        _listing("a", "SoftSync", "AI video CRM, lifetime recurring", [PCT30]),
        _listing("c", "VideoCo", "AI video editor, one-off $20", [{"base_rate": 20, "currency": "USD", "type_": "flat"}]),
    ], "has_more": False}}])
    assert [p["slug"] for p in aff.search_marketplace("ai video", recurring=True)["programs"]] == ["softsync"]
    _fake_pages(monkeypatch, [{"data": {"items": [_listing(str(i), f"P{i}", "ai tool", [PCT30]) for i in range(9)],
                                        "has_more": False}}])
    assert len(aff.search_marketplace("ai", limit=3)["programs"]) == 3


def test_marketplace_search_needs_key_and_reports_http_errors(monkeypatch):
    monkeypatch.delenv("PARTNERSTACK_API_KEY", raising=False)
    with pytest.raises(aff.AffiliateError, match="search_web"):
        aff.search_marketplace("ai")
    monkeypatch.setenv("PARTNERSTACK_API_KEY", "k")

    def down(req, timeout=0):
        raise OSError("offline")
    monkeypatch.setattr(aff.urllib.request, "urlopen", down)
    with pytest.raises(aff.AffiliateError, match="unreachable"):
        aff.search_marketplace("ai")
