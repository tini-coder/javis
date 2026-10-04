"""DETERMINISTIC EVAL — CRM overview first-visit effects are wired and play only once."""

from pathlib import Path

STATIC = Path(__file__).resolve().parents[2] / "tini" / "ops" / "static"


def _read(*parts):
    return STATIC.joinpath(*parts).read_text()


def test_script_is_loaded_and_views_use_its_hooks():
    assert "overview_fx.js" in _read("index.html")
    views = _read("js", "views.js")
    for hook in ("fxPlayOverview", "crmOverviewPlaying", "crm-ov-summary", "crm-ov-funnel"):
        assert hook in views


def test_count_up_plays_once_and_respects_reduced_motion():
    fx = _read("js", "overview_fx.js")
    assert "if (!crmStatsLoaded) return;" in fx and "if (crmOverviewPlayed) return;" in fx   # not before data, not twice
    assert "crmOverviewPlayed = true;" in fx
    assert "prefers-reduced-motion" in fx and "FX_REDUCED" in fx
    views = _read("js", "views.js")
    assert "crmStatsLoaded && !crmOverviewPlayed && !FX_REDUCED" in views   # later renders are static
    assert "async function finishCrmOverviewLoading" in views


def test_loader_never_leaves_the_skeleton_up_on_failure():
    views = _read("js", "views.js")
    catch = views[views.index("Failed to load CRM leads data"):]
    assert "finishCrmOverviewLoading()" in catch[:200]


def test_right_column_waits_then_reveals_and_funnel_has_no_scan_line():
    fx, views = _read("js", "overview_fx.js"), _read("js", "views.js")
    assert "fx-par-wait" in fx and "fx-par" in fx and "crmOverviewColClass()" in views
    assert 'classList.remove("fx-par-wait")' in fx                  # a failed load must not hide the column forever
    assert "fx-scan" not in fx and "fx-scan" not in views


def test_right_column_only_travels_straight_up():
    fx = _read("js", "overview_fx.js")
    column = fx[fx.index("Right column reveal"):fx.index("@keyframes fxParInner")]
    assert "translateY(30px)" in column and "translateY(20px)" in fx[fx.index("@keyframes fxParInner"):]
    for diagonal in ("translateX", "translate3d", "rotate", "perspective"):
        assert diagonal not in column
