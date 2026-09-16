from __future__ import annotations

from email import policy
from email.parser import BytesParser
from pathlib import PurePath
from typing import Mapping

from tini.memory.knowledge.models import SourceValidationError

SUPPORTED_EXTENSIONS = {".txt": "text", ".md": "markdown"}
MAX_UPLOAD_BYTES = 5 * 1024 * 1024


def parse_source_upload(headers: Mapping[str, str], body: bytes) -> dict[str, str]:
    """Parse one multipart source upload without writing the file to disk."""
    if len(body) > MAX_UPLOAD_BYTES:
        raise SourceValidationError("file is too large; maximum size is 5 MB")
    content_type = headers.get("Content-Type", "")
    if not content_type.lower().startswith("multipart/form-data"):
        raise SourceValidationError("knowledge sources must be uploaded as a file")

    message = BytesParser(policy=policy.default).parsebytes(
        f"Content-Type: {content_type}\r\nMIME-Version: 1.0\r\n\r\n".encode() + body
    )
    file_part = next(
        (part for part in message.iter_attachments() if part.get_param("name", header="content-disposition") == "file"),
        None,
    )
    if file_part is None or not file_part.get_filename():
        raise SourceValidationError("choose a .txt or .md file")

    filename = PurePath(file_part.get_filename()).name
    extension = PurePath(filename).suffix.lower()
    source_type = SUPPORTED_EXTENSIONS.get(extension)
    if source_type is None:
        raise SourceValidationError("only .txt and .md files are supported")
    raw_content = file_part.get_payload(decode=True) or b""
    try:
        content = raw_content.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise SourceValidationError("file must be UTF-8 encoded") from exc
    if not content.strip():
        raise SourceValidationError("file cannot be empty")

    fields = {
        part.get_param("name", header="content-disposition"): (part.get_payload(decode=True) or b"").decode("utf-8")
        for part in message.iter_parts()
        if part.get_param("name", header="content-disposition") not in {None, "file"}
    }
    return {
        "title": fields.get("title", "").strip() or PurePath(filename).stem,
        "source_type": source_type,
        "content": content,
        "origin": filename,
        "group_id": fields.get("group_id", "").strip(),
        "expires_at": fields.get("expires_at", "").strip(),
    }
