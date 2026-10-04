"""calc_marketing_metrics — exact marketing arithmetic for the chat agent.

One tool for every metric (CPA, ROAS, break-even ROAS, CVR, AOV, EPC, profit,
affiliate margin, LTV, payback, period-over-period) so the model never does the
sums in its head. The maths lives in tini/ops/marketing_metrics.py.
"""

from __future__ import annotations

import json
from typing import Any

from tini.ops import marketing_metrics
from tini.tools.registry import Tool


def make_tool() -> Tool:
    def calc_marketing_metrics(metric: str, inputs: dict[str, Any]) -> str:
        if metric == "compare":
            result = marketing_metrics.compare(inputs.get("prev") or {}, inputs.get("curr") or {})
        else:
            result = marketing_metrics.compute(metric, inputs or {})
        return json.dumps(result, ensure_ascii=False)

    return Tool(
        name="calc_marketing_metrics",
        description=(
            "Tính chính xác một chỉ số marketing từ số liệu người dùng cung cấp; luôn dùng tool này thay vì tự nhẩm. "
            "metric và inputs: cpa{spend,orders}; roas{revenue,spend}; breakeven_roas{margin}; "
            "cvr{conversions,visitors}; ctr{clicks,impressions}; cpc{spend,clicks}; aov{revenue,orders}; "
            "epc{earnings,clicks}; profit{revenue,margin,spend,commission?}; "
            "affiliate_net_margin{margin,commission_rate}; ltv{aov,purchases_per_customer?,margin?}; "
            "payback{cac,monthly_margin_per_customer}. "
            "Với 'compare' (so hai kỳ), inputs={prev:{spend,orders,revenue}, curr:{...}}. "
            "margin và commission_rate là tỷ lệ 0-1 (60 hiểu là 60%). Không tự giả định biên lợi nhuận: thiếu margin thì hỏi người dùng, "
            "và không kết luận lời/lỗ khi chưa có nó. Thiếu số khác thì tool trả lỗi nêu tên trường: hãy hỏi lại. "
            "Ra kết quả thì nói số trước, rồi một câu đọc: so với ROAS hòa vốn (1/biên) và thay đổi so với kỳ trước; "
            "tách đơn ads trả phí khỏi đơn affiliate."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "metric": {
                    "type": "string",
                    "enum": sorted(marketing_metrics.METRICS) + ["compare"],
                    "description": "Tên chỉ số cần tính",
                },
                "inputs": {"type": "object", "description": "Các trường số theo từng metric (xem mô tả tool)"},
            },
            "required": ["metric", "inputs"],
        },
        fn=calc_marketing_metrics,
    )
