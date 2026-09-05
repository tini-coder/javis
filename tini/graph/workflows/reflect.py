"""The reflection graph workflow — Evaluate and Revise draft responses before returning.

    START ──► generate ──► evaluate ──► (router: pass → END
                                                revise → revise ──► evaluate)
                                        [max_visits=2]
"""

from __future__ import annotations

import json
from collections.abc import Callable

from tini.graph.engine import END, START, Graph, Node
from tini.graph.nodes import key_router

EVALUATE_PROMPT = """\
You are a quality evaluator for an AI assistant. Evaluate the generated reply against the user message.

User message: {message}
Generated reply: {reply}

Check for:
1. Accuracy and clarity
2. Did it follow formatting or instructions?
3. Did it avoid halluciations or error messages?

Reply with ONLY this JSON:
{{"status": "pass" or "revise", "critique": "<short explanation if status is revise, else empty>"}}
"""

REVISE_PROMPT = """\
You are refining an AI assistant's response based on critique.

User message: {message}
Previous draft: {reply}
Critique to fix: {critique}

Provide an improved, final response to the user:"""


def evaluate_reply(client, model: str, message: str, reply: str) -> tuple[str, str]:
    """Returns (status, critique). Fails open to ('pass', '') on error."""
    try:
        response = client.messages.create(
            model=model,
            max_tokens=400,
            messages=[{"role": "user", "content": EVALUATE_PROMPT.format(message=message, reply=reply)}],
        )
        text = "".join(b.text for b in response.content if b.type == "text")
        if "{" in text and "}" in text:
            data = json.loads(text[text.index("{") : text.rindex("}") + 1])
            status = data.get("status", "pass")
            if status not in ("pass", "revise"):
                status = "pass"
            return status, data.get("critique", "")
        return "pass", ""
    except Exception:
        return "pass", ""


def revise_reply(client, model: str, message: str, reply: str, critique: str) -> str:
    """Re-generate reply given critique."""
    try:
        response = client.messages.create(
            model=model,
            max_tokens=1000,
            messages=[{"role": "user", "content": REVISE_PROMPT.format(message=message, reply=reply, critique=critique)}],
        )
        return "".join(b.text for b in response.content if b.type == "text")
    except Exception:
        return reply


def build_reflect_graph(*, generate_fn: Callable[[dict], str],
                        evaluate_fn: Callable[[str, str], tuple[str, str]],
                        revise_fn: Callable[[str, str, str], str]) -> Graph:
    g = Graph("reflect")

    def generate(state: dict) -> dict:
        reply = generate_fn(state)
        return {"reply": reply, "revision_count": 0}

    def evaluate(state: dict) -> dict:
        reply = state.get("reply", "")
        msg = state.get("message", "")
        status, critique = evaluate_fn(msg, reply)
        notify = state.get("_notify")
        if notify:
            notify("reflect_eval", {"status": status, "critique": critique})
        return {"status": status, "critique": critique}

    def revise(state: dict) -> dict:
        reply = state.get("reply", "")
        msg = state.get("message", "")
        critique = state.get("critique", "")
        revised = revise_fn(msg, reply, critique)
        count = state.get("revision_count", 0) + 1
        return {"reply": revised, "revision_count": count}

    g.add_node(Node("generate", generate, kind="agent"))
    g.add_node(Node("evaluate", evaluate, kind="llm", max_visits=3))
    g.add_node(Node("revise", revise, kind="llm", max_visits=2))

    g.add_edge(START, "generate")
    g.add_edge("generate", "evaluate")
    
    g.add_router("evaluate", key_router("status", default="pass"), {"pass": END, "revise": "revise"})
    g.add_router("revise", lambda state: "loop", {"loop": "evaluate"})

    return g
