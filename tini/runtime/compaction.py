"""History compaction — older turns in the window are kept, but kept short.

The window (settings.history_turns) already bounds HOW MANY turns enter the
prompt. This bounds how BIG each of them is. The cost lives in the
"[tools used: ...]" line: a calendar listing or a web page fetched eight turns
ago is resent in full on every later call, though the model only needs to know
THAT it ran (so it doesn't run it again — see Session.add_exchange).

So the newest `keep_full` turns stay verbatim, and in each older turn the reply
and the tools line are each cut to `max_chars`. The tools line is cut on its
own, never dropped: it is what stops a repeated booking. No model call is
made — compaction is free, deterministic, and the same input always yields the
same prompt.
"""

from __future__ import annotations

TOOLS_MARK = "\n[tools used: "


def _clip(text: str, max_chars: int) -> str:
    if len(text) <= max_chars:
        return text
    return f"{text[:max_chars]} ...[{len(text) - max_chars} chars trimmed]"


def compact_message(content: str, max_chars: int) -> str:
    reply, mark, tools = content.partition(TOOLS_MARK)
    if not mark:
        return _clip(reply, max_chars)
    return f"{_clip(reply, max_chars)}{mark}{_clip(tools.removesuffix(']'), max_chars)}]"


def compact_history(history: list[dict], keep_full: int, max_chars: int) -> list[dict]:
    """A copy of `history` (user/assistant rows, 2 per turn) with every row
    older than the last `keep_full` turns clipped. max_chars <= 0 turns it off."""
    if max_chars <= 0:
        return list(history)
    cut = max(len(history) - keep_full * 2, 0)
    older = [{**row, "content": compact_message(row["content"], max_chars)}
             if isinstance(row.get("content"), str) else row
             for row in history[:cut]]
    return older + history[cut:]
