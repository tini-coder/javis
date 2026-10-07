"""DETERMINISTIC EVAL — consolidation turns what a chat states into graph edges, carefully.

A scripted summarizer stands in for the model. Pinned here: confident triples land with a
traceable source and the right date, unsure ones wait for a human, nonsense is dropped,
and a graph problem never costs the batch its facts.
"""

import json
from datetime import date, timedelta

import pytest

from evals.helpers import ScriptedClient, response, text_block
from tini.db import connect
from tini.memory.consolidation import consolidate_if_due
from tini.memory.episodic.store import SqliteEpisodeStore
from tini.memory.graph import (apply_relations, approve_proposal, context_for, list_proposals,
                               match_entities, reject_proposal)
from tini.memory.semantic.store import SqliteFactStore

TODAY = date.today()
D3 = (TODAY - timedelta(days=3)).isoformat()


def triple(src, rel, dst, conf, when=D3, src_type="Employee", dst_type="Contract"):
    return {"src_type": src_type, "src_name": src, "rel": rel, "dst_type": dst_type, "dst_name": dst,
            "when": when, "confidence": conf}


@pytest.fixture
def conn(tmp_path):
    c = connect(tmp_path)
    for i in range(3):
        c.execute("INSERT INTO chat_log (role, content) VALUES ('user', ?)", (f"Tuấn soạn hợp đồng cho Client A {i}",))
        c.execute("INSERT INTO chat_log (role, content) VALUES ('assistant', 'ok')")
    c.commit()
    yield c
    c.close()


def consolidate(conn, relations, graph=True):
    text = json.dumps({"facts": [], "episode": "Drafted a contract.", "relations": relations})
    return consolidate_if_due(conn, ScriptedClient([response([text_block(text)])]), "small", 3,
                              SqliteFactStore(conn), SqliteEpisodeStore(conn), graph=graph)


def edges(conn):
    return conn.execute(
        "SELECT s.name, e.rel, d.name, e.ts, e.source_ref FROM kg_edges e "
        "JOIN kg_entities s ON s.id = e.src JOIN kg_entities d ON d.id = e.dst").fetchall()


def test_a_confident_triple_becomes_a_dated_traceable_edge(conn):
    out = consolidate(conn, [triple("Tuấn", "DRAFTED", "Hợp đồng B", 0.9)])
    assert (out.graph_edges, out.graph_proposed) == (1, 0)
    (name, rel, dst, ts, ref), = edges(conn)
    assert (name, rel, dst) == ("Tuấn", "DRAFTED", "Hợp đồng B")
    assert ts == f"{D3} 00:00:00" and ref.startswith("chat:")


def test_the_agent_can_then_see_it_when_the_message_names_it(conn):
    consolidate(conn, [triple("Tuấn", "DRAFTED", "Hợp đồng B", 0.95),
                       triple("Hợp đồng B", "FOR_CLIENT", "Client A", 0.95, src_type="Contract", dst_type="Client")])
    text, names = context_for(conn, "Tạo hợp đồng với Client A")
    assert names == ["Client A"] and "Tuấn (Employee) DRAFTED Hợp đồng B (Contract)" in text


def test_an_unsure_triple_waits_for_approval_and_writes_nothing(conn):
    out = consolidate(conn, [triple("Tuấn", "DRAFTED", "Hợp đồng B", 0.6)])
    assert (out.graph_edges, out.graph_proposed) == (0, 1)
    assert edges(conn) == [] and match_entities(conn, "Hợp đồng B") == []
    (p,) = list_proposals(conn)
    assert p["confidence"] == 0.6 and p["status"] == "pending"


def test_approving_writes_the_edge_and_rejecting_does_not(conn):
    consolidate(conn, [triple("Tuấn", "DRAFTED", "Hợp đồng B", 0.6), triple("Lan", "DRAFTED", "Hợp đồng C", 0.5)])
    a, b = sorted(list_proposals(conn), key=lambda p: p["id"])
    approve_proposal(conn, a["id"])
    reject_proposal(conn, b["id"])
    assert [(e[0], e[2]) for e in edges(conn)] == [("Tuấn", "Hợp đồng B")]
    assert list_proposals(conn) == []
    with pytest.raises(ValueError, match="no pending"):
        approve_proposal(conn, a["id"])


def test_malformed_triples_are_dropped(conn):
    bad = [triple("X", "LIKES", "Y", 0.99), triple("X", "DRAFTED", "Y", 0.99, src_type="Spaceship"),
           triple("", "DRAFTED", "Y", 0.99), triple("X", "DRAFTED", "Y", 7), "not a dict",
           {"src_type": "Employee"}]
    out = consolidate(conn, bad)
    assert (out.graph_edges, out.graph_proposed) == (0, 0) and edges(conn) == []


def test_a_missing_or_bad_date_falls_back_to_today(conn):
    apply_relations(conn, [triple("Tuấn", "DRAFTED", "Hợp đồng B", 0.9, when="hôm qua")], "chat:1", TODAY.isoformat())
    assert edges(conn)[0][3] == f"{TODAY.isoformat()} 00:00:00"


def test_the_same_chat_twice_does_not_duplicate(conn):
    t = [triple("Tuấn", "DRAFTED", "Hợp đồng B", 0.9), triple("Lan", "DRAFTED", "Hợp đồng C", 0.4)]
    apply_relations(conn, t, "chat:9", "2026-10-07")
    apply_relations(conn, t, "chat:9", "2026-10-07")
    assert len(edges(conn)) == 1 and len(list_proposals(conn)) == 1


def test_a_graph_failure_never_costs_the_batch_its_facts(conn):
    conn.execute("DROP TABLE kg_edges")
    conn.commit()
    out = consolidate(conn, [triple("Tuấn", "DRAFTED", "Hợp đồng B", 0.9)])
    assert out.status == "completed"
    assert conn.execute("SELECT COUNT(*) FROM chat_log WHERE consolidated = 0").fetchone()[0] == 0


def test_graph_off_skips_relations_entirely(conn):
    out = consolidate(conn, [triple("Tuấn", "DRAFTED", "Hợp đồng B", 0.9)], graph=False)
    assert out.status == "completed" and out.graph_edges == 0
    assert conn.execute("SELECT COUNT(*) FROM kg_entities").fetchone()[0] == 0


def test_the_prompt_tells_the_model_today_and_the_closed_lists(conn):
    class Recording(ScriptedClient):
        sent = ""

        def _create(self, **kwargs):
            Recording.sent = kwargs["messages"][0]["content"]
            return super()._create(**kwargs)

    client = Recording([response([text_block('{"facts": [], "episode": "x"}')])])
    consolidate_if_due(conn, client, "small", 3, SqliteFactStore(conn), SqliteEpisodeStore(conn))
    assert f"today is {TODAY.isoformat()}" in Recording.sent
    assert "DRAFTED" in Recording.sent and "FOR_CLIENT" in Recording.sent and "Return [] when" in Recording.sent
