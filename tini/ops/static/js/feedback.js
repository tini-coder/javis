// tini dashboard — Feedback Loop UI & Analytics view.

async function submitFB(el, rating, turnId, sessionId) {
  let category = "";
  let comment = "";
  
  if (rating < 0) {
    comment = prompt("Vui lòng nhập lý do lỗi hoặc câu trả lời mong muốn (Feedback Correction):") || "";
    if (comment) {
      const catChoice = prompt("Chọn phân loại lỗi (1: incorrect_tool, 2: hallucination, 3: formatting, 4: wrong_answer):", "4");
      const cats = {"1": "incorrect_tool", "2": "hallucination", "3": "formatting", "4": "wrong_answer"};
      category = cats[catChoice] || "wrong_answer";
    }
  } else {
    comment = prompt("Nhận xét thêm (không bắt buộc):") || "";
  }

  const payload = {
    session_id: sessionId || SESSION || "default",
    turn_id: turnId || null,
    rating: rating,
    category: category,
    comment: comment
  };

  const res = await postJSON("/api/feedback", payload);
  if (res && res.ok) {
    if (el) {
      el.style.background = rating > 0 ? "rgba(0,200,0,0.2)" : "rgba(200,0,0,0.2)";
      el.innerHTML = rating > 0 ? "&#128077; Thanks!" : "&#128078; Saved!";
    } else {
      alert("Đã ghi nhận phản hồi thành công!");
    }
    if (activeView === "ops" && activeSub === "feedback") render();
  } else {
    alert("Gửi feedback thất bại: " + ((res && res.error) || "Lỗi kết nối"));
  }
}

function renderFeedbackView(d) {
  setTimeout(() => loadFeedbackData(), 0);
  return `
  <div class="card" style="border-color:var(--accent);background:var(--accent-soft)">
    <b>Feedback Loop System & Continuous Learning</b>
    <div class="r" style="margin-top:4px">
      Hệ thống thu thập phản hồi người dùng (Thumbs Up/Down, lỗi, nhận xét sửa đổi). Các phản hồi tiêu cực kèm ghi chú sẽ tự động được hợp nhất thành Fact Memory hoặc export sang Dataset Eval cho regression testing.
    </div>
  </div>
  <div id="feedback-body">
    <div class="card empty">Đang tải dữ liệu feedback...</div>
  </div>
  `;
}

async function loadFeedbackData() {
  const root = document.getElementById("feedback-body");
  if (!root) return;

  let stats = { total: 0, positive: 0, negative: 0, satisfaction_rate: 0.0,
    assistant_replies: 0, feedback_rate: 0.0, negative_feedback_rate: 0.0, categories: {} };
  let feedbacks = [];

  try {
    stats = await (await fetch("/api/feedback/stats")).json();
    const res = await (await fetch("/api/feedback")).json();
    feedbacks = res.feedbacks || [];
  } catch (e) {
    console.error("Failed to load feedback data:", e);
    const el = document.getElementById("feedback-body");
    if (el) el.innerHTML = '<div class="card empty" style="color:var(--bad)">Lỗi khi tải dữ liệu feedback.</div>';
    return;
  }

  if (activeView !== "ops" || activeSub !== "feedback" || !document.getElementById("feedback-body")) return;

  let html = `
  <h2>Feedback quality metrics</h2>
  <div class="tiles" style="grid-template-columns:repeat(auto-fill,minmax(180px,1fr))">
    ${metricTile(stats.total, "total feedback", "Tổng lượt thumbs-up/down đã nhận. Dùng cùng feedback coverage; bản thân số này không phản ánh tổng số turn.", "box")}
    ${metricTile(`${stats.satisfaction_rate}%`, "rated satisfaction", "Tỷ lệ thumbs-up trên các lượt đã được rating. Chỉ phản ánh nhóm người dùng chủ động gửi feedback.", "box")}
    ${metricTile(`${stats.feedback_rate}%`, "feedback coverage", "Tỷ lệ feedback trên tổng assistant replies. Coverage thấp nghĩa là satisfaction rate có cỡ mẫu nhỏ.", "box")}
    ${metricTile(`${stats.negative_feedback_rate}%`, "negative / reply", "Tỷ lệ thumbs-down trên tổng assistant replies. Dùng làm KPI chất lượng thực tế theo thời gian.", "box")}
    ${metricTile(stats.positive, "positive ratings", "Số thumbs-up. Dùng để xem tuyệt đối cùng với feedback coverage.", "box")}
    ${metricTile(stats.negative, "negative ratings", "Số thumbs-down. Phân loại bên dưới giúp chọn regression case hoặc lỗi cần sửa.", "box")}
    ${metricTile(stats.assistant_replies, "assistant replies", "Mẫu số dùng để tính feedback coverage và negative/reply. Đây là các message assistant đã lưu trong chat history.", "box")}
    ${metricTile(D && D.harness_version ? `<a class="reveal" onclick="location.hash='ops/harness'"><code>${esc(D.harness_version.id)}</code></a>` : "—", "active version", "Fingerprint của harness version hiện tại. Bấm để xem chi tiết cấu hình và so sánh phiên bản trong tab Harness version.", "box")}
  </div>

  <h2>Categories Breakdown</h2>
  <div class="card">
    ${Object.keys(stats.categories || {}).length > 0 
      ? Object.entries(stats.categories).map(([cat, count]) => `<span class="pill" style="margin-right:8px">${esc(cat)}: ${count}</span>`).join("")
      : '<div class="empty">Chưa có phân loại lỗi nào</div>'}
  </div>

  <h2>Recent User Feedbacks</h2>
  ${feedbacks.length > 0 ? table(
    ["ID", "Session", "Rating", "Category", "User Comment / Correction", "Created At"],
    feedbacks.map(f => `<tr>
      <td>${f.id}</td>
      <td class="meta">${esc(f.session_id)}</td>
      <td><span class="pill ${f.rating > 0 ? "pass" : "fail"}">${f.rating > 0 ? `${icon("thumbs-up")} +1` : `${icon("thumbs-down")} -1`}</span></td>
      <td><code>${esc(f.category || "general")}</code></td>
      <td>${esc(f.comment || "—")}</td>
      <td class="meta">${esc((f.created_at || "").replace("T", " ").slice(0, 19))}</td>
    </tr>`)
  ) : '<div class="card empty">Chưa có dữ liệu feedback nào</div>'}
  `;

  root.innerHTML = html;
}
