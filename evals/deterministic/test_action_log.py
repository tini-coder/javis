"""DETERMINISTIC EVAL — "what did I do?" is looked up in the action log, not remembered.

Regression: asked which client it had made a contract with, the agent answered from
distilled memory, which only said the contract was being "drafted", and so said none.
Every tool call is now journaled by the registry and read back by recall_actions.
"""

import pytest

from tini.db import connect
from tini.memory import actions
from tini.tools.registry import Tool, ToolRegistry


@pytest.fixture
def conn(tmp_path):
    c = connect(tmp_path)
    yield c
    c.close()


def registry_with(conn, fn):
    reg = ToolRegistry()
    reg.journal = lambda name, args, output: actions.record(conn, name, args, output)
    reg.register(Tool("create_contract", "d", {"type": "object"}, fn))
    reg.register(actions.make_tool(conn))
    return reg


def test_every_call_is_journaled_and_recall_finds_it_by_name_without_accents(conn):
    reg = registry_with(conn, lambda contact: f"Đã tạo [Hợp đồng - {contact}.docx](https://x)")
    reg.execute("create_contract", {"contact": "Bùi Thanh An"})
    out = reg.execute("recall_actions", {"query": "bui thanh an"})
    assert "1 matching" in out and "create_contract" in out and "Bùi Thanh An" in out
    assert "No matching" in reg.execute("recall_actions", {"query": "Nguyễn Minh"})
    assert conn.execute("SELECT COUNT(*) FROM action_log").fetchone()[0] == 1   # recall is not logged


def test_failed_calls_are_kept_but_hidden_unless_asked(conn):
    def boom(contact):
        raise RuntimeError("403")
    reg = registry_with(conn, boom)
    reg.execute("create_contract", {"contact": "An"})
    assert "No matching" in reg.execute("recall_actions", {"tool": "create_contract"})
    assert "[failed]" in reg.execute("recall_actions", {"tool": "create_contract", "include_failed": True})


def test_a_broken_journal_never_costs_the_tool_result(conn):
    reg = ToolRegistry()
    reg.journal = lambda *a: 1 / 0
    reg.register(Tool("echo", "d", {"type": "object"}, lambda x: x))
    assert reg.execute("echo", {"x": "ok"}) == "ok"


def test_older_turns_are_backfilled_once_from_chat_log(conn):
    line = ("Xong.\n[tools used: create_contract({'contact': 'Bùi Thanh An'}) -> Đã tạo file; a; b; "
            "list_leads({'limit': 5}) -> []]")
    conn.execute("INSERT INTO chat_log (role, content) VALUES ('assistant', ?)", (line,))
    conn.commit()
    assert actions.backfill_from_chat(conn) == 2
    assert actions.backfill_from_chat(conn) == 0
    out = actions.recall(conn, tool="create_contract")
    assert "Bùi Thanh An" in out and "Đã tạo file; a; b" in out
