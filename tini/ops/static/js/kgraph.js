// tini dashboard — Knowledge graph on #tools/graph (spec 032).
// See what the agent is given for an entity, approve or reject facts the model proposed from
// chat, hide a fact that is no longer true, delete a wrong one, name an alias.
// Data: /api/kg/*. Classic <script>, shared scope.

let kgQuery = "";
let kgEntities = [];
let kgProposals = [];
let kgSelected = null;     // entity view from GET /api/kg/entities?id=
let kgNote = "";

async function kgJson(url, body) {
  const res = await fetch(url, body ? {method: "POST", headers: {"Content-Type": "application/json"},
                                       body: JSON.stringify(body)} : undefined);
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || res.statusText);
  return data;
}

function kgPaint() {
  const box = document.getElementById("kg-panel");
  if (box) { box.innerHTML = kgPanelHTML(); refreshIcons(); }
}

async function kgLoad() {
  try {
    kgEntities = (await kgJson("/api/kg/entities?q=" + encodeURIComponent(kgQuery))).entities || [];
    kgProposals = (await kgJson("/api/kg/proposals")).proposals || [];
    if (kgSelected) await kgOpen(kgSelected.entity.id, true);
  } catch (e) { kgNote = String(e.message || e); }
  kgPaint();
}

async function kgOpen(id, quiet) {
  try { kgSelected = await kgJson("/api/kg/entities?id=" + id); kgNote = ""; }
  catch (e) { kgSelected = null; kgNote = String(e.message || e); }
  if (!quiet) kgPaint();
}

async function kgAct(url, body) {
  try { await kgJson(url, body); kgNote = ""; } catch (e) { kgNote = String(e.message || e); }
  await kgLoad();
}

function kgSearch(value) {
  kgQuery = value;
  clearTimeout(kgSearch.t);
  kgSearch.t = setTimeout(async () => {   // wait for a pause in typing; repaint only the list
    kgEntities = (await kgJson("/api/kg/entities?q=" + encodeURIComponent(kgQuery))).entities || [];
    const list = document.getElementById("kg-list");
    if (list) { list.innerHTML = kgListHTML(); refreshIcons(); }
  }, 250);
}

function kgAddAlias() {
  const input = document.getElementById("kg-alias");
  if (input && input.value.trim()) kgAct("/api/kg/alias", {entity_id: kgSelected.entity.id, alias: input.value.trim()});
}

function kgListHTML() {
  return kgEntities.map(e => `<a class="kg-item ${kgSelected && kgSelected.entity.id === e.id ? "on" : ""}"
      onclick="kgOpen(${e.id})"><b>${esc(e.name)}</b><span class="meta">${esc(e.type)}</span></a>`).join("")
    || `<div class="meta" style="padding:8px">Không có thực thể nào.</div>`;
}

function kgProposalsHTML() {
  if (!kgProposals.length) return `<div class="meta">Không có fact nào đang chờ duyệt.</div>`;
  return `<table><thead><tr><th>Fact model đề xuất</th><th>Ngày</th><th>Độ chắc</th><th></th></tr></thead><tbody>${
    kgProposals.map(p => `<tr><td>${esc(p.src_name)} <span class="meta">(${esc(p.src_type)})</span>
      <b>${esc(p.rel)}</b> ${esc(p.dst_name)} <span class="meta">(${esc(p.dst_type)})</span></td>
      <td>${esc(p.ts.slice(0, 10))}</td><td>${Math.round(p.confidence * 100)}%</td>
      <td><button class="save" onclick="kgAct('/api/kg/proposals/approve',{id:${p.id}})">Duyệt</button>
          <button class="save ghost" onclick="kgAct('/api/kg/proposals/reject',{id:${p.id}})">Từ chối</button></td></tr>`).join("")
  }</tbody></table>`;
}

function kgDetailHTML() {
  if (!kgSelected) return `<div class="card empty">Chọn một thực thể bên trái để xem agent nhìn thấy gì về nó.</div>`;
  const v = kgSelected, e = v.entity;
  const rows = v.edges.map(x => `<tr class="${x.status === "superseded" ? "kg-off" : ""}">
      <td>${esc(x.src_name)} <b>${esc(x.rel)}</b> ${esc(x.dst_name)}</td>
      <td>${esc(x.ts.slice(0, 10))}</td><td class="meta">${esc(x.source_ref)}</td>
      <td>${x.status === "superseded"
        ? `<button class="save ghost" onclick="kgAct('/api/kg/edge/status',{id:${x.id},status:'active'})">Khôi phục</button>`
        : `<button class="save ghost" onclick="kgAct('/api/kg/edge/status',{id:${x.id},status:'superseded'})">Ẩn</button>`}
        <button class="save ghost" onclick="if(confirm('Xoá hẳn fact này?'))kgAct('/api/kg/edge/delete',{id:${x.id}})">Xoá</button></td></tr>`).join("");
  return `<h2>${esc(e.name)} <span class="meta">${esc(e.type)}</span></h2>
    <div class="meta" style="margin-bottom:8px">Tên khác: ${v.aliases.map(esc).join(", ") || "chưa có"}</div>
    <div class="kg-alias-row">
      <label class="fld">Thêm tên khác
        <input id="kg-alias" placeholder="vd: Công ty A" onfocus="markEditing()" onkeydown="if(event.key==='Enter')kgAddAlias()"></label>
      <button class="save" onclick="kgAddAlias()">Thêm</button>
    </div>
    <h3>Agent nhìn thấy gì</h3>
    <pre class="kg-context">${esc(v.context) || "(không có gì: thực thể này chưa có thông tin hay liên kết nào)"}</pre>
    <h3>Các fact liên quan</h3>
    ${rows ? `<table><thead><tr><th>Fact</th><th>Ngày</th><th>Nguồn</th><th></th></tr></thead><tbody>${rows}</tbody></table>`
           : `<div class="meta">Chưa có fact nào.</div>`}`;
}

function kgPanelHTML() {
  return `${kgNote ? `<div class="card" style="color:var(--bad,#b00)">${esc(kgNote)}</div>` : ""}
    <h2>Fact chờ duyệt <span class="meta">(${kgProposals.length})</span></h2>${kgProposalsHTML()}
    <h2>Thực thể</h2>
    <div class="kg-layout">
      <div class="kg-side">
        <div class="crm-search-box"><span class="crm-search-icon">${icon("search")}</span>
          <input class="crm-search-input" placeholder="Tìm theo tên..." value="${esc(kgQuery)}"
                 onfocus="markEditing()" oninput="kgSearch(this.value)"></div>
        <div id="kg-list" class="kg-list">${kgListHTML()}</div>
      </div>
      <div class="kg-main">${kgDetailHTML()}</div>
    </div>`;
}

function kgraphView() {
  setTimeout(kgLoad, 0);
  setTimeout(lessonsLoad, 0);   // js/lessons.js
  return `<div class="meta" style="margin-bottom:12px">Đồ thị tri thức: những gì hệ thống biết về khách hàng và
    cách chúng liên kết. Phần "Agent nhìn thấy gì" là đúng đoạn văn agent nhận khi bạn nhắc tên thực thể.</div>
    <div id="kg-panel">${kgPanelHTML()}</div>
    <div class="card" id="lessons-panel" style="margin-top:16px">${lessonsHTML()}</div>`;
}
