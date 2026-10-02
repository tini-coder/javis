"""DETERMINISTIC EVAL — an MCP server's "tools" allowlist trims the prompt.

Live bug: Linear's MCP server registered 68 tools (~20k input tokens), so even
"1+1" sent a 35k-token prompt and took seconds longer than it needed to.
"""

from tini.tools.mcp_client import filter_tools

METAS = [{"name": "save_issue"}, {"name": "list_issues"}, {"name": "merge_diff"}]


def test_no_allowlist_keeps_every_tool():
    assert filter_tools(METAS, None) == METAS


def test_allowlist_keeps_only_named_tools():
    kept = filter_tools(METAS, {"save_issue", "list_issues"})
    assert [m["name"] for m in kept] == ["save_issue", "list_issues"]


def test_unknown_allowlisted_name_is_reported(capsys):
    filter_tools(METAS, {"save_issue", "no_such_tool"})
    assert "no_such_tool" in capsys.readouterr().out
