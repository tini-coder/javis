"""DETERMINISTIC EVAL — the vault graph has a fifth, radial mode and every mode button is drawn."""

from pathlib import Path

STATIC = Path(__file__).resolve().parents[2] / "tini" / "ops" / "static" / "js"


def test_radial_is_a_vault_mode_with_its_layout_and_animation_branch():
    src = (STATIC / "markdown_graph.js").read_text(encoding="utf-8")
    assert 'const VAULT_MODES = ["galaxy", "cosmos", "grid", "orbit", "radial"]' in src
    assert "function drawVaultRadial(" in src and "vault-radial-deco" in src
    assert "vaultGraphMode === 'radial'" in src, "the frame loop must ease nodes to their radial slots"
    assert "mode === 'radial'" in src, "switching to the mode must compute the layout"


def test_radial_groups_are_rounded_hexagons_and_notes_stay_circles():
    src = (STATIC / "markdown_graph.js").read_text(encoding="utf-8")
    assert "function roundedHexagon(" in src and "roundedHexagon(ax, ay," in src
    assert "clip-path" not in src, "notes are not reshaped; only the group outline is a hexagon"
    assert 'document.getElementById("vault-radial-deco")?.remove()' in src


def test_the_mode_buttons_come_from_the_one_list_so_a_new_mode_cannot_go_missing():
    markdown_graph = (STATIC / "markdown_graph.js").read_text(encoding="utf-8")
    views = (STATIC / "views.js").read_text(encoding="utf-8")
    assert "VAULT_MODES.map(m => document.getElementById(`btn-graph-mode-${m}`))" in markdown_graph
    assert 'typeof VAULT_MODES !== "undefined" ? VAULT_MODES' in views
    assert '["galaxy", "cosmos", "grid", "orbit"].map(mode' not in views


def test_ring_labels_follow_the_arc_and_never_read_upside_down():
    src = (STATIC / "markdown_graph.js").read_text(encoding="utf-8")
    assert "function arcLabel(" in src and "<textPath" in src
    assert "Math.sin(mid) > 0" in src, "the lower half walks its path the other way so text stays upright"
