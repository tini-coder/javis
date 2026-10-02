"""Facebook scanner: reads Group (or search) feeds through a logged-in browser profile.

How a scan works:
  1. Open the persistent Playwright profile (.tini/facebook-profile). If it has no
     `c_user` cookie the profile is logged out — Facebook then shows ~1 post and a
     login wall, so the scan stops with a clear error instead of "0 leads, done".
     Log in once with `tini connect facebook`.
  2. Per source URL: scroll the feed until `limit` posts are loaded or it stops
     growing, then read every post (and the comments Facebook shows inline) in ONE
     page.evaluate — see EXTRACT_JS for the selectors, verified against the live
     DOM in Oct 2026.
  3. In Python: parse stable ids out of the permalinks, keep only items that match
     a keyword as a whole word, and return them with source evidence.

Facebook changes its DOM often. When a scan reports "observed posts=0" while the
group plainly has posts, EXTRACT_JS is the first place to look.
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

from tini.services.scanners.base import BaseSocialScanner, RawLead

logger = logging.getLogger(__name__)

LOGIN_HINT = "Profile Facebook của scanner chưa đăng nhập. Chạy `tini connect facebook` để đăng nhập một lần."

# One pass over the loaded feed. A post is a direct child of div[role=feed]; its
# text lives in [data-ad-rendering-role=story_message]; the permalink is any
# /posts/<id> | /permalink/<id> link. Comments are NESTED div[role=article]
# whose aria-label starts "Bình luận"/"Comment" and whose links carry comment_id=.
EXTRACT_JS = r"""
() => {
  const text = el => (el ? el.innerText : "").trim();
  const hrefs = el => [...el.querySelectorAll("a[href]")].map(a => a.href);
  // Post author: the h2 inside [data-ad-rendering-role=profile_name]. Logged out,
  // Facebook drops the profile link (href="#"), so name and url are read apart.
  const authorOf = el => {
    const box = el.querySelector("[data-ad-rendering-role='profile_name']");
    const a = (box || el).querySelector("a[href*='/user/'], a[href*='profile.php']");
    return {name: text(box ? box.querySelector("h2, h3, strong") || box : a), url: a ? a.href : ""};
  };
  // Comment author: the comment's aria-label, "Bình luận dưới tên <name> vào ..."
  // / "Comment by <name> ...", which survives even when names are anonymised.
  const commenterOf = c => {
    const m = /^(?:Bình luận dưới tên|Comment by)\s+(.+?)(?:\s+(?:vào|lúc)\s|\s+\d|$)/i
      .exec(c.getAttribute("aria-label") || "");
    const a = c.querySelector("a[href*='/user/'], a[href*='profile.php']");
    return {name: m ? m[1] : "", url: a ? a.href : ""};
  };
  const feed = document.querySelector("div[role='feed']");
  const units = feed ? [...feed.children] : [...document.querySelectorAll("div[role='article']")]
                                               .filter(a => !a.parentElement.closest("div[role='article']"));
  return units.map(unit => {
    const comments = [...unit.querySelectorAll("div[role='article'] div[role='article'], div[role='article'][aria-label]")]
      .filter(c => /^(Bình luận|Comment)/i.test(c.getAttribute("aria-label") || ""))
      .map(c => {
        const a = commenterOf(c);
        const body = [...c.querySelectorAll("div[dir='auto']")].map(text).filter(t => t && t !== a.name);
        return {author_name: a.name, author_url: a.url, content: body.join("\n"), links: hrefs(c)};
      });
    const msg = unit.querySelector("[data-ad-rendering-role='story_message'], [data-ad-comet-preview='message']");
    const a = authorOf(unit);
    return {author_name: a.name, author_url: a.url, content: text(msg), links: hrefs(unit), comments};
  }).filter(p => p.content || p.comments.length);
}
"""

_POST_ID = re.compile(r"/(?:posts|permalink)/(\d+)|[?&](?:story_fbid|multi_permalinks)=(\d+)")
_USER_ID = re.compile(r"/user/(\d+)|[?&]id=(\d+)")


def match_keyword(text: str, keywords: list[str]) -> str | None:
    """First keyword found as a WHOLE word, case-insensitive. Substring matching
    made "AI" hit "hai", "tại", "mai" — nearly every Vietnamese post."""
    folded = text.casefold()
    for kw in keywords:
        k = kw.strip().casefold()
        if k and re.search(rf"(?<!\w){re.escape(k)}(?!\w)", folded):
            return kw
    return None


def post_id_from(links: list[str]) -> tuple[str, str]:
    """(post_id, clean post URL) from a post's links; ('', '') if none is a permalink."""
    for href in links:
        if "comment_id=" in href:
            continue
        m = _POST_ID.search(href)
        if m:
            pid = m.group(1) or m.group(2)
            return pid, href.split("?", 1)[0] if m.group(1) else _strip_tracking(href)
    return "", ""


