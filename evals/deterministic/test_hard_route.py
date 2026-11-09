"""The hard route: triage's third answer runs THE loop on a stronger model.

Same scripted-response order as test_triage_workflow.py: triage first, then
the retrieval gate, then the loop. What this file pins is WHICH brain the loop
ran on, and that every way of misconfiguring TINI_HARD_MODEL still answers.
"""

from __future__ import annotations

import json

import pytest

from evals.helpers import ScriptedClient, make_tini, response, text_block
from tini.graph.workflows.triage import NODE_ROUTE, ROUTES, classify_message
from tini.loop import models
from tini.loop.models import parse_model_ref


class Recording(ScriptedClient):
    """A scripted client that also remembers the model id of every call."""

    def __init__(self, script):
        super().__init__(script)
        self.models: list[str] = []

    def _create(self, **kwargs):
        self.models.append(kwargs.get("model"))
        return super()._create(**kwargs)


def hard_script(reply: str = "Here is the plan."):
    return [
        response([text_block('{"route": "hard", "reason": "multi-step plan"}')]),  # triage
        response([text_block('{"retrieve": false, "query": "", "reason": "n"}')]),   # gate
        response([text_block(reply)]),                                                # loop
    ]


def last_meta(app) -> dict:
    row = app.conn.execute(
        "SELECT meta FROM chat_log WHERE role='assistant' ORDER BY id DESC LIMIT 1"
    ).fetchone()
    return json.loads(row["meta"])


@pytest.mark.parametrize("ref, expected", [
    ("claude-opus-4-8", ("anthropic", "claude-opus-4-8")),
    ("openai:gpt-5.5", ("openai", "gpt-5.5")),
    ("kimi:kimi-k3", ("kimi", "kimi-k3")),
    # openrouter ids carry their own colon; an unknown prefix is never a provider
    ("google/gemma-4-26b-a4b-it:free", ("anthropic", "google/gemma-4-26b-a4b-it:free")),
    ("openrouter:google/gemma-4-26b-a4b-it:free",
     ("openrouter", "google/gemma-4-26b-a4b-it:free")),
    ("  gpt-5.5  ", ("anthropic", "gpt-5.5")),
])
def test_parse_model_ref(ref, expected):
    assert parse_model_ref(ref, "anthropic") == expected


def test_classifier_accepts_hard_and_every_route_has_a_node():
    client = ScriptedClient([response([text_block('{"route": "hard", "reason": "code"}')])])
    assert classify_message(client, "small", "debug this stack trace") == ("hard", "code")
    assert set(NODE_ROUTE.values()) == set(ROUTES)


def test_hard_turn_without_a_hard_model_runs_on_the_main_model(tmp_path):
    client = Recording(hard_script())
    app = make_tini(tmp_path / "home", client=client, graph_workflows=True,
                    model="main-model", small_model="small-model")
    assert app.respond("plan my week around three deadlines").reply == "Here is the plan."
    assert client.models[-1] == "main-model"
    meta = last_meta(app)
    assert meta["graph"]["route"] == "hard"
    assert "hard_agent" in meta["graph"]["path"]
    assert meta["model"] == "main-model"


def test_hard_turn_on_the_same_provider_swaps_only_the_model(tmp_path):
    client = Recording(hard_script())
    app = make_tini(tmp_path / "home", client=client, graph_workflows=True,
                    model="main-model", small_model="small-model",
                    hard_model="strong-model")
    app.respond("compare these three job offers")
    assert client.models == ["small-model", "small-model", "strong-model"]
    assert last_meta(app)["model"] == "strong-model"
    assert last_meta(app)["provider"] == app.settings.provider


def test_full_turn_never_touches_the_hard_model(tmp_path):
    script = [
        response([text_block('{"route": "full", "reason": "one event"}')]),
        response([text_block('{"retrieve": false, "query": "", "reason": "n"}')]),
        response([text_block("Done.")]),
    ]
    client = Recording(script)
    app = make_tini(tmp_path / "home", client=client, graph_workflows=True,
                    model="main-model", small_model="small-model",
                    hard_model="strong-model")
    app.respond("remind me to call mom")
    assert client.models[-1] == "main-model"
    assert app._hard is None, "the hard brain is built lazily, on the first hard turn"


def test_hard_model_on_another_provider_gets_its_own_client(tmp_path, monkeypatch):
    other = Recording([response([text_block("Strong answer.")])])
    built = {}

    def fake_get_client(settings):
        built["provider"], built["model"] = settings.provider, settings.model
        built["api_key"] = settings.api_key
        return other

    monkeypatch.setattr(models, "get_client", fake_get_client)
    main = Recording(hard_script()[:2])  # triage + gate only; the loop is elsewhere
    app = make_tini(tmp_path / "home", client=main, graph_workflows=True,
                    provider="anthropic", model="main-model", small_model="small-model",
                    hard_model="openai:gpt-5.5")
    assert app.respond("write a migration plan").reply == "Strong answer."
    assert built == {"provider": "openai", "model": "gpt-5.5", "api_key": ""}
    assert other.models == ["gpt-5.5"]
    meta = last_meta(app)
    assert (meta["model"], meta["provider"]) == ("gpt-5.5", "openai")


def test_hard_model_without_a_key_falls_back_to_the_main_brain(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    client = Recording(hard_script("Main brain answered."))
    app = make_tini(tmp_path / "home", client=client, graph_workflows=True,
                    provider="anthropic", model="main-model", small_model="small-model",
                    hard_model="openai:gpt-5.5")
    events: list[tuple[str, dict]] = []
    result = app.respond("refactor this module", observer=lambda k, ev: events.append((k, ev)))
    assert result.reply == "Main brain answered."
    assert client.models[-1] == "main-model"
    fallback = [ev for k, ev in events if k == "hard_model"]
    assert fallback and fallback[0]["fallback"] == "main-model"
    assert last_meta(app)["model"] == "main-model"
