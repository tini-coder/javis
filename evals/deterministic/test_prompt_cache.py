"""DETERMINISTIC EVAL — prompt caching marks the stable prefix, never the
working memory, and its tokens are priced in the spend ledger."""

from __future__ import annotations

from types import SimpleNamespace

from evals.helpers import ScriptedClient, make_tini, response, text_block
from tini.loop.agent import run_loop
from tini.loop.caching import mark_last_message, system_blocks, system_text
from tini.loop.models import OpenAICompatClient
from tini.ops.pricing import row_cost
from tini.tools.registry import Tool, ToolRegistry


class Recorder(ScriptedClient):
    def __init__(self, script):
        super().__init__(script)
        self.calls = []

    def _create(self, **kwargs):
        self.calls.append(kwargs)
        return self._script.pop(0)


def _tool_use():
    block = SimpleNamespace(type="tool_use", id="t1", name="ping", input={})
    return response([block], stop_reason="tool_use")


def test_stable_prefix_is_marked_and_dynamic_part_follows():
    blocks = system_blocks("persona", "clock + memory")
    assert blocks[0]["cache_control"] == {"type": "ephemeral"}
    assert "cache_control" not in blocks[1]
    assert system_text(blocks) == "persona\nclock + memory"


def test_mark_last_message_copies_and_never_mutates_working_memory():
    messages = [{"role": "user", "content": "hi"}]
    marked = mark_last_message(messages)
    assert marked[-1]["content"][0]["cache_control"] == {"type": "ephemeral"}
    assert messages == [{"role": "user", "content": "hi"}]   # untouched

    results = [{"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t", "content": "x"}]}]
    marked = mark_last_message(results)
    assert marked[-1]["content"][-1]["cache_control"] == {"type": "ephemeral"}
    assert "cache_control" not in results[-1]["content"][-1]


def test_loop_marks_every_call_and_counts_cache_tokens():
    tools = ToolRegistry()
    tools.register(Tool("ping", "ping", {"type": "object"}, lambda: "pong"))
    cached = response([text_block("done")])
    cached.usage = SimpleNamespace(input_tokens=10, output_tokens=2,
                                   cache_read_input_tokens=900, cache_creation_input_tokens=0)
    client = Recorder([_tool_use(), cached])
    messages = [{"role": "user", "content": "go"}]
    result = run_loop(client, "m", system_blocks("persona", "now"), messages, tools, cache=True)

    assert result.reply == "done"
    for call in client.calls:       # each round's last message carries the mark
        last = call["messages"][-1]["content"]
        assert last[-1]["cache_control"] == {"type": "ephemeral"}
    assert result.usage["cache_read"] == 900
    # the traced working memory holds plain content, no cache marks
    assert messages[0] == {"role": "user", "content": "go"}


def test_cache_off_sends_the_request_unchanged():
    client = Recorder([response([text_block("ok")])])
    run_loop(client, "m", "plain system", [{"role": "user", "content": "go"}], ToolRegistry())
    assert client.calls[0]["system"] == "plain system"
    assert client.calls[0]["messages"][0]["content"] == "go"


def test_app_caches_only_for_anthropic(tmp_path):
    gate = response([text_block('{"retrieve": false, "query": "", "reason": "t"}')])
    client = Recorder([gate, response([text_block("ok")])])
    app = make_tini(tmp_path / "a", client=client, provider="anthropic")
    app.respond("hello")
    assert isinstance(client.calls[-1]["system"], list)

    client = Recorder([gate, response([text_block("ok")])])
    app = make_tini(tmp_path / "b", client=client, provider="anthropic", prompt_cache=False)
    app.respond("hello")
    assert isinstance(client.calls[-1]["system"], str)


def test_openai_wire_flattens_block_system():
    client = OpenAICompatClient.__new__(OpenAICompatClient)
    kwargs = client._to_openai(model="m", max_tokens=10, system=system_blocks("a", "b"),
                               messages=mark_last_message([{"role": "user", "content": "hi"}]))
    assert kwargs["messages"][0] == {"role": "system", "content": "a\nb"}
    assert kwargs["messages"][1]["content"] == [{"type": "text", "text": "hi"}]


def test_ledger_prices_cache_reads_at_a_tenth_and_writes_at_a_premium():
    plain = row_cost({"provider": "anthropic", "model": "claude-sonnet-5", "in": 1_000_000})
    read = row_cost({"provider": "anthropic", "model": "claude-sonnet-5", "cache_read": 1_000_000})
    write = row_cost({"provider": "anthropic", "model": "claude-sonnet-5", "cache_write": 1_000_000})
    assert round(read / plain, 4) == 0.1
    assert round(write / plain, 4) == 1.25