def comment_id_from(links: list[str]) -> str:
    for href in links:
        cid = parse_qs(urlparse(href).query).get("comment_id", [""])[0]
        if cid:
            return cid.split("_")[-1]
    return ""


def user_id_from(url: str) -> str:
    m = _USER_ID.search(url or "")
    return (m.group(1) or m.group(2)) if m else ""


def _strip_tracking(href: str) -> str:
    """Drop Facebook's __cft__/__tn__ tracking params; keep the ones that identify."""
    parsed = urlparse(href)
    keep = {k: v for k, v in parse_qs(parsed.query).items()
            if k in ("story_fbid", "id", "multi_permalinks", "comment_id")}
    query = "&".join(f"{k}={v[0]}" for k, v in keep.items())
    return parsed._replace(query=query, fragment="").geturl()


def _clean_content(text: str) -> str:
    """Feed previews end with a "See more" link; drop it from the snippet."""
    return re.sub(r"\s*(…|\.\.\.)?\s*(Xem thêm|See more)\s*$", "", text.strip())


def normalize_facebook_post(record: dict, keywords: list[str], source_url: str) -> RawLead | None:
    """A post becomes a lead only with a stable id, a permalink, text, and a keyword hit."""
    post_id, post_url = post_id_from(record.get("links") or [])
    content = _clean_content(record.get("content") or "")
    if not post_id or not content:
        return None
    matched = match_keyword(content, keywords)
    if keywords and matched is None:
        return None
    return RawLead(
        channel_id="facebook",
        external_post_id=f"fb_post_{post_id}",
        external_author_id=user_id_from(record.get("author_url", "")),
        author_name=(record.get("author_name") or "").strip(),
        author_profile_url=_strip_tracking(record.get("author_url") or ""),
        content_snippet=content[:500],
        source_type="POST",
        post_url=post_url,
        raw_metadata={"source_verified": True, "post_id": post_id, "group_url": source_url,
                      "matched_keyword": matched or "",
                      "retrieved_at": datetime.now().isoformat(timespec="seconds")},
    )


def normalize_facebook_comment(record: dict, post_id: str, post_url: str,
                               keywords: list[str], source_url: str) -> RawLead | None:
    comment_id = comment_id_from(record.get("links") or [])
    content = _clean_content(record.get("content") or "")
    if not comment_id or not content or not post_url:
        return None
    matched = match_keyword(content, keywords)
    if keywords and matched is None:
        return None
    return RawLead(
        channel_id="facebook",
        external_post_id=f"fb_comment_{comment_id}",
        external_author_id=user_id_from(record.get("author_url", "")),
        author_name=(record.get("author_name") or "").strip(),
        author_profile_url=_strip_tracking(record.get("author_url") or ""),
        content_snippet=content[:500],
        source_type="COMMENT",
        parent_post_id=post_id,
        post_url=post_url,
        raw_metadata={"source_verified": True, "comment_id": comment_id, "post_id": post_id,
                      "group_url": source_url, "comment_url": f"{post_url}{'&' if '?' in post_url else '?'}comment_id={comment_id}",
                      "matched_keyword": matched or "",
                      "retrieved_at": datetime.now().isoformat(timespec="seconds")},
    )


def leads_from_records(records: list[dict], keywords: list[str], source_url: str,
                       stats: dict) -> list[RawLead]:
    """Pure: extracted page records -> leads, counting what was dropped and why."""
    leads: list[RawLead] = []
    for rec in records:
        stats["posts_observed"] += 1
        post_id, post_url = post_id_from(rec.get("links") or [])
        if not post_id:
            stats["missing_id"] += 1
        lead = normalize_facebook_post(rec, keywords, source_url)
        if lead:
            leads.append(lead)
        for com in rec.get("comments") or []:
            stats["comments_observed"] += 1
            c = normalize_facebook_comment(com, post_id, post_url, keywords, source_url)
            if c:
                leads.append(c)
    stats["matched"] += len(leads)
    return leads


