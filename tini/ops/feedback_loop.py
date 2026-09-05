"""Feedback Loop System — offline continuous learning and dataset curation.

Converts negative feedback and user corrections into:
1. Evaluation dataset items (saved to evals/dataset.jsonl for continuous regression testing).
2. Durable facts in memory (facts DB) to avoid repeating mistakes.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any


def process_explicit_feedback(conn: sqlite3.Connection, session_id: str,
                              comment: str, category: str = "") -> bool:
    """Process an explicit negative user feedback comment, converting useful corrections
    into system facts or memory rules."""
    if not comment:
        return False

    # Extract clean correction rule
    subject = "user_preference" if "pref" in category or "tone" in category else "feedback_rule"
    fact_content = f"User feedback correction [{category or 'general'}]: {comment}"

    # Check if duplicate rule already exists
    existing = conn.execute(
        "SELECT id FROM facts WHERE subject = ? AND content = ?", (subject, fact_content)
    ).fetchone()

    if not existing:
        conn.execute(
            "INSERT INTO facts (subject, content, source) VALUES (?, ?, ?)",
            (subject, fact_content, "feedback_loop")
        )
        conn.commit()
        return True
    return False


def export_feedback_to_eval_dataset(conn: sqlite3.Connection,
                                     output_path: Path | str | None = None) -> list[dict[str, Any]]:
    """Export negative feedback and corrected turns to an evaluation dataset format."""
    feedbacks = conn.execute(
        "SELECT f.id, f.session_id, f.turn_id, f.rating, f.category, f.comment, f.created_at "
        "FROM feedbacks f WHERE f.rating < 0 OR f.comment != '' ORDER BY f.id DESC"
    ).fetchall()

    dataset_items = []
    for fb in feedbacks:
        fb_dict = dict(fb)
        turn_id = fb_dict.get("turn_id")
        session_id = fb_dict.get("session_id")
        
        user_msg = ""
        assistant_msg = ""

        if turn_id:
            row = conn.execute("SELECT role, content FROM chat_log WHERE id = ?", (turn_id,)).fetchone()
            if row:
                assistant_msg = row["content"]
                # Find previous user message
                prev = conn.execute(
                    "SELECT content FROM chat_log WHERE session_id = ? AND id < ? AND role = 'user' "
                    "ORDER BY id DESC LIMIT 1",
                    (session_id, turn_id)
                ).fetchone()
                if prev:
                    user_msg = prev["content"]
        
        if not user_msg and session_id:
            # Fallback to latest exchange in session
            user_row = conn.execute(
                "SELECT content FROM chat_log WHERE session_id = ? AND role = 'user' ORDER BY id DESC LIMIT 1",
                (session_id,)
            ).fetchone()
            if user_row:
                user_msg = user_row["content"]

        item = {
            "feedback_id": fb_dict["id"],
            "session_id": session_id,
            "category": fb_dict["category"],
            "input": user_msg,
            "original_output": assistant_msg,
            "correction_or_comment": fb_dict["comment"],
            "rating": fb_dict["rating"],
            "created_at": fb_dict["created_at"]
        }
        dataset_items.append(item)

    if output_path:
        p = Path(output_path)
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            for item in dataset_items:
                f.write(json.dumps(item, ensure_ascii=False) + "\n")

    return dataset_items


def consolidate_feedback_to_memory(conn: sqlite3.Connection) -> int:
    """Consolidate all negative feedback with comments into facts table."""
    rows = conn.execute(
        "SELECT session_id, category, comment FROM feedbacks WHERE rating < 0 AND comment != ''"
    ).fetchall()
    count = 0
    for r in rows:
        if process_explicit_feedback(conn, r["session_id"], r["comment"], r["category"]):
            count += 1
    return count


if __name__ == "__main__":
    import argparse
    from tini.config import load_settings
    from tini.db import connect

    parser = argparse.ArgumentParser(description="Tini Feedback Loop Offline Tool")
    parser.add_argument("--export", type=str, help="Export dataset to JSONL file path")
    parser.add_argument("--consolidate", action="store_true", help="Consolidate feedback comments into memory facts")

    args = parser.parse_args()
    settings = load_settings()
    conn = connect(settings.home)

    if args.consolidate:
        added = consolidate_feedback_to_memory(conn)
        print(f"Consolidated {added} new facts from user feedback.")

    if args.export:
        items = export_feedback_to_eval_dataset(conn, args.export)
        print(f"Exported {len(items)} feedback evaluation items to {args.export}.")

    conn.close()
