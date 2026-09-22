# Feature Specification: Signal Intelligence Page

**Feature Branch**: `027-signal-intelligence-page`

**Created**: 2026-09-19

**Status**: Draft

**Input**: User description: "Nghiên cứu và xây spec cho page Signal Intelligence giúp hợp nhất tín hiệu nhu cầu từ nhiều nguồn thành intent, cơ hội affiliate, cơ hội content và hành động tiếp theo. Không xây lại Google Trends hay các nền tảng nguồn."

## Overview

Signal Intelligence là page giúp marketer hoặc operator trả lời câu hỏi: **người dùng đang cần gì, nhu cầu đó có ý định mua đến đâu, sản phẩm nào có thể đáp ứng, và nên làm gì tiếp theo?**

Page này không phải dashboard sao chép Google Trends và không coi số lượt mention là cơ hội. Nó trình bày các tín hiệu đã được chuẩn hóa, gộp thành demand cluster, phân loại intent, liên kết với sản phẩm/affiliate và biến thành content hoặc lead opportunity có thể kiểm tra lại nguồn.

Người dùng có hai cách bắt đầu trong cùng một Research Intelligence Pipeline:

- **Research mode**: người dùng nhập topic hoặc category cụ thể, chọn nguồn và phạm vi; hệ thống trả lời một câu hỏi nghiên cứu có chủ đích.
- **Discover mode**: người dùng không cần biết topic trước; chỉ chọn nguồn, region và category tùy chọn, sau đó hệ thống tự tìm emerging signals và xếp hạng hot opportunities.

Topic là đầu vào tùy chọn, không phải điều kiện bắt buộc để sử dụng page.

## User Scenarios & Testing

### User Story 1 - Xem tổng quan cơ hội từ tín hiệu (Priority: P1)

As a marketer or affiliate operator, I want to see the strongest demand signals and commercial opportunities in one page so that I can decide what to investigate or publish next.

**Why this priority**: The page must deliver value immediately after loading; otherwise it becomes another raw-source dashboard.

**Independent Test**: Open the page with a completed research result and verify that it shows summary metrics, ranked opportunity clusters, intent distribution, trend direction, and a clear next action for each leading opportunity.

**Acceptance Scenarios**:

1. **Given** a completed research result contains signals from one or more sources, **When** the page loads, **Then** it shows total signals, deduplicated demand clusters, high-intent signal count, and identified monetizable opportunities.
2. **Given** several opportunities are available, **When** the user views the ranked list, **Then** each item shows topic, audience, demand, intent, trend direction, confidence, matching products, and an actionable recommendation.
3. **Given** a research result is stale or still processing, **When** the user opens the page, **Then** the page shows its age and processing state instead of presenting it as current fact.

### User Story 2 - Discover emerging opportunities without a topic (Priority: P1)

As an affiliate operator, I want to discover emerging commercial opportunities from selected sources without entering a topic so that I can find what to promote when I do not yet know which product category to pursue.

**Why this priority**: Discovery is the core AI Affiliate use case. It turns the product from a research form into an opportunity-finding system.

**Independent Test**: Select Discover mode, choose at least one source, leave the topic empty, start a run, and verify that the page returns ranked emerging opportunities with demand, trend, buying intent, confidence, source coverage, and any verified product matches.

**Acceptance Scenarios**:

1. **Given** Discover mode is selected, **When** the user chooses sources and starts discovery without a topic, **Then** the system creates a discovery run and does not reject it for an empty topic.
2. **Given** a discovery run has completed source collection and analysis, **When** the user opens the results, **Then** the page shows a ranked Hot Opportunities list with topic/cluster name, audience, demand level, trend change, buying intent, confidence, and product-match count.
3. **Given** the user selects a region or category, **When** discovery runs, **Then** the run records those constraints and the result states the actual region/category coverage used.
4. **Given** no opportunity passes the configured confidence and evidence threshold, **When** discovery completes, **Then** the page shows a clear no-qualified-opportunity result rather than inventing a recommendation.
5. **Given** one selected source is unavailable, **When** discovery completes, **Then** successful sources still produce results and the page discloses the missing coverage.

### User Story 3 - Chạy research theo chủ đề (Priority: P1)

As a marketer, I want to start a focused research run for a topic or category and choose the sources I am allowed to use so that the page answers a specific commercial question.

