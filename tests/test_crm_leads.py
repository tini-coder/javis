"""Unit tests for CRM Lead Management (DB, Stats, Status update)."""

import pytest
import sqlite3
from pathlib import Path
from tini.db import connect
from tini.ops.social_leads import (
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
