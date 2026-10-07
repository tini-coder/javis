// tini dashboard — Background agents (spec 031) on #tools/subagents.
// Agents run on the server (tini/subagents/background.py): on a schedule or via
// "Chạy ngay". Warnings/urgent findings land in the chat dock; this panel lists
// the agents, edits them, and shows run history. Classic <script>, shared scope.

let bgAgents = null;          // {agents, runs, tools} from GET /api/agents
let bgAgentsAt = 0;
let bgEditing = null;         // agent being edited in the modal (copy), or null
const BG_LEVEL_STYLE = {urgent: "fail", warning: "live", info: ""};

async function loadBgAgents(force = false){
  if (!force && Date.now() - bgAgentsAt < 5000) return;
  bgAgentsAt = Date.now();
  try { bgAgents = await (await fetch("/api/agents")).json(); }
  catch (e) { bgAgents = {agents: [], runs: [], tools: [], error: String(e)}; }
  const box = document.getElementById("bg-agents");
  if (box) box.innerHTML = bgAgentsHTML(false);
}

function bgSchedule(a){
  if (a.schedule === "interval") return `mỗi ${a.every_minutes >= 60 && a.every_minutes % 60 === 0 ? `${a.every_minutes / 60} giờ` : `${a.every_minutes} phút`}`;
  if (a.schedule === "daily") return `hằng ngày ${a.daily_at}`;
  return "thủ công";
}
function bgWhen(iso){ return iso ? iso.replace("T", " ").slice(5, 16) : "—"; }

function bgAgentsHTML(load = true){
  if (load) setTimeout(loadBgAgents, 0);
  if (!bgAgents) return `<section class="bg-agents"><div class="card empty">Đang tải background agents...</div></section>`;
  const runsBy = {};
  (bgAgents.runs || []).forEach(r => { (runsBy[r.agent_id] = runsBy[r.agent_id] || []).push(r); });
  const anyRunning = (bgAgents.agents || []).some(a => a.running);
  if (anyRunning) setTimeout(() => loadBgAgents(true), 3000);
  const cards = (bgAgents.agents || []).map(a => {
    const last = (runsBy[a.id] || [])[0];
    return `<article class="card bg-agent ${a.enabled ? "" : "off"}">
      <div class="bg-agent-head">
        <b>${icon(a.icon || "bot")} ${esc(a.name)}</b>
        <label class="vault-switch" title="${a.enabled ? "Đang bật" : "Đang tắt"}"><input type="checkbox" ${a.enabled ? "checked" : ""}
          onchange="toggleBgAgent('${esc(a.id)}', this.checked)"><span></span></label>
      </div>
      <div class="meta bg-agent-goal">${esc(a.goal.slice(0, 140))}${a.goal.length > 140 ? "…" : ""}</div>
      <div class="bg-agent-meta">
        <span>${esc(bgSchedule(a))}</span><span>báo từ: ${esc(a.notify_level)}</span>
        <span>tools: ${esc((a.tools || []).join(", ") || "không")}</span>
      </div>
      <div class="bg-agent-meta">
        ${a.running ? `<span class="subagent-status live">đang chạy</span>`
          : `<span>lần tới: ${a.enabled && a.next_run_at ? esc(bgWhen(a.next_run_at)) : "—"}</span>`}
        ${last ? `<span>lần cuối: ${esc(bgWhen(last.started_at))} · <span class="subagent-status ${BG_LEVEL_STYLE[last.level] || (last.status === "failed" ? "fail" : "")}">${esc(last.status === "failed" ? "lỗi" : last.level || last.status)}</span>${last.notified ? " · đã báo" : last.note === "deduped" ? " · trùng, không báo" : ""}</span>` : ""}
      </div>
      <div class="bg-agent-actions">
        <button class="save" onclick="runBgAgent('${esc(a.id)}')" ${a.running ? "disabled" : ""}>Chạy ngay</button>
        <button class="save ghost" onclick="editBgAgent('${esc(a.id)}')">Sửa</button>
      </div>
    </article>`;
  }).join("");
  const runs = (bgAgents.runs || []).slice(0, 12).map(r => `
    <details class="bg-run">
      <summary><span class="subagent-status ${BG_LEVEL_STYLE[r.level] || (r.status === "failed" ? "fail" : "")}">${esc(r.status === "failed" ? "lỗi" : r.level || r.status)}</span>
        <b>${esc(r.agent_name || r.agent_id)}</b> · ${esc(r.title || "")} <span class="meta">${esc(bgWhen(r.started_at))}${r.notified ? " · đã báo vào chat" : ""}</span></summary>
      <pre>${esc(r.result || "")}</pre>
    </details>`).join("");
  return `<section class="bg-agents">
    <div class="subagent-toolbar"><h2 style="margin:0">Background agents</h2>
      <button class="save ghost" onclick="editBgAgent(null)">+ Agent mới</button></div>
    <div class="meta" style="margin-bottom:10px">Chạy theo lịch khi dashboard đang chạy. Cảnh báo từ mức đã chọn trở lên được gửi vào khung chat; cùng một cảnh báo chỉ gửi một lần trong 24 giờ.</div>
    <div class="bg-agent-grid">${cards || `<div class="card empty">Chưa có agent.</div>`}</div>
    ${runs ? `<div class="bg-runs"><div class="u" style="margin:14px 0 6px">Lịch sử chạy</div>${runs}</div>` : ""}
    ${bgEditing ? bgEditorHTML() : ""}
  </section>`;
}

