"""The small Settings surface left after Connections owns integrations.

Provider credentials, models, memory backends, search and gateways are managed
by :mod:`tini.integrations`. This module retains the Experimental and
Graph-workflows toggles and the model pin action; catalog remains the sole
owner of pin persistence.
"""

from __future__ import annotations

import shutil
import threading
from pathlib import Path

from tini.config import load_settings
from tini.loop.models import PROVIDERS
from tini.ops import catalog

_settings_lock = threading.Lock()


def pin_action(payload: dict) -> dict:
    """Manage the curated model shortlist: pin / unpin / make-default."""
    action = payload.get("action")
    provider, model = payload.get("provider", ""), payload.get("model", "")
    if not provider or not model:
        return {"error": "provider and model required"}
    spec = f"{provider}:{model}"
    specs = [s for s in catalog.pinned_specs() if s != spec]
    if action == "pin":
        specs.append(spec)
    elif action == "default":
        # move to the front of its provider's group -> becomes that provider's default
        idx = next((i for i, s in enumerate(specs) if s.split(":", 1)[0] == provider), len(specs))
        specs.insert(idx, spec)
    elif action != "unpin":
        return {"error": f"unknown action {action}"}
    catalog.save_pinned(specs)
    return {"ok": True, **settings_info()}


def settings_info() -> dict:
    """Current provider/model + which keys are set — masked to last-4, never
    the full key. `pinned` is the user's curated model shortlist (the chat
    switcher shows exactly these, across providers)."""
    s = load_settings()
    # the curated shortlist, in order; the first pinned model per provider is
    # that provider's default (used when you switch providers).
    pinned, seen = [], set()
    for spec in catalog.pinned_specs():
        p, _, m = spec.partition(":")
        if m:
            pinned.append({"provider": p, "model": m, "default": p not in seen})
            seen.add(p)
    # Group by provider for display (so all of one lab's models sit together,
    # e.g. a late-added claude-fable-5 joins the other anthropic rows). A STABLE
    # sort by provider's first-appearance order keeps each provider's own order —
    # so its default (first pinned) stays on top and the 'default' flags above
    # still line up.
    prov_order: dict = {}
    for row in pinned:
        prov_order.setdefault(row["provider"], len(prov_order))
    pinned.sort(key=lambda row: prov_order[row["provider"]])
    # Resolve the model the same way the loop does. `tini/loop/models.py` fills a
    # blank TINI_MODEL from the provider's default at build time, so the agent is
    # always running SOMETHING — but this dict is what the nav pill and the Models
    # page render, and reporting "" made a fresh install display `anthropic ·`,
    # a trailing separator with no model name. The display must not claim less
    # than the agent actually has.
    prov = PROVIDERS.get(s.provider)
    return {
        "provider": s.provider,
        "model": s.model or (prov.model if prov else ""),
        "small_model": s.small_model or (prov.small_model if prov else ""),
        "base_url": s.base_url or "",
        "custom_key_set": bool(s.api_key),
        # Ids of providers the user disabled in the Models grid; the frontend
        # derives each card's status (unconfigured / configured / enabled) and
        # hides disabled providers from the chat switcher.
        "disabled_providers": sorted(s.disabled_providers),
        "pinned": pinned,
        "providers": [{"name": name} for name in PROVIDERS],
        # experimental tools (delegate_task -> pi). The ARENA can switch this on
        # per-race, but the chat agent reads it from the environment — so without
        # a toggle here, the sidebar chat could never delegate. See settings_save.
        "experimental": s.experimental,
        "pi_installed": bool(shutil.which("pi")),
        # graph workflows (triage-first turns) — same toggle contract as
        # experimental: the UI renders it, apply_settings writes it.
        "graph_workflows": s.graph_workflows,
        "jev_enabled": s.jev_enabled,
        "show_system": s.show_system,
        "show_arena": s.show_arena,
    }


def apply_settings(payload: dict) -> dict:
    """Save the remaining Settings concerns: experimental, graph-workflows,
    JEV, and sidebar section toggles.

    Connection fields and provider changes deliberately live in integrations.
    """
    import os

    from dotenv import find_dotenv, set_key

    if "episodic_store" in payload:
        return {"error": "episodic_store is managed in Connections"}
    if "jev_enabled" in payload:
        value = payload["jev_enabled"]
        if isinstance(value, bool):
            jev_value = "1" if value else ""
        else:
            text = str(value).strip().lower()
            if text in ("1", "true", "yes", "on"):
                jev_value = "1"
            elif text in ("", "0", "false", "no", "off"):
                jev_value = ""
            else:
                return {"error": "jev_enabled must be a boolean or on/off value"}
    else:
        jev_value = None

    toggles = (
        ("experimental", "TINI_EXPERIMENTAL"),
        ("graph_workflows", "TINI_GRAPH_WORKFLOWS"),
        ("jev_enabled", "TINI_JEV_ENABLED"),
        ("show_system", "TINI_SHOW_SYSTEM"),
        ("show_arena", "TINI_SHOW_ARENA"),
    )
    with _settings_lock:
        previous = load_settings()
        env_path = find_dotenv(usecwd=True) or ".env"
        env_file = Path(env_path)
        original_file = env_file.read_bytes() if env_file.exists() else None
        original_env = {env_name: os.environ.get(env_name) for _, env_name in toggles}
        rebuild_fields = {"experimental", "graph_workflows", "jev_enabled"}
        requires_rebuild = False

        try:
            for field, env_name in toggles:
                value = payload.get(field)
                if field == "jev_enabled":
                    value = jev_value
                if value is None:
                    continue
                value = value if field == "jev_enabled" else ("1" if str(value).strip() else "")
                set_key(env_path, env_name, value)
                os.environ[env_name] = value
                if field in rebuild_fields:
                    enabled = value == "1"
                    if enabled != getattr(previous, field):
                        requires_rebuild = True

            if requires_rebuild:
                from tini.ops import browser_agent

                if browser_agent.rebuild():
                    raise RuntimeError("rebuild failed")
        except Exception as exc:
            for env_name, value in original_env.items():
                if value is None:
                    os.environ.pop(env_name, None)
                else:
                    os.environ[env_name] = value
            rollback_error = None
            try:
                if original_file is None:
                    env_file.unlink(missing_ok=True)
                else:
                    env_file.write_bytes(original_file)
            except OSError as rollback_exc:
                rollback_error = rollback_exc
            if requires_rebuild:
                message = "Dashboard agent rebuild failed; the previous agent remains active."
            else:
                message = f"Settings could not be saved ({type(exc).__name__})."
            if rollback_error:
                message += (
                    f" The environment file could not be restored "
                    f"({type(rollback_error).__name__}); review {env_path}."
                )
            else:
                message += " Settings were rolled back."
            return {"error": message}
    return {"ok": True, **settings_info()}
