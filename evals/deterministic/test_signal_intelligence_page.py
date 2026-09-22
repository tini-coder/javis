"""Dashboard contract tests for Signal Intelligence."""

from pathlib import Path


ROOT = Path(__file__).parents[2]


def test_signal_intelligence_route_and_contract_are_exposed():
    dashboard = (ROOT / "tini" / "ops" / "dashboard.py").read_text(encoding="utf-8")
    main = (ROOT / "tini" / "ops" / "static" / "js" / "main.js").read_text(encoding="utf-8")
    index = (ROOT / "tini" / "ops" / "static" / "index.html").read_text(encoding="utf-8")
    views = (ROOT / "tini" / "ops" / "static" / "js" / "views.js").read_text(encoding="utf-8")

    for path in (
        "/api/signal-intelligence/overview",
        "/api/signal-intelligence/runs",
        "/api/signal-intelligence/clusters/",
        "/api/signal-intelligence/opportunities/",
    ):
        assert path in dashboard
    assert 'href="#crm/signals"' in index
    assert '"crm/signals"' in main
    assert "renderSignalIntelligenceHTML" in views


def test_signal_intelligence_ui_contract_has_honest_states_and_dimensions():
    views = (ROOT / "tini" / "ops" / "static" / "js" / "views.js").read_text(encoding="utf-8")
    for text in ("No research runs yet", "partial", "stale", "WHAT", "WHY", "BUY", "WHEN", "ACTION", "confidence", "Evidence", "Product matches", "All intent", "Reset", "Research a topic", "Discover opportunities", "youtube_trending", "pinterest_trends", "exploding_topics", "google_discover"):
        assert text in views


def test_signal_intelligence_action_contract_is_present():
    dashboard = (ROOT / "tini" / "ops" / "dashboard.py").read_text(encoding="utf-8")
    views = (ROOT / "tini" / "ops" / "static" / "js" / "views.js").read_text(encoding="utf-8")
    assert "/api/signal-intelligence/clusters/" in dashboard
    assert "/content" in dashboard
    assert "/handoff" in dashboard
    assert "saveSignalContent" in views
    assert "handoffSignalOpportunity" in views
    assert "item.cluster_id || item.id" in views
    assert "Send to lead" in views
    assert 'fetch("/api/crm/leads/stats")' in views
    assert "crmLeadStatsData.total" in views


def test_empty_query_api_requests_are_routed_to_discover_mode():
    dashboard = (ROOT / "tini" / "ops" / "dashboard.py").read_text(encoding="utf-8")
    views = (ROOT / "tini" / "ops" / "static" / "js" / "views.js").read_text(encoding="utf-8")
    assert '"discover" if not str(query).strip() else "research"' in dashboard
    assert 'data-mode="${signalMode}"' in views
    assert 'const mode = form?.dataset.mode || signalMode;' in views
    assert 'body: JSON.stringify({query, sources, mode, category, region: "vietnam"' in views
    assert 'select.id = "signal-sources"' in views
    assert 'document.getElementById("signal-region")?.remove()' in views
    assert 'if str(mode).strip().lower() == "discover":' in dashboard
    assert 'if (mode === "discover") query.value = "";' in views
    assert "if (signalLoading) {" in views
    assert "signalPollTimer = setTimeout(loadSignalOverview, 500);" in views
    assert "await loadSignalOverview();" in views
    assert 'const controls = submit?.parentElement || form;' in views
    assert 'controls.insertBefore(dropdown, submit);' in views
    assert 'id="signal-source-chips"' in views
    assert 'signal-source-chip' in views
    assert '<header class="page-section-head"><div class="signal-mode-toggle">' in views
    assert '<form class="signal-run-form"' in views


def test_signal_intelligence_has_no_provider_payload_or_private_excerpt_contract():
    source = (ROOT / "tini" / "ops" / "signal_intelligence.py").read_text(encoding="utf-8")
    assert "_public_source_result" in source
    assert "ACCESS_STATES" in source
    assert "_youtube_discovery_signals" in source
    assert "ytsearch" in source
    assert "_opencli_social_signals" in source
    assert '"opencli", platform, "search"' in source
    assert "raw" not in source.split("def _public_source_result", 1)[1].split("def validate_query", 1)[0]