"""browse_web (tools/browser.py): the guardrails and the dashboard contract.

No browser is launched here — these pin what must hold without network:
which URLs are refused, how page text is capped, which screenshot names the
dashboard will serve, and the reply header the chat card parses.
"""

import re
from pathlib import Path

from tini.tools.browser import (
    TEXT_LIMIT,
    check_url,
    clean_text,
    format_result,
    make_browse_tool,
    screen_path,
)

RENDER_JS = Path(__file__).resolve().parents[2] / "tini/ops/static/js/render.js"


def test_refuses_non_http_and_local_addresses():
    for url in ("file:///etc/passwd", "javascript:alert(1)", "ftp://example.com",
                "http://localhost:9000", "http://127.0.0.1/", "http://10.0.0.5/",
                "http://192.168.1.1/admin", "http://169.254.169.254/latest/meta-data",
                "http://[::1]/", "http://printer.local/", "notaurl"):
        assert check_url(url), url


def test_tool_refuses_before_touching_a_browser(tmp_path):
    tool = make_browse_tool(tmp_path)
    out = tool.fn(url="http://127.0.0.1:9000/")
    assert out.startswith("browse_web: refused")
    assert not (tmp_path / "outbox").exists()


def test_text_is_collapsed_and_capped():
    assert clean_text("a   b\n\n\n\nc") == "a b\n\nc"
    long = clean_text("x" * (TEXT_LIMIT + 50))
    assert long.endswith("(truncated)") and len(long) < TEXT_LIMIT + 20


def test_screen_route_serves_only_plain_names_inside_screens(tmp_path):
    shots = tmp_path / "outbox" / "screens"
    shots.mkdir(parents=True)
    (shots / "20261003-101010-abcd1234.jpg").write_bytes(b"jpg")
    (tmp_path / "state.db").write_bytes(b"secret")
    assert screen_path(tmp_path, "20261003-101010-abcd1234.jpg")
    for bad in ("../../state.db", "..%2F..%2Fstate.db", "x.png", "missing.jpg", ""):
        assert screen_path(tmp_path, bad) is None, bad


def test_reply_header_matches_the_chat_card_parser():
    out = format_result("https://example.com/", "Example Domain", "screens/20261003-1-ab.jpg", "Hello")
    js = RENDER_JS.read_text()
    pattern = re.search(r"x\.output\.match\(/(.+?)/\)", js).group(1).replace("\\/", "/")
    m = re.match(pattern.replace("\\n", "\n"), out)
    assert m and m.group(1) == "https://example.com/" and m.group(3) == "20261003-1-ab.jpg"
