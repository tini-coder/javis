"""The triage graph workflow — every message's front door when the flag is on.

The retrieval gate asked one narrow question with a small model ("does this
message need memory?"). Triage generalizes that idea from one gate to a
structure: two things happen AT THE SAME TIME (a small model classifies the
message; today's calendar loads from disk), then a code router picks the path:

    START ── classify ──────┐
         └── check_calendar ┴─► route:  quick → quick_reply (small model)       → END
                                        full  → full_agent (THE loop)           → END
                                        hard  → hard_agent (THE loop, strong model) → END

"thanks!" never wakes the big model. "schedule a swim Saturday" runs the exact
same loop as always — as one node. The user never chooses a mode; this graph
IS the choice. And every seam fails open: a broken classifier, a broken
engine, anything → the plain loop answers, same as if the flag were off.

`hard` is the same loop as `full` with a different brain: TINI_HARD_MODEL
(any provider, "provider:model"). Left unset, hard_agent runs on TINI_MODEL, so
the third route costs nothing until you opt in. Routing UP by mistake only costs
money; routing DOWN costs quality — so the prompt breaks ties upward.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from tini.graph.engine import END, START, Graph, Node
from tini.graph.nodes import key_router
from tini.jev import JEVError, evaluate_system_one
from tini.memory.retrieval_gate import JEV_MEMORY_QUESTION

TRIAGE_PROMPT = """\
You are a triage gate for a personal assistant. Given the user's message,
decide which brain should answer it.

Reply with ONLY this JSON, nothing else:
{{"route": "quick" or "full" or "hard", "reason": "<5 words>"}}

quick — greetings, thanks, acknowledgements, pure small talk: nothing to do,
        nothing to look up.
full  — everyday work: one task, a schedule change, a note, a lookup, a
        question about people or memory. When unsure between quick and full,
        choose full.
hard  — needs real reasoning: multi-step plans, comparing options, analysis,
        writing or debugging code, long or technical documents. When unsure
        between full and hard, choose hard.

User message: {message}"""

QUICK_REPLY_PROMPT = """\
You are Tini, a warm, concise personal assistant. The user's message needs no
tools or memory — reply in one or two short, natural sentences. If today's
calendar (below) is clearly relevant, you may mention it; otherwise ignore it.

Today's calendar: {calendar}

