"""Bounded public TikTok page scanner.

The scanner intentionally reads public page metadata only. TikTok frequently
changes its client-side markup, so a page that does not expose usable metadata
is reported as unavailable rather than replaced with fabricated leads.
"""

from __future__ import annotations

import hashlib
import html
import re
import urllib.request
from collections.abc import Callable
from datetime import UTC, datetime
from html.parser import HTMLParser
from urllib.parse import urlparse

from tini.services.scanners.base import BaseSocialScanner, RawLead
from tini.services.scanners.tiktok_api import TikTokResearchAPI


class _MetadataParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.metadata: dict[str, str] = {}
        self._title: list[str] = []
        self._in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        values = {key.lower(): value or "" for key, value in attrs}
        if tag.lower() == "meta":
            key = values.get("property") or values.get("name")
            content = values.get("content")
            if key and content:
                self.metadata[key.lower()] = html.unescape(content).strip()
        elif tag.lower() == "title":
            self._in_title = True

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self._title.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() == "title":
            self._in_title = False
            self.metadata.setdefault("title", "".join(self._title).strip())


class TikTokScanner(BaseSocialScanner):
    """Scan configured public TikTok pages without login automation."""

    def __init__(
        self,
        fetcher: Callable[[str], str] | None = None,
        provider: TikTokResearchAPI | None = None,
    ):
        super().__init__(channel_id="tiktok")
        self._fetcher = fetcher or self._fetch_page
        if provider is None:
            from tini.config import load_settings

            settings = load_settings()
            provider = TikTokResearchAPI(
                settings.tiktok_research_access_token,
                endpoint=settings.tiktok_research_api_url,
            )
        self._provider = provider

    @staticmethod
    def _fetch_page(url: str) -> str:
        request = urllib.request.Request(
            url,
            headers={"User-Agent": "Mozilla/5.0 (compatible; TiniSocialScanner/1.0)"},
        )
        with urllib.request.urlopen(request, timeout=15) as response:
            return response.read(2_000_000).decode("utf-8", errors="replace")

    @staticmethod
    def _validate_url(url: str) -> None:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or parsed.netloc.lower() not in {
            "tiktok.com", "www.tiktok.com", "m.tiktok.com",
        }:
            raise ValueError(f"TikTok source must be a public TikTok URL: {url}")

    @staticmethod
    def _video_id(url: str) -> str | None:
        match = re.search(r"/(?:@[^/]+/)?video/(\d+)(?:/|$)", urlparse(url).path)
        return match.group(1) if match else None

    @classmethod
    def _validate_video_url(cls, url: str) -> str:
        video_id = cls._video_id(url)
        if not video_id:
            raise ValueError("TikTok source must be a public video URL, not a profile or search URL")
        return video_id

    @staticmethod
    def _keywords_match(text: str, keywords: list[str]) -> str | None:
        folded = text.casefold()
        return next((keyword for keyword in keywords if keyword.casefold() in folded), None)

    @staticmethod
    def _external_id(url: str) -> str:
        video_id = TikTokScanner._video_id(url)
        if video_id:
            return f"tiktok_{video_id}"
        digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
        return f"tiktok_{digest}"

    @classmethod
    def _parse_page(cls, url: str, source: str, keywords: list[str]) -> RawLead | None:
        source_video_id = cls._validate_video_url(url)
        parser = _MetadataParser()
        parser.feed(source)
        meta = parser.metadata
        title = meta.get("og:title") or meta.get("title", "")
        description = meta.get("og:description", "")
        text = "\n".join(part for part in (title, description) if part).strip()
        if not text:
            raise ValueError("TikTok page did not expose public title or description metadata")
        matched = cls._keywords_match(text, keywords)
        if keywords and matched is None:
            return None
        canonical_url = meta.get("og:url") or url
        if cls._video_id(canonical_url) != source_video_id:
            raise ValueError("TikTok page canonical URL does not match the configured video URL")
        author = meta.get("author", "")
        return RawLead(
            channel_id="tiktok",
            external_post_id=f"tiktok_{source_video_id}",
            external_author_id=author.casefold().replace(" ", "_") if author else "",
            author_name=author,
            author_profile_url="",
            content_snippet=text[:500],
            posted_at=datetime.now(),
            source_type="POST",
            post_url=canonical_url,
            raw_metadata={"source_url": url, "matched_keyword": matched or ""},
        )

    def scan_channel(
        self,
        keywords: list[str],
        source_urls: list[str],
        limit: int = 50,
    ) -> list[RawLead]:
        active_keywords = [keyword.strip() for keyword in keywords if keyword.strip()]
        sources = [url.strip() for url in source_urls if url.strip()][:max(limit, 0)]
        if limit <= 0:
            return []
        if not sources:
            return self._scan_keyword_results(active_keywords, limit)

        leads: list[RawLead] = []
        failures: list[str] = []
        for url in sources:
            try:
                self._validate_url(url)
                lead = self._parse_page(url, self._fetcher(url), active_keywords)
                if lead is not None:
                    leads.append(lead)
                if len(leads) >= limit:
                    break
            except Exception as exc:
                failures.append(f"{url}: {exc}")

        if failures and not leads:
            raise RuntimeError("TikTok scan failed: " + " | ".join(failures[:3]))
        return leads

    def _scan_keyword_results(self, keywords: list[str], limit: int) -> list[RawLead]:
        results = self._provider.query_videos(keywords, limit)
        leads: list[RawLead] = []
        seen_ids: set[str] = set()
        for item in results:
            video_id = str(item.get("id") or "").strip()
            share_url = str(item.get("share_url") or "").strip()
            description = str(item.get("video_description") or "").strip()
            if not video_id or not share_url or not description or video_id in seen_ids:
                continue
            if self._video_id(share_url) != video_id:
                continue
            seen_ids.add(video_id)
            matched = self._keywords_match(description, keywords)
            create_time = item.get("create_time")
            posted_at = None
            if isinstance(create_time, (int, float)):
                posted_at = datetime.fromtimestamp(create_time, tz=UTC)
            leads.append(RawLead(
                channel_id="tiktok",
                external_post_id=f"tiktok_{video_id}",
                external_author_id=str(item.get("username") or "").strip(),
                author_name=str(item.get("username") or "").strip(),
                author_profile_url="",
                content_snippet=description[:500],
                posted_at=posted_at,
                source_type="POST",
                post_url=share_url,
                raw_metadata={
                    "provider": "tiktok_research_api",
                    "source_verified": True,
                    "video_id": video_id,
                    "matched_keyword": matched or "",
                    "retrieved_at": datetime.now().isoformat(timespec="seconds"),
                    "data_freshness": "archived_research_api_data",
                },
            ))
            if len(leads) >= limit:
                break
        return leads