**Why this priority**: A useful page needs a repeatable research action, not only a static feed of signals.

**Independent Test**: Select Research mode, submit a topic such as "AI meeting tools", choose available sources, and verify that a research run is created with visible progress, completion, or a recoverable failure state.

**Acceptance Scenarios**:

1. **Given** Research mode is selected and the user enters a non-empty topic, **When** they start research, **Then** the page creates one identifiable research run and prevents accidental duplicate submissions while it is starting.
2. **Given** a research run is in progress, **When** the user returns to the page, **Then** they can see its state, source progress, last completed step, and an option to retry or inspect partial results when available.
3. **Given** one selected source is unavailable, **When** the run completes, **Then** the page reports the source limitation and still presents results from successful sources without claiming full coverage.
4. **Given** Research mode is selected and the topic is empty or unsupported, **When** the user submits it, **Then** the page explains the validation problem and does not create a research run.

### User Story 4 - Phân tích một demand cluster (Priority: P1)

As a marketer, I want to open a demand cluster and understand the WHAT, WHY, BUY, WHEN, and ACTION dimensions so that I can distinguish real demand from noisy mentions.

**Why this priority**: The differentiation is interpretation and traceability, not collection volume.

**Independent Test**: Open a cluster such as "CRM for small salons" and verify that its detail view shows grouped evidence, pain points, audience, intent breakdown, trend history, confidence, and source links.

**Acceptance Scenarios**:

1. **Given** a cluster has supporting signals, **When** the user opens it, **Then** the detail view separates topic/product, pain/need/motivation, awareness/research/comparison/evaluation/purchase intent, trend state, and recommended actions.
2. **Given** several source items describe the same need, **When** the cluster is displayed, **Then** they are shown as supporting evidence for one demand rather than counted as unrelated opportunities.
3. **Given** a cluster contains conflicting or weak evidence, **When** the user inspects it, **Then** the conflict or uncertainty is visible and lowers or qualifies the confidence statement.
4. **Given** the user selects a source item, **When** they open it, **Then** the page shows source name, publication time, canonical link or reference, excerpt, and the reason it supports the cluster.

### User Story 5 - Lọc và so sánh cơ hội (Priority: P2)

As a marketer, I want to filter and compare opportunities by intent, trend, source, audience, category, and monetization so that I can focus on the most relevant work.

**Why this priority**: Research produces more signals than a user can inspect manually; filtering makes the page operational.

**Independent Test**: Apply an intent and trend filter, then confirm that the opportunity list, counts, and empty state update consistently without losing the research context.

**Acceptance Scenarios**:

1. **Given** completed clusters exist, **When** the user filters by intent level, trend state, source, audience, or category, **Then** only matching clusters remain and the result count updates.
2. **Given** the user sorts by opportunity score, confidence, recency, or intent, **When** the sort changes, **Then** the list order changes without changing the underlying cluster values.
3. **Given** filters produce no results, **When** the empty state is shown, **Then** it explains the filter outcome and offers a clear reset action.

### User Story 6 - Chuyển insight thành hành động (Priority: P2)

As a content or affiliate operator, I want to turn a qualified opportunity into a saved content brief, affiliate shortlist, or CRM lead handoff so that research leads to measurable work.

**Why this priority**: The product promise is Signal to Money and action, not passive analysis.

**Independent Test**: From a qualified cluster, save one content opportunity and one affiliate match, then verify both retain the cluster reference and evidence summary.

**Acceptance Scenarios**:

1. **Given** a cluster has sufficient confidence and intent, **When** the user chooses a content action, **Then** the page creates a content opportunity containing the audience, problem, suggested angle, evidence, and source date.
2. **Given** products are matched to a cluster, **When** the user opens the affiliate action, **Then** they can inspect product name, category, match rationale, program availability, and any missing verification before using it.
3. **Given** the user chooses a lead handoff, **When** the cluster meets the configured intent threshold, **Then** the page creates or links a lead/opportunity record with its source cluster and evidence.
4. **Given** a product or affiliate program cannot be verified, **When** it appears in the results, **Then** it is marked as unverified and is not presented as an active monetization opportunity.

## Edge Cases