function bgEditorHTML(){
  const a = bgEditing, tools = bgAgents.tools || [];
  const opt = (v, cur, label) => `<option value="${v}" ${cur === v ? "selected" : ""}>${label}</option>`;
  return `<div class="crm-modal-back" onclick="if(event.target===this)closeBgEditor()"><section class="crm-modal bg-editor" onclick="event.stopPropagation()">
    <h3 style="margin:0 0 10px">${a.id ? "Sửa agent" : "Agent mới"}</h3>
    <label class="fld">Tên<input id="bg-name" value="${esc(a.name || "")}" oninput="markEditing()"></label>
    <label class="fld">Icon (hiện trên timeline ở Overview)<select id="bg-icon" onchange="markEditing()">
      ${Object.entries(bgAgents.icons || {bot: "Chung"}).map(([k, label]) => opt(k, a.icon || "bot", esc(label))).join("")}</select></label>
    <label class="fld">Mục tiêu (agent sẽ làm gì, báo gì)<textarea id="bg-goal" rows="5" oninput="markEditing()">${esc(a.goal || "")}</textarea></label>
    <div class="subagent-fields">
      <label class="fld">Lịch<select id="bg-schedule" onchange="markEditing()">
        ${opt("manual", a.schedule, "Thủ công")}${opt("interval", a.schedule, "Mỗi N phút")}${opt("daily", a.schedule, "Hằng ngày")}</select></label>
      <label class="fld">Mỗi (phút, ≥15)<input id="bg-every" type="number" min="15" value="${esc(String(a.every_minutes || 60))}" oninput="markEditing()"></label>
      <label class="fld">Lúc (HH:MM)<input id="bg-daily" value="${esc(a.daily_at || "08:00")}" oninput="markEditing()"></label>
      <label class="fld">Báo vào chat từ mức<select id="bg-level" onchange="markEditing()">
        ${opt("info", a.notify_level, "info (mọi kết quả)")}${opt("warning", a.notify_level, "warning")}${opt("urgent", a.notify_level, "chỉ urgent")}</select></label>
    </div>
    <label class="fld">Tools (chỉ đọc; tool gửi/xoá/ghi bị chặn)<select id="bg-tools" multiple size="6" onchange="markEditing()">
      ${tools.map(t => `<option value="${esc(t)}" ${(a.tools || []).includes(t) ? "selected" : ""}>${esc(t)}</option>`).join("")}</select></label>
    <label class="conn-check"><input type="checkbox" id="bg-enabled" ${a.enabled ? "checked" : ""}> Bật</label>
    <div class="bg-editor-actions">
      ${a.id ? `<button class="save ghost danger" onclick="deleteBgAgent('${esc(a.id)}')">Xoá</button>` : "<span></span>"}
      <span><button class="save ghost" onclick="closeBgEditor()">Huỷ</button>
      <button class="save" onclick="saveBgAgent()">Lưu</button></span>
    </div>
    <div class="meta" id="bg-msg"></div>
  </section></div>`;
}

async function bgPost(path, body){
  const res = await fetch(path, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
  const out = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(out.error || `HTTP ${res.status}`);
  return out;
}
function bgRepaint(){ const box = document.getElementById("bg-agents"); if (box) box.innerHTML = bgAgentsHTML(false); }

function editBgAgent(id){
  const found = id && (bgAgents.agents || []).find(a => a.id === id);
  bgEditing = found ? JSON.parse(JSON.stringify(found))
                    : {name: "", goal: "", tools: [], schedule: "daily", every_minutes: 60, daily_at: "08:00", notify_level: "warning", enabled: true};
  markEditing(); bgRepaint();
}
function closeBgEditor(){ bgEditing = null; editing = false; bgRepaint(); }

async function saveBgAgent(){
  const val = id => document.getElementById(id).value;
  const body = {id: bgEditing.id, name: val("bg-name"), icon: val("bg-icon"), goal: val("bg-goal"), schedule: val("bg-schedule"),
                every_minutes: Number(val("bg-every")), daily_at: val("bg-daily"), notify_level: val("bg-level"),
                tools: [...document.getElementById("bg-tools").selectedOptions].map(o => o.value),
                enabled: document.getElementById("bg-enabled").checked};
  try { await bgPost("/api/agents/save", body); closeBgEditor(); loadBgAgents(true); }
  catch (e) { document.getElementById("bg-msg").textContent = "Lỗi: " + e.message; }
}
async function deleteBgAgent(id){
  if (!confirm("Xoá agent này và lịch sử chạy của nó?")) return;
  await bgPost("/api/agents/delete", {id}); closeBgEditor(); loadBgAgents(true);
}
async function toggleBgAgent(id, on){
  const a = (bgAgents.agents || []).find(x => x.id === id);
  if (!a) return;
  await bgPost("/api/agents/save", {...a, enabled: on}); loadBgAgents(true);
}
async function runBgAgent(id){
  await bgPost("/api/agents/run", {id});
  const a = (bgAgents.agents || []).find(x => x.id === id);
  if (a) a.running = true;
  bgRepaint(); setTimeout(() => loadBgAgents(true), 1500);
}
