"""Official TikTok Research API video-query provider."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Callable
from datetime import date, timedelta
from typing import Any


class TikTokResearchAPIError(RuntimeError):
    """A safe-to-display provider error with no authorization data."""


class TikTokResearchAPI:
    endpoint = "https://open.tiktokapis.com/v2/research/video/query/"

    def __init__(
        self,
        access_token: str,
        http_post: Callable[[str, dict[str, str], dict[str, Any]], dict[str, Any]] | None = None,
        endpoint: str | None = None,
    ):
        self.access_token = access_token.strip()
        self._http_post = http_post or self._post_json
        self.endpoint = endpoint or self.endpoint

    def query_videos(self, keywords: list[str], limit: int = 50) -> list[dict[str, Any]]:
        if not self.access_token:
            raise TikTokResearchAPIError(
                "TikTok Research API chưa được cấu hình access token hoặc project chưa được duyệt."
            )
        if limit <= 0 or not keywords:
            return []

        videos: list[dict[str, Any]] = []
        cursor = 0
        search_id: str | None = None
        max_count = min(max(limit, 1), 100)
        start_date = (date.today() - timedelta(days=30)).strftime("%Y%m%d")
        end_date = date.today().strftime("%Y%m%d")
        while len(videos) < limit:
            body: dict[str, Any] = {
                "query": {
                    "or": [
                        {"operation": "EQ", "field_name": "keyword", "field_values": [keyword]}
                        for keyword in keywords
                    ]
                },
                "max_count": min(max_count, limit - len(videos)),
                "cursor": cursor,
                "start_date": start_date,
                "end_date": end_date,
                "is_random": False,
            }
            if search_id:
                body["search_id"] = search_id
            payload = self._http_post(
                self.endpoint,
                {"Authorization": f"Bearer {self.access_token}", "Content-Type": "application/json"},
                body,
            )
            error = payload.get("error") if isinstance(payload, dict) else None
            if isinstance(error, dict) and error.get("code") not in (None, "ok"):
                raise TikTokResearchAPIError(str(error.get("message") or error.get("code")))
            data = payload.get("data") if isinstance(payload, dict) else None
            if not isinstance(data, dict):
                raise TikTokResearchAPIError("TikTok Research API trả response không hợp lệ.")
            page = data.get("videos") or []
            if not isinstance(page, list):
                raise TikTokResearchAPIError("TikTok Research API trả danh sách video không hợp lệ.")
            videos.extend(item for item in page if isinstance(item, dict))
            if not data.get("has_more") or not page:
                break
            next_cursor = data.get("cursor")
            next_search_id = data.get("search_id")
            if next_cursor is None or next_search_id == search_id:
                break
            cursor = int(next_cursor)
            search_id = str(next_search_id) if next_search_id else None
        return videos[:limit]

    @staticmethod
    def _post_json(url: str, headers: dict[str, str], body: dict[str, Any]) -> dict[str, Any]:
        request = urllib.request.Request(
            url,
            data=json.dumps(body).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                payload = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code in {401, 403}:
                raise TikTokResearchAPIError("TikTok Research API không được cấp quyền hoặc token đã hết hạn.") from exc
            if exc.code == 429:
                raise TikTokResearchAPIError("TikTok Research API đã vượt quota hoặc rate limit.") from exc
            raise TikTokResearchAPIError(f"TikTok Research API lỗi HTTP {exc.code}.") from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            raise TikTokResearchAPIError("Không kết nối được TikTok Research API.") from exc
        except json.JSONDecodeError as exc:
            raise TikTokResearchAPIError("TikTok Research API trả JSON không hợp lệ.") from exc
        if not isinstance(payload, dict):
            raise TikTokResearchAPIError("TikTok Research API trả response không hợp lệ.")
        return payload
