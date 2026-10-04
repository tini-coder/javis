"""product_metrics — read and extend a product's monthly metrics note in the vault.

Opt-in: registered only when TINI_VAULT points at a Markdown vault. Append is a
two-step handshake: without confirm=true nothing is written and the proposed
row comes back to show the user; the model calls again with confirm=true only
after they say yes. Existing rows are never edited.
"""

from __future__ import annotations

import json
from typing import Any

from tini.ops import product_metrics as pm
from tini.tools.registry import Tool


def make_tool(vault: str) -> Tool:
    def product_metrics(action: str, product: str, **kw: Any) -> str:
        try:
            path = pm.metrics_path(vault, product)
            if action == "read":
                return json.dumps({"path": str(path), "exists": path.exists(), "rows": pm.read_rows(path)}, ensure_ascii=False)
            if action != "append":
                return json.dumps({"error": f"unknown action '{action}' (use read or append)"})
            row = pm.build_row(
                str(kw.get("month", "")), str(kw.get("channel", "")),
                float(kw.get("spend", 0)), float(kw.get("orders", 0)), float(kw.get("revenue", 0)),
                refunds=kw.get("refunds"), commission=kw.get("commission"), margin=kw.get("margin"),
            )
            if not kw.get("confirm"):
                return json.dumps({"written": False, "path": str(path), "proposed_row": dict(zip(pm.COLUMNS, row)),
                                   "next": "Show this row to the user; call again with confirm=true only after they agree."},
                                  ensure_ascii=False)
            pm.append_row(path, product, row)
            return json.dumps({"written": True, "path": str(path), "row": dict(zip(pm.COLUMNS, row))}, ensure_ascii=False)
        except (pm.VaultError, TypeError, ValueError) as exc:
            return json.dumps({"error": str(exc)}, ensure_ascii=False)

    return Tool(
        name="product_metrics",
        description=(
            "Đọc hoặc thêm số liệu tháng của một sản phẩm trong vault (07 - Products/<product>/03-metrics.md). "
            "action='read': trả các dòng đã có, dùng để so với tháng trước. "
            "action='append': thêm một dòng {month 'YYYY-MM', channel (ads/affiliate), spend, orders, revenue, "
            "refunds?, commission?, margin?}; CPA, ROAS, lợi nhuận được tính sẵn. Không có confirm=true thì chỉ trả dòng "
            "đề xuất và KHÔNG ghi: hãy cho người dùng xem và chỉ gọi lại với confirm=true sau khi họ đồng ý. "
            "Không bao giờ sửa hay xóa dòng cũ."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["read", "append"]},
                "product": {"type": "string", "description": "Tên thư mục sản phẩm, vd 'Zoom Javis'"},
                "month": {"type": "string", "description": "YYYY-MM"},
                "channel": {"type": "string"},
                "spend": {"type": "number"},
                "orders": {"type": "number"},
                "revenue": {"type": "number"},
                "refunds": {"type": "number"},
                "commission": {"type": "number"},
                "margin": {"type": "number", "description": "Biên lợi nhuận 0-1, chỉ khi người dùng cung cấp"},
                "confirm": {"type": "boolean", "description": "true chỉ sau khi người dùng đã đồng ý dòng đề xuất"},
            },
            "required": ["action", "product"],
        },
        fn=product_metrics,
    )
