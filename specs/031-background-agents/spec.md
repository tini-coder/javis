# Feature Specification: Background Agents (sub-agent chạy độc lập / theo lịch, báo cảnh báo vào chat)

**Feature Branch**: `031-background-agents`
**Created**: 2026-10-03
**Status**: Implemented
**Input**: "Tổ chức tiniagent có nhiều sub-agent, các sub-agent này có thể hoạt động độc lập hoặc schedule chạy để thu thập info, gửi warning hoặc urgent info cho user trong chat."

---

## 1. Problem

Sub-agent hiện có (`tini/subagents/`: specialists researcher / coder / analyst / reviewer +
`SubAgentManager`) chỉ chạy **bên trong một lượt chat**, khi agent chính gọi. Không có cách
nào để một agent tự chạy định kỳ (quét lead, đọc inbox, theo dõi tin trong ngách) rồi chủ
động báo cho người dùng khi có việc quan trọng. Người dùng phải tự nhớ đi kiểm tra.

## 2. Goals / Non-goals

**Goals**
- Người dùng định nghĩa nhiều **background agent**: tên, mục tiêu (prompt), tool được dùng,
  lịch chạy, ngưỡng cảnh báo, bật/tắt.
- Agent chạy **thủ công** (nút "Chạy ngay") hoặc **theo lịch** (mỗi N phút, hằng ngày HH:MM).
- Kết quả được phân **mức**: `info` / `warning` / `urgent`. Mức ≥ ngưỡng của agent → gửi vào
  **chat** (tin nhắn ghi rõ tên agent) + thông báo nổi trên dashboard. Dưới ngưỡng → chỉ ghi
  lịch sử.
- Không làm phiền lặp lại: cùng một cảnh báo của cùng agent trong 24h chỉ gửi một lần.
- Quan sát được: lịch sử mỗi lần chạy (trạng thái, mức, kết quả, đã gửi hay chưa).

**Non-goals (lần này)**
- Đẩy qua Discord/WhatsApp. (Telegram: cảnh báo **urgent** được đẩy tới TELEGRAM_ALLOWED_USER
  khi đã cấu hình bot — xem FR-11.)
- Agent **hành động** thay người dùng (gửi tin, sửa dữ liệu). Agent chỉ đọc và báo.
- Lịch dạng cron đầy đủ.

## 3. User stories

1. *Lead watcher*: mỗi 3 giờ quét nhóm Facebook; có lead ý định mua cao mới → tin nhắn
   warning trong chat: "Lead watcher: 2 người hỏi mua CRM trong nhóm X…".
2. *Inbox watcher*: 8h và 17h đọc email; có thư khách hỏi gấp → urgent vào chat.
3. *Niche news*: 7h sáng tìm tin trong ngách AI agent; tin bình thường → chỉ lưu lịch sử
   (info); tin lớn (model mới, sự cố lớn) → warning.
4. Người dùng mở `#tools/subagents`, thấy danh sách agent, lần chạy kế tiếp, bấm "Chạy ngay",
   sửa lịch / prompt / ngưỡng, xem lịch sử cảnh báo.

## 4. Requirements

| ID | Requirement |
|---|---|
| FR-1 | Agent lưu trong `state.db` (`background_agents`), sửa được qua dashboard; 3 agent mẫu tạo sẵn ở trạng thái **tắt**. |
| FR-2 | Lịch: `manual`, `interval` (phút, tối thiểu 15), `daily` (HH:MM giờ máy). Tính `next_run_at` sau mỗi lần chạy. |
| FR-3 | Bộ hẹn giờ trong tiến trình dashboard kiểm tra mỗi 60s; mỗi agent chỉ một lượt chạy cùng lúc. |
| FR-4 | Lượt chạy dùng `SubAgentManager` + runner hiện có (loop con, tool giới hạn theo cấu hình agent, timeout). |
| FR-5 | Prompt agent bắt buộc kết thúc bằng dòng `LEVEL: info|warning|urgent` và `TITLE: …`. Thiếu → `info`. |
| FR-6 | Khi JEV bật: JEV xác nhận mức (choice info/warning/urgent) từ kết quả; lấy mức **thấp hơn** giữa agent và JEV nếu JEV tự tin ≥ 0.6 (chống báo động giả). JEV lỗi → giữ mức của agent. |
| FR-7 | Mức ≥ `notify_level` của agent → ghi một tin nhắn assistant vào phiên chat hiện tại (`source = agent:<id>`), phát sự kiện alert (SSE `/api/alerts/stream`) để hiện thông báo nổi. |
| FR-8 | Chống trùng: cùng `agent_id` + cùng `TITLE` (chuẩn hoá) trong 24h → không gửi lại, lịch sử ghi `deduped`. |
| FR-9 | Lịch sử chạy (`background_agent_runs`): thời gian, trạng thái, mức (agent / JEV / cuối), tiêu đề, kết quả rút gọn, `notified`. |
| FR-10 | API: list / save / delete / run-now / runs; quyền `settings.read` / `settings.write`. |
| FR-11 | Mức `urgent` còn được gửi qua Telegram (Bot API, stdlib) tới các id trong `TELEGRAM_ALLOWED_USER`; không có token hoặc không có id cho phép → không gửi. |

## 5. Safety & cost

- Tool của agent lấy từ registry hiện có; tool ghi/gửi (send_message, create_user, delete_user…)
  bị loại khỏi danh sách cho phép.
- Interval tối thiểu 15 phút; mỗi lượt có timeout (mặc định 180s) và giới hạn vòng lặp.
- Chỉ chạy khi dashboard đang chạy (ghi rõ trên trang).

## 6. Success criteria

- Agent theo lịch chạy đúng giờ (±1 phút), cảnh báo ≥ ngưỡng xuất hiện trong chat với tên agent.
- Cùng cảnh báo không lặp trong 24h.
- Test xác định (không mạng, không model) phủ: tính lịch, phân mức + JEV hạ mức, ngưỡng gửi,
  chống trùng, tool bị cấm, không chạy chồng.
