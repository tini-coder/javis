"""HERO MOMENT #1 — the gate that decides WHETHER to retrieve memory at all.

The top audience question across platforms: "why hit the memory store every
turn?" Default-on retrieval is (a) slow — an extra search before every reply —
and (b) worse: irrelevant memories bias the answer ("over-interpretation").

So before touching any store, a cheap fast model answers one question:
    does THIS message need the user's memory?
"what's 2+2" → no. "when am I meeting Alex?" → yes, and here's the search query.

Cost: one small-model call (~a few hundred tokens). Payoff: retrieval only
when it helps. This is the same judge pattern as LLM-as-judge in evals —
a small model making one narrow decision.

With JEV enabled the same question goes to TypeSafe System One as a typed
choice (~0.4s instead of a small-model generation). JEV answers choices, not
free text, so a "retrieve" searches with the message itself — the same query
the LLM gate already falls back to. Any JEV failure drops to the LLM gate.
"""

from __future__ import annotations

import json

import anthropic

from tini.jev import JEVError, evaluate_system_one

GATE_PROMPT = """\
You are a retrieval gate for a personal assistant's long-term memory.
Given the user's message, decide if answering well requires the user's stored
memories (facts about people, projects, preferences, or past events).

Reply with ONLY this JSON, nothing else:
{{"retrieve": true/false, "query": "<search keywords if true, else empty>", "reason": "<5 words>"}}

General knowledge, math, small talk, or self-contained requests → false.
Anything referencing the user's life, people, plans, or history → true.

User message: {message}"""

# Also bundled into the triage request (graph/workflows/triage.py), so a full
# turn gets this answer for free instead of paying a second round trip.
JEV_MEMORY_QUESTION = {
    "type": "choice",
    "instructions": "Does answering this message well need the user's stored memories?",
    "criteria": {
        "retrieve": "References the user's life, people, plans, preferences, projects, or past events.",
        "skip": "General knowledge, math, small talk, or a self-contained request.",
    },
}


def jev_gate_decision(answers: dict, message: str) -> tuple[bool, str, str]:
    """Read the memory answer out of JEV `answers`. Raises JEVError if it is
    missing or not a known choice, so callers fail open the usual way."""
    value = (answers.get("memory") or {}).get("value")
    if value not in JEV_MEMORY_QUESTION["criteria"]:
        raise JEVError("JEV response has an invalid memory decision")
    return value == "retrieve", message, "JEV"


def should_retrieve(
    client: anthropic.Anthropic, small_model: str, message: str, *, jev_enabled: bool = False
) -> tuple[bool, str, str]:
    """Returns (retrieve?, search_query, reason). Fails open: if the gate
    itself errors, we retrieve — a stale memory beats a lost one."""
    fallback = ""
    if jev_enabled:
        try:
            result = evaluate_system_one(message, {"memory": JEV_MEMORY_QUESTION})
            return jev_gate_decision(result.get("answers", {}), message)
        except Exception as exc:
            # exception text is not trusted display text (may echo config)
            fallback = f"JEV fallback ({type(exc).__name__}); "
    retrieve, query, reason = _llm_gate(client, small_model, message)
    return retrieve, query, fallback + reason


def _llm_gate(client, small_model: str, message: str) -> tuple[bool, str, str]:
    try:
        response = client.messages.create(
            model=small_model,
            # generous budget: reasoning models (Kimi K3, ...) spend a thinking
            # block BEFORE the JSON — 100 tokens was truncating the answer away
            max_tokens=600,
            messages=[{"role": "user", "content": GATE_PROMPT.format(message=message)}],
        )
        text = "".join(b.text for b in response.content if b.type == "text")
        if "{" not in text:   # a reasoning-only / truncated reply, not an error
            return True, message, "gate returned no JSON — failing open"
        decision = json.loads(text[text.index("{") : text.rindex("}") + 1])
        return bool(decision.get("retrieve")), decision.get("query", message), decision.get("reason", "")
    except Exception as exc:
        return True, message, f"gate failed open ({type(exc).__name__})"
