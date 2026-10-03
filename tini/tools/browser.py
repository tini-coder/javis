"""browse_web — open a page in a real (headless) browser, read it, and screenshot it.

The "Browser tool" box, phase 1: OPEN AND READ. The agent gets the page's title,
final URL and main text; the dashboard shows the screenshot inline in chat, the
way OpenDots shows its agent's browser. Nothing is clicked, typed or submitted.

Guardrails, all enforced here rather than in the prompt:
  - http(s) only, and never localhost / private / link-local addresses: a
    browsing agent must not become a way into your own network
  - a FRESH browser context every call — never the scanners' logged-in
    Facebook/LinkedIn profiles, so no account is ever exposed to a page the
    model chose
  - text capped, one page per call, a hard timeout

Needs Playwright (the `social-scan` extra already brings it). Screenshots land
in TINI_HOME/outbox/screens/ and stay on this machine.
"""

from __future__ import annotations

import asyncio
import hashlib
import ipaddress
import re
import socket
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlparse

from tini.tools.registry import Tool

TEXT_LIMIT = 6000
NAV_TIMEOUT_MS = 30_000

# Reading view: the page's main content, falling back to the body.
READ_JS = r"""
() => {
  const pick = document.querySelector("main, article, [role=main]") || document.body;
  const clone = pick.cloneNode(true);
  clone.querySelectorAll("script,style,noscript,svg,nav,footer,header,iframe,form,button").forEach(n => n.remove());
  return clone.innerText || "";
}
"""


def check_url(url: str) -> str | None:
    """Why this URL is refused, or None when it may be opened."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        return "only http(s) URLs can be opened"
    host = parsed.hostname
    if host in ("localhost",) or host.endswith((".local", ".localhost", ".internal")):
        return f"refused: {host} is a local address"
    try:
        addrs = {info[4][0] for info in socket.getaddrinfo(host, None)}
    except socket.gaierror:
        return f"could not resolve {host}"
    for addr in addrs:
        ip = ipaddress.ip_address(addr.split("%")[0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return f"refused: {host} points at a private/local address ({addr})"
    return None


def clean_text(text: str, limit: int = TEXT_LIMIT) -> str:
    """Collapse whitespace and cap length — a page dump must not flood the context."""
    text = re.sub(r"[ \t]+", " ", text)
    text = re.sub(r"\n\s*\n+", "\n\n", text).strip()
    return text[:limit] + ("\n… (truncated)" if len(text) > limit else "")


def format_result(final_url: str, title: str, shot: str, text: str) -> str:
    """The tool's reply. The first lines are a fixed header the dashboard parses
    to draw the browser card (URL + screenshot); the model reads all of it."""
    return (f"Opened: {final_url}\nTitle: {title or '(untitled)'}\nScreenshot: {shot}\n\n"
            f"Page text:\n{text or '(no readable text)'}")


async def _open(url: str, shots: Path) -> tuple[str, str, str, str]:
    from playwright.async_api import async_playwright

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        try:
            ctx = await browser.new_context(viewport={"width": 1280, "height": 800}, locale="en-US")
            page = await ctx.new_page()
            await page.goto(url, wait_until="domcontentloaded", timeout=NAV_TIMEOUT_MS)
            await page.wait_for_timeout(1500)   # let client-rendered pages paint
            final, title = page.url, await page.title()
            text = clean_text(await page.evaluate(READ_JS))
            shots.mkdir(parents=True, exist_ok=True)
            name = f"{time.strftime('%Y%m%d-%H%M%S')}-{hashlib.sha1(final.encode()).hexdigest()[:8]}.jpg"
            await page.screenshot(path=str(shots / name), type="jpeg", quality=70)
            return final, title, name, text
        finally:
            await browser.close()


def screen_path(home: Path, name: str) -> Path | None:
    """The screenshot file a dashboard URL names, or None — a plain file name
    inside outbox/screens only, so the route can never read anything else."""
    if not re.fullmatch(r"[\w-]+\.jpg", name):
        return None
    target = home / "outbox" / "screens" / name
    return target if target.is_file() else None


def make_browse_tool(home: Path) -> Tool:
    shots = home / "outbox" / "screens"

    def browse_web(url: str = "", _notify=None) -> str:
        refusal = check_url(url)
        if refusal:
            return f"browse_web: {refusal}."
        try:
            import playwright  # noqa: F401
        except ImportError:
            return "browse_web: Playwright is not installed (pip install -e '.[social-scan]')."
        try:
            # Own thread, own event loop: callers like the Telegram gateway are
            # already inside one, where a bare asyncio.run would raise.
            with ThreadPoolExecutor(max_workers=1) as pool:
                final, title, name, text = pool.submit(asyncio.run, _open(url.strip(), shots)).result()
        except Exception as exc:  # noqa: BLE001 — the model gets an honest failure, not a crash
            return f"browse_web: could not open {url} ({type(exc).__name__}: {str(exc)[:200]})."
        refusal = check_url(final)   # a redirect may land somewhere it should not
        if refusal:
            return f"browse_web: the page redirected to a blocked address ({refusal})."
        return format_result(final, title, f"screens/{name}", text)

    return Tool(
        name="browse_web",
        description=("Open a web page in a real browser and read it: returns the title, final URL "
                     "and main text, and the user sees a screenshot in chat. Use it when the user "
                     "asks to open, look at or summarize a specific URL. Read-only: it does not "
                     "click, log in or submit anything. For finding pages, use search_web first."),
        input_schema={"type": "object",
                      "properties": {"url": {"type": "string", "description": "full http(s) URL to open"}},
                      "required": ["url"]},
        fn=browse_web,
    )
