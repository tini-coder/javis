<!--
Sync Impact Report
- Version change: initial → 1.0.0
- List of modified principles: None (Initial adoption based on project architecture & conventions)
- Added sections: Core Principles, Technical & Architectural Constraints, Quality Gates & Workflow, Governance
- Removed sections: None
- Follow-up TODOs: None
-->

# tini-agent Constitution

## Core Principles

### I. Legibility & Four-Pillar Architecture
tini-agent is built upon four explicit, decoupled pillars: Harness, Loop, Memory, and Eval/LLM-Ops. Every feature and enhancement MUST keep each pillar legible on its own. Code MUST remain honest, clean, and accessible to newcomers. Complexity for its own sake is strictly forbidden; new scope is acceptable ONLY when self-contained, fully tested, and easily understandable.

### II. Gate Before Push & Deterministic Evals (NON-NEGOTIABLE)
Quality gate validation (`make gate`) is strictly non-negotiable. Deterministic unit/contract tests (`evals/deterministic/`, 0/1 pass/fail) and LLM judge evaluations (`evals/judge/`) MUST be kept isolated and never mixed. Whenever a bug or regression is identified, a corresponding regression test MUST be added to `evals/deterministic/`. All PRs must pass `make gate` prior to merging.

### III. Footprint Ladder & Edge-Driven Capability
To preserve a minimal, maintainable core, capability MUST live at the edges. When adding new features, developers MUST evaluate the Footprint Ladder in strict sequence:
1. Extend existing codebase (if directly applicable).
2. Create a declarative skill (`SKILL.md`, zero Python).
3. Create a CLI utility + README documentation.
4. Add a tool behind an optional extra (e.g., `[voice]`, `[telegram]`).
5. Build a gateway component (single file, text in/out protocol).
6. Create a core tool ONLY as a last resort.
Core dependencies MUST remain minimal (stdlib + core LLM provider SDKs).

### IV. Local-First & Data Protection
tini-agent prioritizes user privacy and local control. All runtime state (SQLite databases, session histories, trace logs, outbox files) MUST reside within `.tini/` and remain strictly gitignored. Scripts and operations MUST NEVER wipe runtime data without explicit, per-run confirmation (`--yes` prompt). User privacy and data preservation are paramount.

### V. Protected Main Branch & PR-Based Shipping
Direct commits or pushes to `main` are strictly forbidden (`main` is a protected branch with green CI gates enforced). All changes MUST be delivered through topic branches and pull requests. Commit messages MUST focus strictly on code changes (what changed and concise rationale) under 70 characters for subject lines, avoiding conversational narratives. Every logical milestone MUST be committed and shipped cleanly.

### VI. Example Isolation
Material under `examples/` serves strictly as standalone teaching material, not production application code. Core codebase components (`tini/`) MUST NEVER import from `examples/`. Examples MUST NOT introduce new default dependencies into the core framework and MUST NEVER cause CI quality gates (`make gate`) to fail.

## Technical & Architectural Constraints

- **Language & Environment**: Python 3.10+ managed via `uv`. Standard library is preferred over third-party dependencies.
- **Provider Neutrality**: LLM provider integrations (Anthropic, OpenAI, Gemini, DeepSeek, OpenRouter, etc.) MUST be framed neutrally without bias or arbitrary ranking.
- **UI Surface Standards**: Emojis are strictly prohibited in all user interface surfaces, including CLI output, logs, web dashboard, and project documentation prose.
- **Gateway Protocol**: Gateways (CLI, Voice, Telegram, webhooks) MUST act solely as text translators, passing clean string payloads into the runtime loop.

## Quality Gates & Workflow

1. **Pre-PR Verification**: Developer MUST execute `make gate` locally to verify deterministic test suites and linting standards.
2. **Pull Request Validation**: Every change MUST target a feature branch and submit a GitHub PR. CI workflow (`skills-and-evals`) MUST pass green before merge authorization.
3. **Squash & Merge Policy**: PRs are merged via squash commits to maintain a linear, clean commit history on `main`.

## Governance

- **Supremacy**: This Constitution supersedes all conflicting informal guidelines or ad-hoc conventions.
- **Amendments**: Amendments require a formal pull request modifying `.specify/memory/constitution.md`, documenting rationale, and updating semantic version numbers.
- **Versioning Policy**:
  - `MAJOR`: Fundamental redefinition or removal of core principles or governance policies.
  - `MINOR`: Addition of new principles, structural sections, or material expanded guidelines.
  - `PATCH`: Non-semantic formatting, typo fixes, or wording clarifications.
- **Compliance**: All PR code reviews MUST verify adherence to principles defined in this Constitution.

**Version**: 1.0.0 | **Ratified**: 2026-09-08 | **Last Amended**: 2026-09-08
