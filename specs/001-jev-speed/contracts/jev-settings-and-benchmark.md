# UI và API Contract: Tích hợp JEV và đo tốc độ

## Settings

- Trang cài đặt: `#settings`.
- Thêm trường `jev_enabled` vào dữ liệu Settings và payload lưu `/api/settings`.
- Giá trị trả về phản ánh trạng thái JEV đã lưu dưới dạng boolean.
- Khi lưu thành công, các lượt chat mới sử dụng classifier tương ứng mà không restart dashboard. Session chat hiện tại được giữ nguyên.
- Khi rebuild agent thất bại, trả lỗi tường minh, giữ agent cũ và không báo đã áp dụng thành công.

## JEV service behavior

- Khi `jev_enabled` là true, agent dùng JEV cho câu hỏi phân loại `quick`/`full`.
- Nếu cấu hình TypeSafe thiếu, request lỗi, quá thời gian hoặc câu trả lời không hợp lệ, agent dùng classifier hiện tại và ghi dấu rõ lượt đã fallback.
- Không ghi giá trị `TYPESAFE_API_KEY` vào response, trace, benchmark result hoặc log.
- `tini.jev.evaluate_system_one(state, questions)` nhận state dạng chuỗi và tập câu hỏi có kiểu, trả về câu trả lời đã chuẩn hóa cùng metadata sử dụng. Lỗi cấu hình, HTTP hoặc schema được trả cho caller để caller chọn hành vi fallback hoặc báo lỗi.

## App benchmark streaming

- Trang điều khiển và kết quả: tab JEV hiện hữu `#compare/jev`.
- Request: `POST /api/jev-arena/app-benchmark/stream`, với suite cố định; không nhận nội dung chat tùy ý.
- Response dùng Server-Sent Events:
  - `task`: kết quả từng scenario ở hai chế độ, gồm thời gian, tuyến, tính hợp lệ và lỗi.
  - `done`: báo cáo tổng hợp hoặc lỗi toàn lượt.
- Báo cáo hiển thị p50/p95 của classifier và toàn lượt, độ chính xác, phần trăm chênh lệch, số cặp hợp lệ và mẫu lỗi/bị loại.
- Nếu thiếu cấu hình TypeSafe hoặc không còn mẫu hợp lệ, trả trạng thái lỗi hiển thị được thay vì số liệu mặc định.
- Benchmark dùng scenario synthetic cố định, không chạy tool và không dùng lịch sử chat.

## Existing model-level benchmark

- Giữ nguyên mục đích và hợp đồng hiện tại của `POST /api/jev-arena/stream`: so sánh evaluator JEV với baseline trên cùng state và schema câu hỏi.
- Không diễn giải latency của model-level benchmark như end-to-end latency của ứng dụng.
