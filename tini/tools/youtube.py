"""Read-only YouTube channel and Studio analytics access."""

from __future__ import annotations

import datetime as _dt
import json
import os
import threading
import uuid
from pathlib import Path
from collections.abc import Mapping

from tini.tools.registry import Tool

_SCOPES = [
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/youtube.force-ssl",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]
_INSTALL_HINT = "YouTube support is not installed; run: pip install -e '.[youtube]'"
_SETUP_HINT = "Set TINI_YOUTUBE=1 and YOUTUBE_ACCESS_TOKEN in .env, then restart Tini."
_DEFAULT_TOKEN_FILE = ".tini/youtube-token.json"
_OAUTH_SESSIONS: dict[str, dict] = {}
_OAUTH_LOCK = threading.Lock()


def _client_file(home: Path, credential_file: str | None = None) -> Path:
    configured_file = credential_file or os.environ.get("YOUTUBE_CREDENTIALS_FILE", "")
    client_file = Path(configured_file).expanduser() if configured_file else home / "credentials.json"
    if not client_file.exists() and not credential_file and not os.environ.get("YOUTUBE_CREDENTIALS_FILE"):
        client_file = home / "youtube-credentials.json"
    if not client_file.exists():
        raise RuntimeError(f"YouTube OAuth client is missing; add {client_file}")
    return client_file


def connect(home: Path, credential_file: str | None = None) -> str:
    """Run one local OAuth consent flow and cache YouTube credentials."""
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError as exc:
        raise RuntimeError("YouTube OAuth support is not installed; run pip install -e '.[youtube]'") from exc
    client_file = _client_file(home, credential_file)
    try:
        config = json.loads(client_file.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError("YouTube OAuth client file is not valid JSON") from exc
    if "web" in config and "installed" not in config:
        raise RuntimeError("Use a Desktop app OAuth client JSON, not a Web application client")
    flow = InstalledAppFlow.from_client_secrets_file(str(client_file), scopes=_SCOPES)
    credentials = flow.run_local_server(port=0)
    token_file = home / "youtube-token.json"
    token_file.parent.mkdir(parents=True, exist_ok=True)
    token_file.write_text(credentials.to_json(), encoding="utf-8")
    return str(token_file)


def disconnect(home: Path) -> None:
    """Remove the cached YouTube OAuth token without touching the client JSON."""
    (home / "youtube-token.json").unlink(missing_ok=True)


def start_connect(home: Path, credential_file: str | None = None) -> dict[str, str]:
    """Start OAuth without relying on the dashboard server's browser session."""
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError as exc:
        raise RuntimeError("YouTube OAuth support is not installed; run pip install -e '.[youtube]'") from exc
    client_file = _client_file(home, credential_file)
    try:
        config = json.loads(client_file.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError("YouTube OAuth client file is not valid JSON") from exc
    if "web" in config and "installed" not in config:
        raise RuntimeError("Use a Desktop app OAuth client JSON, not a Web application client")
    flow = InstalledAppFlow.from_client_secrets_file(str(client_file), scopes=_SCOPES)
    session_id = uuid.uuid4().hex
    state = {"status": "pending", "auth_url": "", "token_file": "", "error": ""}
    with _OAUTH_LOCK:
        _OAUTH_SESSIONS[session_id] = state

    class Prompt:
        def format(self, **values):
            state["auth_url"] = values["url"]
            return "Open the authorization URL in your browser: {url}"

    def worker():
        try:
            credentials = flow.run_local_server(
                port=0, open_browser=False, authorization_prompt_message=Prompt(), timeout_seconds=600
            )
            token_file = home / "youtube-token.json"
            token_file.parent.mkdir(parents=True, exist_ok=True)
            token_file.write_text(credentials.to_json(), encoding="utf-8")
            state.update(status="connected", token_file=str(token_file))
        except Exception as exc:
            state.update(status="error", error=str(exc))

    threading.Thread(target=worker, daemon=True).start()
    for _ in range(100):
        if state["auth_url"]:
            return {"session_id": session_id, "auth_url": state["auth_url"]}
        threading.Event().wait(0.05)
    state.update(status="error", error="OAuth server did not produce an authorization URL")
    raise RuntimeError(state["error"])


def connect_status(session_id: str) -> dict[str, str]:
    with _OAUTH_LOCK:
        state = _OAUTH_SESSIONS.get(session_id)
        if state is None:
            return {"status": "not_found", "error": "OAuth session not found"}
        return dict(state)


def _credentials(values: Mapping[str, str]):
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
    except ImportError as exc:
        raise RuntimeError(_INSTALL_HINT) from exc

    token_file = Path(values.get("YOUTUBE_TOKEN_FILE", _DEFAULT_TOKEN_FILE)).expanduser()
    if not token_file.is_absolute():
        token_file = Path.cwd() / token_file
    if token_file.exists():
        credentials = Credentials.from_authorized_user_file(str(token_file), scopes=_SCOPES)
    else:
        token = values.get("YOUTUBE_ACCESS_TOKEN", "").strip()
        if not token:
            raise RuntimeError("YouTube is not connected; use `tini connect youtube`")
        credentials = Credentials(
            token=token,
            refresh_token=values.get("YOUTUBE_REFRESH_TOKEN", "").strip() or None,
            token_uri="https://oauth2.googleapis.com/token",
            client_id=values.get("YOUTUBE_CLIENT_ID", "").strip() or None,
            client_secret=values.get("YOUTUBE_CLIENT_SECRET", "").strip() or None,
            scopes=_SCOPES,
        )
    if credentials.expired and credentials.refresh_token:
        if not credentials.client_id or not credentials.client_secret:
            raise RuntimeError("YOUTUBE_CLIENT_ID and YOUTUBE_CLIENT_SECRET are required to refresh the token")
        credentials.refresh(Request())
        if token_file.exists():
            token_file.write_text(credentials.to_json(), encoding="utf-8")
    if not credentials.valid:
        raise RuntimeError("YouTube OAuth token is invalid or expired; reconnect YouTube")
    return credentials


def _service(values: Mapping[str, str]):
    try:
        from googleapiclient.discovery import build
    except ImportError as exc:
        raise RuntimeError(_INSTALL_HINT) from exc
    return build("youtube", "v3", credentials=_credentials(values), cache_discovery=False)


def _analytics_service(values: Mapping[str, str]):
    try:
        from googleapiclient.discovery import build
    except ImportError as exc:
        raise RuntimeError(_INSTALL_HINT) from exc
    return build("youtubeAnalytics", "v2", credentials=_credentials(values), cache_discovery=False)


def _channel_id(values: Mapping[str, str], service) -> str:
    configured = values.get("YOUTUBE_CHANNEL_ID", "").strip()
    if configured:
        return configured
    response = service.channels().list(part="id", mine=True).execute()
    items = response.get("items", [])
    if not items:
        raise RuntimeError("No YouTube channel is available for this Google account")
    return items[0]["id"]


def probe_youtube(values: Mapping[str, str]) -> None:
    service = _service(values)
    channel_id = _channel_id(values, service)
    service.channels().list(part="id,statistics", id=channel_id).execute()
    _analytics_service(values).reports().query(
        ids=f"channel=={channel_id}",
        startDate=(_dt.date.today() - _dt.timedelta(days=7)).isoformat(),
        endDate=_dt.date.today().isoformat(),
        metrics="views",
    ).execute()


def channel_overview(values: Mapping[str, str]) -> dict:
    service = _service(values)
    channel_id = _channel_id(values, service)
    response = service.channels().list(part="snippet,statistics,contentDetails", id=channel_id).execute()
    item = (response.get("items") or [None])[0]
    if not item:
        raise RuntimeError(f"YouTube channel not found: {channel_id}")
    return {
        "channel_id": channel_id,
        "title": item.get("snippet", {}).get("title", ""),
        "description": item.get("snippet", {}).get("description", ""),
        "thumbnail": item.get("snippet", {}).get("thumbnails", {}).get("high", {}).get("url", ""),
        "statistics": item.get("statistics", {}),
        "uploads_playlist_id": item.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads", ""),
    }


def fetch_all_comments(values: Mapping[str, str], channel_id: str = "") -> list[dict]:
    """Fetch every accessible top-level comment and reply for channel videos."""
    service = _service(values)
    overview = channel_overview({**values, "YOUTUBE_CHANNEL_ID": channel_id} if channel_id else values)
    playlist_id = overview["uploads_playlist_id"]
    videos = []
    token = None
    while True:
        request = service.playlistItems().list(
            part="snippet,contentDetails", playlistId=playlist_id, maxResults=50, pageToken=token
        ).execute()
        videos.extend(request.get("items", []))
        token = request.get("nextPageToken")
        if not token:
            break

    comments = []
    skipped_videos = []
    for video in videos:
        snippet = video.get("snippet", {})
        video_id = video.get("contentDetails", {}).get("videoId") or snippet.get("resourceId", {}).get("videoId", "")
        video_title = snippet.get("title", "")
        page_token = None
        while True:
            try:
                request = service.commentThreads().list(
                    part="snippet,replies", videoId=video_id, maxResults=100, pageToken=page_token,
                    textFormat="plainText",
                ).execute()
            except Exception as exc:
                skipped_videos.append({"video_id": video_id, "video_title": video_title, "error": str(exc)})
                break
            for thread in request.get("items", []):
                top = thread.get("snippet", {}).get("topLevelComment", {})
                comments.append(_comment_record(top, video_id, video_title, thread.get("id", ""), ""))
                reply_count = thread.get("snippet", {}).get("totalReplyCount", 0)
                replies = thread.get("replies", {}).get("comments", [])
                comments.extend(_comment_record(reply, video_id, video_title, thread.get("id", ""), top.get("id", ""), True) for reply in replies)
                reply_token = None
                while len(replies) < reply_count:
                    reply_request = service.comments().list(
                        part="snippet", parentId=thread.get("id", ""), maxResults=100, pageToken=reply_token,
                        textFormat="plainText",
                    ).execute()
                    extra = reply_request.get("items", [])
                    comments.extend(_comment_record(reply, video_id, video_title, thread.get("id", ""), top.get("id", ""), True) for reply in extra)
                    replies.extend(extra)
                    reply_token = reply_request.get("nextPageToken")
                    if not reply_token:
                        break
            page_token = request.get("nextPageToken")
            if not page_token:
                break
    if not comments and skipped_videos:
        first_error = skipped_videos[0]["error"]
        if "insufficient authentication scopes" in first_error.lower() or "insufficient permission" in first_error.lower():
            raise RuntimeError("YouTube comment permission is missing; run `uv run tini connect youtube` again and approve YouTube read access")
        raise RuntimeError(f"Unable to read YouTube comments: {first_error}")
    return comments


def _comment_record(comment: dict, video_id: str, video_title: str, thread_id: str, parent_id: str, is_reply: bool = False) -> dict:
    snippet = comment.get("snippet", {})
    return {
        "comment_id": comment.get("id", ""), "thread_id": thread_id, "parent_id": parent_id,
        "is_reply": is_reply, "video_id": video_id, "video_title": video_title,
        "text": snippet.get("textDisplay", ""), "author": snippet.get("authorDisplayName", ""),
        "author_channel_id": snippet.get("authorChannelId", {}).get("value", ""),
        "author_channel_url": snippet.get("authorChannelUrl", ""),
        "published_at": snippet.get("publishedAt", ""), "updated_at": snippet.get("updatedAt", ""),
        "like_count": snippet.get("likeCount", 0),
    }


def _report(values: Mapping[str, str], start: str, end: str, channel_id: str = "") -> str:
    service = _service(values)
    channel_id = channel_id or _channel_id(values, service)
    channel = service.channels().list(part="snippet,statistics", id=channel_id).execute()
    items = channel.get("items", [])
    if not items:
        return f"YouTube channel not found: {channel_id}"
    info = items[0]
    stats = info.get("statistics", {})
    analytics = _analytics_service(values).reports().query(
        ids=f"channel=={channel_id}",
        startDate=start,
        endDate=end,
        metrics="views,estimatedMinutesWatched,averageViewDuration,subscribersGained,subscribersLost",
        dimensions="day",
        sort="day",
    ).execute()
    headers = [item["name"] for item in analytics.get("columnHeaders", [])]
    rows = [dict(zip(headers, row, strict=False)) for row in analytics.get("rows", [])]
    lines = [
        f"YouTube channel: {info.get('snippet', {}).get('title', '(untitled)')} ({channel_id})",
        f"All-time public totals: views={stats.get('viewCount', '?')}, subscribers={stats.get('subscriberCount', '?')}, videos={stats.get('videoCount', '?')}",
        f"Analytics period: {start} to {end}",
    ]
    if rows:
        lines.append("Daily analytics:")
        lines.extend(" | ".join(f"{key}={row.get(key, '?')}" for key in headers) for row in rows)
    else:
        lines.append("No analytics rows were returned for this period.")
    return "\n".join(lines)


def make_tool() -> Tool:
    def run(start: str = "", end: str = "", channel_id: str = "") -> str:
        today = _dt.date.today()
        end_date = _dt.date.fromisoformat(end[:10]) if end else today
        start_date = _dt.date.fromisoformat(start[:10]) if start else end_date - _dt.timedelta(days=28)
        if start_date > end_date:
            return "Error: start must be on or before end"
        try:
            return _report(os.environ, start_date.isoformat(), end_date.isoformat(), channel_id)
        except Exception as exc:
            return f"YouTube unavailable ({type(exc).__name__}: {str(exc)[:160]})"

    return Tool(
        name="get_youtube_analytics",
        description=(
            "Read the connected YouTube channel's public totals and YouTube Studio daily analytics. "
            "Use for channel performance analysis. Dates are ISO; default is the last 28 days. "
            "Read-only: this tool cannot upload, edit, or delete videos."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "start": {"type": "string", "description": "first day, YYYY-MM-DD"},
                "end": {"type": "string", "description": "last day, YYYY-MM-DD"},
                "channel_id": {"type": "string", "description": "optional channel ID override"},
            },
            "required": [],
        },
        fn=run,
    )