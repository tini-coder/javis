"""Source-faithful Threads scanner for authorized public source pages."""

from __future__ import annotations

import asyncio
import re
import threading
import urllib.request
from collections.abc import Callable, Mapping
from datetime import datetime
from html.parser import HTMLParser
from urllib.parse import quote, urljoin, urlparse
from pathlib import Path

from tini.services.scanners.base import BaseSocialScanner, RawLead

try:
    from playwright.async_api import async_playwright

    PLAYWRIGHT_AVAILABLE = True
except ImportError:
    PLAYWRIGHT_AVAILABLE = False
    async_playwright = None  # type: ignore

_THREADS_HOSTS = {"threads.net", "www.threads.net", "threads.com", "www.threads.com"}
_OFFLINE_MESSAGE = (
    "Threads keyword search cần browser profile đã đăng nhập và được cấp quyền; "
    "không tạo lead nếu không đọc được nguồn Threads thật."
)
_CONNECT_LOCK = threading.Lock()
_CONNECT_STATE = {"status": "not_configured", "message": "", "profile": ""}


class _ThreadsMetadataParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.metadata: dict[str, str] = {}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "meta":
            return
        values = {key.lower(): value or "" for key, value in attrs}
        key = values.get("property") or values.get("name")
        content = values.get("content")
        if key and content:
            self.metadata[key.casefold()] = content.strip()


def _fetch_page(url: str) -> str:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": "Mozilla/5.0 (compatible; TiniSocialScanner/1.0)"},
    )
    with urllib.request.urlopen(request, timeout=15) as response:
        return response.read(2_000_000).decode("utf-8", errors="replace")


def threads_profile_path() -> Path:
    from tini.config import load_settings

    return Path(load_settings().threads_user_data_dir).expanduser()


def threads_connection_status() -> dict[str, str]:
    with _CONNECT_LOCK:
        state = dict(_CONNECT_STATE)
    state["profile"] = str(threads_profile_path())
    if state["status"] == "not_configured" and not Path(state["profile"]).exists():
        state["message"] = "Chưa có browser profile Threads"
    return state


def start_threads_connection() -> dict[str, str]:
    if not PLAYWRIGHT_AVAILABLE:
        raise RuntimeError("Playwright chưa được cài đặt trong môi trường Python.")
    profile = threads_profile_path()
    with _CONNECT_LOCK:
        if _CONNECT_STATE["status"] == "waiting_for_login":
            return threads_connection_status()
        _CONNECT_STATE.update(status="waiting_for_login", message="Đăng nhập Threads trong cửa sổ browser vừa mở", profile=str(profile))
    threading.Thread(target=_run_threads_connection, args=(profile,), name="threads-connect", daemon=True).start()
    return threads_connection_status()


def _set_connection_state(status: str, message: str, profile: Path) -> None:
    with _CONNECT_LOCK:
        _CONNECT_STATE.update(status=status, message=message, profile=str(profile))
    try:
        from tini.integrations import IntegrationState, IntegrationStatus, record_health

        state = IntegrationState.CONNECTED if status == "connected" else IntegrationState.ERROR
        record_health("threads", IntegrationStatus(state, message))
    except Exception:
        pass


def _run_threads_connection(profile: Path) -> None:
    try:
        asyncio.run(_open_threads_connection(profile))
    except Exception as exc:
        _set_connection_state("error", str(exc)[:240], profile)


async def _open_threads_connection(profile: Path) -> None:
    profile.mkdir(parents=True, exist_ok=True)
    async with async_playwright() as playwright:
        context = await playwright.chromium.launch_persistent_context(str(profile), headless=False)
        try:
            page = context.pages[0] if context.pages else await context.new_page()
            await page.goto("https://www.threads.net/", wait_until="domcontentloaded", timeout=20_000)
            for _ in range(180):
                await page.wait_for_timeout(1_000)
                body = (await page.locator("body").inner_text()).casefold()
                current_url = page.url.casefold()
                login_page = "/login" in current_url or "/accounts/login" in current_url
                post_links = await page.query_selector_all('a[href*="/post/"]')
                if not login_page and (post_links or not any(marker in body for marker in ("log in", "đăng nhập", "sign up"))):
                    _set_connection_state("connected", "Threads browser session đã sẵn sàng", profile)
                    return
            _set_connection_state("error", "Hết thời gian chờ đăng nhập Threads", profile)
        finally:
            await context.close()


def probe_threads_profile(values: Mapping[str, str] | None = None) -> None:
    profile = Path((values or {}).get("TINI_THREADS_USER_DATA_DIR") or threads_profile_path()).expanduser()
    if not profile.exists():
        raise ValueError("Chưa kết nối Threads; hãy bấm Connect Threads để đăng nhập thủ công")


