"""DETERMINISTIC EVAL — a lead that becomes a customer becomes exactly one contact."""

import pytest

from tini.db import connect
from tini.ops import social_leads
from tini.services import contacts


@pytest.fixture
def conn(tmp_path):
    c = connect(tmp_path)
    c.execute("INSERT INTO social_leads (channel_id, author_name, company_name, email, phone_number, "
              "content_snippet, status) VALUES ('facebook', 'Lan', 'Cty A', 'lan@a.vn', '0901', 'Cần CRM', 'NEW')")
    c.commit()
    yield c
    c.close()


def _lead_id(conn):
    return conn.execute("SELECT id FROM social_leads WHERE author_name = 'Lan'").fetchone()[0]


def _lan(conn):
    """Lan's contacts only: the seeded demo leads already include WON ones."""
    return [c for c in contacts.list_contacts(conn) if c["name"] == "Lan"]


def test_seeded_won_leads_already_have_contacts(conn):
    won = conn.execute("SELECT COUNT(*) FROM social_leads WHERE status = 'WON'").fetchone()[0]
    assert won and len(contacts.list_contacts(conn)) == won


def test_convert_copies_the_lead_and_keeps_the_link(conn):
    c = contacts.convert_lead(conn, _lead_id(conn))
    assert (c["name"], c["company_name"], c["email"], c["phone"]) == ("Lan", "Cty A", "lan@a.vn", "0901")
    assert c["source_lead_id"] == _lead_id(conn)


def test_converting_twice_returns_the_same_contact(conn):
    first = contacts.convert_lead(conn, _lead_id(conn))
    second = contacts.convert_lead(conn, _lead_id(conn))
    assert first["id"] == second["id"]
    assert len(_lan(conn)) == 1


def test_cancelled_and_missing_leads_are_refused(conn):
    social_leads.update_lead_status(conn, _lead_id(conn), "CANCELLED")
    with pytest.raises(ValueError, match="cancelled"):
        contacts.convert_lead(conn, _lead_id(conn))
    with pytest.raises(ValueError, match="not found"):
        contacts.convert_lead(conn, 9999)


def test_marking_a_lead_won_creates_the_contact(conn):
    social_leads.update_lead_status(conn, _lead_id(conn), "CONTACTED")
    assert _lan(conn) == []
    social_leads.update_lead_status(conn, _lead_id(conn), "WON")
    social_leads.update_lead_status(conn, _lead_id(conn), "WON")
    assert len(_lan(conn)) == 1


def test_won_leads_from_before_the_table_existed_are_picked_up(conn):
    conn.execute("UPDATE social_leads SET status = 'WON' WHERE author_name = 'Lan'")
    conn.commit()
    assert contacts.convert_won_leads(conn) == 1
    assert contacts.convert_won_leads(conn) == 0


def test_deleting_the_lead_keeps_the_contact(conn):
    contacts.convert_lead(conn, _lead_id(conn))
    social_leads.delete_lead(conn, _lead_id(conn))
    (c,) = _lan(conn)
    assert c["source_lead_id"] is None


def test_listing_carries_the_source_lead_fields_the_page_shows(conn):
    contacts.convert_lead(conn, _lead_id(conn))
    (c,) = _lan(conn)
    assert c["channel_id"] == "facebook" and c["content_snippet"] == "Cần CRM"


def test_sidebar_counts_match_the_pages_in_one_query(conn):
    from tini.ops.social_leads import get_crm_lead_stats, get_sidebar_counts
    social_leads.update_lead_status(conn, _lead_id(conn), "WON")
    counts = get_sidebar_counts(conn)
    stats = get_crm_lead_stats(conn)
    assert counts == {"leads": stats["total"], "new": stats["new"], "contacts": len(contacts.list_contacts(conn))}
    assert counts["leads"] >= 1 and counts["contacts"] >= 1


def test_the_dashboard_payload_carries_the_sidebar_counts(tmp_path, monkeypatch):
    monkeypatch.setenv("TINI_HOME", str(tmp_path))
    from tini.ops.dashboard import collect
    assert set(collect()["crm_counts"]) == {"leads", "new", "contacts"}
