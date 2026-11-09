"""DETERMINISTIC EVAL — Sources under a reply list only the passages the reply used.

Regression: a question that shared one common Vietnamese syllable with every uploaded
file ("tạo", "với") cited all of them under an answer that used none.
"""

import sqlite3

import pytest

from tini.db import connect
from tini.memory import Memory
from tini.memory.knowledge import KnowledgeStore
from tini.memory.knowledge.citations import cited
from tini.memory.knowledge.preparation import prepare_source
from tini.memory.knowledge.search import search_sources

RESULTS = [{"source_title": "Sales funnel", "passage_text": "TOFU, MOFU, BOFU"},
           {"source_title": "Agent spec", "passage_text": "The agent drafts posts"}]


def test_only_labelled_passages_are_cited():
    [only] = cited(RESULTS, "Khách đang ở giai đoạn BOFU [K1].")
    assert only["source_title"] == "Sales funnel" and only["label"] == "K1"


def test_an_answer_that_uses_no_passage_cites_nothing():
    assert cited(RESULTS, "Đã tạo hợp đồng cho Bùi Thanh An.") == []
    assert cited(RESULTS, "See [K9].") == []   # a label that was never given


@pytest.fixture
def db(tmp_path) -> sqlite3.Connection:
    conn = connect(tmp_path)
    yield conn
    conn.close()


def test_the_prompt_labels_each_passage_and_says_how_to_cite(monkeypatch, db):
    store = KnowledgeStore(db)
    prepare_source(db, store.create_source("Handbook", "text", "The launch window is Friday.")["id"])
    memory = Memory.__new__(Memory)
    memory.conn, memory.client = db, object()
    memory.settings = type("S", (), {"small_model": "s", "retrieval_top_k": 4, "jev_enabled": False})()
    memory.facts = type("F", (), {"search": lambda self, q, top_k: []})()
    memory.episodes = type("E", (), {"search": lambda self, q, top_k: []})()
    monkeypatch.setattr("tini.memory.retrieval_gate.should_retrieve",
                        lambda client, model, message, **_: (True, message, "test"))
    text = memory.gated_retrieve("When is the launch window?")
    assert "[K1] [source: Handbook" in text and "end that sentence with its label" in text


def test_a_passage_sharing_one_common_word_trails_the_real_match_and_is_dropped(db):
    store = KnowledgeStore(db)
    for title, body in (("Funnel", "Quy trình sales funnel gồm TOFU, MOFU và BOFU cho khách hàng."),
                        ("Agent", "Agent viết bài với giọng thân thiện.")):
        prepare_source(db, store.create_source(title, "text", body)["id"])
    titles = [r["source_title"] for r in search_sources(db, "quy trình sales funnel với TOFU")]
    assert titles == ["Funnel"]
