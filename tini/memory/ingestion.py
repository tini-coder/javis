from __future__ import annotations

import re
from pathlib import Path
import sqlite3

from tini.memory.knowledge.models import validate_source_input
from tini.memory.knowledge.preparation import prepare_source
from tini.memory.knowledge.store import KnowledgeStore
from tini.memory.semantic.store import SqliteFactStore


class IngestionService:
    """Normalize incoming knowledge and distill it into semantic memory."""

    def __init__(self, conn: sqlite3.Connection):
        self.conn = conn
        self.store = KnowledgeStore(conn)

    @staticmethod
    def _sentence_split(text: str) -> list[str]:
        cleaned = re.sub(r"\s+", " ", text).strip()
        if not cleaned:
            return []
        return [part.strip() for part in re.split(r"(?<=[.!?])\s+", cleaned) if part.strip()]

    @staticmethod
    def _extract_subject_and_fact(sentence: str, fallback_title: str = "general") -> tuple[str, str]:
        normalized = sentence.strip().rstrip(".?!")
        if not normalized:
            return fallback_title, ""

        lowered = normalized.lower()
        patterns = [
            " is ", " are ", " was ", " were ", " has ", " have ", " prefers ",
            " include ", " includes ", " contains ", " needs ", " uses ", " will ",
            " can ", " should ", " must ", " believes ", " plans ", " expects ",
        ]

        subject = None
        for pattern in patterns:
            if pattern in lowered:
                subject = normalized.split(pattern, 1)[0].strip()
                break

        if subject is None:
            subject = fallback_title.strip() or "general"

        subject = re.sub(r"^(the|a|an)\s+", "", subject, flags=re.IGNORECASE)
        subject = re.sub(r"\s+", " ", subject).strip()
        if not subject:
            subject = fallback_title.strip() or "general"

        return subject, normalized

    def extract_facts(self, content: str, fallback_title: str = "general") -> list[tuple[str, str]]:
        facts: list[tuple[str, str]] = []
        for sentence in self._sentence_split(content):
            subject, fact_text = self._extract_subject_and_fact(sentence, fallback_title)
            if fact_text:
                facts.append((subject, fact_text))
        return facts

    def distill_existing_source(
        self,
        source_id: str,
        title: str | None = None,
        content: str | None = None,
        source_version_id: str | None = None,
    ) -> list[dict]:
        source = self.store.get_source(source_id)
        if source is None:
            raise ValueError(f"source not found: {source_id}")

        text = content if content is not None else source.get("content") or ""
        if not text.strip():
            return []

        version_id = source_version_id or source.get("current_version_id")
        semantic = SqliteFactStore(self.conn)
        fact_rows: list[dict] = []
        for subject, fact_text in self.extract_facts(text, fallback_title=title or source.get("title") or "general"):
            semantic.add(
                subject,
                fact_text,
                source="knowledge_ingest",
                source_id=source["id"],
                source_version_id=version_id,
            )
            fact_rows.append({
                "subject": subject,
                "content": fact_text,
                "source_id": source["id"],
                "source_version_id": version_id,
            })
        return fact_rows

    def ingest_text(
        self,
        title: str,
        content: str,
        origin: str = "",
        group_id: str | None = None,
        created_by: int | None = None,
        expires_at: str | None = None,
        source_provider: str = "upload",
    ) -> dict:
        clean = validate_source_input({
            "title": title,
            "source_type": "text",
            "content": content,
            "origin": origin,
        })

        source = self.store.create_source(
            title=clean["title"],
            source_type="text",
            content=clean["content"],
            origin=clean["origin"],
            group_id=group_id,
            created_by=created_by,
            expires_at=expires_at,
            source_provider=source_provider,
        )

        prepare_source(self.conn, source["id"])
        source = self.store.get_source(source["id"])
        fact_rows = self.distill_existing_source(
            source["id"],
            title=source["title"],
            content=clean["content"],
            source_version_id=source["current_version_id"],
        )

        stored = self.store.get_source(source["id"])
        return {
            "source": stored,
            "facts": [{"subject": item["subject"], "content": item["content"]} for item in fact_rows],
            "fact_rows": fact_rows,
        }

    def ingest_file(
        self,
        path: str | Path,
        origin: str = "",
        group_id: str | None = None,
        created_by: int | None = None,
        expires_at: str | None = None,
        source_provider: str = "upload",
    ) -> dict:
        file_path = Path(path)
        if not file_path.exists():
            raise FileNotFoundError(f"knowledge source not found: {file_path}")

        text = file_path.read_text(encoding="utf-8")
        return self.ingest_text(
            title=file_path.name,
            content=text,
            origin=origin,
            group_id=group_id,
            created_by=created_by,
            expires_at=expires_at,
            source_provider=source_provider,
        )
