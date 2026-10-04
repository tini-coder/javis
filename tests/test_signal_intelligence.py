"""Deterministic tests for Signal Intelligence domain records."""

import sqlite3
from pathlib import Path
from unittest.mock import patch

import pytest

from tini.db import connect
from tini.ops.signal_intelligence import (
    add_opportunity,
    add_raw_signal,
    add_product_match,
    create_research_run,
    get_overview,
    handoff_to_crm,
    save_content_opportunity,
    signal_fingerprint,
    update_run,
    upsert_cluster,
)
from tini.ops.signal_intelligence import (
    _google_trends_signals,
    _opencli_social_signals,
    _youtube_discovery_signals,
    _youtube_trending_signals,
)


@pytest.fixture
def temp_db(tmp_path: Path) -> sqlite3.Connection:
    return connect(tmp_path)


def test_research_run_normalizes_query_and_deduplicates_active_runs(temp_db):
    first, created = create_research_run(temp_db, "  AI   meeting tools  ", ["youtube", "reddit", "reddit"])
    second, created_again = create_research_run(temp_db, "AI meeting tools", ["reddit"])

    assert created is True
    assert created_again is False
    assert first["id"] == second["id"]
    assert first["query"] == "AI meeting tools"
    assert first["requested_sources"] == ["reddit", "youtube"]


def test_discover_run_allows_empty_query_and_records_scope(temp_db):
    run, created = create_research_run(
        temp_db, "", ["youtube", "reddit"], mode="discover", region="global", category="SaaS"
    )

    assert created is True
    assert run["mode"] == "discover"
    assert run["query"] == ""
    assert run["region"] == "global"
    assert run["category"] == "SaaS"

    with pytest.raises(ValueError, match="requires at least one source"):
        create_research_run(temp_db, "", [], mode="discover")


def test_signal_discover_form_uses_fixed_vietnam_region_without_region_control():
    views = Path(__file__).parents[1] / "tini" / "ops" / "static" / "js" / "views.js"
    source = views.read_text(encoding="utf-8")

    assert 'id="signal-region"' not in source
    assert 'document.getElementById("signal-region")?.remove();' in source
    assert 'region: "vietnam"' in source
    assert 'id="signal-category"' in source
    assert 'id="signal-sources"' in source
    assert "Discover opportunities" in source


def test_youtube_discovery_uses_bounded_agent_reach_backend():
    completed = type("Completed", (), {
        "returncode": 0,
        "stderr": "",
        "stdout": '{"id":"video-1","title":"SaaS tools for freelancers"}\n',
    })()
    with patch("tini.ops.signal_intelligence.subprocess.run", return_value=completed) as run:
        signals = _youtube_discovery_signals("SaaS", "global", limit=10)

    command = run.call_args.args[0]
    assert command[:3] == ["yt-dlp", "--dump-json", "--flat-playlist"]
    assert command[-1] == "ytsearch10:SaaS"
    assert signals[0]["source_id"] == "video-1"
    assert signals[0]["canonical_url"].endswith("video-1")


def test_youtube_trending_uses_public_trending_feed():
    completed = type("Completed", (), {
        "returncode": 0,
        "stderr": "",
        "stdout": '{"id":"trend-1","title":"Trending topic"}\n',
    })()
    with patch("tini.ops.signal_intelligence.subprocess.run", return_value=completed) as run:
        signals = _youtube_trending_signals("vietnam", limit=10)

    assert run.call_args.args[0][-1] == "https://www.youtube.com/feed/trending"
    assert signals[0]["source"] == "youtube_trending"


def test_google_trends_reads_rss_without_claiming_search_volume():
    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def read(self):
            return b"<rss><channel><item><title>AI tools</title><link>https://trends.google.com/item</link><pubDate>today</pubDate></item></channel></rss>"

    with patch("tini.ops.signal_intelligence.urlopen", return_value=Response()) as open_url:
        signals = _google_trends_signals("AI tools", "vietnam")

    assert open_url.call_args.args[0].full_url == "https://trends.google.com/trending/rss?geo=VN"
    assert signals[0]["source"] == "trends"
    assert signals[0]["source_id"] == "https://trends.google.com/item"


def test_opencli_social_search_normalizes_reddit_and_facebook_results():
    completed = type("Completed", (), {
        "returncode": 0,
        "stderr": "",
        "stdout": '{"results":[{"id":"post-1","title":"Need CRM","selftext":"Looking for a simple CRM","permalink":"https://reddit.com/r/test/post-1"}]}',
    })()
    with patch("tini.ops.signal_intelligence.subprocess.run", return_value=completed) as run:
        signals = _opencli_social_signals("reddit", "CRM", limit=10)

    assert run.call_args.args[0][:4] == ["opencli", "reddit", "search", "CRM"]
    assert signals == [{
        "source": "reddit",
        "source_id": "post-1",
        "canonical_url": "https://reddit.com/r/test/post-1",
        "title": "Need CRM",
        "content_excerpt": "Looking for a simple CRM",
        "published_at": None,
        "collected_at": signals[0]["collected_at"],
    }]


