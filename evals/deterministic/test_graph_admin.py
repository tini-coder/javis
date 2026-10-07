"""DETERMINISTIC EVAL — what the graph page can show and fix."""

import pytest

from tini.db import connect
from tini.memory.graph import add_edge, subgraph, upsert_entity
from tini.memory.graph import admin as kg_admin


@pytest.fixture
def conn(tmp_path):
    c = connect(tmp_path)
    yield c
    c.close()


@pytest.fixture
def world(conn):
    client = upsert_entity(conn, "Client", "Client A")
    contract = upsert_entity(conn, "Contract", "Hợp đồng B")
    edge = add_edge(conn, contract, "FOR_CLIENT", client, "chat:1", ts="2026-10-04 10:00:00")
    return client, contract, edge


def test_listing_finds_by_name_ignoring_accents_and_case(conn, world):
    assert [e["name"] for e in kg_admin.list_entities(conn, "hop dong")] == ["Hợp đồng B"]
    assert {e["name"] for e in kg_admin.list_entities(conn)} == {"Client A", "Hợp đồng B"}
    assert kg_admin.list_entities(conn, "zzz") == []


def test_entity_view_shows_edges_aliases_and_the_exact_agent_text(conn, world):
    client, _, _ = world
    kg_admin.add_entity_alias(conn, client, "Công ty A")
    v = kg_admin.entity_view(conn, client)
    assert v["entity"]["name"] == "Client A" and v["aliases"] == ["cong ty a"]
    assert [(e["src_name"], e["rel"], e["dst_name"]) for e in v["edges"]] == [("Hợp đồng B", "FOR_CLIENT", "Client A")]
    assert "[chat:1]" in v["context"]


def test_a_superseded_edge_stays_listed_but_leaves_the_agent_text_until_restored(conn, world):
    client, _, edge = world
    kg_admin.set_edge_status(conn, edge, "superseded")
    v = kg_admin.entity_view(conn, client)
    assert v["edges"][0]["status"] == "superseded" and v["context"] == ""
    kg_admin.set_edge_status(conn, edge, "active")
    assert "FOR_CLIENT" in kg_admin.entity_view(conn, client)["context"]


def test_deleting_an_edge_removes_it(conn, world):
    client, _, edge = world
    kg_admin.delete_edge(conn, edge)
    assert kg_admin.entity_view(conn, client)["edges"] == []
    assert len(subgraph(conn, client)["edges"]) == 0


def test_bad_input_is_refused(conn, world):
    client, _, edge = world
    with pytest.raises(ValueError, match="status"):
        kg_admin.set_edge_status(conn, edge, "gone")
    with pytest.raises(ValueError, match="not found"):
        kg_admin.delete_edge(conn, 999)
    with pytest.raises(ValueError, match="empty"):
        kg_admin.add_entity_alias(conn, client, "  ")
    with pytest.raises(ValueError, match="not found"):
        kg_admin.add_entity_alias(conn, 999, "x")
    kg_admin.add_entity_alias(conn, client, "Công ty A")
    other = upsert_entity(conn, "Client", "Client Z")
    with pytest.raises(ValueError, match="already belongs"):
        kg_admin.add_entity_alias(conn, other, "Công ty A")
