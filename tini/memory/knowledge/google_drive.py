"""Google Drive source sync and controlled file upload helpers.

Drive is the external source of truth. Tini stores a local, versioned copy and
passes it through the existing pending -> prepared -> current lifecycle.
"""

from __future__ import annotations

import io
import json
import os
from datetime import datetime
from pathlib import Path
from typing import Any

DRIVE_READONLY_SCOPE = "https://www.googleapis.com/auth/drive.readonly"
DRIVE_FILE_SCOPE = "https://www.googleapis.com/auth/drive.file"
DRIVE_OAUTH_SCOPES = [DRIVE_READONLY_SCOPE, DRIVE_FILE_SCOPE]
EXPORT_TYPES = {
    "application/vnd.google-apps.document": ("text", "text/plain"),
    "application/vnd.google-apps.spreadsheet": ("text", "text/csv"),
    "application/vnd.google-apps.presentation": ("text", "text/plain"),
}


def connect(home: Path) -> str:
    """Run local OAuth consent once and cache a read-only Drive token."""
    try:
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError as exc:
        raise RuntimeError("Google Drive support is not installed; run pip install -e '.[gcal]'") from exc
    client_file = Path(os.environ.get("GOOGLE_DRIVE_CREDENTIALS_FILE", str(home / "credentials.json")))
    if not client_file.exists():
        raise RuntimeError("Google OAuth client is missing; add .tini/credentials.json")
    try:
        client_config = json.loads(client_file.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError("Google OAuth client file is not valid JSON") from exc
    if "web" in client_config and "installed" not in client_config:
        raise RuntimeError(
            "Google OAuth client is a Web application. Create OAuth Client ID "
            "type Desktop app in Google Cloud, download that JSON, and replace "
            f"{client_file}. Tini uses a local loopback redirect."
        )
    flow = InstalledAppFlow.from_client_secrets_file(str(client_file), scopes=DRIVE_OAUTH_SCOPES)
    credentials = flow.run_local_server(port=0)
    token_path = home / "google-drive-token.json"
    token_path.write_text(credentials.to_json(), encoding="utf-8")
    return str(token_path)


def connect_from_file(home: Path, credential_file: str | Path) -> str:
    """Install an already-authorized token or service-account JSON file.

    An OAuth client file (``installed``/``web``) is intentionally rejected:
    it identifies an app but does not grant Drive access by itself.
    """
    source = Path(credential_file).expanduser()
    try:
        payload = json.loads(source.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise RuntimeError(f"Google credential file not found: {source}") from exc
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"Google credential file is not valid JSON: {source}") from exc
    kind = payload.get("type")
    if kind == "service_account":
        if not payload.get("client_email") or not payload.get("private_key"):
            raise RuntimeError("service account JSON is missing client_email or private_key")
        target = home / "google-drive-service-account.json"
    elif kind == "authorized_user" or payload.get("refresh_token"):
        if not payload.get("refresh_token"):
            raise RuntimeError("authorized user JSON is missing refresh_token")
        target = home / "google-drive-token.json"
    else:
        raise RuntimeError(
            "This is an OAuth client config, not an access token. "
            "Use `tini connect google-drive` for browser consent, or provide "
            "an authorized_user token/service_account JSON file."
        )
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(payload), encoding="utf-8")
    return str(target)


