# Tasks: CRM Gmail Inbox

## Phase 1: Setup

- [ ] T001 Confirm the Gmail feature files and existing API signatures in `tini/ops/gmail.py`, `tini/ops/dashboard.py`, and `tini/ops/static/js/main.js`.

## Phase 2: Foundational

- [ ] T002 [P] Add deterministic Gmail OAuth/token fixtures and service fakes in `evals/deterministic/test_gmail_inbox.py`.
- [ ] T003 [P] Define the Gmail connection endpoint contract and error mapping in `tini/ops/dashboard.py`.

## Phase 3: User Story 1 - Connect Gmail

**Independent test**: A mocked OAuth flow creates the token, status becomes connected, and disconnect removes it without exposing token data.

- [ ] T004 [US1] Add `POST /api/crm/gmail/connect` and `POST /api/crm/gmail/disconnect` handlers in `tini/ops/dashboard.py`.
- [ ] T005 [US1] Extend `tini/ops/gmail.py` with idempotent disconnect and connection-status behavior needed by the dashboard.
- [ ] T006 [US1] Add Gmail-specific Connect and Disconnect controls to the Connections modal in `tini/ops/static/js/views.js`.
- [ ] T007 [US1] Add deterministic tests for OAuth success, missing credentials, disconnect, and status transitions in `evals/deterministic/test_gmail_inbox.py`.

## Phase 4: User Story 2 - Open CRM Gmail Inbox

**Independent test**: CRM navigation opens `#crm/gmail`; disconnected state shows guidance and does not request messages.

- [ ] T008 [P] [US2] Add the `crm/gmail` title, nav entry, and route handling in `tini/ops/static/js/main.js` and `tini/ops/static/index.html`.
- [ ] T009 [US2] Add the Gmail Inbox renderer and connection-first loading flow in `tini/ops/static/js/views.js`.
- [ ] T010 [US2] Add deterministic navigation and disconnected Inbox tests in `evals/deterministic/test_gmail_inbox.py`.

## Phase 5: User Story 3 - Fetch and Browse Email

**Independent test**: Connected Inbox renders real API messages, passes search/labels/cursors through, and shows empty/error states safely.

- [ ] T011 [US3] Wire Inbox message loading, label loading, query reset, cursor pagination, and load-more behavior in `tini/ops/static/js/views.js`.
- [ ] T012 [US3] Harden Gmail API route error handling and response shape in `tini/ops/dashboard.py` and `tini/ops/gmail.py`.
- [ ] T013 [US3] Add mocked Gmail list/detail/labels tests for real IDs, pagination, search passthrough, empty results, and API failures in `evals/deterministic/test_gmail_inbox.py`.

## Phase 6: Polish and Validation

- [ ] T014 [P] Add focused JavaScript syntax checks and manual validation notes to `specs/023-crm-gmail-inbox/quickstart.md`.
- [ ] T015 Run focused tests, JavaScript checks, and the full deterministic suite; fix only feature-related failures.

## Dependencies

- T001 precedes T002-T003.
- T002-T003 precede US1.
- US1 precedes US2 and US3 because Inbox requires a working connection flow.
- US2 precedes US3 because message loading is mounted by the Inbox route.
- T015 follows all implementation tasks.

## MVP Scope

Deliver US1, US2, and the first connected page slice of US3: status, OAuth, real message list, empty/error states, and cursor pagination. Search and labels remain part of US3 because the existing API already supports them.
