from __future__ import annotations

import sqlite3
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from tini.db import connect
from tini.memory.knowledge.models import (
    SourceStatus,
    SourceValidationError,
    can_transition,
    validate_source_input,
)
from tini.memory.knowledge.preparation import prepare_source
from tini.memory.knowledge.search import search_sources
from tini.memory.knowledge.service import change_source_status
from tini.memory.knowledge.store import KnowledgeStore
from tini.memory.knowledge.upload import parse_source_upload
from tini.memory.knowledge import google_drive
from tini.memory import Memory
from tini.ops import auth


@pytest.fixture
def knowledge_db(tmp_path: Path) -> sqlite3.Connection:
    return connect(tmp_path)


def test_source_input_requires_title_and_content():
    with pytest.raises(SourceValidationError):
        validate_source_input({"title": "", "source_type": "text", "content": "body"})
    with pytest.raises(SourceValidationError):
        validate_source_input({"title": "Guide", "source_type": "text", "content": ""})


def test_source_lifecycle_transitions_are_guarded():
    assert can_transition(SourceStatus.PENDING, SourceStatus.READY)
    assert can_transition(SourceStatus.FAILED, SourceStatus.PENDING)
    assert can_transition(SourceStatus.READY, SourceStatus.DISABLED)
    assert not can_transition(SourceStatus.REMOVED, SourceStatus.READY)


def test_source_and_group_crud(knowledge_db: sqlite3.Connection):
    store = KnowledgeStore(knowledge_db)
    group = store.create_group("Product", "Product knowledge")
    source = store.create_source(
        title="Product guide",
        source_type="text",
        content="Refunds are available within thirty days.",
        origin="internal",
        group_id=group["id"],
        created_by=1,
    )

    assert source["status"] == SourceStatus.PENDING.value
    assert store.get_source(source["id"])["title"] == "Product guide"
    assert store.list_sources()[0]["group_id"] == group["id"]

    updated = store.update_source(source["id"], {"title": "Updated product guide"})
    assert updated["title"] == "Updated product guide"
    with pytest.raises(ValueError, match="group must be empty"):
        store.delete_group(group["id"])
    store.update_source(source["id"], {"group_id": None})
    assert store.delete_group(group["id"])
    assert store.get_source(source["id"])["group_id"] is None


def test_unknown_source_returns_none(knowledge_db: sqlite3.Connection):
    assert KnowledgeStore(knowledge_db).get_source("missing") is None


def test_preparation_creates_ready_passages_and_search_results(knowledge_db: sqlite3.Connection):
    store = KnowledgeStore(knowledge_db)
    source = store.create_source(
        title="Refund policy",
        source_type="text",
        content="Refunds are available within thirty days.\n\nContact support for help.",
    )

    result = prepare_source(knowledge_db, source["id"])

    assert result["status"] == SourceStatus.READY.value
    matches = search_sources(knowledge_db, "refunds thirty days")
    assert matches[0]["source_id"] == source["id"]
    assert "thirty days" in matches[0]["passage_text"]


def test_source_update_creates_pending_version(knowledge_db: sqlite3.Connection):
    store = KnowledgeStore(knowledge_db)
    source = store.create_source("Guide", "text", "Version one")
    prepare_source(knowledge_db, source["id"])

    updated = store.update_source(source["id"], {"content": "Version two"})

    assert updated["status"] == SourceStatus.PENDING.value
    assert updated["version_number"] == 2
    assert updated["pending_version_number"] == 2
    assert search_sources(knowledge_db, "Version two") == []


def test_disabled_source_is_excluded_from_search(knowledge_db: sqlite3.Connection):
    store = KnowledgeStore(knowledge_db)
    source = store.create_source("Internal note", "text", "Private launch detail")
    prepare_source(knowledge_db, source["id"])

    change_source_status(knowledge_db, source["id"], SourceStatus.DISABLED)

    assert search_sources(knowledge_db, "launch detail") == []


def test_memory_retrieval_includes_ready_knowledge(monkeypatch, knowledge_db: sqlite3.Connection):
    store = KnowledgeStore(knowledge_db)
    source = store.create_source("Handbook", "text", "The launch window is Friday.")
    prepare_source(knowledge_db, source["id"])

    memory = Memory.__new__(Memory)
    memory.conn = knowledge_db
    memory.settings = type("Settings", (), {"small_model": "small", "retrieval_top_k": 4,
                                       "jev_enabled": False})()
    memory.client = object()
    memory.facts = type("Facts", (), {"search": lambda self, query, top_k: []})()
    memory.episodes = type("Episodes", (), {"search": lambda self, query, top_k: []})()
    monkeypatch.setattr(
        "tini.memory.retrieval_gate.should_retrieve",
        lambda client, model, message, **_: (True, message, "knowledge test"),
    )

    result = memory.gated_retrieve("When is the launch window?")

    assert "The launch window is Friday." in result
    assert source["id"] in result


