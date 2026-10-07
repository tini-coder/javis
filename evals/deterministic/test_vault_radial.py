"""DETERMINISTIC EVAL — the vault graph has a fifth, radial mode and every mode button is drawn."""

from pathlib import Path

STATIC = Path(__file__).resolve().parents[2] / "tini" / "ops" / "static" / "js"


def test_radial_is_a_vault_mode_with_its_layout_and_animation_branch():
    src = (STATIC / "markdown_graph.js").read_text(encoding="utf-8")
    assert 'const VAULT_MODES = ["galaxy", "cosmos", "grid", "orbit", "radial"]' in src
    assert "function drawVaultRadial(" in src and "vault-radial-deco" in src
    assert "vaultGraphMode === 'radial'" in src, "the frame loop must ease nodes to their radial slots"
    assert "mode === 'radial'" in src, "switching to the mode must compute the layout"


def test_radial_notes_are_hexagons_and_only_while_the_mode_is_on():
    src = (STATIC / "markdown_graph.js").read_text(encoding="utf-8")
    assert ".vault-node-group circle{clip-path:${hex}}" in src and "polygon(50% 0%, 93.3% 25%" in src
    # the rule is a <style> inside the decoration group, which every mode switch removes
    assert src.index("<style>.vault-node-group circle") > src.index('id="vault-radial-deco"')
    assert 'document.getElementById("vault-radial-deco")?.remove()' in src


def test_the_mode_buttons_come_from_the_one_list_so_a_new_mode_cannot_go_missing():
    markdown_graph = (STATIC / "markdown_graph.js").read_text(encoding="utf-8")
    views = (STATIC / "views.js").read_text(encoding="utf-8")
    assert "VAULT_MODES.map(m => document.getElementById(`btn-graph-mode-${m}`))" in markdown_graph
    assert 'typeof VAULT_MODES !== "undefined" ? VAULT_MODES' in views
    assert '["galaxy", "cosmos", "grid", "orbit"].map(mode' not in views
