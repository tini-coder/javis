# Feature Specification: CRM Overview Dashboard

**Feature Branch**: `feature/crm-overview`

**Created**: 2026-09-18

**Status**: Draft

**Input**: User description: "Replace CRM inbox page with a CRM Overview page that matches the provided mockup; remove the CRM inbox page from the sidebar and section; keep the style consistent with the attached dashboard design, and include KPI cards, lead growth chart, and sales pipeline funnel."

## User Scenarios & Testing *(mandatory)*

### User Story 1 - CRM Overview landing page (Priority: P1)

As a sales or CRM user, I want a dedicated CRM Overview page in the CRM section so that I can quickly see the current sales performance summary without navigating to the inbox page.

**Why this priority**: The Overview page is the primary entry point for CRM analytics and is the default page users expect when entering this section.

**Independent Test**: Open the CRM section, confirm the Overview page loads by default, and verify the KPI cards, lead chart, and pipeline funnel render with real or demo data.

**Acceptance Scenarios**:

1. **Given** a user opens the CRM section, **When** they land on the CRM module, **Then** the Overview page is shown as the default, not the inbox view.
2. **Given** a user is on the CRM Overview page, **When** they inspect the top KPI row, **Then** the four summary cards render with the correct labels, values, and percentage change indicators.
3. **Given** a user views the lead trend chart, **When** they look at the historical month-over-month view, **Then** the chart visually represents the lead growth trajectory for the month in a dashboard-friendly style.

---

### User Story 2 - Remove CRM Inbox page from the CRM section (Priority: P1)

As a product user, I want the CRM section to no longer expose the Gmail inbox page so that the navigation is aligned to the CRM analytics experience in the mockup.

**Why this priority**: The inbox implementation was a separate feature and conflicts with the single Overview-centric CRM experience requested by the UI design.

**Independent Test**: Confirm the CRM sidebar and hash routes no longer include the inbox route or entry, and that the CRM menu only exposes Overview as the working page.

**Acceptance Scenarios**:

1. **Given** a user navigates the CRM menu, **When** they inspect the CRM section, **Then** they do not see the Inbox page as a CRM option.
2. **Given** any old CRM inbox route is requested directly, **Then** the app either redirects to Overview or shows the correct CRM landing page instead of the old Gmail inbox interface.
3. **Given** the dashboard renderer maps CRM routes, **When** the route is resolved, **Then** it resolves to the Overview state rather than the inbox state.

---

### User Story 3 - KPI cards and summary metrics (Priority: P1)

As a sales manager, I want the KPI row to present the key statistical indicators in a compact, polished card layout so that the business snapshot is immediately understandable.

**Why this priority**: This row is the first content users read and anchors their understanding of the current sales health.

**Independent Test**: Confirm each KPI card displays the expected title, numeric value, and directional percentage change, using the values provided in the mockup.

**Acceptance Scenarios**:

1. **Given** the CRM Overview page, **When** the KPI cards are rendered, **Then** they show Total Leads, Open Deals, Won Deals, and Revenue with their respective values and month-over-month deltas.
2. **Given** an item has a positive change, **When** the card is displayed, **Then** an up-arrow or green increase indicator is shown in the card footer.
3. **Given** the page is updated with live or demo data, **When** values change, **Then** the KPI cards refresh and keep consistent formatting without breaking layout.

---

### User Story 4 - Lead overview chart (Priority: P2)

As a user reviewing lead performance, I want a lead growth chart over the month so that I can understand the historical trend and spot notable movement periods.

**Why this priority**: Trend charts help users interpret the pipeline trend and identify periods of acceleration or decline.

**Independent Test**: Render the chart using sample or static metrics and confirm the plotting, axes, and markers align with the design and values in the mockup.

**Acceptance Scenarios**:

1. **Given** the lead overview panel, **When** it renders, **Then** the chart includes a multi-point line or area trend for the selected date range.
2. **Given** the static mockup values, **When** the data is plotted, **Then** the maximum peak and date markers reflect the shown month timeline and visually match the provided sample.
3. **Given** the user views the chart, **When** they inspect the axes, **Then** the labels remain readable and aligned within the dashboard card layout.

---