def test_memory_log_chat_persists_knowledge_citations(knowledge_db: sqlite3.Connection):
    store = KnowledgeStore(knowledge_db)
    source = store.create_source("Handbook", "text", "The launch window is Friday.")
    prepare_source(knowledge_db, source["id"])
    citation = search_sources(knowledge_db, "launch window")[0]

    memory = Memory.__new__(Memory)
    memory.conn = knowledge_db
    memory.log_chat("When is launch?", "Friday", meta={"knowledge_citations": [citation]})

    row = knowledge_db.execute("SELECT source_id, source_version_id, passage_text FROM knowledge_citations").fetchone()
    assert tuple(row) == (source["id"], citation["source_version_id"], citation["passage_text"])


def test_failed_preparation_is_recorded_and_retryable(monkeypatch, knowledge_db: sqlite3.Connection):
    store = KnowledgeStore(knowledge_db)
    source = store.create_source("Broken", "text", "Retry me")
    with monkeypatch.context() as failure_patch:
        failure_patch.setattr(
            "tini.memory.knowledge.preparation.split_content",
            lambda content: (_ for _ in ()).throw(ValueError("bad input")),
        )
        with pytest.raises(ValueError, match="bad input"):
            prepare_source(knowledge_db, source["id"])
    assert store.get_source(source["id"])["status"] == SourceStatus.FAILED.value
    assert store.list_preparation_runs(source["id"])[0]["status"] == "FAILED"
    retried = change_source_status(knowledge_db, source["id"], SourceStatus.PENDING)
    assert retried["status"] == SourceStatus.READY.value


def test_no_match_and_paged_source_search_are_empty_or_bounded(knowledge_db: sqlite3.Connection):
    store = KnowledgeStore(knowledge_db)
    for index in range(3):
        store.create_source(f"Guide {index}", "text", f"Unique phrase {index}")
    assert search_sources(knowledge_db, "phrase not present") == []
    assert len(store.list_sources(limit=2)) == 2


def test_dashboard_knowledge_views_keep_table_and_map_renderers():
    static_views = Path(__file__).parents[2] / "tini" / "ops" / "static" / "js" / "views.js"
    source = static_views.read_text(encoding="utf-8")

    assert 'let knowledgeViewMode = "map";' in source
    assert "function renderKnowledgeTable(filtered)" in source
    assert "function renderKnowledgeMap(filtered)" in source
    assert "function setKnowledgeViewMode(mode)" in source
    assert source.count('class="knowledge-view-button ') == 2
    assert 'groupNames.get(groupId) || "Ungrouped"' in source
    assert 'knowledgeViewMode === "map" ? renderKnowledgeMap(filtered) : renderKnowledgeTable(filtered)' in source
    assert 'Manage Group' in source
    assert "function openKnowledgeGroupsModal()" in source
    assert 'group.source_count || 0' in source
    assert 'Move all documents out of this group first' in source
    assert "function saveKnowledgeSource()" in source
    assert "function removeKnowledgeSource()" in source
    assert "function googleDriveFileId(value)" in source
    assert "function importKnowledgeFromDrive()" in source
    assert "knowledge-source-add-group" in source
    assert "knowledge-button-drive-icon" in source
    assert 'class="knowledge-modal-tabs knowledge-source-add-group"' in source
    assert 'onclick="openKnowledgeUploadModal()">Add source</button>' in source
    assert 'src="/static/logos/connections/google_drive.svg"' in source
    assert 'fetch("/api/knowledge/drive/sync"' in source
    assert 'file_id: fileId' in source
    assert 'group_id: groupInput && groupInput.value ? groupInput.value : null' in source
    assert 'expires_at: expiresInput && expiresInput.value ? expiresInput.value : null' in source
    assert "knowledge-edit-content" in source
    assert "knowledge-source-modal" in source
    assert 'id="knowledge-edit-group"' in source
    assert 'id="knowledge-edit-expires"' in source


def test_ingestion_service_creates_source_and_distills_facts(knowledge_db: sqlite3.Connection):
    from tini.memory.ingestion import IngestionService

    service = IngestionService(knowledge_db)
    result = service.ingest_text(
        title="Launch brief",
        content="The launch window is Friday. The team prefers morning reviews.",
        origin="internal",
    )

    assert result["source"]["title"] == "Launch brief"
    assert result["source"]["status"] == "READY"
    assert result["facts"]
    assert knowledge_db.execute("SELECT COUNT(*) FROM knowledge_sources").fetchone()[0] == 1

    remembered = knowledge_db.execute(
        "SELECT subject, content FROM facts ORDER BY id"
    ).fetchall()
    assert any("launch window" in row[1].lower() for row in remembered)
    assert any("prefers" in row[1].lower() for row in remembered)


