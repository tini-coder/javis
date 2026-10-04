# Research: Signal Discover Form Simplification

## Decision: Keep Vietnam as an implementation default

**Rationale**: `startSignalResearch()` already sends `region: "vietnam"`. Removing the visible selector can therefore simplify the form without changing the server contract or introducing a second source of truth.

**Alternatives considered**: Sending an empty region and relying on backend fallback would make the UI behavior less explicit and could change existing request semantics.

## Decision: Reuse the existing form and CSS hooks

**Rationale**: `.signal-run-form`, `.signal-source-dropdown`, and the existing input/button styles already own this surface. Small local changes preserve the dashboard's current visual language and reduce regression risk.

**Alternatives considered**: Adding a new component or dependency would add complexity for a single compact form.

## Decision: Preserve both modes

**Rationale**: The request targets Discover mode, but the shared form also supports Research mode. Removing only the region UI and preserving the existing mode toggle avoids changing unrelated behavior.

**Alternatives considered**: Creating a separate Discover form would duplicate state and submission logic.
