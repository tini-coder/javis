# Research: Knowledge Source Brain

## Decision 1: Add a dedicated knowledge-source layer beside semantic facts

- **Decision**: Store user-managed knowledge sources and their revisions as distinct entities from the existing semantic `facts` records. Feed searchable source passages into the existing memory retrieval path.
- **Rationale**: Facts are distilled claims with simple CRUD semantics. Knowledge sources need lifecycle status, origin metadata, version history, preparation failures, and answer provenance. Reusing the facts table would erase those distinctions and make source citations unreliable.
- **Alternatives considered**:
  - Reuse `facts` as the source store: rejected because a fact cannot represent a source document, source version, preparation state, or supporting passage safely.
  - Replace the current memory system: rejected because the feature should extend the existing Harness/Loop/Memory architecture and preserve current fact and episodic behavior.

## Decision 2: Research SQLite as the v1 storage boundary

- **Decision**: Phase 0 will validate the repository's local SQLite/FTS5 approach for source metadata and searchable passages as the v1 source of truth, while keeping storage behind a replaceable knowledge-store boundary.
- **Rationale**: The project constitution requires local-first behavior, minimal default dependencies, readable code, and isolated runtime state. The current semantic store already provides Unicode-aware query normalization and deterministic local search behavior. A replaceable boundary lets later versions add another local or hosted backend without changing source-management, retrieval, or citation contracts.
- **Alternatives considered**:
  - Require an external vector database: rejected because it would add a default dependency and make the core feature unavailable offline.
  - Commit permanently to one storage backend: rejected because future source volume, sharing, or retrieval requirements may justify another backend.
  - Add a new hosted provider before validating the local path: rejected because provider adapters are optional expansion, not a prerequisite for the user workflow.

## Decision 3: Treat source preparation as an explicit lifecycle

- **Decision**: A source moves through `PENDING`, `READY`, `FAILED`, `DISABLED`, and `REMOVED` states. Preparation is retryable and must be idempotent for a source version.
- **Rationale**: The UI and retrieval path need to distinguish content that is saved from content that is actually usable. Explicit status prevents failed or disabled sources from silently influencing answers.
- **Alternatives considered**:
  - Make every save immediately searchable: rejected because document parsing or refresh can fail and would leave the UI claiming knowledge is ready when it is not.
  - Delete failed sources automatically: rejected because users need a visible reason and a retry path.

## Decision 4: Preserve immutable source versions for citations

- **Decision**: Every successful source update creates a new source version; citations point to the source version and passage used for an answer.
- **Rationale**: Editing or disabling a source must not make historical answer provenance unreadable. Immutable versions let the app explain what it used at answer time.
- **Alternatives considered**:
  - Cite only the current source: rejected because later edits would rewrite the meaning of old answers.
  - Store only a citation string in chat history: rejected because it cannot reliably reproduce the supporting source passage.

## Decision 5: Integrate retrieval after the existing retrieval gate

- **Decision**: Keep the existing gate as the decision point for whether durable context is needed, then search available knowledge sources alongside semantic facts and episodic memory when retrieval is enabled.
- **Rationale**: This preserves the current cost and privacy behavior while making the new source layer part of the same working-memory assembly. The feature does not create a second agent loop or bypass existing fail-open behavior.
- **Alternatives considered**:
  - Search knowledge sources on every message: rejected because it increases latency and context noise, contrary to the current retrieval-gate design.
  - Add a separate knowledge agent: rejected because it would duplicate the loop and make source retrieval harder to observe and test.

## Decision 6: Use current dashboard permissions

- **Decision**: Read operations use the existing `memory.read` permission and source mutations use `memory.write`.
- **Rationale**: The repository already has a permission model for memory and a dashboard route guard. Reusing it avoids introducing a parallel authorization vocabulary.
- **Alternatives considered**:
  - Add separate `knowledge.read` and `knowledge.write` permissions immediately: deferred because it increases role migration and UI complexity without a current security boundary beyond memory access.

## Decision 7: Bound version 1 source inputs

- **Decision**: Version 1 supports user-supplied text and document-like sources with explicit origin metadata. Arbitrary web crawling and autonomous source discovery remain out of scope.
- **Rationale**: This delivers the core knowledge workflow while keeping ingestion deterministic, privacy-preserving, and testable. External crawling has separate authentication, freshness, and safety concerns.
- **Alternatives considered**:
  - Include web-wide crawling in the first release: rejected because it expands scope beyond source management and makes provenance/failure behavior substantially harder to guarantee.
