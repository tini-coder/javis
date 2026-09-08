"""DETERMINISTIC EVAL — Feedback Loop System & Reflection Workflow tests."""

from __future__ import annotations

import tempfile
from pathlib import Path

from tini.db import add_feedback, connect, get_feedback_stats, get_feedbacks
from tini.graph.engine import run_graph
from tini.graph.workflows.reflect import build_reflect_graph
from tini.ops.feedback_loop import (
    consolidate_feedback_to_memory,
    export_feedback_to_eval_dataset,
    process_explicit_feedback,
)


def test_feedback_db_storage():
    with tempfile.TemporaryDirectory() as tmpdir:
        home = Path(tmpdir)
        conn = connect(home)

        # Add positive and negative feedback
        id1 = add_feedback(conn, session_id="test_sess", rating=1, comment="Great answer!")
        id2 = add_feedback(conn, session_id="test_sess", rating=-1, category="wrong_answer", comment="Should specify Python 3")

        assert id1 > 0
        assert id2 > id1

        # Coverage must use all assistant replies as its denominator, rather
        # than quietly treating rated messages as the entire population.
        conn.execute("INSERT INTO chat_log (role, content) VALUES ('assistant', 'One')")
        conn.execute("INSERT INTO chat_log (role, content) VALUES ('assistant', 'Two')")
        conn.commit()

        items = get_feedbacks(conn, session_id="test_sess")
        assert len(items) == 2
        assert items[0]["rating"] == -1
        assert items[1]["rating"] == 1

        stats = get_feedback_stats(conn)
        assert stats["total"] == 2
        assert stats["positive"] == 1
        assert stats["negative"] == 1
        assert stats["satisfaction_rate"] == 50.0
        assert stats["assistant_replies"] == 2
        assert stats["feedback_rate"] == 100.0
        assert stats["negative_feedback_rate"] == 50.0
        assert stats["categories"].get("wrong_answer") == 1

        conn.close()


def test_feedback_loop_pipeline():
    with tempfile.TemporaryDirectory() as tmpdir:
        home = Path(tmpdir)
        conn = connect(home)

        # Insert test chat turn
        conn.execute("INSERT INTO chat_log (id, role, content, session_id) VALUES (1, 'user', 'What is 2+2?', 's1')")
        conn.execute("INSERT INTO chat_log (id, role, content, session_id) VALUES (2, 'assistant', '5', 's1')")
        conn.commit()

        # Submit negative feedback with correction
        add_feedback(conn, session_id="s1", turn_id=2, rating=-1, category="wrong_answer", comment="2+2 equals 4")

        # Process feedback correction into facts
        consolidated = consolidate_feedback_to_memory(conn)
        assert consolidated == 1

        fact_rows = conn.execute("SELECT * FROM facts WHERE source = 'feedback_loop'").fetchall()
        assert len(fact_rows) == 1
        assert "2+2 equals 4" in fact_rows[0]["content"]

        # Export eval dataset
        export_file = home / "eval_dataset.jsonl"
        items = export_feedback_to_eval_dataset(conn, export_file)
        assert len(items) == 1
        assert items[0]["input"] == "What is 2+2?"
        assert items[0]["original_output"] == "5"
        assert items[0]["correction_or_comment"] == "2+2 equals 4"
        assert export_file.exists()

        conn.close()


def test_reflect_graph_workflow():
    eval_calls = []

    def mock_generate(state):
        return "Draft answer"

    def mock_evaluate(msg, reply):
        eval_calls.append(reply)
        if len(eval_calls) == 1:
            return "revise", "Be more concise"
        return "pass", ""

    def mock_revise(msg, reply, critique):
        return "Revised short answer"

    graph = build_reflect_graph(
        generate_fn=mock_generate,
        evaluate_fn=mock_evaluate,
        revise_fn=mock_revise,
    )

    state = run_graph(graph, {"message": "Test prompt"})
    assert state["reply"] == "Revised short answer"
    assert len(eval_calls) == 2
