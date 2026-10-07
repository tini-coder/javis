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


# ---- naming an entity pulls its neighbourhood into the prompt

from tini.memory.graph import context_for, match_entities  # noqa: E402


def test_message_naming_an_entity_matches_it_whole_word_only(conn, world):
    assert match_entities(conn, "Tạo hợp đồng với client a nhé") == [world["client"]]
    assert match_entities(conn, "what is 2+2") == []
    assert match_entities(conn, "tuanvu is a different person") == [], "'tuan' inside a word must not match"
    add_alias(conn, world["client"], "Công ty A")
    assert match_entities(conn, "gọi cho công ty a") == [world["client"]]


def test_any_entity_type_matches_and_longest_name_wins(conn, world):
    big = upsert_entity(conn, "Client", "Client A Holdings")
    assert match_entities(conn, "việc với Client A Holdings", limit=1) == [big]
    assert match_entities(conn, "Tuấn đâu?") == [world["tuan"]]


def test_context_for_gives_the_three_events_or_nothing(conn, world):
    text, names = context_for(conn, "Tạo hợp đồng với Client A", now=NOW)
    assert names == ["Client A"]
    assert text.count("\n- ") >= 3 and "[gmail:abc]" in text and "[calendar:5]" in text
    assert context_for(conn, "what's the weather", now=NOW) == ("", [])


class _Memory:
    """Just enough Memory for Session.build_system, with a real graph behind it."""
    def __init__(self, conn, enabled=True):
        from types import SimpleNamespace

        from tini.memory import Memory
        self.conn, self.settings = conn, SimpleNamespace(knowledge_graph=enabled)
        self.graph_context = lambda m, notify=None: Memory.graph_context(self, m, notify)

    def gated_retrieve(self, *a, **k):
        return ""

    def matching_skills(self, *a, **k):
        return ""


def _system(conn, message, enabled=True, events=None):
    from tini.config import load_settings
    from tini.runtime.session import Session

    settings = load_settings()
    settings.ensure_home()
    notify = (lambda kind, data: events.append((kind, data))) if events is not None else None
    return Session(settings, memory=_Memory(conn, enabled)).build_system(message, notify=notify)


def test_system_prompt_carries_the_graph_only_when_an_entity_is_named(conn, world):
    events = []
    named = _system(conn, "Tạo hợp đồng với Client A", events=events)
    assert "Relevant context (knowledge graph):" in named and "[gmail:abc]" in named
    assert ("graph_context", {"status": "ok", "entities": ["Client A"], "lines": 5}) in events
    assert "knowledge graph" not in _system(conn, "what's 2+2")


def test_graph_can_be_switched_off_and_never_breaks_the_turn(conn, world):
    assert "knowledge graph" not in _system(conn, "Tạo hợp đồng với Client A", enabled=False)
    conn.execute("DROP TABLE kg_edges")
    events = []
    assert "knowledge graph" not in _system(conn, "Tạo hợp đồng với Client A", events=events)
    assert events and events[0][1]["status"] == "failed"


def test_a_contact_with_an_email_is_still_found_by_name_and_a_namesake_is_not_hijacked(conn):
    first = upsert_entity(conn, "Contact", "Lan", email="lan@a.vn")
    second = upsert_entity(conn, "Contact", "Lan", email="lan@b.vn")
    assert first != second
    assert match_entities(conn, "gọi Lan") == [first], "the name stays with the first claim"
    assert match_entities(conn, "mail lan@b.vn") == [second]


# ---- near-misses: one candidate is used and said so; two are put back to the user

from tini.memory.graph import context_with_status  # noqa: E402


@pytest.fixture
def venues(conn):
    fine = upsert_entity(conn, "Contact", "Cơ sở Fine Dining An Nhiên", props={"need": "suất ăn và rượu vang"})
    upsert_entity(conn, "Contact", "Nguyễn Minh Khoa", props={"company": "Cty Sao"})
    upsert_entity(conn, "Contact", "Nguyễn Minh Khánh", props={"company": "Cty Biển"})
    return fine


def test_exact_names_never_go_through_the_fuzzy_path(conn, venues):
    text, names, how = context_with_status(conn, "hợp đồng với Cơ sở Fine Dining An Nhiên")
    assert how == "exact" and names == ["Cơ sở Fine Dining An Nhiên"]


def test_one_close_name_is_used_and_the_agent_is_told_to_say_so(conn, venues):
    text, names, how = context_with_status(conn, "Tạo hợp đồng với Cơ sở FIuine Dining AN Nhiên")
    assert how == "fuzzy" and names == ["Cơ sở Fine Dining An Nhiên"]
    assert 'read as "Cơ sở Fine Dining An Nhiên"' in text and "rượu vang" in text


def test_two_close_names_are_not_guessed_the_user_is_asked(conn, venues):
    text, names, how = context_with_status(conn, "Tạo hợp đồng với Nguyễn Minh Khao")
    assert how == "ambiguous" and set(names) == {"Nguyễn Minh Khoa", "Nguyễn Minh Khánh"}
    assert "Ask the user which one" in text and "Cty Sao" in text and "Cty Biển" in text
    assert "what is known about" not in text, "no profile of either is leaked while undecided"


def test_short_and_unrelated_text_never_fuzzy_matches(conn, venues):
    upsert_entity(conn, "Contact", "Lan")
    assert context_with_status(conn, "gọi Lam giúp tôi")[2] == "none"
    assert context_with_status(conn, "what's the weather in Hanoi")[2] == "none"


def test_a_prompt_for_an_ambiguous_name_carries_the_question_and_is_traced(conn, venues):
    events = []
    system = _system(conn, "Tạo hợp đồng với Nguyễn Minh Khao", events=events)
    assert "Ask the user which one they mean" in system
    assert events[0] == ("graph_context", {"status": "ambiguous",
                                           "entities": events[0][1]["entities"], "lines": 0})
    assert len(events[0][1]["entities"]) == 2
