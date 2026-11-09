// tini dashboard — lessons waiting for approval, on #tools/graph under the knowledge graph.
// A model proposes them from feedback and lead outcomes (tini/memory/lessons.py); approving
// one appends it to the marketing brain's references/history.md. Classic <script>, shared scope.

let lessonList = [];
let lessonNote = "";

async function lessonsLoad() {
  try { lessonList = (await kgJson("/api/lessons")).lessons || []; lessonNote = ""; }
  catch (e) { lessonNote = String(e.message || e); }
  const box = document.getElementById("lessons-panel");
  if (box) box.innerHTML = lessonsHTML();
}

async function lessonAct(action, id) {
  try {
    const r = await kgJson("/api/lessons/" + action, {id});
    lessonNote = r.written_to ? "Đã thêm vào " + r.written_to : "";
  } catch (e) { lessonNote = String(e.message || e); }
  const note = lessonNote;
  await lessonsLoad();
  lessonNote = note;
  const box = document.getElementById("lessons-panel");
  if (box) box.innerHTML = lessonsHTML();
}

function lessonsHTML() {
  const KIND = {preference: "Sở thích", hypothesis: "Giả thuyết"};
  const rows = lessonList.map(p => `<tr><td style="white-space:nowrap"><span class="pill">${KIND[p.kind] || esc(p.kind)}</span></td>
      <td>${esc(p.lesson)}${p.evidence ? `<div class="meta">Bằng chứng: ${esc(p.evidence)}</div>` : ""}</td>
      <td class="meta">${esc(p.applies_to)}</td><td class="meta" style="white-space:nowrap">${esc((p.created_at || "").slice(0, 10))}</td>
      <td style="white-space:nowrap"><button class="save" onclick="lessonAct('approve',${p.id})">Duyệt</button>
          <button class="save ghost" onclick="lessonAct('reject',${p.id})">Từ chối</button></td></tr>`).join("");
  return `<h3 style="margin:0 0 6px">Bài học chờ duyệt</h3>
    <div class="meta" style="margin-bottom:10px">Đề xuất từ feedback và kết quả lead. Bài được duyệt
      sẽ được ghi vào marketing brain (references/history.md) và dùng cho các lần viết sau.</div>
    ${lessonNote ? `<div class="meta" style="margin-bottom:8px">${esc(lessonNote)}</div>` : ""}
    ${rows ? `<table><thead><tr><th>Loại</th><th>Bài học</th><th>Áp dụng cho</th><th>Ngày</th><th></th></tr></thead>
      <tbody>${rows}</tbody></table>` : `<div class="meta">Chưa có bài học nào đang chờ duyệt.</div>`}`;
}
