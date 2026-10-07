"""DETERMINISTIC EVAL — the knowledge graph returns the right neighbourhood, with sources."""

from datetime import UTC, datetime

import pytest

from tini.db import connect
from tini.memory.graph import (add_alias, add_edge, find_entity, render_subgraph, subgraph,
                               supersede_edge, upsert_entity)

NOW = datetime(2026, 10, 7, 9, 0, tzinfo=UTC)


@pytest.fixture
def conn(tmp_path):
    c = connect(tmp_path)
    yield c
    c.close()


@pytest.fixture
def world(conn):
    """The spec's example: Client A with a draft, a pricing-complaint meeting, a quote email."""
    e = {
        "tuan": upsert_entity(conn, "Employee", "Tuấn"),
        "contract": upsert_entity(conn, "Contract", "Hợp đồng B"),
        "client": upsert_entity(conn, "Client", "Client A"),
        "meeting": upsert_entity(conn, "Meeting", "Họp phàn nàn giá"),
        "product": upsert_entity(conn, "Product", "Gói X"),
        "email": upsert_entity(conn, "Email", "Hỏi báo giá"),
        "other": upsert_entity(conn, "Client", "Client Z"),
    }
    add_edge(conn, e["tuan"], "DRAFTED", e["contract"], "chat:1", ts="2026-10-04 10:00:00")
    add_edge(conn, e["contract"], "FOR_CLIENT", e["client"], "chat:1", ts="2026-10-04 10:00:00")
    add_edge(conn, e["client"], "DISCUSSED_IN", e["meeting"], "calendar:5", ts="2026-10-06 15:00:00")
    add_edge(conn, e["meeting"], "MENTIONED_NEED", e["product"], "calendar:5", ts="2026-10-06 15:00:00")
    add_edge(conn, e["email"], "ABOUT", e["client"], "gmail:abc", ts="2026-10-07 07:30:00")
    return e


def names(sg):
    return {n["name"] for n in sg["nodes"].values()}


def test_one_hop_around_the_client_finds_its_three_events(conn, world):
    sg = subgraph(conn, world["client"], hops=1)
    assert names(sg) == {"Client A", "Hợp đồng B", "Họp phàn nàn giá", "Hỏi báo giá"}
    assert "Client Z" not in names(sg)


def test_two_hops_reach_the_product_and_the_drafter(conn, world):
    assert {"Gói X", "Tuấn"} <= names(subgraph(conn, world["client"], hops=2))


def test_a_cycle_terminates(conn, world):
    add_edge(conn, world["product"], "ABOUT", world["client"], "chat:2")   # closes client > meeting > product > client
    sg = subgraph(conn, world["client"], hops=10)
    assert len(sg["nodes"]) == 6


def test_node_budget_keeps_near_and_newest_first(conn, world):
    sg = subgraph(conn, world["client"], hops=2, max_nodes=3)
    assert len(sg["nodes"]) == 3
    assert {"Hỏi báo giá", "Họp phàn nàn giá"} <= names(sg), "newest hop-1 edges win"


def test_superseded_edges_stay_out_of_the_context(conn, world):
    edge = conn.execute("SELECT id FROM kg_edges WHERE rel = 'DRAFTED'").fetchone()[0]
    supersede_edge(conn, edge)
    assert "Tuấn" not in names(subgraph(conn, world["client"], hops=2))
    assert "Tuấn" in names(subgraph(conn, world["client"], hops=2, include_superseded=True))


def test_since_drops_older_facts(conn, world):
    sg = subgraph(conn, world["client"], hops=2, since="2026-10-06 00:00:00")
    assert names(sg) == {"Client A", "Họp phàn nàn giá", "Hỏi báo giá", "Gói X"}


def test_an_edge_without_a_source_is_refused(conn, world):
    with pytest.raises(ValueError, match="source_ref"):
        add_edge(conn, world["tuan"], "DRAFTED", world["contract"], "  ")


def test_closed_lists_refuse_unknown_types_and_relations(conn, world):
    with pytest.raises(ValueError, match="entity type"):
        upsert_entity(conn, "Spaceship", "X")
    with pytest.raises(ValueError, match="relation"):
        add_edge(conn, world["tuan"], "LIKES", world["contract"], "chat:1")


def test_same_edge_twice_is_one_edge(conn, world):
    a = add_edge(conn, world["tuan"], "DRAFTED", world["contract"], "chat:1")
    b = add_edge(conn, world["tuan"], "DRAFTED", world["contract"], "chat:1")
    assert a == b
    assert conn.execute("SELECT COUNT(*) FROM kg_edges WHERE rel = 'DRAFTED'").fetchone()[0] == 1


def test_entities_match_across_accents_case_and_alias(conn, world):
    assert upsert_entity(conn, "Employee", "TUAN") == world["tuan"]
    add_alias(conn, world["client"], "Công ty A")
    assert find_entity(conn, "Client", "cong ty a") == world["client"]
    with pytest.raises(ValueError, match="already belongs"):
        add_alias(conn, world["other"], "Công ty A")


def test_email_is_the_identity_when_there_is_one(conn):
    a = upsert_entity(conn, "Contact", "Lan", email="lan@a.vn")
    assert upsert_entity(conn, "Contact", "Lan Nguyễn", email="LAN@a.vn") == a


def test_render_lists_each_fact_with_age_and_source(conn, world):
    text = render_subgraph(subgraph(conn, world["client"], hops=1), now=NOW)
    assert text.splitlines()[0].startswith("Client A (Client)")
    assert "2026-10-07 (today): Hỏi báo giá (Email) ABOUT Client A (Client) [gmail:abc]" in text
    assert "3 days ago" in text and "[chat:1]" in text
    assert text.index("gmail:abc") < text.index("calendar:5") < text.index("chat:1"), "newest first"


def test_render_drops_the_oldest_facts_when_over_budget(conn, world):
    sg = subgraph(conn, world["client"], hops=1)
    text = render_subgraph(sg, now=NOW, budget_tokens=70)
    assert "gmail:abc" in text and "chat:1" not in text


def test_a_lone_entity_renders_nothing(conn):
    lone = upsert_entity(conn, "Client", "Nobody")
    assert render_subgraph(subgraph(conn, lone), now=NOW) == ""
