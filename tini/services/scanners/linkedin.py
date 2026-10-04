"""LinkedIn scanner: keyword search over POSTS through a logged-in browser profile.

Two ways in:
  - keywords (the default): open LinkedIn's content search for each keyword in the
    scanner's own browser profile (.tini/linkedin-profile, `tini connect linkedin`
    or the dashboard's login window) and read the posts while they are on screen,
    the same way the Facebook scanner works. Posts, not profiles: a post is where
    someone says what they need.
  - source URLs: public post pages, read from their metadata (no login).

LinkedIn actively detects automation. A scan reads at most `limit` posts, at most
three keywords, with human-paced pauses, and stops at any checkpoint/CAPTCHA
instead of pushing through. Use a secondary account.
"""

from __future__ import annotations

import asyncio
import random
import re
import urllib.request
from collections.abc import Callable
from datetime import datetime
from html.parser import HTMLParser
from urllib.parse import quote, urlparse

from tini.services.scanners import discover
from tini.services.scanners.base import BaseSocialScanner, LoginRequired, RawLead

LOGIN_HINT = "Profile LinkedIn của scanner chưa đăng nhập. Chạy `tini connect linkedin` để đăng nhập một lần."


class LinkedInLoginRequired(LoginRequired):
    """The scanner's LinkedIn profile has no session (no li_at cookie)."""


def _fetch_page(url: str) -> str:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (compatible; TiniSocialScanner/1.0)"},
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        return response.read(2_000_000).decode("utf-8", errors="replace")


class _LinkedInMetadataParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.metadata: dict[str, str] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {key.lower(): value or "" for key, value in attrs}
        if tag.lower() == "meta":
            key = values.get("property") or values.get("name")
            content = values.get("content")
            if key and content:
                self.metadata[key.lower()] = content.strip()


