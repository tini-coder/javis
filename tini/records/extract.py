"""One document → one record, read by a vision-capable model.

The model gets the file and the target object's field list, and answers with
JSON only. Everything it says is then cleaned by schema.clean_record — the
model proposes, the schema decides — and the human confirms in pipeline.py.
"""

from __future__ import annotations

import base64
import json
from pathlib import Path

from tini.records.schema import describe_for_model

IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
               ".webp": "image/webp", ".gif": "image/gif"}
DOCUMENT_TYPES = {".pdf": "application/pdf"}
MAX_BYTES = 10 * 1024 * 1024

EXTRACT_PROMPT = """\
Read the attached document and extract ONE `{obj}` record.

Fields:
{fields}

Rules:
- Copy values exactly as printed; do not invent anything. Leave a field out if
  it is not on the document.
- Numbers as plain numbers without currency symbols or thousands separators.
- Dates as YYYY-MM-DD.
- Reply with ONLY a JSON object, no prose."""


def file_block(path: Path) -> dict:
    """The file as an Anthropic-shape content block (the loop's one dialect)."""
    suffix = path.suffix.lower()
    media = IMAGE_TYPES.get(suffix) or DOCUMENT_TYPES.get(suffix)
    if media is None:
        raise ValueError(f"unsupported file type '{suffix}' "
                         f"(images: {', '.join(IMAGE_TYPES)}; documents: .pdf)")
    data = path.read_bytes()
    if len(data) > MAX_BYTES:
        raise ValueError("file is larger than 10 MB")
    kind = "image" if suffix in IMAGE_TYPES else "document"
    return {"type": kind, "source": {"type": "base64", "media_type": media,
                                     "data": base64.b64encode(data).decode("ascii")}}


def parse_json_object(text: str) -> dict:
    if "{" not in text:
        raise ValueError("model returned no JSON")
    value = json.loads(text[text.index("{"): text.rindex("}") + 1])
    if not isinstance(value, dict):
        raise TypeError("model returned JSON that is not an object")
    return value


def extract_record(client, model: str, path: Path, obj: str, objects: dict) -> dict:
    """Ask the model for the raw field values of one `obj` on the document."""
    prompt = EXTRACT_PROMPT.format(obj=obj, fields=describe_for_model(objects, obj))
    response = client.messages.create(
        model=model, max_tokens=4096,
        messages=[{"role": "user", "content": [file_block(path),
                                               {"type": "text", "text": prompt}]}])
    text = "".join(b.text for b in response.content if b.type == "text")
    return parse_json_object(text)