User message: {message}"""


JEV_TRIAGE_QUESTIONS = {
    "route": {
        "type": "choice",
        "instructions": "Choose the safest route for this user message.",
        "criteria": {
            "quick": "Greeting, thanks, acknowledgement, or small talk with no action.",
            "full": "Everyday work: one task, schedule change, note, lookup, or memory question.",
            "hard": "Multi-step planning, comparing options, analysis, or writing/debugging code.",
        },
    },
    # The retrieval gate's question rides along in the SAME request: a full
    # turn then skips the gate's own small-model call (one round trip saved).
    "memory": JEV_MEMORY_QUESTION,
}


# The three routes, and which graph node answers each. Dashboards and turn meta
# read a finished run's route back from the node it reached.
ROUTES = ("quick", "full", "hard")
NODE_ROUTE = {"quick_reply": "quick", "full_agent": "full", "hard_agent": "hard"}


def classify_message(
    client, small_model: str, message: str, *, jev_enabled: bool = False,
    on_jev_answers: Callable[[dict], None] | None = None,
) -> tuple[str, str]:
    """Returns (route, reason). Fails open to "full": a broken triage must
    cost latency, never capability — mirror of retrieval_gate.should_retrieve.
    When JEV is enabled, any service or answer error falls back to this same
    classifier and is included in the reason shown on the turn.
    `on_jev_answers` receives the full JEV answers (route AND memory) so the
    caller can reuse the memory decision instead of asking again."""
    fallback_reason = ""
    if jev_enabled:
        try:
            result = evaluate_system_one(message, JEV_TRIAGE_QUESTIONS)
            answers = result.get("answers", {})
            route = answers.get("route", {}).get("value")
            if route not in ROUTES:
                raise JEVError("JEV response has an invalid triage route")
            if on_jev_answers:
                on_jev_answers(answers)
            return route, "JEV"
        except Exception as exc:
            # Exceptions from integrations are not trusted display text. Keep a
            # visible signal without risking credentials in an error message.
            fallback_reason = f"JEV fallback ({type(exc).__name__})"
    try:
        response = client.messages.create(
            model=small_model,
            max_tokens=600,  # reasoning models think before the JSON
            messages=[{"role": "user", "content": TRIAGE_PROMPT.format(message=message)}],
        )
        text = "".join(b.text for b in response.content if b.type == "text")
        if "{" not in text:
            reason = "no JSON — failing open"
            return "full", f"{fallback_reason}; {reason}" if fallback_reason else reason
        decision = json.loads(text[text.index("{") : text.rindex("}") + 1])
        route = decision.get("route")
        if route not in ROUTES:
            reason = f"bad route '{route}' — failing open"
            return "full", f"{fallback_reason}; {reason}" if fallback_reason else reason
        reason = decision.get("reason", "")
        return route, f"{fallback_reason}; {reason}" if fallback_reason else reason
    except Exception as exc:
        reason = f"triage failed open ({type(exc).__name__})"
        return "full", f"{fallback_reason}; {reason}" if fallback_reason else reason


def todays_events(home: Path) -> str:
    """Today's events straight from calendar.ics — a local file read, which is
    exactly why it can run in parallel with the classifier's network call."""
    ics = home / "calendar.ics"
    if not ics.exists():
        return "(no calendar)"
    today = datetime.now().strftime("%Y%m%d")
    lines, title = [], ""
    for line in ics.read_text(encoding="utf-8").splitlines():
        if line.startswith("SUMMARY:"):
            title = line[len("SUMMARY:"):]
        elif line.startswith("DTSTART") and today in line and title:
            lines.append(title)
    return "; ".join(lines) or "(nothing today)"


def build_triage_graph(*, classify_fn: Callable[[str], tuple[str, str]],
                       calendar_fn: Callable[[], str],
                       quick_fn: Callable[[dict], str],
                       full_fn: Callable[[dict], object],
                       hard_fn: Callable[[dict], object] | None = None) -> Graph:
    """Callables injected so evals script them, the dashboard builds it with
    stubs just to describe(), and app.py binds the real client/loop.
    `hard_fn` defaults to `full_fn`: same loop, and app.py swaps the model."""
    hard_fn = hard_fn or full_fn
    g = Graph("triage")

    def classify(state: dict) -> dict:
        route, reason = classify_fn(state["message"])
        notify = state.get("_notify")
        if notify:  # the human-readable "why" — traced, and shown on the turn card
            notify("triage", {"route": route, "reason": reason})
        return {"route": route, "triage_reason": reason}

    g.add_node(Node("classify", classify, kind="llm"))
    g.add_node(Node("check_calendar", lambda s: {"calendar": calendar_fn()}, kind="tool"))
    g.add_node(Node("quick_reply", lambda s: {"reply": quick_fn(s)}, kind="llm"))
    g.add_node(Node("full_agent", lambda s: {"result": full_fn(s)}, kind="agent"))
    g.add_node(Node("hard_agent", lambda s: {"result": hard_fn(s)}, kind="agent"))
    g.add_edge(START, "classify")
    g.add_edge(START, "check_calendar")
    # the router waits on BOTH parallel branches before deciding
    g.add_node(Node("gather", lambda s: {}, kind="fn"))
    g.add_edge("classify", "gather")
    g.add_edge("check_calendar", "gather")
    g.add_router("gather", key_router("route", default="full"),
                 {"quick": "quick_reply", "full": "full_agent", "hard": "hard_agent"})
    g.add_edge("quick_reply", END)
    g.add_edge("full_agent", END)
    g.add_edge("hard_agent", END)
    return g


def triage_topology() -> dict:
    """The topology as data, for the dashboard — built with stubs, never run."""
    noop = lambda *a, **k: ""  # noqa: E731
    return build_triage_graph(classify_fn=lambda m: ("full", ""), calendar_fn=noop,
                              quick_fn=noop, full_fn=noop).describe()
