// tini dashboard — lead board: the same leads as the table, one column per status, drag a
// card to another column to change its status. Reuses changeLeadStatus() (views.js), so a
// drop goes through the same POST /api/crm/leads/update-status as the dropdown.
// Classic <script>, shared scope.

const KANBAN_COLUMNS = [
  ["NEW", "Vừa quét"],
  ["CONTACTED", "Đã liên hệ"],
  ["RESPONDED", "Phản hồi"],
  ["WON", "Thành công"],
  ["CANCELLED", "Đã huỷ"],
];

let crmLeadsView = "table";   // "table" | "board"
try { crmLeadsView = localStorage.getItem("tini-crm-leads-view") === "board" ? "board" : "table"; } catch (e) {}

function setCrmLeadsView(view) {
  crmLeadsView = view === "board" ? "board" : "table";
  try { localStorage.setItem("tini-crm-leads-view", crmLeadsView); } catch (e) {}
  const box = document.getElementById("crm-leads-container");
  if (box) box.innerHTML = renderCrmLeadsHTML();
}

function crmViewToggleHTML() {
  const btn = (view, label) =>
    `<button class="filter-pill ${crmLeadsView === view ? "active" : ""}" type="button" onclick="setCrmLeadsView('${view}')">${label}</button>`;
  return `<div style="display:flex;gap:4px">${btn("table", "Bảng")}${btn("board", "Kanban")}</div>`;
}

function kanbanCardHTML(lead) {
  return `<div class="kb-card" draggable="true" data-lead="${Number(lead.id)}"
      onclick="openLeadDetailModal(${Number(lead.id)})"
      ondragstart="kanbanDragStart(event)" ondragend="this.classList.remove('dragging')">
    <div class="kb-card-name"><span class="${esc(lead.channel_id)}">${socialChannelIcon(lead.channel_id)}</span> ${esc(lead.author_name || "Không rõ")}</div>
    <div class="kb-card-text">${esc(lead.ai_reason || lead.content_snippet || "")}</div>
    <div class="kb-card-foot">${crmIntentBadge(lead)}</div>
  </div>`;
}

function kanbanBoardHTML(leads) {
  return `<div class="kb-board">${KANBAN_COLUMNS.map(([status, label]) => {
    const cards = leads.filter(l => (l.status || "NEW") === status);
    return `<section class="kb-col" data-status="${status}"
        ondragover="event.preventDefault();this.classList.add('over')"
        ondragleave="this.classList.remove('over')"
        ondrop="kanbanDrop(event, '${status}')">
      <header><b>${label}</b><span class="meta">${cards.length}</span></header>
      <div class="kb-cards">${cards.map(kanbanCardHTML).join("") || `<div class="meta kb-empty">Trống</div>`}</div>
    </section>`;
  }).join("")}</div>`;
}

function kanbanDragStart(event) {
  event.dataTransfer.setData("text/plain", event.currentTarget.dataset.lead);
  event.dataTransfer.effectAllowed = "move";
  event.currentTarget.classList.add("dragging");
}

function kanbanDrop(event, status) {
  event.preventDefault();
  event.currentTarget.classList.remove("over");
  const id = Number(event.dataTransfer.getData("text/plain"));
  const lead = crmLeadsList.find(l => l.id === id);
  if (!lead || (lead.status || "NEW") === status) return;
  changeLeadStatus(id, status);   // POSTs, then reloads the list and repaints
}
