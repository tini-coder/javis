# Data Model: Tích hợp JEV và đo tốc độ

## JEV settings

Trạng thái cấu hình do người dùng chọn.

| Field | Meaning | Validation |
|---|---|---|
| `jev_enabled` | Bật classifier JEV cho triage trên các lượt chat mới. | Boolean trong cấu hình đã nạp; API settings nhận giá trị bật/tắt theo hợp đồng hiện hành. |

Khi giá trị đổi, dashboard dựng agent mới. Agent mới giữ cùng session; nếu dựng agent mới lỗi, agent đang chạy tiếp tục hoạt động và giao diện nhận lỗi.

## Benchmark scenario

Một tin nhắn synthetic cố định, tuyến mong đợi là quick, và đầu ra phân loại mong đợi. Scenario không chứa lịch sử hoặc dữ liệu cá nhân.

| Field | Meaning | Validation |
|---|---|---|
| `id` | Định danh scenario ổn định. | Không rỗng và duy nhất trong suite. |
| `message` | Nội dung synthetic được gửi qua đường triage. | Chuỗi không rỗng. |
| `expected_route` | Tuyến triage mong đợi. | Giá trị hợp lệ là `quick`. |

## Benchmark result

Một lần chạy có ghép cặp trên cùng suite, với classifier hiện tại và JEV.

| Field | Meaning | Validation |
|---|---|---|
| `mode` | Classifier được đo. | `current` hoặc `jev`. |
| `scenario_id` | Scenario tương ứng. | Phải trỏ tới scenario trong suite. |
| `classifier_latency_ms` | Thời gian của bước classifier. | Số nguyên không âm; thiếu khi lời gọi lỗi. |
| `turn_latency_ms` | Thời gian từ lúc bắt đầu triage đến khi có quick reply. | Số nguyên không âm; thiếu khi lượt lỗi. |
| `route` | Kết quả triage. | `quick`, `full`, hoặc không có nếu classifier lỗi. |
| `valid` | Scenario hoàn tất với câu trả lời classifier có thể dùng. | Boolean. |
| `error` | Lỗi đã xảy ra nếu không hợp lệ. | Chuỗi có thể đọc được; không chứa khóa truy cập. |

## Benchmark report

Tổng hợp các result của một lượt benchmark ghép cặp.

| Field | Meaning |
|---|---|
| `created_at` | Thời điểm bắt đầu benchmark. |
| `suite_id` | Bộ scenario đã chạy. |
| `current` | Số mẫu hợp lệ/lỗi, p50/p95 classifier latency, p50/p95 turn latency và độ chính xác. |
| `jev` | Cùng các số liệu như `current`. |
| `latency_delta_percent` | Phần trăm thay đổi JEV so với current, tính riêng cho classifier và toàn lượt. Không có giá trị nếu không đủ dữ liệu hoặc mẫu số bằng 0. |

Lỗi của một phía không biến thành kết quả thành công ở phía đó. Chỉ dùng cặp mẫu hợp lệ để tính chênh lệch ghép cặp; luôn hiển thị số cặp đã dùng và số mẫu bị loại.
