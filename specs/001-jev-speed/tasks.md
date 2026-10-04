# Tasks: Tích hợp JEV và đo tốc độ

## Scale note

Phạm vi dự kiến 19 file ở bốn bề mặt: cấu hình/runtime, dashboard, benchmark và evals. Giữ ranh giới giữa triage JEV và vòng lặp trả lời; benchmark chỉ chạy dữ liệu tổng hợp trên quick path để tránh thao tác công cụ.

## Phase 1: Setup

**Wave 1 — independent (different files):**

- [x] **T001** [P] [US1] Ghi cách cấu hình khóa TypeSafe trong mẫu môi trường, không đặt khóa thật · `.env.example`
- [x] **T002** [P] [US1] Thêm cờ `jev_enabled` mặc định tắt vào cấu hình ứng dụng · `tini/config.py`

## Phase 2: Foundational

**Wave 1 — independent (different files):**

- [x] **T003** [P] [US1] Viết kiểm thử offline cho request TypeSafe, chuẩn hóa câu trả lời, lỗi và không rò khóa · `evals/deterministic/test_jev_client.py`
- [x] **T004** [P] [US1] Tạo helper HTTP TypeSafe dùng chung theo contract, với timeout và lỗi cấu hình/HTTP/schema tường minh · `tini/jev.py`

## Phase 3: User Story 1 — Bật hoặc tắt JEV cho triage

**Goal**: Người dùng bật JEV từ Settings để áp dụng cho lượt mới, hoặc tắt để trở lại hành vi classifier hiện tại.

**Independent Test**: Chạy evals Settings và triage bằng client giả lập. Xác nhận lưu/reload, áp dụng không restart, fallback có ghi nhận và không đổi hành vi khi JEV tắt.

### Tests

**Wave 1 — independent (different files):**

- [x] **T005** [P] [US1] Thêm kiểm thử classifier JEV cho lựa chọn quick/full, câu trả lời hỏng và fallback · `evals/deterministic/test_triage_workflow.py`
- [x] **T006** [P] [US1] Thêm kiểm thử lưu công tắc, rebuild agent, giữ session và lỗi rebuild · `evals/deterministic/test_jev_settings.py`
- [x] **T007** [P] [US1] Ghim tương thích giữa cờ graph hiện có và cờ JEV mới · `evals/deterministic/test_graph_flag.py`
- [x] **T021** [P] [US1] Ghim JEV tắt mặc định trong factory evals để `.env` không làm suite phụ thuộc máy maintainer · `evals/helpers.py`

### Implementation

**⟶ Wait for Wave 1 to finish, then:**

**Wave 2 — independent (different files):**

- [x] **T008** [P] [US1] Dùng helper TypeSafe để phân loại tuyến quick/full và fallback an toàn · `tini/graph/workflows/triage.py`
- [x] **T009** [P] [US1] Đưa cờ JEV vào Settings API, lưu bật/tắt và rebuild agent dashboard an toàn · `tini/ops/settings_api.py`
- [x] **T010** [P] [US1] Hiển thị công tắc JEV và trạng thái đã lưu trong Settings · `tini/ops/static/js/views.js`
- [x] **T011** [P] [US1] Gửi trạng thái công tắc khi lưu và cập nhật Settings sau phản hồi · `tini/ops/static/js/models.js`

**⟶ Wait for Wave 2 to finish, then:**

- [x] **T012** [US1] Kích hoạt triage graph khi JEV bật, chọn classifier tương ứng và giữ nguyên graph hiện tại khi JEV tắt · `tini/app.py`

**Checkpoint**: Người dùng có thể bật/tắt JEV; lượt mới dùng cấu hình đã lưu, lỗi JEV fallback có dấu vết, và session hiện tại được giữ.

## Phase 4: User Story 2 — So sánh tốc độ trước và sau tích hợp

**Goal**: Người dùng chạy cùng bộ tình huống synthetic qua classifier hiện tại và JEV rồi xem tốc độ và độ chính xác cạnh nhau.

**Independent Test**: Dùng stub cho model và TypeSafe để chạy benchmark streaming; xác nhận ghép cặp, số liệu p50/p95, chênh lệch, độ chính xác và các lỗi được phân loại riêng.

### Tests

**Wave 1 — independent (different files):**

- [x] **T013** [P] [US2] Viết kiểm thử benchmark app cho số liệu ghép cặp, percentiles, ground truth và mẫu lỗi · `evals/deterministic/test_jev_app_benchmark.py`
- [x] **T014** [P] [US2] Cập nhật kiểm thử arena để giữ nguyên model benchmark và kiểm tra helper TypeSafe dùng chung · `evals/deterministic/test_jev_arena.py`
- [x] **T015** [P] [US2] Ghim route streaming mới và giữ các route JEV hiện hữu · `evals/deterministic/test_dashboard_routes.py`

### Implementation

**⟶ Wait for Wave 1 to finish, then:**

**Wave 2 — independent (different files):**

- [x] **T016** [P] [US2] Chạy suite synthetic trên cùng quick graph ở hai chế độ, tổng hợp p50/p95, accuracy, delta và lỗi · `tini/ops/jev_arena.py`
- [x] **T017** [P] [US2] Thêm điều khiển benchmark và báo cáo kết quả ghép cặp ở trang JEV · `tini/ops/static/js/jev.js`

**⟶ Wait for Wave 2 to finish, then:**

- [x] **T018** [US2] Thêm endpoint SSE riêng, xác thực quyền dashboard và phát sự kiện benchmark · `tini/ops/dashboard.py`

**Checkpoint**: Trang JEV chạy được bộ tình huống ghép cặp và cho thấy độ trễ classifier/toàn lượt, độ chính xác, chênh lệch và mọi lỗi mà không dùng chat thật.

## Phase 5: Polish

**Wave 1 — independent (different files):**

- [x] **T019** [P] [US2] Ghi cách cấu hình JEV, chạy app benchmark và diễn giải số đo; thêm tài liệu vào mục lục · `docs/jev-benchmark.md`, `docs/README.md`

**⟶ Wait for Wave 1 to finish, then:**

- [ ] **T020** Chạy quality gate để kiểm tra deterministic evals, lint và Success Criteria · `make gate`

## Dependencies & Execution Order

- Phase 1 → Phase 2 → User Story 1 → User Story 2 → Polish.
- Phase 1 Wave 1 độc lập. Phase 2 Wave 1 độc lập theo contract helper.
- User Story 1: kiểm thử Wave 1 → classifier/settings/UI Wave 2 → wiring app Wave 3.
- User Story 2: kiểm thử Wave 1 → benchmark/UI Wave 2 → endpoint Wave 3.
- Polish: tài liệu Wave 1 → quality gate Wave 2.