def profile_path() -> Path:
    return Path(os.getenv("TINI_FACEBOOK_USER_DATA_DIR", ".tini/facebook-profile")).expanduser()


class FacebookLoginRequired(RuntimeError):
    """The browser profile has no Facebook session."""


class FacebookScanner(BaseSocialScanner):
    def __init__(self, headless: bool = True, user_data_dir: str | None = None):
        super().__init__(channel_id="facebook")
        self.headless = headless
        self.profile = Path(user_data_dir).expanduser() if user_data_dir else profile_path()
        self.last_errors: list[str] = []
        self.last_scan_diagnostics: list[str] = []

    def scan_channel(self, keywords: list[str], source_urls: list[str], limit: int = 50) -> list[RawLead]:
        try:
            from playwright.async_api import async_playwright  # noqa: F401
        except ImportError as exc:
            raise RuntimeError("Playwright chưa được cài (pip install 'tini-agent[social-scan]')") from exc
        self.last_errors, self.last_scan_diagnostics = [], []
        return asyncio.run(self._scan(keywords, source_urls, limit))

    async def _scan(self, keywords: list[str], source_urls: list[str], limit: int) -> list[RawLead]:
        from playwright.async_api import async_playwright

        targets = source_urls or [f"https://www.facebook.com/search/posts/?q={quote(k)}" for k in keywords]
        leads: list[RawLead] = []
        async with async_playwright() as p:
            ctx = await p.chromium.launch_persistent_context(str(self.profile), headless=self.headless,
                                                             locale="vi-VN")
            try:
                if not any(c["name"] == "c_user" for c in await ctx.cookies("https://www.facebook.com")):
                    raise FacebookLoginRequired(LOGIN_HINT)
                page = ctx.pages[0] if ctx.pages else await ctx.new_page()
                for url in targets:
                    stats = {"posts_observed": 0, "comments_observed": 0, "matched": 0, "missing_id": 0}
                    try:
                        records = await self._read_feed(page, url, limit)
                    except Exception as exc:  # one dead source must not sink the others
                        self.last_errors.append(f"{url}: {exc}")
                        continue
                    leads += leads_from_records(records, keywords, url, stats)
                    self.last_scan_diagnostics.append(
                        f"{url}: posts={stats['posts_observed']}, comments={stats['comments_observed']}, "
                        f"keyword matches={stats['matched']}, posts without permalink={stats['missing_id']}")
            finally:
                await ctx.close()
        return leads

    async def _read_feed(self, page, url: str, limit: int) -> list[dict]:
        await page.goto(url, wait_until="domcontentloaded", timeout=45_000)
        await page.wait_for_timeout(3_000)
        if any(part in page.url for part in ("/login", "/checkpoint/")):
            raise FacebookLoginRequired(f"Facebook chuyển hướng tới {page.url.split('?')[0]}. {LOGIN_HINT}")
        # Scroll until enough posts are loaded or three rounds bring nothing new.
        count, stagnant = 0, 0
        for _ in range(25):
            await page.mouse.wheel(0, 2_500)
            await page.wait_for_timeout(1_500)
            now = await page.locator("div[role='feed'] > div").count()
            stagnant = stagnant + 1 if now == count else 0
            count = now
            if count >= limit or stagnant >= 3:
                break
        return await page.evaluate(EXTRACT_JS)


def connect(timeout_s: int = 300) -> str:
    """Open a VISIBLE browser on the scanner profile so you can log in yourself.
    Returns once Facebook sets its session cookie (or raises on timeout)."""
    return asyncio.run(_connect(timeout_s))


async def _connect(timeout_s: int) -> str:
    from playwright.async_api import async_playwright

    profile = profile_path()
    profile.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as p:
        ctx = await p.chromium.launch_persistent_context(str(profile), headless=False, locale="vi-VN")
        try:
            page = ctx.pages[0] if ctx.pages else await ctx.new_page()
            await page.goto("https://www.facebook.com/login", wait_until="domcontentloaded")
            for _ in range(timeout_s):
                if any(c["name"] == "c_user" for c in await ctx.cookies("https://www.facebook.com")):
                    await page.wait_for_timeout(2_000)   # let Facebook finish writing the session
                    return str(profile)
                await page.wait_for_timeout(1_000)
            raise RuntimeError("Hết thời gian chờ đăng nhập Facebook")
        finally:
            await ctx.close()
