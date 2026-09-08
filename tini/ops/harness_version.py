"""A privacy-safe identity for a harness configuration.

Changing the model, SOUL/system prompt, or a retrieval knob changes the
experiment.  The gate stores this fingerprint beside its verdict so dashboard
comparisons never pretend two different harnesses are the same run.
"""

from __future__ import annotations

import hashlib
import json

from tini.config import load_settings
from tini.loop.models import PROVIDERS


def current_harness_version() -> dict[str, str | int | bool]:
    """Return a reproducible identity without persisting prompt contents."""
    settings = load_settings()
    provider = PROVIDERS.get(settings.provider)
    soul_path = settings.home / "SOUL.md"
    soul = soul_path.read_text(encoding="utf-8") if soul_path.exists() else ""
    identity = {
        "provider": settings.provider,
        "model": settings.model or (provider.model if provider else ""),
        "small_model": settings.small_model or (provider.small_model if provider else ""),
        "soul_sha": hashlib.sha256(soul.encode("utf-8")).hexdigest()[:12],
        "retrieval_top_k": settings.retrieval_top_k,
        "history_turns": settings.history_turns,
        "graph_workflows": settings.graph_workflows,
    }
    encoded = json.dumps(identity, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return {"id": hashlib.sha256(encoded).hexdigest()[:12], **identity}