class LinkedInScanner(BaseSocialScanner):
    """Read only configured LinkedIn post pages that expose public metadata."""

    def __init__(self, fetcher: Callable[[str], str] | None = None, headless: bool = True):
        super().__init__(channel_id="linkedin")
        self._fetcher = fetcher or _fetch_page
        self.headless = headless
        self.last_errors: list[str] = []
        self.last_scan_diagnostics: list[str] = []

    @staticmethod
    def _validate_url(url: str) -> None:
        parsed = urlparse(url)
        hostname = (parsed.hostname or "").lower()
        if (
            parsed.scheme not in {"http", "https"}
            or (hostname not in {"linkedin.com", "www.linkedin.com"} and not hostname.endswith(".linkedin.com"))
        ):
            raise ValueError("LinkedIn source must be an authorized LinkedIn URL")
        if "/posts/" not in parsed.path and "/feed/update/" not in parsed.path:
            raise ValueError("LinkedIn source must be a public post URL")

    @staticmethod
    def _keywords_match(text: str, keywords: list[str]) -> str | None:
        from tini.services.scanners.facebook import match_keyword
        return match_keyword(text, keywords)

    @staticmethod
    def _source_id(url: str, metadata: dict[str, str]) -> str:
        explicit_id = metadata.get("linkedin:post_id") or metadata.get("post:id")
        if explicit_id:
            return explicit_id.strip()
        match = re.search(r"activity[-:](\d{6,})", url)
        if match:
            return match.group(1)
        raise ValueError("LinkedIn source did not expose a stable post ID")

    @staticmethod
    def _posted_at(metadata: dict[str, str]) -> datetime | None:
        value = metadata.get("article:published_time") or metadata.get("datepublished")
        if not value:
            return None
        try:
            return datetime.fromisoformat(value)
        except ValueError:
            return None

    @classmethod
    def _parse_page(cls, url: str, source: str, keywords: list[str]) -> RawLead | None:
        cls._validate_url(url)
        parser = _LinkedInMetadataParser()
        parser.feed(source)
        metadata = parser.metadata
        content = metadata.get("og:description", "").strip()
        if not content:
            raise ValueError("LinkedIn source did not expose observed post content")
        matched = cls._keywords_match(content, keywords)
        if keywords and matched is None:
            return None

        canonical_url = metadata.get("og:url", url).strip()
        if not canonical_url.startswith("https://www.linkedin.com/"):
            raise ValueError("LinkedIn canonical URL is missing or invalid")
        external_id = cls._source_id(canonical_url, metadata)
        author_name = metadata.get("author", "").strip()
        author_url = metadata.get("author:url", "").strip()
        return RawLead(
            channel_id="linkedin",
            external_post_id=f"linkedin_{external_id}",
            external_author_id=author_url.rstrip("/").rsplit("/", 1)[-1] if author_url else "",
            author_name=author_name,
            author_profile_url=author_url,
            content_snippet=content[:500],
            posted_at=cls._posted_at(metadata),
            source_type="POST",
            post_url=canonical_url,
            raw_metadata={
                "source_url": url,
                "canonical_url": canonical_url,
                "matched_keyword": matched or "",
                "source_verified": True,
                "retrieved_at": datetime.now().isoformat(timespec="seconds"),
            },
        )

    def scan_channel(self, keywords: list[str], source_urls: list[str], limit: int = 50) -> list[RawLead]:
        self.last_errors = []
        active_keywords = [keyword.strip() for keyword in keywords if keyword.strip()]
        sources = [url.strip() for url in source_urls if url.strip()][:max(limit, 0)]
        if limit <= 0:
            return []
        if not sources:
            try:
                return self._scan_posts(active_keywords, limit)
            except LinkedInLoginRequired:
                if not discover.available():
                    raise
                self.progress("Chưa đăng nhập LinkedIn, tìm bài công khai qua Exa")
                urls = self._discover(active_keywords, limit)
                if not urls:
                    raise
                return self._scan_sources(urls, active_keywords, limit)
        return self._scan_sources(sources, active_keywords, limit)

    def _discover(self, keywords: list[str], limit: int) -> list[str]:
        urls: list[str] = []
        for kw in keywords[:3]:
            try:
                found = discover.exa_post_urls(kw, "linkedin.com", limit)
            except Exception as exc:  # noqa: BLE001 — discovery is best-effort
                self.last_errors.append(f"exa \"{kw}\": {exc}")
                continue
            urls += [u for u in found if u not in urls and ("/posts/" in u or "/feed/update/" in u)]
        return urls[:limit]

    def _scan_sources(self, sources: list[str], active_keywords: list[str], limit: int) -> list[RawLead]:
        leads: list[RawLead] = []
        for url in sources:
            try:
                lead = self._parse_page(url, self._fetcher(url), active_keywords)
                if lead is not None:
                    leads.append(lead)
                if len(leads) >= limit:
                    break
            except Exception as exc:
                self.last_errors.append(f"{url}: {exc}")

        if self.last_errors and not leads:
            raise RuntimeError("LinkedIn scan failed: " + " | ".join(self.last_errors[:3]))
        return leads

    def _scan_posts(self, keywords: list[str], limit: int) -> list[RawLead]:
        if not keywords:
            raise RuntimeError("LinkedIn: chưa cấu hình từ khóa để tìm bài đăng")
        try:
            from playwright.async_api import async_playwright  # noqa: F401
        except ImportError as exc:
            raise RuntimeError("Playwright chưa được cài (pip install 'tini-agent[social-scan]')") from exc
        self.last_scan_diagnostics = []
        return asyncio.run(self._search(keywords[:3], limit))

    async def _search(self, keywords: list[str], limit: int) -> list[RawLead]:
        from playwright.async_api import async_playwright

        leads: list[RawLead] = []
        seen: set[str] = set()
        self.progress("Mở trình duyệt LinkedIn")
        async with async_playwright() as p:
            ctx = await p.chromium.launch_persistent_context(str(profile_path()), headless=self.headless,
                                                             locale="vi-VN")
            try:
                if not any(c["name"] == "li_at" for c in await ctx.cookies("https://www.linkedin.com")):
                    raise LinkedInLoginRequired(LOGIN_HINT)
                self.progress("Phiên đăng nhập hợp lệ")
                page = ctx.pages[0] if ctx.pages else await ctx.new_page()
                per_keyword = max(1, limit // len(keywords))
                for n, kw in enumerate(keywords, 1):
                    self.progress(f"Tìm bài đăng {n}/{len(keywords)}: \"{kw}\"")
                    try:
                        records = await self._read_results(page, kw, per_keyword)
                    except LoginRequired:
                        raise
                    except Exception as exc:  # one keyword failing must not sink the others
                        self.last_errors.append(f"{kw}: {exc}")
                        continue
                    found = [lead for rec in records
                             if (lead := lead_from_post(rec, kw)) and lead.external_post_id not in seen]
                    seen.update(lead.external_post_id for lead in found)
                    leads += found
                    self.last_scan_diagnostics.append(
                        f"\"{kw}\": posts={len(records)}, kept={len(found)}")
                    await page.wait_for_timeout(random.randint(2_000, 4_000))   # pace like a person
            finally:
                await ctx.close()
        if self.last_errors and not leads:
            raise RuntimeError("LinkedIn scan failed: " + " | ".join(self.last_errors[:3]))
        return leads[:limit]

    async def _read_results(self, page, keyword: str, limit: int) -> list[dict]:
        url = ("https://www.linkedin.com/search/results/content/?keywords="
               + quote(keyword) + "&sortBy=%22date_posted%22")
        await page.goto(url, wait_until="domcontentloaded", timeout=45_000)
        await page.wait_for_timeout(random.randint(3_000, 5_000))
        if any(part in page.url for part in ("/login", "/authwall", "/uas/")):
            raise LinkedInLoginRequired(f"LinkedIn chuyển hướng tới trang đăng nhập. {LOGIN_HINT}")
        if "/checkpoint/" in page.url:
            raise RuntimeError("LinkedIn yêu cầu xác minh (checkpoint/CAPTCHA): mở LinkedIn bằng tay để xử lý")
        records: list[dict] = []
        stagnant = 0
        for _ in range(20):
            fresh = await page.evaluate(MARK_JS)
            if fresh:
                self.progress(f"Đang đọc bài: {min(len(records) + len(fresh), limit)}/{limit}")
            for idx in fresh:
                more = page.locator(f'[data-tini-idx="{idx}"] button', has_text=re.compile(r"(more|thêm)$", re.IGNORECASE)).first
                try:
                    if await more.count():
                        await more.click(timeout=2_000)   # expand truncated text in place
                except Exception:  # noqa: BLE001 — a missed expand costs text, not the scan
                    pass
                rec = await page.evaluate(READ_JS, idx)
                if rec and rec.get("urn") and rec.get("content"):
                    records.append(rec)
            stagnant = 0 if fresh else stagnant + 1
            if len(records) >= limit or stagnant >= 3:
                break
            await page.mouse.wheel(0, random.randint(900, 1_500))
            await page.wait_for_timeout(random.randint(1_500, 2_800))
        return records[:limit]


# Search results render each post with a data-urn / data-chameleon-result-urn of
# "urn:li:activity:<id>" — the stable handle; class names churn. MARK_JS tags new
# ones; READ_JS reads one. Verify against the live DOM when results come back empty.
MARK_JS = r"""
() => {
  let next = Number(document.body.dataset.tiniNext || 0);
  const fresh = [];
  const units = document.querySelectorAll("[data-urn^='urn:li:activity'], [data-chameleon-result-urn^='urn:li:activity']");
  for (const unit of units) {
    if (unit.dataset.tiniIdx || unit.parentElement.closest("[data-tini-idx]")) continue;
    unit.dataset.tiniIdx = String(next);
    fresh.push(next++);
  }
  document.body.dataset.tiniNext = String(next);
  return fresh;
}
"""

READ_JS = r"""
(idx) => {
  const unit = document.querySelector(`[data-tini-idx="${idx}"]`);
  if (!unit) return null;
  const text = el => (el ? el.innerText : "").trim();
  const urn = unit.getAttribute("data-urn") || unit.getAttribute("data-chameleon-result-urn") || "";
  const actor = unit.querySelector("a[href*='/in/'], a[href*='/company/']");
  const name = unit.querySelector(".update-components-actor__title span[aria-hidden='true'], .update-components-actor__name, .update-components-actor__title");
  const body = unit.querySelector(".update-components-text, .feed-shared-update-v2__description, .feed-shared-inline-show-more-text");
  return {urn, author_name: text(name).split("\n")[0], author_url: actor ? actor.href : "",
          content: text(body)};
}
"""

_ACTIVITY = re.compile(r"urn:li:activity:(\d+)")


def lead_from_post(record: dict, keyword: str) -> RawLead | None:
    """Pure: one READ_JS record -> a lead with its permalink, or None."""
    m = _ACTIVITY.search(record.get("urn") or "")
    content = re.sub(r"\s*(…|\.\.\.)?\s*(see more|xem thêm|…more)\s*$", "",
                     (record.get("content") or "").strip(), flags=re.IGNORECASE)
    if not m or not content:
        return None
    activity = m.group(1)
    author_url = (record.get("author_url") or "").split("?")[0]
    url = f"https://www.linkedin.com/feed/update/urn:li:activity:{activity}/"
    return RawLead(
        channel_id="linkedin",
        external_post_id=f"linkedin_{activity}",
        external_author_id=author_url.rstrip("/").rsplit("/", 1)[-1] if author_url else "",
        author_name=(record.get("author_name") or "").strip(),
        author_profile_url=author_url,
        content_snippet=content[:500],
        source_type="POST",
        post_url=url,
        raw_metadata={"source_verified": True, "matched_keyword": keyword, "activity_id": activity,
                      "retrieved_at": datetime.now().isoformat(timespec="seconds")},
    )


# --- logged-in browser profile (keyword search over posts) --------------------

def profile_path():
    import os
    from pathlib import Path

    return Path(os.getenv("TINI_LINKEDIN_USER_DATA_DIR", ".tini/linkedin-profile")).expanduser()


def connect(timeout_s: int = 300) -> str:
    """Open a VISIBLE browser on the scanner's LinkedIn profile so you log in
    yourself; returns once LinkedIn sets its `li_at` session cookie."""
    import asyncio

    return asyncio.run(_connect(timeout_s))


async def _connect(timeout_s: int) -> str:
    import asyncio

    from playwright.async_api import async_playwright

    profile = profile_path()
    profile.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as p:
        ctx = await p.chromium.launch_persistent_context(str(profile), headless=False, locale="vi-VN")
        try:
            page = ctx.pages[0] if ctx.pages else await ctx.new_page()
            await page.goto("https://www.linkedin.com/login", wait_until="domcontentloaded")
            # Poll the COOKIE, not the page: logging in (e.g. "Sign in with Google")
            # opens and closes tabs, and a page-bound wait dies with its tab.
            for _ in range(timeout_s):
                if any(c["name"] == "li_at" for c in await ctx.cookies("https://www.linkedin.com")):
                    await asyncio.sleep(2)   # let the site finish writing the session
                    return str(profile)
                if not ctx.pages:
                    raise RuntimeError("closed")
                await asyncio.sleep(1)
            raise RuntimeError("Hết thời gian chờ đăng nhập LinkedIn")
        except Exception as exc:
            if "closed" in str(exc).lower():   # the user closed the window
                raise RuntimeError("Cửa sổ đã bị đóng trước khi đăng nhập LinkedIn xong") from None
            raise
        finally:
            try:
                await ctx.close()
            except Exception:  # noqa: BLE001 — already closed by the user
                pass