- Discover mode has no topic seed; the system must use the selected source, region, category, recency, and evidence thresholds to bound the search rather than returning arbitrary noise.
- The same demand appears across multiple sources, URLs, or spellings; the page must avoid inflating demand by counting duplicates independently.
- A source publishes many high-engagement mentions with low buying intent; engagement must not by itself label the cluster as commercial.
- A keyword is rising while its supporting evidence is old or sparse; the page must expose recency and confidence separately.
- A source is private, restricted, unavailable, or outside the user's authorization; the page must not show inaccessible content and must identify the coverage gap.
- A source item is deleted or its URL changes after collection; the stored evidence and provenance summary must remain readable without pretending the live link still works.
- A cluster has no matching product, affiliate program, or content angle; the page must show the research result as non-monetized rather than inventing a match.
- A research run is interrupted, rate-limited, or partially complete; completed evidence remains inspectable and the run can be retried without duplicating signals.
- No research has been run yet; the page must offer both Research and Discover modes rather than forcing a topic or showing empty charts with fabricated numbers.
- The page is viewed on a narrow viewport; evidence, filters, charts, and actions must remain readable without horizontal clipping.

## Requirements

### Functional Requirements

- **FR-001**: The page MUST provide Research mode and Discover mode as separate entry choices that share the same downstream Research Intelligence Pipeline.
- **FR-002**: In Research mode, the page MUST allow an authorized user to start a run from a topic, category, or seed query.
- **FR-003**: In Discover mode, the page MUST allow an authorized user to start a run without entering a topic, using selected sources and optional region and category constraints.
- **FR-004**: Every research run MUST record its mode, query when present, selected sources, region, category, recency scope, and coverage limitations.
- **FR-005**: The page MUST show research run status, created time, last updated time, source coverage, and failure or limitation messages.
- **FR-006**: The page MUST present summary metrics for raw signals, deduplicated demand clusters, high-intent signals, and monetizable opportunities.
- **FR-007**: The page MUST represent a demand cluster with a stable identity, topic, audience, category, evidence count, recency, trend state, intent distribution, confidence, and recommended actions.
- **FR-008**: The page MUST distinguish at least Awareness, Problem, Research, Comparison, Evaluation, Purchase, and Post-purchase intent states.
- **FR-009**: The page MUST show the separate dimensions WHAT, WHY, BUY, WHEN, and ACTION for a cluster when the corresponding evidence exists.
- **FR-010**: The page MUST display evidence provenance for each material insight, including source, source reference, publication or collection time, excerpt, and supporting relationship.
- **FR-011**: The page MUST deduplicate or group semantically equivalent source items before presenting cluster counts and opportunity rankings.
- **FR-012**: The page MUST support filtering by intent, trend state, source, region, audience, category, confidence, and monetization availability.
- **FR-013**: The page MUST support sorting opportunities by opportunity score, confidence, recency, trend change, and intent.
- **FR-014**: The page MUST show trend direction as a time-aware state such as Emerging, Rising, Peak, Stable, or Declining, and MUST expose the time window used.
- **FR-015**: The page MUST keep demand, intent, trend, competition, and monetization as distinguishable factors rather than reducing every result to one unexplained number.
- **FR-016**: The page MUST show a plain-language rationale for each opportunity score and confidence value.
- **FR-017**: The page MUST allow a user to save a qualified cluster as a content opportunity with audience, problem, suggested angle, evidence, and source date.
- **FR-018**: The page MUST show matched products or affiliate programs with match rationale, verification state, and source or program reference.
- **FR-019**: The page MUST allow an eligible cluster to be handed off as a lead or CRM opportunity while preserving its originating cluster and evidence.
- **FR-020**: The page MUST clearly distinguish collected evidence, system interpretation, and user-created actions.
- **FR-021**: The page MUST never present inaccessible, unverified, stale, or failed source data as current confirmed evidence.
- **FR-022**: The page MUST provide loading, first-run, partial, empty, stale, no-qualified-opportunity, and recoverable error states for both modes.
- **FR-023**: The page MUST preserve a readable research history so users can compare later runs with earlier observations of the same topic or discovery scope.

### Non-Functional Requirements

