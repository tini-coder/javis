# Feature Specification: Unified Memory System (Semantic, Episodic, Procedural & Consolidation)

**Feature Branch**: `feature/unified-memory-system`

**Created**: 2026-09-08

**Status**: Draft

**Input**: User description: "Unified multi-tier memory system for tini-agent including FTS5 semantic search, episodic chat history, procedural skill loading, and periodic memory consolidation"

## User Scenarios & Testing *(mandatory)*

### User Story 1 - Semantic Memory Retrieval via FTS5 & Vector Stores (Priority: P1)

As a user interacting with tini-agent, I want the agent to retrieve relevant historical facts and preference memories (via FTS5 full-text search or configured backends like Mem0/Zep/LangMem/Supabase) so that the agent maintains context across sessions without repeating questions.

**Why this priority**: Core long-term recall is essential for personal assistant continuity.

**Independent Test**: Can be tested by inserting a memory fact, querying with keywords or semantically related terms via `retrieval_gate.py`, and verifying accurate memory scoring and retrieval.

**Acceptance Scenarios**:

1. **Given** a stored user preference ("User prefers dark mode"), **When** the user asks a related question, **Then** the semantic memory engine returns the relevant memory snippet with appropriate relevance score.
2. **Given** multiple memory entries, **When** `retrieval_gate` evaluates a prompt, **Then** only relevant memory entries above threshold are injected into working context.

---

### User Story 2 - Automated Memory Consolidation (Priority: P2)

As a system, I want to automatically summarize and consolidate episodic conversation logs every N turns so that context windows stay compact while extracting critical facts into long-term semantic memory.

**Why this priority**: Prevents context overflow, reduces token costs, and continuously enriches semantic memory from raw chat turns.

**Independent Test**: Can be tested by executing N conversation turns, triggering `consolidation.py`, and verifying that episodic turns are summarized and new semantic entities/facts are written.

**Acceptance Scenarios**:

1. **Given** N completed dialogue exchanges, **When** the turn threshold is reached, **Then** `consolidation.py` generates a concise summary and extracts new key facts.
2. **Given** consolidated facts, **When** saved to SQLite/FTS5, **Then** redundant raw history turns are safely pruned or archived.

---

### User Story 3 - Procedural Memory & Declarative Skill Loading (Priority: P3)

As a developer, I want the agent to dynamically load and register procedural skills (`SKILL.md` files) into working context so that the agent can execute structured procedures without hardcoding new Python tools.

**Why this priority**: Supports the Footprint Ladder principle (Skill > Code), enabling declarative capability additions.

**Independent Test**: Can be tested by placing a valid `SKILL.md` file in the skills directory, running `procedural/loader.py`, and verifying the skill prompt is available to the agent loop.

**Acceptance Scenarios**:

1. **Given** a valid `SKILL.md` file in `.agents/skills/` or `skills/`, **When** the session starts, **Then** `loader.py` parses and registers the skill description into system context.
2. **Given** an invalid or corrupted skill file, **When** loaded, **Then** the loader logs a warning and skips the file without crashing the session.

---

### Edge Cases

- What happens when semantic search returns zero matching results? (System MUST fall back gracefully to raw recent chat history without error).
- How does memory handle conflicting user statements over time? (Consolidation MUST update or supersede older conflicting semantic entries).
- What happens if the SQLite FTS5 database file (`.tini/state.db`) is locked by another process? (System MUST retry with exponential backoff before reporting a database lock error).

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: System MUST maintain semantic memory using SQLite FTS5 as the local-first default backend.
- **FR-002**: System MUST support pluggable semantic store adapters (Mem0, Zep, LangMem, Supabase, Notion).
- **FR-003**: System MUST execute a retrieval gate filter on user prompts before every agent turn.
- **FR-004**: System MUST consolidate raw episodic conversation turns into semantic summaries every N exchanges.
- **FR-005**: System MUST discover, parse, and load procedural skills (`SKILL.md` files) at session initialization.
- **FR-006**: System MUST isolate runtime memory database files within the gitignored `.tini/` directory.

### Key Entities

- **Semantic Memory Record**: Individual fact or preference item (id, content, metadata, score, created_at).
- **Episodic Turn**: Raw user/assistant conversation pair (session_id, role, content, timestamp).
- **Procedural Skill**: Declarative skill definition parsed from `SKILL.md` (name, description, prompt_instructions, parameters).
- **Consolidation Job**: Audit record of consolidation runs (last_consolidated_turn, summary_text, facts_extracted_count).

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: FTS5 semantic memory retrieval returns matching records in under 50ms.
- **SC-002**: Retrieval gate filters out >80% of irrelevant long-term memories to minimize prompt context bloat.
- **SC-003**: Consolidation processes 20 turns of chat history in under 3 seconds.
- **SC-004**: 100% of valid `SKILL.md` files in designated directories are successfully loaded on startup.

## Assumptions

- SQLite with FTS5 extension enabled is available in standard Python environment.
- External memory backends (Mem0, Zep, Supabase) require user-configured API credentials; default is local SQLite.
