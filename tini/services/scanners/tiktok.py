"""Bounded public TikTok search scanner powered by Playwright.

It reads only public search results. It deliberately stops for a login wall,
CAPTCHA, or an unexpected page instead of attempting to bypass those controls.
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable
from datetime import datetime
from urllib.parse import quote, urljoin, urlparse

from tini.services.scanners.base import BaseSocialScanner, RawLead

try:
    from playwright.async_api import async_playwright

    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False
    async_playwright = None  # type: ignore


class TikTokScanner(BaseSocialScanner):
    """Find keyword-matching public TikTok videos using a persistent browser profile."""

    def __init__(
        self,
        searcher: Callable[[list[str], int], list[dict[str, str]]] | None = None,
        *,
        headless: bool = True,
        user_data_dir: str | None = None,
    ):
        super().__init__(channel_id="tiktok")
        self._searcher = searcher
        self.headless = headless
        if user_data_dir is None:
            from tini.config import load_settings

            user_data_dir = load_settings().tiktok_user_data_dir
        self.user_data_dir = user_data_dir
        self.last_errors: list[str] = []

    @staticmethod
    def _video_id(url: str) -> str | None:
        match = re.search(r"/@[^/]+/video/(\d+)(?:/|$|[?#])", urlparse(url).path)
        return match.group(1) if match else None

    @staticmethod
    def _matched_keyword(text: str, keywords: list[str]) -> str | None:
        folded = text.casefold()
        return next((keyword for keyword in keywords if keyword.casefold() in folded), None)

    @classmethod
    def _normalize_result(cls, item: dict[str, str], keywords: list[str]) -> RawLead | None:
        url = str(item.get("url") or "").strip()
        description = str(item.get("description") or "").strip()
        video_id = cls._video_id(url)
        if not video_id or not description:
            return None
        matched = str(item.get("matched_keyword") or "").strip()
        if matched not in keywords:
            matched = cls._matched_keyword(description, keywords)
        if keywords and matched is None:
            return None
        author = str(item.get("author") or "").strip()
        return RawLead(
            channel_id="tiktok",
            external_post_id=f"tiktok_{video_id}",
            external_author_id=author.lstrip("@"),
            author_name=author,
            author_profile_url=f"https://www.tiktok.com/@{author.lstrip('@')}" if author else "",
            content_snippet=description[:500],
            posted_at=datetime.now(),
            source_type="POST",
            post_url=url,
            raw_metadata={
                "provider": "tiktok_playwright",
                "source_verified": True,
                "video_id": video_id,
                "matched_keyword": matched or "",
                "retrieved_at": datetime.now().isoformat(timespec="seconds"),
            },
        )

    def scan_channel(
        self, keywords: list[str], source_urls: list[str], limit: int = 50,
    ) -> list[RawLead]:
        """Search public TikTok results; ``source_urls`` is retired for this channel."""
        del source_urls
        active_keywords = list(dict.fromkeys(k.strip() for k in keywords if k.strip()))
        if not active_keywords or limit <= 0:
            return []
        if self._searcher:
            results = self._searcher(active_keywords, limit)
        else:
            if not PLAYWRIGHT_AVAILABLE:
                raise RuntimeError("Playwright chưa được cài đặt trong môi trường Python.")
            try:
                results = asyncio.run(self._search_public_videos(active_keywords, limit))
            except RuntimeError:
                raise
            except Exception as exc:
                raise RuntimeError(f"TikTok Playwright scan failed: {exc}") from exc

        leads: list[RawLead] = []
        seen: set[str] = set()
        for result in results:
            lead = self._normalize_result(result, active_keywords)
            if lead is None or lead.external_post_id in seen:
                continue
            seen.add(lead.external_post_id)
            leads.append(lead)
            if len(leads) >= limit:
                break
        return leads

    async def _search_public_videos(self, keywords: list[str], limit: int) -> list[dict[str, str]]:
        """Collect public video cards without Crawlee retries or cross-loop state."""
        results: list[dict[str, str]] = []
        target_urls = [f"https://www.tiktok.com/search?q={quote(keyword)}" for keyword in keywords]
        async with async_playwright() as playwright:
            context = await playwright.chromium.launch_persistent_context(
                self.user_data_dir, headless=self.headless,
            )
            try:
                page = context.pages[0] if context.pages else await context.new_page()
                for keyword, target_url in zip(keywords, target_urls, strict=True):
                    await page.goto(target_url, wait_until="domcontentloaded", timeout=20_000)
                    await page.wait_for_timeout(1_000)
                    body = (await page.locator("body").inner_text()).casefold()
                    blocked = (
                        "log in to tiktok", "captcha", "verify to continue",
                        "temporarily blocked", "unusual traffic",
                    )
                    if any(marker in body for marker in blocked):
                        raise RuntimeError(
                            "TikTok yêu cầu đăng nhập hoặc CAPTCHA; hãy xử lý thủ công rồi quét lại."
                        )

                    links = await page.query_selector_all('a[href*="/video/"]')
                    for link in links:
                        href = await link.get_attribute("href") or ""
                        url = urljoin("https://www.tiktok.com", href)
                        if not self._video_id(url):
                            continue
                        description = (await link.evaluate(
                            "node => node.closest('[data-e2e]')?.innerText || "
                            "node.parentElement?.innerText || node.innerText"
                        )).strip()
                        if not description:
                            continue
                        author_match = re.search(r"/@([^/?#]+)", url)
                        results.append({
                            "url": url,
                            "description": description,
                            "author": f"@{author_match.group(1)}" if author_match else "",
                            # The result originates from this exact TikTok search query.
                            # Captions often omit or paraphrase the query text, so do not
                            # discard source-observed video cards for that reason.
                            "matched_keyword": keyword,
                        })
                        if len(results) >= limit:
                            return results
            finally:
                await context.close()
        return results
