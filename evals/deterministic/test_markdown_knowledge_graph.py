"""DETERMINISTIC EVAL — Markdown Knowledge Graph extraction & path resolution (Spec 030)."""

from __future__ import annotations

import json
import pathlib
import shutil
import subprocess

import pytest

STATIC_JS = pathlib.Path(__file__).resolve().parents[2] / "tini" / "ops" / "static" / "js"
MARKDOWN_GRAPH_JS = STATIC_JS / "markdown_graph.js"


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_markdown_link_extraction_and_resolution():
    """Verify that extractMarkdownLinks strips code blocks, extracts wiki-links and md-links,
    and resolveMarkdownLink handles relative and basename matches."""
    node_script = f"""
    const fs = require('fs');
    const vm = require('vm');
    const code = fs.readFileSync('{MARKDOWN_GRAPH_JS.as_posix()}', 'utf8');
    const sandbox = {{
      console: console,
      setTimeout: () => 0,   // markdown_graph.js schedules a folder restore on load
      Set: Set,
      Map: Map,
      Object: Object,
      Array: Array,
      String: String,
      Math: Math,
      RegExp: RegExp,
    }};
    vm.createContext(sandbox);
    vm.runInContext(code, sandbox);

    // 1. Link Extraction
    const content = `
# Title
Here is a [[Target Note]] and another [[Folder/Sub Note|alias]] and [[Heading Note#Section]].
Standard markdown link: [architecture guide](./docs/arch.md).
Another relative: [parent guide](../parent.md).
External link to ignore: [Google](https://google.com) and [Email](mailto:test@example.com).
Image to ignore: ![diagram](./image.png).
Anchor to ignore: [internal section](#overview).

\\`\\`\\`markdown
Code block with [[Ignored Link]] should not be matched.
\\`\\`\\`

Inline code \\`[[Also Ignored]]\\` should not be matched.
    `;

    const extracted = sandbox.extractMarkdownLinks(content);

    // 2. Path Resolution
    const allPaths = [
      'index.md',
      'Target Note.md',
      'Folder/Sub Note.md',
      'Heading Note.md',
      'docs/arch.md',
      'parent.md'
    ];
    const pathIndex = sandbox.buildMarkdownPathIndex(allPaths);

    const resolved = extracted.map(item => ({{
      raw: item.raw,
      target: item.target,
      kind: item.kind,
      resolved: sandbox.resolveMarkdownLink(item.target, 'index.md', pathIndex, item.kind)
    }}));

    process.stdout.write(JSON.stringify({{ extracted, resolved }}));
    """

    res = subprocess.run(
        [shutil.which("node"), "-e", node_script],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert res.returncode == 0, f"Node script failed: {res.stderr}"

    data = json.loads(res.stdout)
    extracted = data["extracted"]
    resolved = data["resolved"]

    # Test extraction
    targets = [x["target"] for x in extracted]
    assert "Target Note" in targets
    assert "Folder/Sub Note" in targets
    assert "Heading Note" in targets
    assert "./docs/arch.md" in targets
    assert "../parent.md" in targets
    assert "Ignored Link" not in targets
    assert "Also Ignored" not in targets
    assert "https://google.com" not in targets

    # Test resolution
    resolved_map = {r["target"]: r["resolved"] for r in resolved}
    assert resolved_map["Target Note"] == "Target Note.md"
    assert resolved_map["Folder/Sub Note"] == "Folder/Sub Note.md"
    assert resolved_map["Heading Note"] == "Heading Note.md"
    assert resolved_map["./docs/arch.md"] == "docs/arch.md"
    assert resolved_map["../parent.md"] == "parent.md"


@pytest.mark.skipif(not shutil.which("node"), reason="node not installed")
def test_vault_graph_model_builder():
    """Verify buildVaultGraphModel builds nodes with in/out degree and edges correctly."""
    node_script = f"""
    const fs = require('fs');
    const vm = require('vm');
    const code = fs.readFileSync('{MARKDOWN_GRAPH_JS.as_posix()}', 'utf8');
    const sandbox = {{
      console: console,
      setTimeout: () => 0,   // markdown_graph.js schedules a folder restore on load
      Set: Set,
      Map: Map,
      Object: Object,
      Array: Array,
      String: String,
      Math: Math,
      RegExp: RegExp,
    }};
    vm.createContext(sandbox);
    vm.runInContext(code, sandbox);

    const files = [
      {{ path: 'A.md', name: 'A.md', content: 'Links to [[B]] and [[C]]' }},
      {{ path: 'B.md', name: 'B.md', content: 'Links to [[C]]' }},
      {{ path: 'C.md', name: 'C.md', content: 'Orphan note in terms of outbound' }}
    ];

    const model = sandbox.buildVaultGraphModel(files);
    process.stdout.write(JSON.stringify(model));
    """

    res = subprocess.run(
        [shutil.which("node"), "-e", node_script],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert res.returncode == 0, f"Node script failed: {res.stderr}"

    model = json.loads(res.stdout)
    assert model["count"] == 3
    assert model["linkCount"] == 3  # A->B, A->C, B->C

    nodes_by_id = {n["id"]: n for n in model["nodes"]}
    assert nodes_by_id["A.md"]["outbound"] == ["B.md", "C.md"]
    assert nodes_by_id["A.md"]["inbound"] == []
    assert nodes_by_id["C.md"]["inbound"] == ["A.md", "B.md"]
    assert nodes_by_id["C.md"]["outbound"] == []