def test_ingestion_service_tracks_source_provenance_and_ingests_files(knowledge_db: sqlite3.Connection, tmp_path: Path):
    from tini.memory.ingestion import IngestionService

    service = IngestionService(knowledge_db)
    source_file = tmp_path / "brief.txt"
    source_file.write_text("The launch is next week. The sales team prefers Monday follow-ups.", encoding="utf-8")

    result = service.ingest_file(source_file, origin="internal")

    assert result["source"]["title"] == "brief.txt"
    assert result["fact_rows"][0]["source_id"] == result["source"]["id"]
    assert result["fact_rows"][0]["source_version_id"] == result["source"]["current_version_id"]

    provenance = knowledge_db.execute(
        "SELECT source_id, source_version_id, COUNT(*) FROM facts GROUP BY source_id, source_version_id"
    ).fetchall()
    assert provenance
    assert all(row[0] == result["source"]["id"] for row in provenance)


def test_sequence_builder_is_nested_under_knowledge_without_crm_tabs():
    root = Path(__file__).parents[2] / "tini" / "ops" / "static"
    views = (root / "js" / "views.js").read_text(encoding="utf-8")
    main = (root / "js" / "main.js").read_text(encoding="utf-8")
    index = (root / "index.html").read_text(encoding="utf-8")
    # The sidebar no longer lists Sequence (the nav was reorganised around Workflows); the
    # route itself must keep working for bookmarks and links.
    assert 'href="#crm/workflows"' in index
    assert 'href="#crm/knowledge/sequence"' not in index
    assert 'let subRaw = routeParts.join("/");' in main
    assert 'activeSub === "knowledge/sequence"' in views
    assert "sequence-stop" not in views
    # The builder itself moved to workflows.js when workflows became server-side.
    workflows = (root / "js" / "workflows.js").read_text(encoding="utf-8")
    assert "function sequenceAddNode(type" in workflows
    assert "function sequenceDeleteNode(id)" in workflows
    assert "function sequenceDeleteEdge(from, to)" in workflows
    assert "Click to remove" in workflows


def test_dashboard_exposes_drive_sync_route():
    dashboard = Path(__file__).parents[2] / "tini" / "ops" / "dashboard.py"
    source = dashboard.read_text(encoding="utf-8")
    assert 'self.path == "/api/knowledge/drive/sync"' in source
    assert "file_id is required" in source


def test_role_group_grants_filter_sources_and_search_results(knowledge_db: sqlite3.Connection):
    store = KnowledgeStore(knowledge_db)
    allowed = store.create_group("Allowed")
    denied = store.create_group("Denied")
    allowed_source = store.create_source("Allowed guide", "text", "visible phrase", group_id=allowed["id"])
    denied_source = store.create_source("Denied guide", "text", "classified launch detail", group_id=denied["id"])
    prepare_source(knowledge_db, allowed_source["id"])
    prepare_source(knowledge_db, denied_source["id"])

    role = knowledge_db.execute("SELECT id FROM auth_roles WHERE name='Viewer'").fetchone()
    auth.save_role(knowledge_db, role[0], "Viewer", "Read-only", ["memory.read"], [allowed["id"]])
    user = {"role_id": role[0], "permissions": {"memory.read"}}
    visible = auth.visible_group_ids(knowledge_db, user)

    assert [source["id"] for source in store.list_sources(visible_group_ids=visible)] == [allowed_source["id"]]
    assert search_sources(knowledge_db, "visible phrase", visible_group_ids=visible)[0]["source_id"] == allowed_source["id"]
    assert search_sources(knowledge_db, "classified launch", visible_group_ids=visible) == []
    assert auth.visible_group_ids(knowledge_db, {"permissions": {"admin.roles"}}) is None


def test_expired_sources_are_not_searchable(knowledge_db: sqlite3.Connection):
    store = KnowledgeStore(knowledge_db)
    source = store.create_source(
        "Expired policy", "text", "obsolete policy detail",
        expires_at=(datetime.now() - timedelta(days=1)).isoformat(),
    )
    prepare_source(knowledge_db, source["id"])

    assert search_sources(knowledge_db, "obsolete policy") == []
    assert store.get_source(source["id"])["expires_at"] is not None


