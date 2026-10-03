"""Marketing metric arithmetic — pure functions, no I/O.

The model is good at knowing WHAT to compute and bad at doing the sums, so the
sums live here and the `calc_marketing_metrics` tool is a thin wrapper.
Every result carries its formula so the agent can quote it back honestly.
Money is in whatever currency the caller used (VND in practice); nothing here
converts or rounds to a currency — only to 4 decimals for ratios.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

Inputs = dict[str, Any]


class MetricError(ValueError):
    """Bad or missing input; the message names the field so the agent can ask for it."""


def _num(inputs: Inputs, key: str, *, default: float | None = None, minimum: float = 0.0) -> float:
    if key not in inputs or inputs[key] is None:
        if default is not None:
            return default
        raise MetricError(f"missing input '{key}'")
    try:
        value = float(inputs[key])
    except (TypeError, ValueError):
        raise MetricError(f"input '{key}' must be a number, got {inputs[key]!r}") from None
    if value < minimum:
        raise MetricError(f"input '{key}' must be >= {minimum:g}, got {value:g}")
    return value


def _positive(inputs: Inputs, key: str) -> float:
    value = _num(inputs, key)
    if value == 0:
        raise MetricError(f"input '{key}' must be greater than 0")
    return value


def _ratio(inputs: Inputs, key: str, *, default: float | None = None) -> float:
    """A 0-1 share (margin, commission rate). 60 is read as 60%."""
    value = _num(inputs, key, default=default)
    if value > 1:
        value /= 100
    if value > 1:
        raise MetricError(f"input '{key}' must be a share between 0 and 1 (or 0-100%), got {inputs[key]!r}")
    return value


def _cpa(i: Inputs) -> tuple[float, str]:
    return _num(i, "spend") / _positive(i, "orders"), "chi tiêu / số đơn"


def _roas(i: Inputs) -> tuple[float, str]:
    return _num(i, "revenue") / _positive(i, "spend"), "doanh thu / chi tiêu"


def _breakeven_roas(i: Inputs) -> tuple[float, str]:
    margin = _ratio(i, "margin")
    if margin == 0:
        raise MetricError("input 'margin' must be greater than 0")
    return 1 / margin, "1 / biên lợi nhuận (sau phí, hoàn tiền, hoa hồng)"


def _cvr(i: Inputs) -> tuple[float, str]:
    return _num(i, "conversions") / _positive(i, "visitors"), "đơn / lượt truy cập"


def _ctr(i: Inputs) -> tuple[float, str]:
    return _num(i, "clicks") / _positive(i, "impressions"), "click / lượt hiển thị"


def _cpc(i: Inputs) -> tuple[float, str]:
    return _num(i, "spend") / _positive(i, "clicks"), "chi tiêu / click"


def _aov(i: Inputs) -> tuple[float, str]:
    return _num(i, "revenue") / _positive(i, "orders"), "doanh thu / số đơn"


def _epc(i: Inputs) -> tuple[float, str]:
    return _num(i, "earnings") / _positive(i, "clicks"), "thu nhập affiliate / click"


def _profit(i: Inputs) -> tuple[float, str]:
    value = _num(i, "revenue") * _ratio(i, "margin") - _num(i, "spend") - _num(i, "commission", default=0.0)
    return value, "doanh thu x biên - chi tiêu - hoa hồng đã trả"


def _affiliate_net_margin(i: Inputs) -> tuple[float, str]:
    return _ratio(i, "margin") - _ratio(i, "commission_rate"), "biên - tỷ lệ hoa hồng"


def _ltv(i: Inputs) -> tuple[float, str]:
    value = _num(i, "aov") * _num(i, "purchases_per_customer", default=1.0)
    if "margin" in i and i["margin"] is not None:
        return value * _ratio(i, "margin"), "AOV x số lần mua x biên (LTV lợi nhuận gộp)"
    return value, "AOV x số lần mua (LTV doanh thu)"


def _payback(i: Inputs) -> tuple[float, str]:
    return _num(i, "cac") / _positive(i, "monthly_margin_per_customer"), "CAC / lãi gộp mỗi khách mỗi tháng (tháng)"


METRICS: dict[str, Callable[[Inputs], tuple[float, str]]] = {
    "cpa": _cpa,
    "roas": _roas,
    "breakeven_roas": _breakeven_roas,
    "cvr": _cvr,
    "ctr": _ctr,
    "cpc": _cpc,
    "aov": _aov,
    "epc": _epc,
    "profit": _profit,
    "affiliate_net_margin": _affiliate_net_margin,
    "ltv": _ltv,
    "payback": _payback,
}


def compute(metric: str, inputs: Inputs) -> dict[str, Any]:
    """One metric -> {metric, value, formula}; bad input -> {error}."""
    fn = METRICS.get(metric)
    if fn is None:
        return {"error": f"unknown metric '{metric}'", "available": sorted(METRICS) + ["compare"]}
    try:
        value, formula = fn(inputs)
    except MetricError as exc:
        return {"metric": metric, "error": str(exc)}
    return {"metric": metric, "value": round(value, 4), "formula": formula, "inputs": inputs}


def _period(data: Inputs) -> dict[str, float]:
    """spend/orders/revenue as given, plus the CPA and ROAS they imply."""
    out: dict[str, float] = {}
    for key in ("spend", "orders", "revenue"):
        if data.get(key) is not None:
            out[key] = _num(data, key)
    if out.get("spend") is not None and out.get("orders"):
        out["cpa"] = out["spend"] / out["orders"]
    if out.get("revenue") is not None and out.get("spend"):
        out["roas"] = out["revenue"] / out["spend"]
    return out


def compare(prev: Inputs, curr: Inputs) -> dict[str, Any]:
    """Period-over-period: for every field both periods have, the two values,
    the absolute change and the % change (None when prev is 0)."""
    try:
        before, after = _period(prev), _period(curr)
    except MetricError as exc:
        return {"metric": "compare", "error": str(exc)}
    shared = [k for k in before if k in after]
    if not shared:
        return {"metric": "compare", "error": "need at least one of spend, orders, revenue in both periods"}
    rows = {}
    for key in shared:
        change = after[key] - before[key]
        pct = None if before[key] == 0 else round(change / before[key] * 100, 2)
        rows[key] = {
            "prev": round(before[key], 4),
            "curr": round(after[key], 4),
            "change": round(change, 4),
            "change_pct": pct,
        }
    return {"metric": "compare", "formula": "(curr - prev) / prev", "rows": rows}
