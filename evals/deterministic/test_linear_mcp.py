"""Deterministic contract tests for the optional Linear MCP connection."""

from __future__ import annotations

import json
from pathlib import Path

from tini.runtime.session import DEFAULT_SOUL

ROOT = Path(__file__).parents[2]


def _config(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_linear_example_uses_mcp_remote_without_credentials():
    config = _config(ROOT / "examples" / "linear.mcp.json")
    server = config["servers"][0]

    assert server["name"] == "linear"
    assert server["command"] == "npx"
    assert server["args"] == ["-y", "mcp-remote", "https://mcp.linear.app/mcp"]
    assert "env" not in server
    assert "token" not in json.dumps(server).lower()
    assert "api_key" not in json.dumps(server).lower()


def test_local_mcp_config_preserves_demo_and_adds_linear():
    config = _config(ROOT / ".tini" / "mcp.json")
    servers = {server["name"]: server for server in config["servers"]}

    assert "demo" in servers
    assert servers["linear"]["command"] == "npx"
    assert servers["linear"]["args"][-1] == "https://mcp.linear.app/mcp"


def test_default_prompt_requires_confirmation_before_linear_writes():
    prompt = DEFAULT_SOUL.lower()

    assert "external write tools" in prompt
    assert "explicitly confirms" in prompt


def test_default_prompt_routes_ambiguous_project_tasks_to_memory():
    prompt = DEFAULT_SOUL.lower()

    assert "explicitly names linear, a task" in prompt
    assert "save_note under that project" in prompt.replace("\n", " ")
    assert "after confirmation" in prompt