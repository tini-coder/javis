"""DETERMINISTIC EVAL — older turns in the window are clipped, never dropped,
and the [tools used: ...] line that prevents repeated actions survives."""

from __future__ import annotations

from evals.helpers import ScriptedClient, make_tini, response, text_block
from tini.runtime.compaction import compact_history, compact_message


def _turns(n, size):
    rows = []
    for i in range(n):
        rows.append({"role": "user", "content": f"q{i}"})
        rows.append({"role": "assistant",
                     "content": f"a{i}" + "x" * size + f"\n[tools used: list_events({{}}) -> {'e' * size}]"})
    return rows


def test_newest_turns_stay_verbatim_and_older_ones_are_clipped():
    history = _turns(6, 2000)
    out = compact_history(history, keep_full=2, max_chars=100)
    assert len(out) == len(history)                 # nothing dropped
    assert out[-4:] == history[-4:]                 # last 2 turns untouched
    for row in out[:-4]:
        assert len(row["content"]) < 400
    assert history[0]["content"] == "q0"            # input not mutated


def test_tools_line_survives_clipping():
    clipped = compact_message("reply" + "r" * 5000 + "\n[tools used: create_event({'t': 1}) -> ok" + "o" * 5000 + "]",
                              max_chars=80)
    assert "\n[tools used: create_event(" in clipped
    assert clipped.endswith("trimmed]]")


def test_zero_turns_compaction_off():
    history = _turns(3, 2000)
    assert compact_history(history, keep_full=0, max_chars=0) == history


def test_app_sends_compacted_history(tmp_path, monkeypatch):
    monkeypatch.setenv("TINI_HISTORY_KEEP_FULL", "1")
    monkeypatch.setenv("TINI_HISTORY_TRIM_CHARS", "50")
    sent = []

    class Recorder(ScriptedClient):
        def _create(self, **kwargs):
            sent.append(list(kwargs.get("messages", [])))
            return self._script.pop(0)

    gate = response([text_block('{"retrieve": false, "query": "", "reason": "t"}')])
    long_reply = "long answer " * 200
    script = [gate, response([text_block(long_reply)])] * 3
    app = make_tini(tmp_path / "home", client=Recorder(script), prompt_cache=False)
    for i in range(3):
        app.respond(f"message {i}")
    last = sent[-1]
    assert len(last[1]["content"]) < 200            # oldest reply clipped
    assert last[-2]["content"] == long_reply        # newest reply verbatim
