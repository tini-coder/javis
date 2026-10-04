"""Facebook scanner: reads Group (or search) feeds through a logged-in browser profile.

How a scan works:
  1. Open the persistent Playwright profile (.tini/facebook-profile). If it has no
     `c_user` cookie the profile is logged out — Facebook then shows ~1 post and a
     login wall, so the scan stops with a clear error instead of "0 leads, done".
     Log in once with `tini connect facebook`.
  2. Per source URL: scroll the feed and read each post WHILE it is on screen
     (Facebook empties posts once scrolled past), hovering its timestamp so the
     permalink appears — see MARK_JS / READ_JS for the selectors, verified
     against the live DOM in Oct 2026.
  3. In Python: parse stable ids out of the permalinks, keep only items that match
     a keyword as a whole word, and return them with source evidence.

Facebook changes its DOM often. When a scan reports "observed posts=0" while the
group plainly has posts, READ_JS is the first place to look.
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

from tini.services.scanners.base import BaseSocialScanner, LoginRequired, RawLead

logger = logging.getLogger(__name__)

LOGIN_HINT = "Profile Facebook của scanner chưa đăng nhập. Chạy `tini connect facebook` để đăng nhập một lần."

# Facebook VIRTUALISES the feed: posts scrolled past are emptied out, so a scan
# reads posts while they are on screen (see _read_feed), one unit at a time.
# MARK_JS tags each newly rendered post (a div[role=feed] child with an author
# header) with data-tini-idx and returns the new indexes; READ_JS reads one.
MARK_JS = r"""
() => {
  const feed = document.querySelector("div[role='feed']");
  if (!feed) return [];
  let next = Number(feed.dataset.tiniNext || 0);
  const fresh = [];
  for (const unit of feed.children) {
    if (unit.dataset.tiniIdx || !unit.querySelector("[data-ad-rendering-role='profile_name']")) continue;
    unit.dataset.tiniIdx = String(next);
    fresh.push(next++);
  }
  feed.dataset.tiniNext = String(next);
  return fresh;
}
"""

# Selectors verified on the live DOM (logged in, Oct 2026):
#   text      [data-ad-rendering-role=story_message]
#   author    the h2 in [data-ad-rendering-role=profile_name]; profile link /user/<id>
#   permalink the header's a[aria-labelledby] — a placeholder "?__cft__..." href
#             until hovered, then /groups/<g>/posts/<id>/ (see _read_feed)
#   comments  nested div[role=article] whose aria-label starts "Bình luận"/"Comment";
#             their timestamp links carry comment_id=
READ_JS = r"""
(idx) => {
  const unit = document.querySelector(`[data-tini-idx="${idx}"]`);
  if (!unit) return null;
  const text = el => (el ? el.innerText : "").trim();
  const hrefs = el => [...el.querySelectorAll("a[href]")].map(a => a.href);
  const box = unit.querySelector("[data-ad-rendering-role='profile_name']");
  const authorLink = unit.querySelector("a[href*='/user/'], a[href*='profile.php']");
  // Commenter: from the aria-label "Bình luận dưới tên <name> vào ..." / "Comment by <name> ...".
  const commenterOf = c => {
    const m = /^(?:Bình luận dưới tên|Comment by)\s+(.+?)(?:\s+(?:vào|lúc)\s|\s+\d|$)/i
      .exec(c.getAttribute("aria-label") || "");
    const a = c.querySelector("a[href*='/user/'], a[href*='profile.php']");
    return {name: m ? m[1] : "", url: a ? a.href : ""};
  };
  const comments = [...unit.querySelectorAll("div[role='article'][aria-label]")]
    .filter(c => /^(Bình luận|Comment)/i.test(c.getAttribute("aria-label") || ""))
    .map(c => {
      const a = commenterOf(c);
      const body = [...c.querySelectorAll("div[dir='auto']")].map(text).filter(t => t && t !== a.name);
      return {author_name: a.name, author_url: a.url, content: body.join("\n"), links: hrefs(c)};
    });
  return {
    author_name: text(box && (box.querySelector("h2, h3, strong") || box)).split("\n")[0],
    author_url: authorLink ? authorLink.href : "",
    content: text(unit.querySelector("[data-ad-rendering-role='story_message'], [data-ad-comet-preview='message']")),
    links: hrefs(unit),
    comments,
  };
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


class FacebookLoginRequired(LoginRequired):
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
        self.progress("Mở trình duyệt Facebook")
        async with async_playwright() as p:
            ctx = await p.chromium.launch_persistent_context(str(self.profile), headless=self.headless,
                                                             locale="vi-VN")
            try:
                if not any(c["name"] == "c_user" for c in await ctx.cookies("https://www.facebook.com")):
                    raise FacebookLoginRequired(LOGIN_HINT)
                self.progress("Phiên đăng nhập hợp lệ")
                page = ctx.pages[0] if ctx.pages else await ctx.new_page()
                for n, url in enumerate(targets, 1):
                    self.progress(f"Mở nguồn {n}/{len(targets)}: {url.split('?')[0]}")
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
        records: list[dict] = []
        stagnant = 0
        for _ in range(40):
            fresh = await page.evaluate(MARK_JS)
            if fresh:
                self.progress(f"Đang đọc bài: {min(len(records) + len(fresh), limit)}/{limit}")
            for idx in fresh:
                unit = page.locator(f'[data-tini-idx="{idx}"]')
                await self._prepare_unit(page, unit)
                rec = await page.evaluate(READ_JS, idx)
                if rec and (rec["content"] or rec["comments"]):
                    records.append(rec)
            stagnant = 0 if fresh else stagnant + 1
            if len(records) >= limit or stagnant >= 4:
                break
            await page.mouse.wheel(0, 1_500)
            await page.wait_for_timeout(1_200)
        return records[:limit]

    @staticmethod
    async def _prepare_unit(page, unit) -> None:
        """Make the post's permalink and full text readable. Both are display-only
        actions: hovering fills in the timestamp link's real href, and "Xem thêm"
        expands truncated text in place. Failures just leave the post as-is."""
        try:
            stamp = unit.locator("a[aria-labelledby]").first
            if await stamp.count():
                await stamp.hover(timeout=2_000)
                await page.wait_for_timeout(250)
            more = unit.locator("[data-ad-rendering-role='story_message'] div[role='button']",
                                has_text=re.compile(r"^(Xem thêm|See more)$")).first
            if await more.count():
                await more.click(timeout=2_000)
                await page.wait_for_timeout(250)
        except Exception as exc:  # noqa: BLE001 — a missed hover costs one permalink, not the scan
            logger.debug("prepare_unit: %s", exc)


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
            # Poll the COOKIE, not the page: logging in (e.g. "Sign in with Google")
            # opens and closes tabs, and a page-bound wait dies with its tab.
            for _ in range(timeout_s):
                if any(c["name"] == "c_user" for c in await ctx.cookies("https://www.facebook.com")):
                    await asyncio.sleep(2)   # let the site finish writing the session
                    return str(profile)
                if not ctx.pages:
                    raise RuntimeError("closed")
                await asyncio.sleep(1)
            raise RuntimeError("Hết thời gian chờ đăng nhập Facebook")
        except Exception as exc:
            if "closed" in str(exc).lower():   # the user closed the window
                raise RuntimeError("Cửa sổ đã bị đóng trước khi đăng nhập Facebook xong") from None
            raise
        finally:
            try:
                await ctx.close()
            except Exception:  # noqa: BLE001 — already closed by the user
                pass
