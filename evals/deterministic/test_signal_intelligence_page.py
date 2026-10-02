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
    assert "renderRadarHTML" in views   # the Signals page now shows the content radar
