# Feature Specification: Signal Discover Form Simplification

**Feature Branch**: `028-signal-discover-form`
**Created**: 2026-09-20
**Status**: Draft
**Input**: User request: "#crm/signals phần form input của Discover opportunities thiết kế kiểu như hình này. remove field region đi, để default vietnam"

## User Scenarios & Testing

### User Story 1 - Run Discover with a Focused Compact Form (Priority: P1)

As a CRM operator, I want the Discover opportunities form to use a compact single-row layout like the provided reference so that I can start a Vietnam-focused discovery run quickly without choosing a region.

**Why this priority**: This is the requested interaction and the only required user journey.

**Independent Test**: Open `#crm/signals`, select Discover opportunities, verify the form shows category, sources, and the Discover button without a visible region field, then submit and verify the run request uses Vietnam.

**Acceptance Scenarios**:

1. **Given** Discover mode is selected, **When** the form renders, **Then** it shows the category input, sources control, and Discover opportunities button in the reference-style row, with no visible region field.
2. **Given** a user submits Discover opportunities, **When** the request is created, **Then** the region value is `vietnam` without requiring user input.
3. **Given** a narrow viewport, **When** the form is displayed, **Then** controls wrap or resize without overlapping or becoming unusable.

## Edge Cases

- Switching between Research and Discover keeps the existing mode behavior and does not expose a region selector.
- Existing source selection behavior remains available through the current sources control.
- A failed run submission still displays the existing error message and does not lose the form controls.

## Requirements

### Functional Requirements

- **FR-001**: The Discover opportunities form MUST omit the visible region field.
- **FR-002**: Discover submissions MUST use `vietnam` as the region value.
- **FR-003**: The form MUST preserve category, sources, and submit controls.
- **FR-004**: The form MUST match the reference layout with compact aligned controls on desktop widths.
- **FR-005**: The form MUST remain usable on narrow viewports through responsive wrapping or sizing.
- **FR-006**: Existing Research mode submission and source-selection behavior MUST remain unchanged except for the removed region control.

## Key Entities

- **Signal run request**: The existing request payload containing mode, category, sources, fixed Vietnam region, and recency window.
- **Discover form**: The existing Signal Intelligence form whose visible controls are being simplified.

## Success Criteria

### Measurable Outcomes

- **SC-001**: The Discover form contains no visible element with the `signal-region` control.
- **SC-002**: 100% of covered Discover submissions send `region` equal to `vietnam`.
- **SC-003**: The compact form remains usable at desktop and narrow dashboard widths without control overlap.
- **SC-004**: Existing focused Signal Intelligence tests pass after the UI change.

## Assumptions

- The existing request handler already accepts and defaults correctly to the `vietnam` region value.
- The screenshot is a visual reference for spacing and control arrangement, not an exact pixel specification.
- No new dependency or data model change is required.