- **NFR-001**: An authorized user should understand the leading opportunity and its next action within 30 seconds of opening a completed run.
- **NFR-002**: The page should remain usable on desktop and narrow viewport layouts without horizontal scrolling or overlapping controls.
- **NFR-003**: Every displayed opportunity should be explainable from visible evidence or a clear limitation state.
- **NFR-004**: Source permissions and sensitive content must follow existing access controls; the page must not broaden access through excerpts or exports.
- **NFR-005**: A failure in one source or analysis step must not make successful source results disappear.

### Key Entities

- **Research Run**: One investigation in Research or Discover mode, including optional query, source scope, region, category, recency, status, coverage, timestamps, and limitations.
- **Raw Signal**: A source observation such as a search result, post, comment, video, review, or forum item with provenance and collection metadata.
- **Demand Cluster**: A deduplicated group of related signals representing one need, topic, or commercial problem.
- **Intent Observation**: An evidence-backed classification of where a signal or cluster sits in the buying journey.
- **Trend Observation**: A time-bounded view of change in demand, mentions, engagement, or intent.
- **Opportunity**: A ranked interpretation of a cluster with demand, intent, trend, competition, monetization, confidence, and a recommended action.
- **Product Match**: A candidate product or affiliate program associated with an opportunity, including match rationale and verification state.
- **Content Opportunity**: A saved content idea linked to an opportunity and its supporting evidence.
- **Research Evidence**: A user-readable source excerpt/reference connecting an insight to the observation that supports it.

## Success Criteria

### Measurable Outcomes

- **SC-001**: In usability testing, at least 90% of users can identify the highest-priority opportunity, its intent level, and its next action within 30 seconds of opening a completed run.
- **SC-002**: 100% of displayed opportunities in acceptance-test data show a source-backed rationale and a confidence value or an explicit limitation state.
- **SC-003**: In a seeded duplicate dataset, semantically equivalent observations are represented as one demand cluster and do not inflate the displayed opportunity count.
- **SC-004**: A user can start either a valid topic run or a valid topic-free discovery run in under 60 seconds and can determine whether it completed, partially completed, or failed without inspecting logs.
- **SC-005**: A user can open a cluster and reach its supporting source evidence in no more than two interactions.
- **SC-006**: At least 90% of valid content or affiliate actions created from acceptance-test clusters retain the originating cluster, evidence summary, and source date.
- **SC-007**: When a selected source is unavailable, 100% of acceptance-test runs identify the coverage limitation and preserve results from available sources.
- **SC-008**: A completed run with no qualifying commercial opportunity produces a clear non-opportunity result rather than an invented product, affiliate, or lead recommendation.

## Assumptions

- The primary user is an authenticated marketer, affiliate operator, or app owner with permission to view the selected research sources.
- Research and Discover modes use one shared pipeline after run creation; they differ only in whether the user supplies a query and which discovery constraints are recorded.
- Discover mode applies bounded source, region, category, recency, and evidence thresholds so "no topic" does not mean unbounded or arbitrary crawling.
- The page consumes normalized research results from approved connectors or imported datasets; it does not replace Google Trends, Reddit, YouTube, TikTok, Facebook, search providers, affiliate marketplaces, or review platforms.
- Version 1 may use a small, explicitly configured source set and sample data while connector coverage expands; the UI must disclose actual coverage.
- Only public or explicitly authorized source content is eligible for collection and display. Private-group access, CAPTCHA bypass, and unauthorized scraping are outside this feature.
- Existing dashboard navigation, authentication, CRM handoff, affiliate records, and content workflow concepts are reused where available.
- Scores are decision support, not guaranteed demand, revenue, or conversion forecasts. The page must show the factors behind them.
- Historical observations are retained sufficiently to compare trend direction and detect continuation of previously observed topics.
- The initial release prioritizes trustworthy provenance, graceful partial failure, and actionable ranking over maximum source count.

## Out of Scope

- Rebuilding Google Trends, search engines, social networks, affiliate marketplaces, or review platforms.
- A web-wide autonomous crawler, private-group scraping, CAPTCHA bypass, proxy marketplace, or platform anti-bot strategy.
- Guaranteed traffic, revenue, conversion, or affiliate commission forecasts.
- Automatic publishing of content, automatic affiliate enrollment, or sending outreach without explicit user action.
- A full knowledge graph or vector database as a user-facing feature.
- Replacing the existing CRM, memory, source-management, or agent-loop features.
- Building every connector before the page can demonstrate value with a configured subset.