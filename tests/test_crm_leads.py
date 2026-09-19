"""Unit tests for CRM Lead Management (DB, Stats, Status update)."""

import pytest
import sqlite3
from pathlib import Path
from tini.ops.dashboard import crm_leads_csv
from tini.db import connect
from tini.ops.social_leads import (
    delete_lead,
    get_crm_lead_stats,
    update_lead_status,
    get_channel_leads,
)


@pytest.fixture
def temp_db(tmp_path: Path) -> sqlite3.Connection:
    return connect(tmp_path)


def test_crm_lead_stats(temp_db: sqlite3.Connection):
    """Verify that CRM lead stats aggregation returns correct KPI numbers."""
    stats = get_crm_lead_stats(temp_db)
    assert "total" in stats
    assert "new" in stats
    assert "contacted" in stats
    assert "responded" in stats
    assert "won" in stats
    assert stats["total"] >= 6


def test_update_lead_status(temp_db: sqlite3.Connection):
    """Verify updating a lead's status in DB."""
    leads = get_channel_leads(temp_db)
    assert len(leads) > 0

    lead_id = leads[0]["id"]
    update_lead_status(temp_db, lead_id, "WON")

    updated_leads = get_channel_leads(temp_db)
    updated_lead = next(l for l in updated_leads if l["id"] == lead_id)
    assert updated_lead["status"] == "WON"


def test_delete_lead_removes_only_the_selected_record(temp_db: sqlite3.Connection):
    leads = get_channel_leads(temp_db)
    assert len(leads) > 1

    deleted_id = leads[0]["id"]
    retained_id = leads[1]["id"]

    assert delete_lead(temp_db, deleted_id) is True
    assert delete_lead(temp_db, deleted_id) is False

    remaining_ids = {lead["id"] for lead in get_channel_leads(temp_db)}
    assert deleted_id not in remaining_ids
    assert retained_id in remaining_ids


def test_crm_leads_csv_preserves_utf8_and_quotes_fields():
    content = crm_leads_csv([{
        "author_name": 'Nguyễn, "An"',
        "channel_id": "facebook",
        "ai_reason": "Hỏi giá\nở Hà Nội",
        "phone_number": "0900000000",
        "email": "an@example.com",
        "status": "NEW",
        "segment_name": "Vinhomes",
    }])

    assert content.startswith(b"\xef\xbb\xbf")
    text = content.decode("utf-8-sig")
    assert '"Nguyễn, ""An"""' in text
    assert '"Hỏi giá\nở Hà Nội"' in text
    assert text.splitlines()[0] == "STT,Tên khách hàng,Kênh,Lý do AI,SĐT,Email,Trạng thái,Tệp khách hàng"


def test_crm_drive_export_contract_is_present():
    dashboard = Path(__file__).parents[1] / "tini" / "ops" / "dashboard.py"
    views = Path(__file__).parents[1] / "tini" / "ops" / "static" / "js" / "views.js"
    assert '"/api/crm/leads/export/drive"' in dashboard.read_text(encoding="utf-8")
    source = views.read_text(encoding="utf-8")
    assert "function filteredCrmLeads()" in source
    assert "function exportCrmLeadsToDrive()" in source
    assert 'fetch("/api/crm/leads/export/drive"' in source
    assert "Lưu vào Drive" in source


def test_crm_dynamic_segment_filter_contract_is_present():
    views = Path(__file__).parents[1] / "tini" / "ops" / "static" / "js" / "views.js"
    source = views.read_text(encoding="utf-8")
    assert "Tạo nhóm Lead động" in source
    assert "function createCrmDynamicSegment()" in source
    assert "function matchesCrmDynamicSegment(lead, segment)" in source
    assert "crmDynamicSegments" in source
    assert "intent_score" in source
    assert "watched_video" in source
    assert "dynamic-segment-menu-button" in source


def test_crm_lead_delete_contract_is_present():
    dashboard = Path(__file__).parents[1] / "tini" / "ops" / "dashboard.py"
    views = Path(__file__).parents[1] / "tini" / "ops" / "static" / "js" / "views.js"
    dashboard_source = dashboard.read_text(encoding="utf-8")
    views_source = views.read_text(encoding="utf-8")
    assert 'if self.path == "/api/crm/leads/delete":' in dashboard_source
    assert "social_leads.delete_lead(conn, lead_id)" in dashboard_source
    assert "function openDeleteLeadModal(leadId)" in views_source
    assert "function deleteCrmLead(leadId, button)" in views_source
    assert 'fetch("/api/crm/leads/delete"' in views_source
    assert "OK, xoá vĩnh viễn" in views_source
    assert "openDeleteLeadModal(${l.id})" in views_source


def test_crm_contact_cell_falls_back_to_dash_when_no_contact_details():
    views = Path(__file__).parents[1] / "tini" / "ops" / "static" / "js" / "views.js"
    source = views.read_text(encoding="utf-8")

    assert 'const email = String(l.email || "").trim();' in source
    assert 'const phoneNumber = String(l.phone_number || "").trim();' in source
    assert 'const contactHtml = email || phoneNumber' in source
    assert '`<span style="color:var(--ink3)">-</span>`' in source
    assert '<td>${contactHtml}</td>' in source