def _credentials(home: Path, scopes: list[str] | None = None):
    scopes = scopes or [DRIVE_READONLY_SCOPE]
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
    except ImportError as exc:
        raise RuntimeError("Google Drive support is not installed; run pip install -e '.[gcal]'") from exc
    service_account_path = home / "google-drive-service-account.json"
    if service_account_path.exists():
        try:
            from google.oauth2 import service_account

            return service_account.Credentials.from_service_account_file(str(service_account_path), scopes=scopes)
        except (OSError, ValueError) as exc:
            raise RuntimeError("Google service-account JSON is invalid") from exc
    token_path = home / "google-drive-token.json"
    if not token_path.exists():
        return None
    # What the user actually granted is the "scopes" saved in the token file. Passing our wish
    # list to from_authorized_user_file would overwrite it, so has_scopes() then always said yes
    # and a read-only login only failed later, at upload, with a bare 403.
    try:
        granted = json.loads(token_path.read_text(encoding="utf-8")).get("scopes") or scopes
    except (OSError, ValueError, AttributeError):
        granted = scopes
    granted = granted.split() if isinstance(granted, str) else list(granted)
    if DRIVE_FILE_SCOPE in scopes and DRIVE_FILE_SCOPE not in granted:
        raise RuntimeError("Google Drive is connected read-only, so Tini cannot create files there. "
                           "Run `tini connect google-drive` and allow file access, then try again.")
    creds = Credentials.from_authorized_user_file(str(token_path), scopes=granted)
    if creds.expired and creds.refresh_token:
        from google.auth.exceptions import RefreshError

        try:
            creds.refresh(Request())
        except RefreshError as exc:
            # invalid_grant: Google no longer honours the saved login (revoked, password changed, or an
            # app still in "Testing" on the consent screen, whose tokens last 7 days). Only a new
            # consent fixes it, so say that instead of showing the raw OAuth error.
            raise RuntimeError(
                "Google Drive login has expired or was revoked. Run `tini connect google-drive` "
                "to sign in again (OAuth apps in Testing mode expire every 7 days; "
                "publish the app in Google Cloud to stop that)."
            ) from exc
        token_path.write_text(creds.to_json(), encoding="utf-8")
    return creds if creds.valid else None


def _service(home: Path, scopes: list[str] | None = None):
    try:
        from googleapiclient.discovery import build
    except ImportError as exc:
        raise RuntimeError("Google Drive support is not installed; run pip install -e '.[gcal]'") from exc
    creds = _credentials(home, scopes)
    if creds is None:
        raise RuntimeError("Google Drive is not connected; add .tini/google-drive-token.json first")
    return build("drive", "v3", credentials=creds, cache_discovery=False)


def upload_csv(home: Path, filename: str, content: bytes) -> dict[str, str]:
    """Upload one app-created CSV and return its Drive identity and web link."""
    service = _service(home, [DRIVE_READONLY_SCOPE, DRIVE_FILE_SCOPE])
    try:
        from googleapiclient.http import MediaIoBaseUpload
    except ImportError as exc:
        raise RuntimeError("Google Drive support is not installed; run pip install -e '.[gcal]'") from exc
    media = MediaIoBaseUpload(io.BytesIO(content), mimetype="text/csv", resumable=False)
    result = service.files().create(
        body={"name": filename, "mimeType": "text/csv"},
        media_body=media,
        fields="id,webViewLink",
    ).execute()
    file_id = result.get("id", "")
    return {"id": file_id, "url": result.get("webViewLink") or f"https://drive.google.com/open?id={file_id}"}


DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


def find_file(home: Path, name: str) -> dict[str, Any] | None:
    """The newest non-trashed file called exactly `name` (id, name, mimeType, parents, link)."""
    service = _service(home)
    escaped = name.replace("\\", "\\\\").replace("'", "\\'")
    files = service.files().list(
        q=f"name = '{escaped}' and trashed = false", orderBy="modifiedTime desc", pageSize=1,
        fields="files(id,name,mimeType,parents,webViewLink)",
    ).execute().get("files", [])
    return files[0] if files else None


def download_docx(home: Path, file: dict[str, Any]) -> bytes:
    """A .docx file's bytes; a Google Doc is exported as .docx first."""
    service = _service(home)
    if file.get("mimeType") == "application/vnd.google-apps.document":
        return service.files().export(fileId=file["id"], mimeType=DOCX_MIME).execute()
    buffer = io.BytesIO()
    downloader = _media_downloader(service.files().get_media(fileId=file["id"]), buffer)
    done = False
    while not done:
        _, done = downloader.next_chunk()
    return buffer.getvalue()


