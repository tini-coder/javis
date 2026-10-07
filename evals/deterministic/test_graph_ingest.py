"""DETERMINISTIC EVAL — the graph fills itself from contacts, calendar and sent messages."""

import pytest

from tini.db import connect
from tini.memory.graph import ingest_all, match_entities, render_subgraph, subgraph, upsert_entity
from tini.services import contacts


@pytest.fixture
def conn(tmp_path):
    c = connect(tmp_path)
    c.execute("DELETE FROM contacts")   # drop the seeded demo contacts; this test owns its data
    c.execute("INSERT INTO social_leads (id, channel_id, author_name, company_name, email, content_snippet, status) "
              "VALUES (900, 'facebook', 'Lan', 'Cty Alpha', 'lan@alpha.vn', 'Cần CRM', 'WON')")
    c.commit()
    contacts.convert_lead(c, 900)
    yield c
    c.close()


def _event(conn, title, start, attendees="", notes=""):
    conn.execute('INSERT INTO calendar_events (title, start, attendees, notes) VALUES (?,?,?,?)',
                 (title, start, attendees, notes))
    conn.commit()


def _rels(conn):
    return {(r[0], r[1], r[2]) for r in conn.execute(
        "SELECT s.name, e.rel, d.name FROM kg_edges e JOIN kg_entities s ON s.id = e.src JOIN kg_entities d ON d.id = e.dst")}


def test_a_contact_and_their_company_become_linked_entities(conn):
    ingest_all(conn)
    assert ("Lan", "WORKS_AT", "Cty Alpha") in _rels(conn)
    assert conn.execute("SELECT type FROM kg_entities WHERE name = 'Cty Alpha'").fetchone()[0] == "Client"


def test_a_business_that_is_its_own_contact_gets_no_second_client(conn):
    conn.execute("INSERT INTO contacts (name, company_name) VALUES ('Quán An', 'Quán An')")
    conn.commit()
    ingest_all(conn)
    assert conn.execute("SELECT COUNT(*) FROM kg_entities WHERE name = 'Quán An'").fetchone()[0] == 1


def test_a_meeting_links_the_client_and_the_attendee_it_names(conn):
    _event(conn, "Họp giá với Cty Alpha", "2026-10-06T15:00:00", attendees="Lan, Người lạ")
    ingest_all(conn)
    rels = _rels(conn)
    assert ("Cty Alpha", "DISCUSSED_IN", "Họp giá với Cty Alpha (2026-10-06)") in rels
    assert ("Lan", "ATTENDED", "Họp giá với Cty Alpha (2026-10-06)") in rels
    assert match_entities(conn, "Người lạ") == [], "unknown names are not invented into entities"


def test_a_meeting_mentioning_a_known_product_records_the_need(conn):
    upsert_entity(conn, "Product", "Gói Pro")
    _event(conn, "Demo", "2026-10-06T10:00:00", attendees="Lan", notes="Muốn Gói Pro")
    ingest_all(conn)
    assert ("Demo (2026-10-06)", "MENTIONED_NEED", "Gói Pro") in _rels(conn)


def test_an_event_about_nothing_known_creates_nothing(conn):
    _event(conn, "Đi khám răng", "2026-10-06T10:00:00")
    ingest_all(conn)
    assert conn.execute("SELECT COUNT(*) FROM kg_entities WHERE type = 'Meeting'").fetchone()[0] == 0


def test_only_sent_messages_to_a_contact_become_emails(conn):
    conn.execute("INSERT INTO crm_message_drafts (lead_id, channel, subject, body, status) VALUES (900,'email','Báo giá','x','sent')")
    conn.execute("INSERT INTO crm_message_drafts (lead_id, channel, subject, body, status) VALUES (900,'email','Nháp','x','pending')")
    conn.commit()
    ingest_all(conn)
    emails = [r[0] for r in conn.execute("SELECT name FROM kg_entities WHERE type = 'Email'")]
    assert len(emails) == 1 and emails[0].startswith("Báo giá to Lan")


def test_running_twice_adds_nothing_and_new_rows_are_picked_up(conn):
    _event(conn, "Họp giá với Cty Alpha", "2026-10-06T15:00:00", attendees="Lan")
    assert ingest_all(conn) > 0
    assert ingest_all(conn) == 0
    _event(conn, "Chốt với Cty Alpha", "2026-10-07T09:00:00")
    assert ingest_all(conn) == 1


def test_the_ingested_client_neighbourhood_reads_like_the_spec_example(conn):
    _event(conn, "Họp giá với Cty Alpha", "2026-10-06T15:00:00", attendees="Lan")
    ingest_all(conn)
    client = match_entities(conn, "hợp đồng với Cty Alpha")[0]
    text = render_subgraph(subgraph(conn, client), now=None)
    assert "Họp giá với Cty Alpha (2026-10-06) (Meeting)" in text and "[calendar:" in text


def test_a_contact_with_no_links_still_tells_the_agent_who_they_are(conn):
    conn.execute("UPDATE social_leads SET company_name = '', phone_number = '0908 111 222', "
                 "content_snippet = 'Hỏi mua căn 2PN, ngân sách 3.2 tỷ', intent_level = 'HIGH' WHERE id = 900")
    conn.execute("UPDATE contacts SET company_name = '', phone = '0908 111 222' WHERE source_lead_id = 900")
    conn.commit()
    ingest_all(conn)
    from tini.memory.graph import context_for
    text, names = context_for(conn, "Tạo hợp đồng với Lan giúp tôi")
    assert names == ["Lan"]
    assert "ngân sách 3.2 tỷ" in text and "came from: facebook" in text and "buying intent: HIGH" in text
    assert "0908" not in text and "lan@alpha.vn" not in text, "phone and email stay out of the prompt"


def test_the_contract_skill_matches_a_vietnamese_request():
    from pathlib import Path

    from tini.memory.procedural.loader import SkillLoader
    loader = SkillLoader([Path(__file__).resolve().parents[2] / "skills"])
    assert "create-contract" in [s.name for s in loader.match("Tạo hợp đồng với Nguyễn Minh giúp tôi")]
    assert "create-contract" not in [s.name for s in loader.match("Lên lịch họp với Minh chiều mai")]
