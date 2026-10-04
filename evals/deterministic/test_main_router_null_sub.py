"""DETERMINISTIC EVAL — the router survives views with no sub-route.

Live bug: `effSub.startsWith(...)` in render() threw on #models, #connections,
#settings, #roles and #users (effSub is null there), leaving every Setup page
blank. No JS runtime in CI, so pin it in the source.
"""

import re
from pathlib import Path

MAIN = Path(__file__).resolve().parents[2] / "tini" / "ops" / "static" / "js" / "main.js"


def test_no_string_method_on_a_possibly_null_sub():
    src = MAIN.read_text(encoding="utf-8")
    assert not re.search(r"(?<![\w.])effSub\.\w+\(", src), "guard effSub: it is null on Setup pages"
