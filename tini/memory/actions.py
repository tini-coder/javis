"""Action log — what Tini DID, recorded as it happens, so "what did I do?" has an exact answer.

Facts and episodes are distilled from chat by a model, every few exchanges, and can miss
or blur things ("drafted" vs "created", a name dropped). An action is different: the tool
call itself is the record. So every tool call the main loop runs is written here
(ToolRegistry.journal), and one tool reads it back:

    any tool call ──► action_log (tool, args, output, ok, when)
    recall_actions(query?, tool?, days?) ──► newest matching actions, verbatim

"Đã tạo hợp đồng với ai?", "tuần trước đã gửi mail cho ai?", "đổi trạng thái lead nào?"
are all the same question, so there is one tool, not one per feature.

Older turns are backfilled once from the [tools used: ...] lines kept in chat_log.
"""

from __future__ import annotations

import ast
import json
import re
import sqlite3
import unicodedata

from tini.tools.registry import Tool

OUTPUT_CHARS = 600
RECALL_TOOL = "recall_actions"
FAILED = ("error", "permission denied")


def _fold(text: str) -> str:
    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    return "".join(c for c in text if unicodedata.category(c) != "Mn").lower()


def record(conn: sqlite3.Connection, tool: str, args: dict, output: str, at: str | None = None) -> None:
    """Write one call. Reading the log back is not itself an action worth logging."""
    if tool == RECALL_TOOL:
        return
    ok = 0 if (output or "").strip().lower().startswith(FAILED) else 1
    conn.execute(
        "INSERT INTO action_log (tool, args, output, ok, at) VALUES (?, ?, ?, ?, COALESCE(?, datetime('now')))",
        (tool, json.dumps(args, ensure_ascii=False, default=str), (output or "")[:OUTPUT_CHARS], ok, at))
    conn.commit()


TOOLS_LINE = re.compile(r"\[tools used: (.*)\]\s*$", re.DOTALL)
CALL = re.compile(r"(\w+)\((\{.*?\})\) -> (.*?)(?=; \w+\(\{|$)", re.DOTALL)


def backfill_from_chat(conn: sqlite3.Connection) -> int:
    """Seed an empty log from chat_log's [tools used: name({args}) -> output; ...] lines.
    Best effort: a line that does not parse is skipped, never guessed at."""
    if conn.execute("SELECT 1 FROM action_log LIMIT 1").fetchone():
        return 0
    added = 0
    for row in conn.execute("SELECT content, created_at FROM chat_log WHERE role = 'assistant' "
                            "AND content LIKE '%[tools used: %' ORDER BY id").fetchall():
        line = TOOLS_LINE.search(row["content"])
        for name, raw_args, output in CALL.findall(line[1] if line else ""):
            try:
                args = ast.literal_eval(raw_args)
            except (ValueError, SyntaxError):
                continue
            if isinstance(args, dict):
                record(conn, name, args, output.strip(), at=row["created_at"])
                added += 1
    return added


def recall(conn: sqlite3.Connection, query: str = "", tool: str = "", days: int = 0,
           include_failed: bool = False, limit: int = 15) -> str:
    sql, params = "SELECT tool, args, output, ok, at FROM action_log WHERE 1=1", []
    if tool:
        sql += " AND tool = ?"
        params.append(tool)
    if days and days > 0:
        sql += " AND at >= datetime('now', ?)"
        params.append(f"-{int(days)} days")
    if not include_failed:
        sql += " AND ok = 1"
    rows = conn.execute(sql + " ORDER BY id DESC LIMIT 2000", params).fetchall()
    words = [w for w in re.findall(r"\w+", _fold(query)) if len(w) >= 2]
    if words:   # every word must appear somewhere in the call, accents ignored
        rows = [r for r in rows if all(w in _fold(f"{r['tool']} {r['args']} {r['output']}") for w in words)]
    if not rows:
        return "No matching actions in the log." + (" (Only successful calls were searched.)"
                                                    if not include_failed else "")
    shown = rows[:max(1, min(limit, 50))]
    lines = [f"- {r['at']} {r['tool']}({r['args']}){'' if r['ok'] else ' [failed]'} -> "
             + " ".join(r["output"].split())[:240] for r in shown]
    more = f"\n({len(rows) - len(shown)} older matches not shown)" if len(rows) > len(shown) else ""
    return f"{len(rows)} matching action(s), newest first:\n" + "\n".join(lines) + more


def make_tool(conn: sqlite3.Connection) -> Tool:
    return Tool(
        name=RECALL_TOOL,
        description=(
            "Look up what you (Tini) actually did before: every tool call is logged with its arguments, "
            "result and time. Use it whenever the user asks about past actions, e.g. 'đã tạo hợp đồng với ai', "
            "'đã gửi mail cho ai', 'hôm qua đã làm gì', 'đã đổi trạng thái lead nào'. Answer from its output; "
            "never claim an action happened (or did not) without checking here first."),
        input_schema={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "words to match in the call (name, contact, ...); "
                                                           "accents ignored; empty for all"},
                "tool": {"type": "string", "description": "only this tool, e.g. create_contract, send_message"},
                "days": {"type": "integer", "description": "only the last N days; 0 for all time"},
                "include_failed": {"type": "boolean", "description": "also show calls that errored"},
            },
        },
        fn=lambda query="", tool="", days=0, include_failed=False: recall(conn, query, tool, days, include_failed),
    )
