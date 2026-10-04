"""Read-only Gmail summary tool for chat and daily briefings."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from tini.ops import gmail as gmail_ops
from tini.tools.registry import Tool


def get_status(home: Path) -> dict:
    return gmail_ops.get_status(home)


def list_messages(home: Path, q: str = "", label_ids: list[str] | None = None,
                 page_token: str | None = None, max_results: int = 20) -> dict:
    return gmail_ops.list_messages(
        home,
        q=q,
        label_ids=label_ids,
        page_token=page_token,
        max_results=max_results,
    )


def read_gmail_today(home: Path, days: int = 1, limit: int = 10) -> str:
    """Return a short summary of recent Gmail messages."""
    status = get_status(home)
    if not status.get("connected"):
        return (
            "Gmail is not connected. Go to Settings → Connections → Gmail and connect it first, "
            "then ask me again for today's email summary."
        )

    lookback_days = max(1, int(days))
    max_results = max(1, int(limit))
    query = f"newer_than:{lookback_days}d"
    result = list_messages(home, q=query, max_results=max_results)
    messages = result.get("messages") or []

    if not messages:
        return f"No new mail in the last {lookback_days} day(s) for {status.get('email') or 'your Gmail account'}."

    lines = [
        f"{len(messages)} new emails in the last {lookback_days} day(s) for {status.get('email') or 'your Gmail account'}:",
    ]
    for index, msg in enumerate(messages[:max_results], 1):
        sender = (msg.get("from") or "Unknown sender").replace("\n", " ")
        subject = (msg.get("subject") or "(no subject)").replace("\n", " ")
        date = msg.get("date") or ""
        snippet = (msg.get("snippet") or "").replace("\n", " ")
        lines.append(f"{index}. {subject} — {sender}")
        if date:
            try:
                parsed = datetime.strptime(date, "%a, %d %b %Y %H:%M:%S %z")
                lines[-1] += f" ({parsed.astimezone(UTC).strftime('%Y-%m-%d %H:%M UTC')})"
            except ValueError:
                pass
        if snippet:
            lines.append(f"   {snippet[:180]}")

    return "\n".join(lines)


def make_tool(home: Path) -> Tool:
    return Tool(
        name="read_gmail_today",
        description=(
            "Read the user's recent Gmail inbox and summarize the newest messages. "
            "Use when the user asks what is new in email today or asks for a summary of recent mail."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "days": {"type": "integer", "description": "look-back window in days, default 1"},
                "limit": {"type": "integer", "description": "number of messages to summarize, default 10"},
            },
        },
        fn=lambda days=1, limit=10: read_gmail_today(home, days=int(days), limit=int(limit)),
    )
