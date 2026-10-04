"""DETERMINISTIC EVAL — marketing arithmetic is exact, and the tool/skill are wired in.

Reference month: spend 29,292,803d, 47 orders at 990k -> CPA 623,251d, ROAS 1.59.
"""

import json
from pathlib import Path

from evals.helpers import ScriptedClient, response, text_block
from tini.memory.procedural.loader import SkillLoader
from tini.ops import marketing_metrics as mm
from tini.runtime.session import DEFAULT_SOUL
from tini.tools import marketing

SEPT = {"spend": 29_292_803, "orders": 47, "revenue": 47 * 990_000}


def test_cpa_and_roas_for_the_reference_month():
    assert round(mm.compute("cpa", SEPT)["value"]) == 623_251
    assert mm.compute("roas", SEPT)["value"] == 1.5884


def test_break_even_roas_from_margin_share_or_percent():
    assert mm.compute("breakeven_roas", {"margin": 0.6})["value"] == 1.6667
    assert mm.compute("breakeven_roas", {"margin": 60})["value"] == 1.6667


def test_affiliate_commission_can_turn_a_profit_into_a_loss():
    net = mm.compute("affiliate_net_margin", {"margin": 0.9, "commission_rate": 0.3})["value"]
    assert net == 0.6
    assert mm.compute("profit", {**SEPT, "margin": 0.9})["value"] > 0
    assert mm.compute("profit", {**SEPT, "margin": net})["value"] < 0


def test_funnel_and_value_metrics():
    assert mm.compute("cvr", {"conversions": 47, "visitors": 1880})["value"] == 0.025
    assert mm.compute("ctr", {"clicks": 50, "impressions": 2000})["value"] == 0.025
    assert mm.compute("aov", SEPT)["value"] == 990_000
    assert mm.compute("epc", {"earnings": 500_000, "clicks": 250})["value"] == 2000
    assert mm.compute("ltv", {"aov": 100, "purchases_per_customer": 3, "margin": 0.5})["value"] == 150
    assert mm.compute("payback", {"cac": 600, "monthly_margin_per_customer": 200})["value"] == 3


def test_compare_two_periods():
    prev = {"spend": 25_440_355, "orders": 90, "revenue": 90 * 147_000}
    out = mm.compare(prev, SEPT)["rows"]
    assert out["spend"]["change_pct"] == 15.14
    assert out["orders"]["change"] == -43
    assert out["cpa"]["curr"] > out["cpa"]["prev"]


def test_bad_input_names_the_field_instead_of_guessing():
    assert "orders" in mm.compute("cpa", {"spend": 100})["error"]
    assert "greater than 0" in mm.compute("cpa", {"spend": 100, "orders": 0})["error"]
    assert "unknown metric" in mm.compute("nope", {})["error"]
    assert "error" in mm.compare({}, {})
    assert mm.compare({"spend": 0}, {"spend": 5})["rows"]["spend"]["change_pct"] is None


def test_tool_wrapper_returns_json():
    tool = marketing.make_tool()
    assert tool.name == "calc_marketing_metrics"
    assert json.loads(tool.fn("cpa", {"spend": 1000, "orders": 4}))["value"] == 250
    assert json.loads(tool.fn("compare", {"prev": {"spend": 1}, "curr": {"spend": 2}}))["rows"]["spend"]["change_pct"] == 100


def test_tool_is_registered(tmp_path):
    from evals.helpers import make_tini

    tini = make_tini(tmp_path, client=ScriptedClient([response([text_block("ok")])]))
    assert "calc_marketing_metrics" in tini.tools._tools


def test_soul_rule_and_skill_trigger():
    assert "calc_marketing_metrics" in DEFAULT_SOUL
    loader = SkillLoader([Path(__file__).resolve().parents[2] / "skills"])
    for msg in (
        "báo cáo ads tháng 9, ROAS và CPA bao nhiêu",
        "phân tích chỉ số ads tháng 9 cho tôi",
        "báo cáo ads tháng 9 của Zoom Javis",
        "ROAS hòa vốn nếu biên 60%",
        "tôi chạy quảng cáo lỗ hay lời",
    ):
        assert "marketing-metrics" in [s.name for s in loader.match(msg)], msg
