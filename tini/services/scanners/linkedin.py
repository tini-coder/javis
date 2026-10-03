"""Bounded LinkedIn public-source scanner with no synthetic fallback results."""

from __future__ import annotations

import json
import re
import subprocess
import urllib.request
from collections.abc import Callable
from datetime import datetime
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urlparse

from tini.services.scanners.base import BaseSocialScanner, RawLead

_CONNECTOR_OFFLINE_MARKERS = (
    "linkedin-scraper appears offline",
    "econnrefused",
    "failed to connect",
)
_CONNECTOR_SETUP_HINT = (
    "LinkedIn connector đang offline: không thể kết nối tới MCP endpoint đã cấu hình. "
    "Hãy khởi động service linkedin-scraper hoặc cập nhật config/mcporter.json."
)


def _connector_error_message(raw_error: str) -> str:
    """Turn an unavailable local MCP endpoint into an actionable operator error."""
    if any(marker in raw_error.casefold() for marker in _CONNECTOR_OFFLINE_MARKERS):
        return _CONNECTOR_SETUP_HINT
    return raw_error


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


def _fetch_page(url: str) -> str:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (compatible; TiniSocialScanner/1.0)"},
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        return response.read(2_000_000).decode("utf-8", errors="replace")


def _search_people(keyword: str, limit: int) -> list[dict[str, Any]]:
    """Query the configured LinkedIn MCP connector; never synthesize results."""
    try:
        result = subprocess.run(
            [
                "mcporter", "call", "linkedin-scraper.search_people",
                "--args", json.dumps({"keywords": keyword}, ensure_ascii=False),
                "--output", "json", "--no-oauth",
            ],
            capture_output=True, text=True, timeout=45, check=False,
        )
    except FileNotFoundError as exc:
        raise RuntimeError("LinkedIn connector chưa được cài đặt") from exc
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError("LinkedIn connector timeout") from exc
    if result.returncode != 0:
        raw_error = (result.stderr or result.stdout).strip()
        try:
            payload = json.loads(raw_error)
            detail = payload.get("error") if isinstance(payload, dict) else ""
        except json.JSONDecodeError:
            detail = ""
        if not detail:
            detail = raw_error.splitlines()[-1] if raw_error else "LinkedIn connector không trả kết quả"
        raise RuntimeError(_connector_error_message(str(detail)))
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError("LinkedIn connector trả dữ liệu không hợp lệ") from exc
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if isinstance(payload, dict):
        references = payload.get("references")
        if isinstance(references, dict) and isinstance(references.get("search_results"), list):
            return [item for item in references["search_results"] if isinstance(item, dict)]
        for key in ("results", "people", "profiles", "data"):
            items = payload.get(key)
            if isinstance(items, list):
                return [item for item in items if isinstance(item, dict)]
    return []


class LinkedInScanner(BaseSocialScanner):
    """Read only configured LinkedIn post pages that expose public metadata."""

    def __init__(
        self,
        fetcher: Callable[[str], str] | None = None,
        searcher: Callable[[str, int], list[dict[str, Any]]] | None = None,
    ):
        super().__init__(channel_id="linkedin")
        self._fetcher = fetcher or _fetch_page
        self._searcher = searcher or _search_people
        self.last_errors: list[str] = []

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
        folded = text.casefold()
        return next((keyword for keyword in keywords if keyword.casefold() in folded), None)

    @staticmethod
    def _source_id(url: str, metadata: dict[str, str]) -> str:
        explicit_id = metadata.get("linkedin:post_id") or metadata.get("post:id")
        if explicit_id:
            return explicit_id.strip()
        match = re.search(r"(?:activity|urn:li:activity:)(\d{6,})", url)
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
            return self._scan_people(active_keywords, limit)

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

    def _scan_people(self, keywords: list[str], limit: int) -> list[RawLead]:
        if not keywords:
            return []
        leads: list[RawLead] = []
        seen_urls: set[str] = set()
        for keyword in keywords:
            try:
                results = self._searcher(keyword, limit - len(leads))
                for item in results:
                    url = str(item.get("linkedin_url") or item.get("profile_url") or item.get("url") or "").strip()
                    if url.startswith("/"):
                        url = "https://www.linkedin.com" + url
                    parsed = urlparse(url)
                    if parsed.hostname not in {"linkedin.com", "www.linkedin.com"}:
                        continue
                    name = str(item.get("name") or item.get("full_name") or item.get("text") or "").strip()
                    text = " — ".join(
                        str(item.get(key) or "").strip()
                        for key in ("name", "full_name", "text", "headline", "title", "about", "context")
                        if str(item.get(key) or "").strip()
                    )
                    if not url or not name or not text or url in seen_urls:
                        continue
                    seen_urls.add(url)
                    external_id = url.rstrip("/").rsplit("/", 1)[-1]
                    leads.append(RawLead(
                        channel_id="linkedin",
                        external_post_id=f"linkedin_{external_id}",
                        external_author_id=external_id,
                        author_name=name,
                        author_profile_url=url,
                        content_snippet=text[:500],
                        source_type="PROFILE",
                        post_url=url,
                        raw_metadata={
                            "source_verified": True,
                            "source_url": url,
                            "matched_keyword": keyword,
                            "retrieved_at": datetime.now().isoformat(timespec="seconds"),
                        },
                    ))
                    if len(leads) >= limit:
                        return leads
            except Exception as exc:
                self.last_errors.append(f"{keyword}: {exc}")
        if self.last_errors and not leads:
            raise RuntimeError("LinkedIn scan failed: " + " | ".join(self.last_errors[:3]))
        return leads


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
