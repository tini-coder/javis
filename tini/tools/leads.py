"""Tools for Social Lead Scanner & CRM Lead Management."""

from __future__ import annotations

import json
import sqlite3
from typing import Any, Dict, List

from tini.ops import social_leads
from tini.tools.registry import Tool


def make_tools(conn: sqlite3.Connection) -> List[Tool]:
    def get_lead_stats() -> str:
        stats = social_leads.get_crm_lead_stats(conn)
        return json.dumps(stats, ensure_ascii=False)

    def list_leads(channel_id: str = "all", limit: int = 20) -> str:
        leads = social_leads.get_channel_leads(conn, channel_id=channel_id, limit=limit)
        leads = [lead for lead in leads if not lead.get("is_demo")]   # mock-up rows are not leads
        return json.dumps(leads, ensure_ascii=False)

    def trigger_lead_scan(channel_id: str) -> str:
        result = social_leads.trigger_scan_job(conn, channel_id=channel_id)
        return json.dumps(result, ensure_ascii=False)

    def update_lead_status(lead_id: int, new_status: str) -> str:
        success = social_leads.update_lead_status(conn, lead_id=lead_id, new_status=new_status)
        return f"Đã cập nhật trạng thái Lead #{lead_id} thành '{new_status}'" if success else f"Không thể cập nhật trạng thái Lead #{lead_id}"

    return [
        Tool(
            name="get_lead_stats",
            description="Lấy thống kê chỉ số KPI tổng quan về Lead/Khách hàng tiềm năng (tổng số lead, lead mới NEW, đã liên hệ CONTACTED, đã phản hồi RESPONDED, chốt thành công WON).",
            input_schema={"type": "object", "properties": {}, "required": []},
            fn=get_lead_stats,
        ),
        Tool(
            name="list_leads",
            description="Liệt kê danh sách các Lead/khách hàng tiềm năng thu thập được. Có thể lọc theo kênh ('facebook', 'threads', 'tiktok', hoặc 'all').",
            input_schema={
                "type": "object",
                "properties": {
                    "channel_id": {"type": "string", "description": "ID kênh: 'facebook', 'threads', 'tiktok', hoặc 'all'"},
                    "limit": {"type": "integer", "description": "Số lượng lead tối đa cần xem (mặc định 20)"},
                },
                "required": [],
            },
            fn=list_leads,
        ),
        Tool(
            name="trigger_lead_scan",
            description="Kích hoạt quá trình quét thủ công tìm kiếm Lead mới trên các kênh mạng xã hội (facebook, threads, tiktok).",
            input_schema={
                "type": "object",
                "properties": {
                    "channel_id": {"type": "string", "description": "Kênh cần quét: 'facebook', 'threads', hoặc 'tiktok'"},
                },
                "required": ["channel_id"],
            },
            fn=trigger_lead_scan,
        ),
        Tool(
            name="update_lead_status",
            description="Cập nhật trạng thái CRM của một Lead (ví dụ: 'NEW', 'CONTACTED', 'RESPONDED', 'WON', 'CANCELLED').",
            input_schema={
                "type": "object",
                "properties": {
                    "lead_id": {"type": "integer", "description": "ID của Lead cần cập nhật"},
                    "new_status": {"type": "string", "description": "Trạng thái mới: NEW, CONTACTED, RESPONDED, WON, CANCELLED"},
                },
                "required": ["lead_id", "new_status"],
            },
            fn=update_lead_status,
        ),
    ]