def test_failed_new_version_keeps_previous_ready_version(monkeypatch, knowledge_db: sqlite3.Connection):
    store = KnowledgeStore(knowledge_db)
    source = store.create_source("Versioned policy", "text", "original policy detail")
    prepare_source(knowledge_db, source["id"])
    original = search_sources(knowledge_db, "original policy")[0]
    store.update_source(source["id"], {"content": "classified replacement memorandum"})

    monkeypatch.setattr(
        "tini.memory.knowledge.preparation.split_content",
        lambda content: (_ for _ in ()).throw(ValueError("invalid replacement")),
    )
    with pytest.raises(ValueError, match="invalid replacement"):
        prepare_source(knowledge_db, source["id"])

    current = search_sources(knowledge_db, "original policy")
    assert current and current[0]["source_version_id"] == original["source_version_id"]
    assert search_sources(knowledge_db, "classified memorandum") == []


def test_google_drive_sync_is_idempotent_and_promotes_revisions(monkeypatch, knowledge_db: sqlite3.Connection):
    group = KnowledgeStore(knowledge_db).create_group("Drive docs")
    payload = {
        "title": "Drive handbook", "source_type": "text", "content": "drive original",
        "origin": "Drive handbook", "external_id": "drive-1",
        "external_url": "https://drive.google.com/open?id=drive-1",
        "external_mime_type": "text/plain", "external_modified_at": "2026-09-16T10:00:00Z",
        "external_revision_id": "1",
    }
    monkeypatch.setattr(google_drive, "fetch_file", lambda home, file_id: dict(payload))

    first = google_drive.sync_file(knowledge_db, Path("/tmp"), "drive-1", group_id=group["id"])
    same = google_drive.sync_file(knowledge_db, Path("/tmp"), "drive-1")
    assert same["id"] == first["id"]
    assert same["version_number"] == 1

    payload.update({"content": "drive revision two", "external_revision_id": "2"})
    updated = google_drive.sync_file(knowledge_db, Path("/tmp"), "drive-1")
    assert updated["id"] == first["id"]
    assert updated["status"] == SourceStatus.READY.value
    assert updated["version_number"] == 2
    assert updated["group_id"] == group["id"]
    assert search_sources(knowledge_db, "drive revision two")[0]["source_id"] == first["id"]


def test_google_drive_authorized_user_json_can_be_installed(tmp_path: Path):
    credential_file = tmp_path / "authorized-user.json"
    credential_file.write_text(
        '{"type":"authorized_user","client_id":"client","client_secret":"secret",'
        '"refresh_token":"refresh"}',
        encoding="utf-8",
    )

    target = google_drive.connect_from_file(tmp_path, credential_file)

    assert Path(target).name == "google-drive-token.json"
    assert '"refresh_token": "refresh"' in Path(target).read_text(encoding="utf-8")


def test_google_drive_rejects_client_only_json(tmp_path: Path):
    credential_file = tmp_path / "credentials.json"
    credential_file.write_text('{"installed":{"client_id":"client"}}', encoding="utf-8")

    with pytest.raises(RuntimeError, match="OAuth client config"):
        google_drive.connect_from_file(tmp_path, credential_file)


def test_google_drive_rejects_web_oauth_client_for_loopback_flow(tmp_path: Path, monkeypatch):
    # A developer's .env can point this at real credentials, which made the test run the live
    # OAuth consent flow (a browser window and a 60s wait) instead of the check under test.
    monkeypatch.delenv("GOOGLE_DRIVE_CREDENTIALS_FILE", raising=False)
    credential_file = tmp_path / "credentials.json"
    credential_file.write_text('{"web":{"client_id":"client"}}', encoding="utf-8")

    with pytest.raises(RuntimeError, match="Web application.*Desktop app"):
        google_drive.connect(tmp_path)


def test_upload_parser_accepts_utf8_txt_and_markdown():
    body = (
        b'--knowledge-test\r\nContent-Disposition: form-data; name="file"; filename="handbook.md"\r\n'
        b"Content-Type: text/markdown\r\n\r\n# Handbook\n\nHello\r\n--knowledge-test--\r\n"
    )

    result = parse_source_upload(
        {"Content-Type": "multipart/form-data; boundary=knowledge-test"},
        body,
    )

    assert result["title"] == "handbook"
    assert result["source_type"] == "markdown"
    assert "Hello" in result["content"]


def test_upload_parser_rejects_non_multipart_and_unsupported_files():
    with pytest.raises(SourceValidationError, match="uploaded as a file"):
        parse_source_upload({"Content-Type": "application/json"}, b"{}")

    body = (
        b'--knowledge-test\r\nContent-Disposition: form-data; name="file"; filename="manual.pdf"\r\n'
        b"Content-Type: application/pdf\r\n\r\nbinary\r\n--knowledge-test--\r\n"
    )
    with pytest.raises(SourceValidationError, match="only .txt and .md"):
        parse_source_upload(
            {"Content-Type": "multipart/form-data; boundary=knowledge-test"},
            body,
        )