def test_signal_fingerprint_is_stable_and_duplicate_insert_is_idempotent(temp_db):
    run, _ = create_research_run(temp_db, "CRM for salons", ["reddit"])
    signal = {
        "source": "Reddit",
        "source_id": "post-123",
        "title": "Simple CRM",
        "content_excerpt": "Need a simple CRM",
    }

    first_id, inserted = add_raw_signal(temp_db, run["id"], signal)
    second_id, inserted_again = add_raw_signal(temp_db, run["id"], {**signal, "title": "same post"})

    assert signal_fingerprint(signal) == signal_fingerprint({**signal, "title": "same post"})
    assert inserted is True
    assert inserted_again is False
    assert first_id == second_id


def test_restricted_signal_drops_excerpt_and_partial_run_preserves_source_state(temp_db):
    run, _ = create_research_run(temp_db, "CRM for salons", ["reddit", "trends"])
    signal_id, _ = add_raw_signal(temp_db, run["id"], {
        "source": "reddit",
        "source_id": "private-1",
        "content_excerpt": "private content must not escape",
        "access_state": "restricted",
    })
    row = temp_db.execute("SELECT content_excerpt, access_state FROM signal_raw_signals WHERE id = ?", (signal_id,)).fetchone()
    result = update_run(temp_db, run["id"], "PARTIAL", {
        "reddit": {"status": "completed", "count": 1},
        "trends": {"status": "unavailable", "message": "No configured connector", "raw": "secret"},
    })

    assert row[0] == ""
    assert row[1] == "restricted"
    assert result["status"] == "PARTIAL"
    assert result["source_results"][1]["status"] == "unavailable"
    assert "raw" not in result["source_results"][1]


def test_overview_exposes_component_scores_and_metrics(temp_db):
    run, _ = create_research_run(temp_db, "CRM for salons", ["reddit"])
    signal_id, _ = add_raw_signal(temp_db, run["id"], {
        "source": "reddit", "source_id": "post-1", "content_excerpt": "Need CRM",
    })
    cluster_id = upsert_cluster(temp_db, run["id"], {
        "topic": "CRM for salons", "audience": "salon owners", "category": "CRM",
        "intent_breakdown": {"evaluation": 2, "purchase": 1}, "confidence": 87,
        "confidence_rationale": "Multiple recent buying questions",
    })
    add_opportunity(temp_db, cluster_id, {
        "demand_score": 80, "intent_score": 75, "trend_score": 60,
        "competition_score": 30, "monetization_score": 90, "opportunity_score": 78,
        "confidence": 87, "recommended_action": "Compare affordable CRM tools",
        "action_rationale": "High evaluation intent with verified category demand",
    })
    update_run(temp_db, run["id"], "COMPLETED", {"reddit": {"status": "completed", "count": 1}})

    overview = get_overview(temp_db, run["id"])

    assert overview["metrics"] == {"signals": 1, "clusters": 1, "high_intent": 3, "opportunities": 1}
    assert overview["opportunities"][0]["opportunity_score"] == 78
    assert overview["opportunities"][0]["intent_breakdown"]["purchase"] == 1


def test_actions_preserve_links_and_handoff_is_idempotent(temp_db):
    run, _ = create_research_run(temp_db, "CRM for salons", ["reddit"])
    cluster_id = upsert_cluster(temp_db, run["id"], {
        "topic": "CRM for salons", "audience": "salon owners", "what_summary": "CRM",
        "confidence": 90, "confidence_rationale": "Recent evidence",
    })
    opportunity_id = add_opportunity(temp_db, cluster_id, {
        "intent_score": 80, "confidence": 90, "opportunity_score": 85,
        "action_rationale": "Strong buying intent",
    })

    content_id = save_content_opportunity(temp_db, cluster_id, opportunity_id, "Affordable CRM comparison")
    product_id = add_product_match(temp_db, opportunity_id, {
        "product_name": "Example CRM", "verification_state": "unverified",
        "match_rationale": "Matches the CRM category",
    })
    first_handoff = handoff_to_crm(temp_db, opportunity_id)
    second_handoff = handoff_to_crm(temp_db, opportunity_id)

    assert content_id.startswith("content-")
    assert product_id.startswith("product-")
    assert first_handoff["created"] is True
    assert second_handoff == {"handoff_id": first_handoff["handoff_id"], "lead_id": first_handoff["lead_id"], "created": False}
    assert temp_db.execute("SELECT COUNT(*) FROM social_leads WHERE channel_id = 'signal'").fetchone()[0] == 1