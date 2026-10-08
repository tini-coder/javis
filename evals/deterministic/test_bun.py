"""DETERMINISTIC EVAL — Bao, the steamed-bun mascot under the chat dock's header (js/bun.js).

The maths runs in Node (skipped without it); the wiring is checked in the source. The look and
feel (does the gaze follow, does petting squash it) was checked by hand in the browser.
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

STATIC = Path(__file__).resolve().parents[2] / "tini" / "ops" / "static"
SRC = (STATIC / "js" / "bun.js").read_text(encoding="utf-8")
needs_node = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")


def run(expression: str):
    pure = SRC[: SRC.index("// ---- the drawing")]
    out = subprocess.run(["node", "-e", f"{pure}\nconsole.log(JSON.stringify({expression}))"],
                         capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def draw(expression: str):
    """Evaluate against the helpers plus the drawing (looks and the svg builder), still without a DOM."""
    code = SRC[: SRC.index("function bunEnsureStyle")]
    out = subprocess.run(["node", "-e", f"{code}\nconsole.log(JSON.stringify({expression}))"],
                         capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


@needs_node
def test_the_gaze_points_at_the_pointer_and_weakens_close_to_the_bun():
    assert run("bunGaze(300, 0)") == {"x": 1, "y": 0, "m": 1}
    assert run("bunGaze(0, -120)") == {"x": 0, "y": -1, "m": 0.5}
    assert run("bunGaze(0, 0)") == {"x": 0, "y": 0, "m": 0}
    far = run("bunGaze(3000, 4000)")
    assert far["m"] == 1 and (far["x"], far["y"]) == pytest.approx((0.6, 0.8))


@needs_node
def test_the_spring_settles_on_its_target_and_wobbles_on_the_way():
    path = run("(() => { const s = {x: 0, v: 0}; const xs = []; for (let i = 0; i < 120; i++) xs.push(bunSpring(s, 1, 0.22, 0.82, 1)); return xs; })()")
    assert abs(path[-1] - 1) < 0.01, "it comes to rest on the target"
    assert max(path) > 1.01, "an underdamped spring overshoots: that is the squash wobble"


@needs_node
def test_a_blink_closes_the_lids_fully_half_way_through_and_reopens():
    assert run("[0, 75, 150, 300, -5].map(bunBlinkScale)") == pytest.approx([1, 0.1, 1, 1, 1])


def test_it_has_a_name_and_a_status_line_that_the_chat_state_updates():
    assert '<div class="bun-label"><b>Bao</b><span id="bun-status">Sẵn sàng</span></div>' in SRC, "the label the status code writes into"
    assert 'document.getElementById("bun-status")' in SRC


def test_when_the_chat_is_hidden_it_replaces_the_corner_button_and_a_click_opens_the_chat():
    assert 'new MutationObserver(bunPlace).observe(document.body, {attributes: true, attributeFilter: ["class"]})' in SRC
    assert 'reopen.insertBefore(s.stage, reopen.firstChild)' in SRC and 'head.insertAdjacentElement("afterend", s.stage)' in SRC
    assert "#dock-reopen.bun-on .dock-reopen-text{display:none}" in SRC and "#dock-reopen.bun-on .dock-reopen-badge{position:absolute" in SRC
    assert "align-items:flex-start" in SRC, "a button centres its content on its own, which pushed the bun below the corner"
    assert 'document.body.classList.contains("dock-closed")) return;   // in the corner a click opens the chat instead' in SRC
    assert 'reopen.classList.contains("has-badge")' in SRC, "it hops now and then while there are unread events"


def test_it_hangs_under_the_dock_header_and_is_loaded_with_the_dashboard():
    assert 'head.insertAdjacentElement("afterend", stage)' in SRC and 'dock.querySelector(".dockhead")' in SRC
    assert '<script src="/static/js/bun.js"></script>' in (STATIC / "index.html").read_text(encoding="utf-8")


def test_it_reacts_to_the_pointer_a_click_and_the_chat():
    assert 'window.addEventListener("pointermove"' in SRC, "the gaze follows the pointer anywhere on the page"
    assert 'hit.addEventListener("mouseenter"' in SRC and 'hit.addEventListener("click", bunPoke)' in SRC
    assert "CHAT.some(m => m.pending)" in SRC and "Đang nghĩ" in SRC, "it thinks while Tini answers"
    assert "BUN_SLEEP_AFTER_MS" in SRC and "!s.thinking" in SRC, "it dozes off when left alone, but never while Tini is working"


def test_it_is_a_small_peach_dome_with_chevron_eyes_when_petted_and_no_steam():
    assert "steam" not in SRC.split("function bunEnsureStyle")[0].split("// ---- the drawing")[1], "no steam in the drawing"
    assert ".bun-steam" not in SRC and "@keyframes bun-steam" not in SRC
    assert ".bun-wrap{position:relative;width:46px;height:41px}" in SRC, "smaller than the 56x50 peach version, which was half the first 112x108"
    assert 'M-8-8L7 0L-8 8' in SRC and 'M8-8L-7 0L8 8' in SRC, "the petted eyes are > and <"
    assert "bun-mouth-open" in SRC and "#ff8a9b" in SRC, "a wide open smile with a tongue"


@needs_node
def test_two_looks_share_one_drawing_and_the_hearts_stay_pink():
    mono, peach = draw('bunSvg("mono")'), draw('bunSvg("peach")')
    assert "#1f1f23" in mono and "#ff8a9b" not in mono and "#e9b87c" not in mono, "black ink and outline, no peach"
    assert "#e9b87c" in peach and "#ff8a9b" in peach, "the peach look is kept exactly, so switching back is one word"
    assert draw('bunSvg("nonsense") === bunSvg("peach")') is True, "an unknown look falls back to peach"
    assert 'const BUN_LOOK = "mono"' in SRC
    assert SRC.count("#ff6f8f") == 1, "one pink for the hearts, whatever the look"
    for name in ("mono", "peach"):
        for cls in ("bun-hit", "bun-arc", "bun-mouth-open", "bun-gaze", "bun-lid", "bun-blush", "bun-mouth-smile"):
            assert cls in draw(f'bunSvg("{name}")'), f"{cls} missing from {name}"


def test_it_respects_reduced_motion_and_uses_no_emoji():
    assert "prefers-reduced-motion" in SRC and "if (s.reduced) return;" in SRC, "no animation loop for people who ask for none"
    assert "|| bunState.reduced ||" in SRC, "no hearts either"
    assert all(ord(ch) < 0x2190 or ch in "…·" for ch in SRC.replace("—", "-")), "hearts are drawn as vectors, not emoji characters"
