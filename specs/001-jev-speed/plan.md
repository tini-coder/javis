# Implementation Plan: Tích hợp JEV và đo tốc độ

## Scale note

Thay đổi trải qua bốn bề mặt: cấu hình và vòng lặp triage, dashboard settings, benchmark, và deterministic evals. Giữ luồng trả lời hiện tại làm đường dự phòng; benchmark phải so sánh cùng một luồng ứng dụng và báo riêng độ trễ classifier với độ trễ toàn lượt.

## Summary

Thêm lựa chọn bật JEV trong Settings để Tini dùng JEV phân loại đầu vào trong triage graph. Khi bật, triage graph được dùng ngay cả khi graph workflows đang tắt; khi tắt, cài đặt graph và classifier hiện tại vẫn giữ nguyên. Benchmark ghép cặp chạy cùng các tin nhắn tổng hợp an toàn qua cùng graph, rồi hiển thị độ trễ classifier và toàn lượt, p50/p95, độ chính xác và lỗi. Tích hợp dùng TypeSafe System One qua kết nối HTTPS hiện có, không thêm dependency mặc định; lưu setting sẽ dựng lại agent trong tiến trình và giữ nguyên cuộc trò chuyện.

## Project Structure

```text
tini/
  config.py
  app.py
  jev.py
  graph/workflows/triage.py
  ops/
    settings_api.py
    jev_arena.py
    dashboard.py
    static/js/
      models.js
      views.js
      jev.js
docs/
  benchmarks.md
.env.example
evals/deterministic/
  test_jev_client.py
  test_graph_flag.py
  test_triage_workflow.py
  test_jev_arena.py
  test_dashboard_routes.py
  test_jev_settings.py
  test_jev_app_benchmark.py
```

**Structure Decision**: Mở rộng các bề mặt Tini và JEV arena hiện có. Giữ benchmark và classifier trong ops/graph hiện hữu, không thêm tool lõi hoặc gói SDK bắt buộc. Cập nhật hướng dẫn cấu hình và benchmark ở những tài liệu tương ứng.

## Constitution Check

| Principle | Assessment | Basis |
|---|---|---|
| I. Legibility & Four-Pillar Architecture | PASS | JEV chỉ đảm nhiệm câu hỏi triage có cấu trúc; vòng lặp và bộ nhớ không đổi. |
| II. Gate Before Push & Deterministic Evals | PASS | Bổ sung kiểm thử không mạng cho bật/tắt, phân loại, phương án dự phòng, benchmark và hợp đồng dashboard. |
| III. Footprint Ladder & Edge-Driven Capability | PASS | Mở rộng workflow và dashboard hiện có; không đăng ký tool lõi hay thêm dependency mặc định. |
| IV. Local-First & Data Protection | PASS | Benchmark chỉ dùng tin nhắn tổng hợp cố định và không gửi lịch sử chat hoặc dữ liệu cá nhân. |
| V. Protected Main Branch & PR-Based Shipping | PASS | Không có thay đổi quy trình nhánh hoặc phát hành trong phạm vi plan. |
| VI. Example Isolation | PASS | Không thay đổi hoặc phụ thuộc thư mục examples. |

## Complexity Tracking

Không có ngoại lệ cần biện minh.
