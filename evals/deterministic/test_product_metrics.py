"""DETERMINISTIC EVAL — monthly metrics rows are appended to the vault safely.

Append-only, confirm-before-write, confined to `07 - Products/`.
"""

import json

import pytest

from tini.ops import product_metrics as pm
from tini.tools import product_metrics as tool_mod

SEPT = {"month": "2026-09", "channel": "ads", "spend": 29_292_803, "orders": 47, "revenue": 46_530_000}


def call(vault, **kw):
    return json.loads(tool_mod.make_tool(str(vault)).fn(**kw))


def test_append_without_confirm_writes_nothing(tmp_path):
    out = call(tmp_path, action="append", product="Zoom Javis", **SEPT)
    assert out["written"] is False
    assert out["proposed_row"]["CPA"] == "623251" and out["proposed_row"]["ROAS"] == "1.59"
    assert not (tmp_path / "07 - Products").exists()


def test_confirmed_append_creates_note_then_adds_rows_without_touching_old_ones(tmp_path):
    call(tmp_path, action="append", product="Zoom Javis", confirm=True, **SEPT)
    note = tmp_path / "07 - Products" / "Zoom Javis" / "03-metrics.md"
    note.write_text(note.read_text(encoding="utf-8") + "\nNotes: keep this line.\n", encoding="utf-8")
    before = note.read_text(encoding="utf-8")
    call(tmp_path, action="append", product="Zoom Javis", confirm=True, **{**SEPT, "month": "2026-10", "orders": 50})
    after = note.read_text(encoding="utf-8")
    assert after.startswith(before.split("\nNotes:")[0])
    assert "Notes: keep this line." in after
    rows = call(tmp_path, action="read", product="Zoom Javis")["rows"]
    assert [r["Month"] for r in rows] == ["2026-09", "2026-10"]
    assert after.index("2026-10") < after.index("Notes:"), "new row joins the table, not the prose"


def test_duplicate_month_and_channel_is_refused(tmp_path):
    call(tmp_path, action="append", product="P", confirm=True, **SEPT)
    out = call(tmp_path, action="append", product="P", confirm=True, **SEPT)
    assert "already has a row" in out["error"]
    assert len(call(tmp_path, action="read", product="P")["rows"]) == 1


def test_profit_only_when_margin_is_given(tmp_path):
    assert call(tmp_path, action="append", product="P", **SEPT)["proposed_row"]["Profit"] == ""
    out = call(tmp_path, action="append", product="P", margin=0.9, **SEPT)
    assert out["proposed_row"]["Profit"] == str(round(46_530_000 * 0.9 - 29_292_803))


@pytest.mark.parametrize("name", ["../x", "a/b", "..", ".hidden", "", "a\\b"])
def test_product_name_cannot_escape_the_products_folder(tmp_path, name):
    with pytest.raises(pm.VaultError):
        pm.metrics_path(tmp_path, name)
    assert "error" in call(tmp_path, action="append", product=name, confirm=True, **SEPT)


def test_bad_month_and_read_of_missing_note(tmp_path):
    assert "month" in call(tmp_path, action="append", product="P", **{**SEPT, "month": "09/2026"})["error"]
    assert call(tmp_path, action="read", product="Nope")["rows"] == []


def test_tool_registered_only_when_vault_is_set(tmp_path):
    from evals.helpers import ScriptedClient, make_tini, response, text_block

    off = make_tini(tmp_path / "a", client=ScriptedClient([response([text_block("ok")])]))
    assert "product_metrics" not in off.tools._tools
    on = make_tini(tmp_path / "b", client=ScriptedClient([response([text_block("ok")])]), vault=str(tmp_path))
    assert "product_metrics" in on.tools._tools
