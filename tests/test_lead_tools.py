"""Unit tests for Lead Agent Tools."""

import json
import sqlite3
from pathlib import Path
import pytest

from tini.config import Settings
from tini.db import connect
from tini.tools import build_registry


@pytest.fixture
def temp_db(tmp_path: Path) -> sqlite3.Connection:
    return connect(tmp_path)


def test_lead_tools_registered_and_executable(temp_db: sqlite3.Connection, tmp_path: Path):
    settings = Settings(home=tmp_path)
    registry = build_registry(temp_db, settings)

    tool_names = [t["name"] for t in registry.schemas()]
    assert "get_lead_stats" in tool_names
    assert "list_leads" in tool_names
    assert "trigger_lead_scan" in tool_names
    assert "update_lead_status" in tool_names

    # Test get_lead_stats
    stats_raw = registry.execute("get_lead_stats", {})
    stats = json.loads(stats_raw)
    assert "total" in stats
    assert "new" in stats
    assert "contacted" in stats
    assert "responded" in stats
    assert "won" in stats

    # Test list_leads
    leads_raw = registry.execute("list_leads", {"channel_id": "facebook", "limit": 5})
    leads = json.loads(leads_raw)
    assert isinstance(leads, list)

    # Test trigger_lead_scan
    scan_raw = registry.execute("trigger_lead_scan", {"channel_id": "facebook"})
    scan_res = json.loads(scan_raw)
    assert scan_res["status"] == "success"

    # Test update_lead_status
    if leads:
        lead_id = leads[0]["id"]
        res = registry.execute("update_lead_status", {"lead_id": lead_id, "new_status": "CONTACTED"})
        assert "Đã cập nhật" in res