def _parse_timestamp(value: str) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _source_id(url: str, metadata: dict[str, str]) -> str:
    explicit = metadata.get("threads:post_id") or metadata.get("post:id")
    if explicit:
        return explicit.strip()
    path = urlparse(url).path.rstrip("/")
    match = re.search(r"/post/([^/]+)(?:/|$)", path)
    if match:
        return match.group(1)
    raise ValueError("Threads source did not expose a stable post ID")


class ThreadsScanner(BaseSocialScanner):
    """Read only observed Threads source pages; never synthesize leads."""

    def __init__(
        self,
        fetcher: Callable[[str], str] | None = None,
        searcher: Callable[[str, int], list[dict[str, object]]] | None = None,
        *,
        headless: bool = True,
        user_data_dir: str | None = None,
    ):
        super().__init__(channel_id="threads")
        self._fetcher = fetcher or _fetch_page
        self._searcher = searcher or self._search_public_posts
        self.headless = headless
        if user_data_dir is None:
            from tini.config import load_settings

            user_data_dir = load_settings().threads_user_data_dir
        self.user_data_dir = user_data_dir
        self.last_errors: list[str] = []
        self.last_scan_diagnostics: list[str] = []

    @staticmethod
    def _validate_url(url: str) -> None:
        parsed = urlparse(url)
        hostname = (parsed.hostname or "").lower()
        if parsed.scheme not in {"http", "https"} or hostname not in _THREADS_HOSTS:
            raise ValueError("Threads source must be an authorized Threads URL")
        if "/post/" not in parsed.path:
            raise ValueError("Threads source must be a public post URL")

    @staticmethod
    def _keyword_match(text: str, keywords: list[str]) -> str | None:
        folded = text.casefold()
        return next((keyword for keyword in keywords if keyword.casefold() in folded), None)

    @classmethod
    def _parse_source(cls, url: str, source: str, keywords: list[str]) -> RawLead | None:
        cls._validate_url(url)
        parser = _ThreadsMetadataParser()
        parser.feed(source)
        metadata = parser.metadata
        content = (metadata.get("og:description") or metadata.get("description") or "").strip()
        if not content:
            raise ValueError("Threads source did not expose observed post text")
        matched = cls._keyword_match(content, keywords)
        if keywords and matched is None:
            return None

        canonical_url = (metadata.get("og:url") or url).strip()
        cls._validate_url(canonical_url)
        external_id = _source_id(canonical_url, metadata)
        author_url = metadata.get("threads:author_url") or metadata.get("author:url") or ""
        return RawLead(
            channel_id="threads",
            external_post_id=f"threads_{external_id}",
            external_author_id=metadata.get("threads:author_id") or "",
            author_name=metadata.get("author") or metadata.get("og:author") or "",
            author_profile_url=author_url,
            content_snippet=content[:500],
            posted_at=_parse_timestamp(metadata.get("article:published_time") or metadata.get("datepublished") or ""),
            post_url=canonical_url,
            raw_metadata={
                "provider": "threads_public_source",
                "source_url": url,
                "canonical_url": canonical_url,
                "matched_keyword": matched or "",
                "source_verified": True,
                "retrieved_at": datetime.now().isoformat(timespec="seconds"),
            },
        )

    def scan_channel(self, keywords: list[str], source_urls: list[str], limit: int = 50) -> list[RawLead]:
        self.last_errors = []
        self.last_scan_diagnostics = []
        if limit <= 0:
            return []
        active_keywords = [keyword.strip() for keyword in keywords if keyword.strip()]
        leads: list[RawLead] = []
        seen_ids: set[str] = set()
        if not source_urls:
            if not active_keywords:
                raise RuntimeError("Threads keyword search cần ít nhất một keyword")
            return self._scan_search_results(active_keywords, limit, seen_ids)

        sources = list(dict.fromkeys(url.strip() for url in source_urls if url.strip()))[:limit]
        for url in sources:
            try:
                lead = self._parse_source(url, self._fetcher(url), active_keywords)
                if lead is None or lead.external_post_id in seen_ids:
                    continue
                seen_ids.add(lead.external_post_id)
                leads.append(lead)
                if len(leads) >= limit:
                    break
            except Exception as exc:
                self.last_errors.append(f"{url}: {exc}")

        if self.last_errors:
            self.last_scan_diagnostics.append(f"Threads: skipped {len(self.last_errors)} invalid or unavailable source(s)")
        if self.last_errors and not leads:
            raise RuntimeError("Threads scan failed: " + " | ".join(self.last_errors[:3]))
        return leads

    def _scan_search_results(self, keywords: list[str], limit: int, seen_ids: set[str]) -> list[RawLead]:
        query = " OR ".join(keywords)
        try:
            records = self._searcher(query, limit)
        except Exception as exc:
            self.last_errors.append(str(exc))
            raise RuntimeError(f"{_OFFLINE_MESSAGE} Chi tiết: {exc}") from exc
        leads: list[RawLead] = []
        for record in records:
            try:
                lead = self._parse_search_record(record, keywords)
            except Exception as exc:
                self.last_errors.append(str(exc))
                continue
            if lead is None or lead.external_post_id in seen_ids:
                continue
            seen_ids.add(lead.external_post_id)
            leads.append(lead)
            if len(leads) >= limit:
                break
        if self.last_errors:
            self.last_scan_diagnostics.append(f"Threads: skipped {len(self.last_errors)} search result(s)")
        return leads

    @classmethod
    def _parse_search_record(cls, record: dict[str, object], keywords: list[str]) -> RawLead | None:
        post_id = str(record.get("id") or record.get("post_id") or record.get("thread_id") or "").strip()
        post_url = str(record.get("url") or record.get("permalink") or record.get("post_url") or "").strip()
        text = str(record.get("text") or record.get("content") or record.get("caption") or "").strip()
        if not post_id or not post_url or not text:
            raise ValueError("Threads search result lacks observed ID, URL, or text")
        cls._validate_url(post_url)
        matched = cls._keyword_match(text, keywords)
        if matched is None:
            return None
        return RawLead(
            channel_id="threads",
            external_post_id=f"threads_{post_id}",
            external_author_id=str(record.get("author_id") or record.get("user_id") or ""),
            author_name=str(record.get("author_name") or record.get("username") or ""),
            author_profile_url=str(record.get("author_url") or record.get("profile_url") or ""),
            content_snippet=text[:500],
            post_url=post_url,
            raw_metadata={
                "provider": "threads_opencli",
                "canonical_url": post_url,
                "matched_keyword": matched,
                "source_verified": True,
                "retrieved_at": datetime.now().isoformat(timespec="seconds"),
            },
        )

    def _search_public_posts(self, query: str, limit: int) -> list[dict[str, object]]:
        if not PLAYWRIGHT_AVAILABLE:
            raise RuntimeError("Playwright chưa được cài đặt trong môi trường Python.")
        try:
            return asyncio.run(self._search_public_posts_async(query, limit))
        except RuntimeError:
            raise
        except Exception as exc:
            raise RuntimeError(f"Threads Playwright search failed: {exc}") from exc

    async def _search_public_posts_async(self, query: str, limit: int) -> list[dict[str, object]]:
        results: list[dict[str, object]] = []
        target_url = f"https://www.threads.net/search?q={quote(query)}"
        async with async_playwright() as playwright:
            context = await playwright.chromium.launch_persistent_context(
                self.user_data_dir,
                headless=self.headless,
            )
            try:
                page = context.pages[0] if context.pages else await context.new_page()
                await page.goto(target_url, wait_until="domcontentloaded", timeout=20_000)
                await page.wait_for_timeout(1_500)
                body = (await page.locator("body").inner_text()).casefold()
                links = await page.query_selector_all('a[href*="/post/"]')
                blocked = (
                    "log in", "ログイン", "captcha", "verify to continue",
                    "unusual traffic", "temporarily blocked", "đăng nhập",
                )
                login_page = "/login" in page.url.casefold() or "/accounts/login" in page.url.casefold()
                if login_page or (not links and any(marker in body for marker in blocked)):
                    raise RuntimeError(
                        "Threads yêu cầu đăng nhập hoặc CAPTCHA; hãy đăng nhập thủ công "
                        "trong profile rồi quét lại."
                    )
                detail_page = await context.new_page()
                try:
                    seen_urls: set[str] = set()
                    for link in links:
                        href = await link.get_attribute("href") or ""
                        post_url = urljoin("https://www.threads.net", href).split("/media", 1)[0]
                        if post_url in seen_urls:
                            continue
                        seen_urls.add(post_url)
                        try:
                            self._validate_url(post_url)
                            await detail_page.goto(post_url, wait_until="domcontentloaded", timeout=15_000)
                            description = (await detail_page.locator('meta[property="og:description"]').get_attribute("content") or "").strip()
                            canonical = (await detail_page.locator('meta[property="og:url"]').get_attribute("content") or post_url).strip()
                            if not description:
                                continue
                            results.append({
                                "id": _source_id(canonical, {}),
                                "url": canonical,
                                "text": description,
                                "author_name": (await detail_page.locator('meta[property="author"]').get_attribute("content") or "").strip(),
                            })
                            if len(results) >= max(1, min(limit, 100)):
                                break
                        except Exception:
                            continue
                finally:
                    await detail_page.close()
            finally:
                await context.close()
        return results
