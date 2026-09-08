"""The Reflection operational binder — runs the reflect workflow on a message.

Usage:
    /reflect <message>
"""

from __future__ import annotations

from typing import Any

from tini.config import load_settings
from tini.graph.engine import run_graph
from tini.graph.workflows.reflect import (
    build_reflect_graph,
    evaluate_reply,
    revise_reply,
)
from tini.loop.models import get_client


def run_reflect(observer=None, message: str = "Explain quantum computing simply.") -> dict[str, Any]:
    settings = load_settings()
    client = get_client(settings)

    def generate(state: dict) -> str:
        res = client.messages.create(
            model=settings.model,
            max_tokens=800,
            messages=[{"role": "user", "content": state["message"]}],
        )
        return "".join(b.text for b in res.content if b.type == "text")

    graph = build_reflect_graph(
        generate_fn=generate,
        evaluate_fn=lambda msg, reply: evaluate_reply(client, settings.small_model, msg, reply),
        revise_fn=lambda msg, reply, critique: revise_reply(client, settings.model, msg, reply, critique),
    )

    state = run_graph(graph, {"message": message}, observer=observer)
    digest = state.get("reply", "")
    if state.get("critique"):
        digest += f"\n\n*(Evaluation Critique: {state['critique']})*"

    return {
        "digest": digest,
        "reply": state.get("reply", ""),
        "critique": state.get("critique", ""),
        "errors": state.get("errors", {}),
    }
