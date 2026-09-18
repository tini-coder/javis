"""Gmail backend operations for CRM Inbox.

Mirrors the pattern of tini/memory/knowledge/google_drive.py:
  - connect()        → OAuth flow (InstalledAppFlow, loopback), saves token
  - _credentials()   → load + auto-refresh token; returns None if not connected
  - get_status()     → {connected, email}
  - list_messages()  → proxy to Gmail API messages.list with cursor pagination
  - get_message()    → proxy to Gmail API messages.get (full payload)
  - list_labels()    → proxy to Gmail API labels.list
  - disconnect()     → delete cached token file

OAuth: Desktop app (InstalledAppFlow, localhost loopback).
Scope: gmail.readonly — read-only MVP.
Token: .tini/gmail-token.json (never committed to source).
Credentials: .tini/credentials.json (Google Desktop OAuth client JSON),
             path overridden by GOOGLE_GMAIL_CREDENTIALS_FILE env var.
"""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path
from typing import Any

GMAIL_READONLY_SCOPE = "https://www.googleapis.com/auth/gmail.readonly"
GMAIL_OAUTH_SCOPES = [GMAIL_READONLY_SCOPE]

_TOKEN_FILENAME = "gmail-token.json"


def connect(home: Path) -> str:
    """Run local OAuth consent once and cache a read-only Gmail token.

    Opens a browser window (loopback redirect) for the user to authorise.
    The resulting token is written to ``home/gmail-token.json`` and returned
    as a path string.

    Raises RuntimeError when:
    - google-auth-oauthlib is not installed (pip install -e '.[gcal]')
    - The credentials file is missing or is not a Desktop app JSON.
    """
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError as exc:
        raise RuntimeError(
            "Gmail support requires: pip install -e '.[gcal]'"
        ) from exc

    client_file = Path(
        os.environ.get("GOOGLE_GMAIL_CREDENTIALS_FILE", str(home / "credentials.json"))
    )
    if not client_file.exists():
        raise RuntimeError(
            f"Google OAuth client file not found: {client_file}\n"
            "Create a Desktop app OAuth Client in Google Cloud Console, "
            "download the JSON, and place it at that path."
        )
    try:
        client_config = json.loads(client_file.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError("Google OAuth client file is not valid JSON") from exc

    if "web" in client_config and "installed" not in client_config:
        raise RuntimeError(
            "Google OAuth client is a Web application type. "
            "Create a Desktop app OAuth Client ID in Google Cloud Console "
            f"and replace {client_file}. Tini uses a local loopback redirect."
        )

    flow = InstalledAppFlow.from_client_secrets_file(
        str(client_file), scopes=GMAIL_OAUTH_SCOPES
    )
    credentials = flow.run_local_server(port=0)
    token_path = home / _TOKEN_FILENAME
    token_path.write_text(credentials.to_json(), encoding="utf-8")
    return str(token_path)


def _credentials(home: Path):
    """Load cached Gmail credentials, auto-refreshing if expired.

    Returns the credentials object on success, None if no token exists.
    Raises RuntimeError on import failure or if the token file is corrupt.
    """
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
    except ImportError as exc:
        raise RuntimeError(
            "Gmail support requires: pip install -e '.[gcal]'"
        ) from exc

    token_path = home / _TOKEN_FILENAME
    if not token_path.exists():
        return None

    try:
        creds = Credentials.from_authorized_user_file(
            str(token_path), scopes=GMAIL_OAUTH_SCOPES
        )
    except (OSError, ValueError) as exc:
        raise RuntimeError(f"Gmail token file is corrupt: {exc}") from exc

    if creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            token_path.write_text(creds.to_json(), encoding="utf-8")
        except Exception:
            return None

    return creds if creds.valid else None


def _extract_google_error_text(exc: Exception) -> str:
    """Pull the user-facing error message out of HttpError objects and JSON payloads."""
    message = str(exc)
    content = getattr(exc, "content", None)
    if isinstance(content, (bytes, bytearray)):
        try:
            payload = json.loads(content.decode("utf-8"))
        except Exception:
            payload = None
        if isinstance(payload, dict):
            error = payload.get("error") or {}
            if isinstance(error, dict):
                message = error.get("message") or payload.get("message") or message
    return message


def _api_error_message(message: str) -> str:
    """Translate raw Google OAuth/Gmail API failures into a clear user-facing fix."""
    lowered = message.lower()
    if (
        "gmail api has not been used" in lowered
        or "accessnotconfigured" in lowered
        or "api has not been used" in lowered
        or "not enabled" in lowered
    ):
        return (
            "Gmail API is not enabled for the Google Cloud project used by this connection. "
            "Open Google Cloud Console → APIs & Services → Library → Gmail API and enable it, "
            "then reconnect Gmail and retry."
        )
    return f"Gmail API request failed: {message}"


def _normalize_runtime_error(exc: RuntimeError) -> RuntimeError:
    """Preserve explicit connection errors, but translate disabled-API cases."""
    message = str(exc)
    lowered = message.lower()
    if (
        "gmail api has not been used" in lowered
        or "accessnotconfigured" in lowered
        or "api has not been used" in lowered
        or "not enabled" in lowered
    ):
        return RuntimeError(_api_error_message(message))
    return exc


def _normalize_google_error(exc: Exception) -> Exception:
    """Turn raw googleapiclient HttpError payloads into user-facing RuntimeError messages."""
    message = _extract_google_error_text(exc)
    if (
        "gmail api has not been used" in message.lower()
        or "accessnotconfigured" in message.lower()
        or "api has not been used" in message.lower()
        or "not enabled" in message.lower()
    ):
        return RuntimeError(_api_error_message(message))
    return RuntimeError(f"Gmail API request failed: {message}")


def _service(home: Path):
    """Build an authenticated Gmail API service client."""
    try:
        from googleapiclient.discovery import build
    except ImportError as exc:
        raise RuntimeError(
            "Gmail support requires: pip install -e '.[gcal]'"
        ) from exc

    creds = _credentials(home)
    if creds is None:
        raise RuntimeError(
            "Gmail is not connected. "
            "Go to Settings → Connections → Gmail and click 'Ket noi Gmail'."
        )
    try:
        return build("gmail", "v1", credentials=creds, cache_discovery=False)
    except Exception as exc:  # pragma: no cover - runtime Google Cloud configuration
        raise RuntimeError(_api_error_message(str(exc))) from exc


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------

def get_status(home: Path) -> dict[str, Any]:
    """Return connection status: {connected, email}.

    Never raises — always returns a safe dict so the dashboard endpoint
    can call this without a try/except.
    """
    try:
        creds = _credentials(home)
    except RuntimeError:
        return {"connected": False, "email": None}

    if creds is None:
        return {"connected": False, "email": None}

    token_path = home / _TOKEN_FILENAME
    email: str | None = None
    try:
        payload = json.loads(token_path.read_text(encoding="utf-8"))
        id_token = payload.get("id_token") or ""
        if id_token:
            parts = id_token.split(".")
            if len(parts) >= 2:
                padded = parts[1] + "=" * (-len(parts[1]) % 4)
                claims = json.loads(base64.urlsafe_b64decode(padded))
                email = claims.get("email")
    except Exception:
        pass

    return {"connected": True, "email": email}


def list_messages(
    home: Path,
    q: str = "",
    label_ids: list[str] | None = None,
    page_token: str | None = None,
    max_results: int = 50,
) -> dict[str, Any]:
    """Fetch a page of messages from Gmail.

    Returns:
        {messages: [...], nextPageToken: str|None, resultSizeEstimate: int}
    """
    try:
        svc = _service(home)

        list_kwargs: dict[str, Any] = {
            "userId": "me",
            "maxResults": min(max(1, max_results), 500),
        }
        if q:
            list_kwargs["q"] = q
        if label_ids:
            list_kwargs["labelIds"] = label_ids
        if page_token:
            list_kwargs["pageToken"] = page_token

        result = svc.users().messages().list(**list_kwargs).execute()

        raw_messages = result.get("messages") or []
        next_page_token = result.get("nextPageToken")
        size_estimate = result.get("resultSizeEstimate", 0)

        messages: list[dict] = []
        for raw in raw_messages:
            msg_id = raw.get("id", "")
            try:
                detail = svc.users().messages().get(
                    userId="me",
                    id=msg_id,
                    format="metadata",
                    metadataHeaders=["From", "To", "Subject", "Date"],
                ).execute()
            except Exception:
                continue
            messages.append(_parse_message_metadata(detail))

        return {
            "messages": messages,
            "nextPageToken": next_page_token,
            "resultSizeEstimate": size_estimate,
        }
    except RuntimeError as exc:
        raise _normalize_runtime_error(exc) from exc
    except Exception as exc:
        raise RuntimeError(_api_error_message(str(exc))) from exc


def get_message(home: Path, message_id: str) -> dict[str, Any]:
    """Fetch the full content of one message.

    Returns header fields, sanitised body (HTML preferred, plain-text
    fallback, truncated at 50 KB), and attachment metadata (no binaries).
    """
    try:
        svc = _service(home)
        detail = svc.users().messages().get(
            userId="me", id=message_id, format="full"
        ).execute()
        return _parse_message_full(detail)
    except RuntimeError as exc:
        raise _normalize_runtime_error(exc) from exc
    except Exception as exc:
        raise RuntimeError(_api_error_message(str(exc))) from exc


def list_labels(home: Path) -> list[dict[str, str]]:
    """Return all labels for the connected account.

    Each item: {id, name, type} where type is "system" or "user".
    """
    try:
        svc = _service(home)
        result = svc.users().labels().list(userId="me").execute()
        labels = result.get("labels") or []
        return [
            {
                "id": lbl.get("id", ""),
                "name": lbl.get("name", ""),
                "type": lbl.get("type", ""),
            }
            for lbl in labels
        ]
    except RuntimeError as exc:
        raise _normalize_runtime_error(exc) from exc
    except Exception as exc:
        raise RuntimeError(_api_error_message(str(exc))) from exc


def disconnect(home: Path) -> None:
    """Remove the cached OAuth token, resetting the connection.

    Idempotent — does not raise if the token file does not exist.
    """
    token_path = home / _TOKEN_FILENAME
    try:
        token_path.unlink(missing_ok=True)
    except OSError:
        pass


# ---------------------------------------------------------------------------
# Internal parsers
# ---------------------------------------------------------------------------

def _header_value(headers: list[dict], name: str) -> str:
    name_lower = name.lower()
    for h in headers:
        if (h.get("name") or "").lower() == name_lower:
            return h.get("value") or ""
    return ""


def _parse_message_metadata(msg: dict) -> dict[str, Any]:
    headers = (msg.get("payload") or {}).get("headers") or []
    label_ids = msg.get("labelIds") or []
    return {
        "id": msg.get("id", ""),
        "threadId": msg.get("threadId", ""),
        "from": _header_value(headers, "From"),
        "to": _header_value(headers, "To"),
        "subject": _header_value(headers, "Subject"),
        "snippet": msg.get("snippet", ""),
        "date": _header_value(headers, "Date"),
        "labelIds": label_ids,
        "unread": "UNREAD" in label_ids,
    }


def _decode_body(data: str) -> str:
    try:
        return base64.urlsafe_b64decode(data + "==").decode("utf-8", errors="replace")
    except Exception:
        return ""


def _extract_body(payload: dict) -> tuple[str, str]:
    MAX_BYTES = 50 * 1024

    def _walk(part: dict, html: list[str], plain: list[str]) -> None:
        mime = (part.get("mimeType") or "").lower()
        body = part.get("body") or {}
        data = body.get("data") or ""
        if data:
            decoded = _decode_body(data)[:MAX_BYTES]
            if mime == "text/html":
                html.append(decoded)
            elif mime == "text/plain":
                plain.append(decoded)
        for sub in part.get("parts") or []:
            _walk(sub, html, plain)

    html_parts: list[str] = []
    plain_parts: list[str] = []
    _walk(payload, html_parts, plain_parts)
    return "".join(html_parts), "".join(plain_parts)


def _extract_attachments(payload: dict) -> list[dict[str, str]]:
    attachments: list[dict] = []

    def _walk(part: dict) -> None:
        filename = part.get("filename") or ""
        body = part.get("body") or {}
        attachment_id = body.get("attachmentId") or ""
        if filename and attachment_id:
            attachments.append({
                "filename": filename,
                "mimeType": part.get("mimeType") or "",
                "size": str(body.get("size") or 0),
                "attachmentId": attachment_id,
            })
        for sub in part.get("parts") or []:
            _walk(sub)

    _walk(payload)
    return attachments


def _parse_message_full(msg: dict) -> dict[str, Any]:
    payload = msg.get("payload") or {}
    headers = payload.get("headers") or []
    label_ids = msg.get("labelIds") or []
    html_body, plain_body = _extract_body(payload)
    attachments = _extract_attachments(payload)

    return {
        "id": msg.get("id", ""),
        "threadId": msg.get("threadId", ""),
        "from": _header_value(headers, "From"),
        "to": _header_value(headers, "To"),
        "cc": _header_value(headers, "Cc"),
        "bcc": _header_value(headers, "Bcc"),
        "subject": _header_value(headers, "Subject"),
        "date": _header_value(headers, "Date"),
        "snippet": msg.get("snippet", ""),
        "labelIds": label_ids,
        "unread": "UNREAD" in label_ids,
        "htmlBody": html_body,
        "plainBody": plain_body,
        "attachments": attachments,
        "truncated": len(html_body) >= 50 * 1024 or len(plain_body) >= 50 * 1024,
    }
