"""DETERMINISTIC EVAL — links in chat replies: clickable, whole, and opening in a new tab (run in Node)."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

UTIL = Path(__file__).resolve().parents[2] / "tini" / "ops" / "static" / "js" / "util.js"
pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")


def render(text: str) -> str:
    code = UTIL.read_text(encoding="utf-8")
    pure = code[code.index("// Escapes quotes too"):code.index("function copyCode")]
    out = subprocess.run(["node", "-e", f"{pure}\nconsole.log(JSON.stringify(renderMarkdown({json.dumps(text)})))"],
                         capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def test_a_bare_drive_link_is_whole_and_opens_in_a_new_tab():
    html = render("Đã tạo file: https://drive.google.com/open?id=1aB_cD_eF.")
    assert '<a href="https://drive.google.com/open?id=1aB_cD_eF" target="_blank" rel="noopener">' in html
    assert "<em>" not in html and html.endswith("</a>.</div>")


def test_a_markdown_link_keeps_its_text_and_underscores_in_the_url():
    html = render("Xem [Hợp đồng - Lan.docx](https://drive.google.com/file/d/1a_b_c/view) và _ghi chú_")
    assert '<a href="https://drive.google.com/file/d/1a_b_c/view" target="_blank" rel="noopener">Hợp đồng - Lan.docx</a>' in html
    assert "<em>ghi chú</em>" in html and html.count("<a ") == 1
