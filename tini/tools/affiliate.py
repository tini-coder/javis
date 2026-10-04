"""affiliate — track programs, the links we publish, and what each link earns.

Opt-in: registered when TINI_AFFILIATE=1. Data lives in state.db; the directory
search is a live read of PartnerStack's marketplace. One tool, six actions, so it adds a
single schema to the prompt. The logic is in tini/ops/affiliate.py.
"""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from tini.ops import affiliate as aff
from tini.tools.registry import Tool


def make_tool(conn: sqlite3.Connection) -> Tool:
    def affiliate(action: str, **kw: Any) -> str:
        try:
            if action == "search":
                result = aff.search_marketplace(str(kw.get("query", "")), int(kw.get("limit", 5)),
                                                bool(kw.get("recurring")))
            elif action == "sync":
                result = {**aff.sync_partnerstack(conn), "earnings": aff.sync_earnings(conn)}
            elif action == "track":
                result = aff.track_program(
                    conn, str(kw.get("program", "")), kw.get("name", ""), kw.get("url", ""),
                    kw.get("reward_type", ""), kw.get("reward_value", ""), kw.get("reward_duration", ""),
                    kw.get("cookie_days"), kw.get("tags"), kw.get("status", ""), kw.get("notes", ""))
            elif action == "link":
                result = aff.add_link(conn, str(kw.get("program", "")), str(kw.get("label", "")),
                                      kw.get("url", ""), kw.get("content_ref", ""), kw.get("lead_id"))
            elif action == "record":
                result = aff.record_stats(conn, str(kw.get("program", "")), str(kw.get("label", "")),
                                          str(kw.get("month", "")), int(kw.get("clicks", 0)),
                                          int(kw.get("conversions", 0)), float(kw.get("earnings", 0)))
            elif action == "report":
                result = aff.report(conn, str(kw.get("month", "")))
            else:
                result = {"error": f"unknown action '{action}' (search, sync, track, link, record, report)"}
        except (aff.AffiliateError, TypeError, ValueError) as exc:
            result = {"error": str(exc)}
        return json.dumps(result, ensure_ascii=False, default=str)

    return Tool(
        name="affiliate",
        description=(
            "Theo dõi affiliate: chương trình, hoa hồng, cookie, và hiệu quả từng link. Dữ liệu lưu ở .tini/state.db. "
            "action='search' {query, recurring?, limit?}: tìm trên marketplace PartnerStack (cần PARTNERSTACK_API_KEY; không có cookie_days, recurring là khớp chữ trong mô tả). "
            "'sync': kéo từ PartnerStack (cần PARTNERSTACK_API_KEY) các chương trình của người dùng (trạng thái, hoa hồng, link) và earnings theo tháng (USD, gồm cả reward đang pending); "
            "clicks và conversions không có trong API nên vẫn nhập bằng record, record ghi đè earnings của tháng đó. "
            "'track' {program(slug), name?, url?, reward_type?, reward_value?, reward_duration?, cookie_days?, tags?, "
            "status? watching|joined|dropped, notes?}: lưu hoặc cập nhật một chương trình, nhập tay nếu thư mục không có. "
            "'link' {program, label, url?, content_ref?, lead_id?}: một link ta đăng; content_ref là video/bài chứa nó, "
            "lead_id là lead (list_leads) mà link được gửi tới. "
            "'record' {program, label, month YYYY-MM, clicks, conversions, earnings}: đặt số liệu tháng của link (ghi đè tháng đó). "
            "'report' {month?}: kết quả từng link (clicks, CVR, EPC, earnings) và tổng theo chương trình, theo nội dung, theo lead. "
            "Chỉ ghi số người dùng đưa, không bịa clicks hay earnings; thiếu thì hỏi."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["search", "sync", "track", "link", "record", "report"]},
                "query": {"type": "string"}, "recurring": {"type": "boolean"},
                "limit": {"type": "integer"},
                "program": {"type": "string", "description": "slug, vd 'heygen'"},
                "name": {"type": "string"}, "url": {"type": "string"},
                "reward_type": {"type": "string"}, "reward_value": {"type": "string", "description": "vd '30%'"},
                "reward_duration": {"type": "string"}, "cookie_days": {"type": "integer"},
                "status": {"type": "string", "enum": ["watching", "joined", "dropped"]},
                "notes": {"type": "string"},
                "label": {"type": "string"}, "content_ref": {"type": "string"}, "lead_id": {"type": "integer"},
                "month": {"type": "string", "description": "YYYY-MM"},
                "clicks": {"type": "integer"}, "conversions": {"type": "integer"}, "earnings": {"type": "number"},
            },
            "required": ["action"],
        },
        fn=affiliate,
    )