def upload_docx(home: Path, filename: str, content: bytes, parents: list[str] | None = None) -> dict[str, str]:
    """Create a new .docx in Drive, next to `parents` when Drive allows it, else in My Drive.
    The drive.file scope only covers files this app creates, so this never touches the template."""
    service = _service(home, [DRIVE_READONLY_SCOPE, DRIVE_FILE_SCOPE])
    try:
        from googleapiclient.errors import HttpError
        from googleapiclient.http import MediaIoBaseUpload
    except ImportError as exc:
        raise RuntimeError("Google Drive support is not installed; run pip install -e '.[gcal]'") from exc

    def create(body: dict) -> dict:
        media = MediaIoBaseUpload(io.BytesIO(content), mimetype=DOCX_MIME, resumable=False)
        return service.files().create(body=body, media_body=media, fields="id,webViewLink").execute()

    body = {"name": filename, "mimeType": DOCX_MIME}
    try:
        result = create({**body, "parents": parents} if parents else body)
    except HttpError as exc:
        if not parents or getattr(exc, "status_code", None) not in (403, 404):
            raise
        result = create(body)   # no write access to the template's folder: My Drive instead
    file_id = result.get("id", "")
    return {"id": file_id, "url": result.get("webViewLink") or f"https://drive.google.com/open?id={file_id}"}


def fetch_file(home: Path, file_id: str) -> dict[str, Any]:
    service = _service(home)
    metadata = service.files().get(
        fileId=file_id,
        fields="id,name,mimeType,modifiedTime,version,webViewLink,md5Checksum",
    ).execute()
    mime_type = metadata.get("mimeType", "")
    source_type, export_mime = EXPORT_TYPES.get(mime_type, ("text", None))
    if export_mime:
        content = service.files().export(fileId=file_id, mimeType=export_mime).execute()
    else:
        buffer = io.BytesIO()
        request = service.files().get_media(fileId=file_id)
        downloader = _media_downloader(request, buffer)
        done = False
        while not done:
            _, done = downloader.next_chunk()
        content = buffer.getvalue()
    if isinstance(content, bytes):
        content = content.decode("utf-8")
    return {
        "title": metadata.get("name") or file_id,
        "source_type": source_type,
        "content": content,
        "origin": metadata.get("name") or file_id,
        "external_id": metadata["id"],
        "external_url": metadata.get("webViewLink") or f"https://drive.google.com/open?id={metadata['id']}",
        "external_mime_type": mime_type,
        "external_modified_at": metadata.get("modifiedTime"),
        "external_revision_id": str(metadata.get("version") or metadata.get("md5Checksum") or ""),
    }


def _media_downloader(request, buffer):
    try:
        from googleapiclient.http import MediaIoBaseDownload
    except ImportError as exc:
        raise RuntimeError("Google Drive support is not installed; run pip install -e '.[gcal]'") from exc
    return MediaIoBaseDownload(buffer, request)


def sync_file(conn, home: Path, file_id: str, *, group_id: str | None = None,
              expires_at: str | None = None) -> dict[str, Any]:
    from tini.memory.knowledge.preparation import prepare_source
    from tini.memory.knowledge.store import KnowledgeStore

    payload = fetch_file(home, file_id)
    store = KnowledgeStore(conn)
    existing = conn.execute(
        "SELECT id, external_revision_id FROM knowledge_sources WHERE source_provider='google_drive' AND external_id=?",
        (file_id,),
    ).fetchone()
    if existing and existing["external_revision_id"] == payload["external_revision_id"]:
        return store.get_source(existing["id"])
    if existing:
        current = store.get_source(existing["id"])
        source = store.update_source(existing["id"], {
            "title": payload["title"], "content": payload["content"],
            "group_id": current["group_id"] if group_id is None else group_id,
            "expires_at": current["expires_at"] if expires_at is None else expires_at,
        })
        source_id = source["id"]
    else:
        source = store.create_source(**payload, group_id=group_id, expires_at=expires_at,
                                     source_provider="google_drive")
        source_id = source["id"]
    store.update_external_metadata(source_id, {
        **payload, "last_synced_at": datetime.now().isoformat(timespec="seconds"),
    })
    prepare_source(conn, source_id)
    return store.get_source(source_id)