### User Story 5 - Sales pipeline funnel (Priority: P1)

As a sales user, I want a pipeline funnel comparing lead stage values so that I can understand the conversion progression from New Leads to Won deals.

**Why this priority**: The funnel is the central operational view for pipeline health and is explicitly shown in the mockup as the second major dashboard block.

**Independent Test**: Confirm the funnel stage values are rendered with the correct stage naming, counts, and color-coded segments when the Overview page loads.

**Acceptance Scenarios**:

1. **Given** the CRM Overview page, **When** the sales pipeline panel is rendered, **Then** the rows or segments for New Leads, Contacted, Qualified, Proposal, and Won are visible in order.
2. **Given** the stage values from the mockup, **When** the funnel is shown, **Then** the counts match 2,350, 1,420, 820, 320, and 180 respectively.
3. **Given** the pipeline stage values are displayed, **When** the user inspects the funnel, **Then** the design uses colored blocks consistent with the mockup and maintains clear stage labeling.

---

### Edge Cases

- What happens if there are zero leads or zero values for a KPI? (The UI MUST display the metric with a neutral empty state instead of a broken card.)
- What happens if the data source is missing or unavailable? (The page must gracefully show a fallback state or empty placeholders without crashing the dashboard.)
- What happens when the CRM section loads on a small viewport or tablet width? (The layout must gracefully stack and remain readable without clipping important content.)
- What happens if old browser hash routes still reference the inbox route? (The router should redirect to Overview rather than loading a stale CRM inbox view.)

## Requirements *(mandatory)*

### Functional Requirements

- **FR-001**: The CRM section MUST expose a default Overview page instead of the previous inbox interface.
- **FR-002**: The CRM navigation MUST remove the Inbox option from the primary section navigation and route mapping.
- **FR-003**: The CRM Overview page MUST render four KPI cards with labels, numeric values, and directional change values matching the mockup. 
- **FR-004**: The Overview page MUST include a lead overview chart representing month-over-month lead growth trends.
- **FR-005**: The Overview page MUST include a sales pipeline funnel with stage labels and values matching the provided sample data.
- **FR-006**: The layout MUST visually match the supplied dashboard composition: compact cards, clean chart panel, and pipeline block styling in a modern sales dashboard aesthetic.
- **FR-007**: The product MUST support a fallback or empty-state rendering when live CRM data is not available.
- **FR-008**: Any legacy CRM inbox route or link MUST redirect to the Overview route or be removed from UI navigation.
- **FR-009**: For the CRM Overview experience, the user-facing copy and numbers must follow the mockup values unless live data sources override them.

### Non-Functional Requirements

- **NFR-001**: The CRM Overview layout should remain responsive across desktop and tablet widths without horizontal overflow.
- **NFR-002**: Data cards and chart panels should retain a professional dashboard appearance consistent with the current UI style.
- **NFR-003**: The route change from Inbox to Overview should be low-risk, using the existing dashboard routing patterns instead of introducing a second dashboard framework.

### Key Entities

- **CRM Overview**: The summary page representing current sales and lead metrics.
- **KPI Card**: A stat block showing a metric name, current total, and percentage change.
- **Lead Trend Chart**: A chart plotting lead volume over time for the selected period.
- **Sales Pipeline Stage**: A funnel stage representing a lead progression state, its count, and associated color coding.
- **CRM Route**: Dashboard section route used to display the active CRM page.

## Success Criteria *(mandatory)*

### Measurable Outcomes

- **SC-001**: The CRM section opens to Overview by default for the dashboard flow.
- **SC-002**: No Inbox entry is visible in the CRM navigation or route definitions.
- **SC-003**: The dashboard renders the KPI cards, lead chart, and sales funnel using the mockup values or equivalent live data without broken layout.
- **SC-004**: Legacy inbox route access resolves to Overview or fallback instead of the old inbox view.

## Assumptions

- The CRM dashboard will use the existing lightweight dashboard architecture and static JS rendering patterns already used by the project.
- The design is treated as a front-end mockup to be implemented with current dashboard data structures and static values until real CRM data hooks are added.
- The Gmail inbox feature is intentionally removed from the CRM section for this overview-first experience and can be reintroduced later behind a separate feature flow if needed.
