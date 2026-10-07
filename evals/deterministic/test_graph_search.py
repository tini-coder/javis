"""DETERMINISTIC EVAL — questions with no name in them search the graph's words.

"Which customer asked about apartments?" names nobody, so the name lookup finds nothing.
The retrieval gate hands over keywords; the graph is searched for them.
"""

import pytest

from evals.helpers import ScriptedClient, make_tini
from tini.db import connect
from tini.memory.graph import add_edge, ingest_all, search_entities, upsert_entity
from tini.memory.graph.store import reindex_entities


@pytest.fixture
def conn(tmp_path):
    c = connect(tmp_path)
    c.execute("DELETE FROM contacts")
    c.execute("INSERT INTO social_leads (id, channel_id, author_name, email, content_snippet, intent_level, status) "
              "VALUES (900, 'facebook', 'Nguyễn Minh', 'minh@x.vn', 'Đang hỏi mua căn 2PN Vinhomes, ngân sách 3.2 tỷ', 'HIGH', 'WON')")
    c.execute("INSERT INTO social_leads (id, channel_id, author_name, content_snippet, intent_level, status) "
              "VALUES (901, 'google_maps', 'Nhà hàng An', 'Cần nguồn rượu vang cho nhà hàng Quận 1', 'MEDIUM', 'WON')")
    c.commit()
    from tini.services import contacts
    contacts.convert_won_leads(c)
    ingest_all(c)
    yield c
    c.close()


def test_a_question_with_no_name_finds_the_contact_by_what_they_asked_for(conn):
    (line,) = search_entities(conn, "khách nào hỏi mua căn hộ 2PN")[:1]
    assert line.startswith("[graph] Nguyễn Minh (Contact)") and "ngân sách 3.2 tỷ" in line


def test_the_search_ignores_accents_and_ranks_the_better_match_first(conn):
    hits = search_entities(conn, "ruou vang quan 1")
    assert hits and hits[0].startswith("[graph] Nhà hàng An")


def test_a_meeting_hit_leads_to_the_client_who_had_it(conn):
    client = upsert_entity(conn, "Client", "Client A")
    meeting = upsert_entity(conn, "Meeting", "Họp phàn nàn về giá")
    add_edge(conn, client, "DISCUSSED_IN", meeting, "calendar:1")
    (line,) = search_entities(conn, "ai phàn nàn về giá")
    assert "Họp phàn nàn về giá (Meeting)" in line and "linked to Client A (Client)" in line


def test_email_and_phone_are_not_searchable_or_shown(conn):
    assert search_entities(conn, "x vn") == [], "the email's words are not in the index"
    assert all("@" not in line for line in search_entities(conn, "Nguyễn Minh căn hộ"))


def test_nothing_matches_and_punctuation_only_are_empty(conn):
    assert search_entities(conn, "thời tiết bão") == []
    assert search_entities(conn, "?!") == []


def test_the_index_follows_updates_and_can_be_rebuilt(conn):
    upsert_entity(conn, "Contact", "Nguyễn Minh", email="minh@x.vn", props={"need": "thuê văn phòng quận 3"})
    assert search_entities(conn, "thuê văn phòng") and search_entities(conn, "văn phòng")[0].startswith("[graph] Nguyễn Minh")
    conn.execute("DELETE FROM kg_entities_fts")
    assert search_entities(conn, "văn phòng") == []
    assert reindex_entities(conn) > 0 and search_entities(conn, "văn phòng")


def test_the_retrieval_path_returns_graph_hits_for_a_nameless_question(tmp_path):
    app = make_tini(tmp_path, client=ScriptedClient([]))
    conn = app.memory.conn
    conn.execute("DELETE FROM contacts")
    conn.execute("INSERT INTO social_leads (id, channel_id, author_name, content_snippet, intent_level, status) "
                 "VALUES (900, 'facebook', 'Nguyễn Minh', 'Đang hỏi mua căn 2PN Vinhomes', 'HIGH', 'WON')")
    conn.commit()
    from tini.memory.graph import ingest_all
    from tini.services import contacts
    contacts.convert_won_leads(conn)
    ingest_all(conn)
    out = app.memory.gated_retrieve("khách nào đang hỏi mua căn hộ?", decision=(True, "mua căn hộ", "asks about people"))
    assert "[graph] Nguyễn Minh (Contact)" in out
    app.settings.knowledge_graph = False
    assert "[graph]" not in app.memory.gated_retrieve("khách nào đang hỏi mua căn hộ?",
                                                      decision=(True, "mua căn hộ", "x"))
