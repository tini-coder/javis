"""Prompt caching — pay full price for the stable prefix once, not every call.

Every loop call resends the same tools + persona. Anthropic can cache that
prefix: the first call WRITES it (1.25x input price), later calls within ~5
minutes READ it (0.1x). A request is cached up to each `cache_control` mark,
in the order tools -> system -> messages, so two marks do the work:

  1. the end of the STABLE system block (persona + model line). Tools come
     before system, so this one mark caches tools + persona together. The
     clock and retrieved memory change every turn, so they sit AFTER it.
  2. the last message of the request. Inside one turn the loop calls the model
     again after every tool round; each call then reads everything up to the
     previous call's last message from cache instead of paying for it again.

Nothing here changes what the model sees — only what it costs. A prefix
shorter than the model's minimum (about 1024 tokens) is simply not cached.
"""

from __future__ import annotations

EPHEMERAL = {"type": "ephemeral"}


def system_blocks(stable: str, dynamic: str = "") -> list[dict]:
    """The system prompt as blocks, with the cache mark after the stable part."""
    blocks = [{"type": "text", "text": stable, "cache_control": EPHEMERAL}]
    if dynamic.strip():
        blocks.append({"type": "text", "text": dynamic})
    return blocks


def mark_last_message(messages: list[dict]) -> list[dict]:
    """A copy of `messages` whose last block carries the cache mark.

    The loop's own `messages` list is working memory that gets traced, so it is
    never touched: only the request copy is marked."""
    if not messages:
        return messages
    last = dict(messages[-1])
    content = last.get("content")
    if isinstance(content, str):
        last["content"] = [{"type": "text", "text": content, "cache_control": EPHEMERAL}]
    elif isinstance(content, list) and content and isinstance(content[-1], dict):
        last["content"] = content[:-1] + [{**content[-1], "cache_control": EPHEMERAL}]
    else:
        return messages  # SDK objects (an assistant turn) are left unmarked
    return messages[:-1] + [last]


def system_text(system: str | list[dict]) -> str:
    """Flatten block-form system back to one string, for wires without blocks."""
    if isinstance(system, str):
        return system
    return "\n".join(block.get("text", "") for block in system)
