// tini dashboard — CRM > Workflows. Build a workflow by dragging blocks (n8n
// style), then apply it to leads. Everything is stored and RUN on the server
// (tini/services/workflows.py); this file only draws it. An Action block drafts
// a message for review — nothing is ever sent from here.
// Classic <script>, shared global scope (no build step).

const SEQUENCE_NODE_TYPES = {
  action: {label: "Action", icon: "↗", color: "blue", help: "Draft a message for review"},
  delay: {label: "Delay", icon: "◷", color: "gold", help: "Wait before the next step"},
  condition: {label: "If / Else", icon: "◇", color: "purple", help: "Branch: replied / converted"},
  mutation: {label: "Tag / Status", icon: "#", color: "green", help: "Update the lead in CRM"},
  safeguard: {label: "Safeguard", icon: "!", color: "red", help: "Stop if replied / converted"},
};
const LEAD_STATUSES = ["NEW", "CONTACTED", "RESPONDED", "WON", "CANCELLED"];

let wfData = null;             // {workflows, runs, drafts} from GET /api/workflows
let wfLeads = [];              // leads to apply a workflow to
let wfSelectedId = null;       // workflow shown on the list page
let wfLeadPick = new Set();    // lead ids ticked for "Apply"
let wfLeadFilter = "";
let wfNotice = "";             // result of the last action, shown on the page
let wfOpenRun = null;          // run whose event log is expanded
let wfRunEvents = [];
let wfShownLeadIds = [];       // leads passing the filter, for "Select shown"

function wfSelectShown(){ wfShownLeadIds.forEach(id => wfLeadPick.add(id)); paintWorkflowPage(); }

// --- data -------------------------------------------------------------------

async function wfPost(path, body){
  const res = await fetch(path, {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)});
  const out = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(out.error || `HTTP ${res.status}`);
  return out;
}

async function loadWorkflows(){
  try {
    const [w, l] = await Promise.all([
      fetch("/api/workflows").then(r => r.json()),
      fetch("/api/social-leads/leads").then(r => r.json()),
    ]);
    wfData = w; wfLeads = l.leads || [];
    if (!wfSelectedId || !wfData.workflows.some(x => x.id === wfSelectedId))
      wfSelectedId = wfData.workflows[0] ? wfData.workflows[0].id : null;
  } catch(e){ wfNotice = "Could not load workflows: " + e; }
  paintWorkflowPage();
}

function paintWorkflowPage(){
  const el = document.getElementById("workflow-page");
  if (el) el.innerHTML = workflowPageHTML();
}

// --- list page ----------------------------------------------------------------

function renderWorkflowManagerHTML(){
  setTimeout(loadWorkflows, 0);
  return `<div id="workflow-page">${workflowPageHTML()}</div>`;
}

// Blocks in the order a run walks them, from the start block along first edges.
function workflowWalk(graph){
  const nodes = graph.nodes || [], edges = graph.edges || [];
  const targets = new Set(edges.map(e => e.to));
  const out = [], seen = new Set();
  let node = nodes.find(n => !targets.has(n.id));
  while (node && !seen.has(node.id)){
    seen.add(node.id); out.push(node);
    const next = edges.find(e => e.from === node.id);
    node = next && nodes.find(n => n.id === next.to);
  }
  return out.concat(nodes.filter(n => !seen.has(n.id)));
}

function blockSummary(node){
  const c = node.config || {};
  if (node.type === "action") return `${c.channel || "email"}: ${(c.message || "").slice(0, 60)}`;
  if (node.type === "delay") return `wait ${c.amount} ${c.unit}`;
  if (node.type === "condition") return `if lead ${c.event}`;
  if (node.type === "mutation") return [c.status && `status ${c.status}`, c.tag && `tag "${c.tag}"`].filter(Boolean).join(", ");
  return "stop if replied / converted";
}

function workflowPageHTML(){
  if (!wfData) return `<div class="card empty">Loading workflows...</div>`;
  const wf = wfData.workflows.find(x => x.id === wfSelectedId);
  const list = wfData.workflows.map(x => `
    <div class="workflow-card ${wf && x.id === wf.id ? "active" : ""}" onclick="wfSelectedId='${esc(x.id)}';paintWorkflowPage()">
      <div class="workflow-card-head"><span>${esc(x.name)}</span>
        <div class="workflow-card-actions">
          <button class="save ghost wf-card-edit" type="button" onclick="event.stopPropagation();location.hash='#crm/workflows/${esc(x.id)}'">Edit</button>
        </div></div>
      <div class="workflow-card-copy">${(x.graph.nodes || []).length} blocks · ${x.active_runs} active run(s)</div>
      <div class="workflow-card-tagline">${x.errors.length
        ? `<span class="workflow-badge muted">needs fixing</span>` : `<span class="workflow-badge">ready</span>`}</div>
    </div>`).join("");
  return `<div class="workflow-manager">
    ${wfNotice ? `<div class="card">${esc(wfNotice)}</div>` : ""}
    <div class="workflow-grid">
      <aside class="workflow-list-panel">
        <div class="workflow-list-header"><div class="section-title">Workflows</div>
          <button class="workflow-list-add" type="button" onclick="location.hash='#crm/workflows/new'" aria-label="Create workflow">+</button></div>
        ${list || `<div class="meta">No workflows yet. Press + to build one.</div>`}
      </aside>
      <section class="workflow-detail-panel">${wf ? workflowDetailHTML(wf) : `<div class="meta">Select or create a workflow.</div>`}</section>
    </div>
    ${draftsHTML()}
    ${runsHTML()}
  </div>`;
}

function workflowDetailHTML(wf){
  const steps = workflowWalk(wf.graph).map((n, i) => `
    <div class="workflow-step"><div class="workflow-step-index">${i + 1}</div>
      <div class="workflow-step-copy"><strong>${esc(SEQUENCE_NODE_TYPES[n.type]?.label || n.type)}</strong>
      <span>${esc(blockSummary(n))}</span></div></div>`).join("");
  const q = wfLeadFilter.toLowerCase();
  const leads = wfLeads.filter(l => !q || `${l.author_name} ${l.status} ${l.intent_level} ${l.content_snippet}`.toLowerCase().includes(q));
  wfShownLeadIds = leads.map(l => l.id);
  const leadRows = leads.map(l => `
    <label class="conn-check wf-lead"><input type="checkbox" ${wfLeadPick.has(l.id) ? "checked" : ""}
      onchange="this.checked ? wfLeadPick.add(${l.id}) : wfLeadPick.delete(${l.id});paintWorkflowPage()">
      <b>${esc(l.author_name || "Lead")}</b> <span class="meta">${esc(l.status)} · ${esc(l.intent_level)} · ${esc((l.content_snippet || "").slice(0, 70))}</span></label>`).join("");
  return `
    <div class="workflow-detail-head"><div><div class="meta">Selected workflow</div><h3>${esc(wf.name)}</h3></div>
      <div><button class="save ghost" onclick="location.hash='#crm/workflows/${esc(wf.id)}'">Edit</button>
      <button class="save ghost danger" onclick="deleteWorkflow('${esc(wf.id)}')">Delete</button></div></div>
    <div class="workflow-step-list">${steps || `<div class="meta">No blocks yet.</div>`}</div>
    ${wf.errors.length ? `<div class="card wf-errors"><b>Fix before applying:</b><ul>${wf.errors.map(e => `<li>${esc(e)}</li>`).join("")}</ul></div>` : ""}
    <div class="workflow-run-controls">
      <div class="section-title">Apply to leads</div>
      <input class="wf-filter" placeholder="Filter leads by name, status, intent, text..." value="${esc(wfLeadFilter)}"
        oninput="wfLeadFilter=this.value;paintWorkflowPage();const f=document.querySelector('.wf-filter');f.focus();f.setSelectionRange(f.value.length,f.value.length)">
      <div class="wf-lead-tools"><button class="save ghost" onclick="wfSelectShown()">Select shown (${leads.length})</button>
        <button class="save ghost" onclick="wfLeadPick.clear();paintWorkflowPage()">Clear</button></div>
      <div class="wf-lead-list">${leadRows || `<div class="meta">No leads match.</div>`}</div>
      <button class="save" ${wf.errors.length || !wfLeadPick.size ? "disabled" : ""} onclick="applyWorkflow('${esc(wf.id)}')">
        Apply to ${wfLeadPick.size} lead(s)</button>
    </div>`;
}

function draftsHTML(){
  const drafts = wfData.drafts || [];
  if (!drafts.length) return "";
  return `<div class="workflow-run-panel"><div class="section-title">Messages to review and send (${drafts.length})</div>
    <div class="meta">Tini drafted these; send them yourself from your account, then mark them sent.</div>
    ${drafts.map(d => `<div class="workflow-run-item">
      <div class="workflow-run-head"><strong>${esc(d.lead_name)}</strong><span class="workflow-status">${esc(d.channel)}</span></div>
      ${d.subject ? `<div><b>${esc(d.subject)}</b></div>` : ""}
      <div class="wf-draft-body">${esc(d.body)}</div>
      <div class="wf-draft-actions">
        <button class="save ghost" onclick="navigator.clipboard.writeText(${esc(JSON.stringify(d.body))})">Copy</button>
        ${d.post_url ? `<a class="save ghost" href="${esc(d.post_url)}" target="_blank" rel="noopener">Open post</a>` : ""}
        <button class="save" onclick="markDraft(${d.id},'sent')">Mark sent</button>
        <button class="save ghost danger" onclick="markDraft(${d.id},'discarded')">Discard</button>
      </div></div>`).join("")}</div>`;
}

function runsHTML(){
  const runs = wfData.runs || [];
  return `<div class="workflow-run-panel"><div class="section-title">Runs</div>
    ${runs.length ? runs.map(r => `<div class="workflow-run-item" onclick="toggleRunEvents(${r.id})">
      <div class="workflow-run-head"><strong>${esc(r.lead_name)} · ${esc(r.workflow_name)}</strong>
        <span class="workflow-status ${esc(r.status)}">${esc(r.status)}</span></div>
      <div class="meta">${esc(r.last_event || "")}${r.current_label && ["running", "waiting"].includes(r.status) ? ` · at ${esc(r.current_label)}` : ""} · ${esc(r.updated_at)} UTC</div>
      ${["running", "waiting"].includes(r.status) ? `<button class="save ghost danger" onclick="event.stopPropagation();stopRun(${r.id})">Stop</button>` : ""}
      ${wfOpenRun === r.id ? `<ol class="wf-events">${wfRunEvents.map(e => `<li>${esc(e.created_at)} · ${esc(e.detail)}</li>`).join("")}</ol>` : ""}
    </div>`).join("") : `<div class="meta">No runs yet. Apply a workflow to leads to start one.</div>`}</div>`;
}

async function wfAction(fn){
  try { wfNotice = (await fn()) || ""; } catch(e){ wfNotice = "Error: " + e.message; }
  await loadWorkflows();
}
function applyWorkflow(id){
  return wfAction(async () => {
    const out = await wfPost("/api/workflows/apply", {workflow_id: id, lead_ids: [...wfLeadPick]});
    wfLeadPick.clear();
    const skipped = out.skipped.length ? `, ${out.skipped.length} skipped (${[...new Set(out.skipped.map(s => s.reason))].join("; ")})` : "";
    return `Started ${out.started.length} run(s)${skipped}.`;
  });
}
function deleteWorkflow(id){
  if (!confirm("Delete this workflow? Its active runs will be stopped.")) return;
  return wfAction(async () => { await wfPost("/api/workflows/delete", {id}); wfSelectedId = null; return "Workflow deleted."; });
}
function stopRun(id){ return wfAction(async () => { await wfPost("/api/workflows/stop", {run_id: id}); return "Run stopped."; }); }
function markDraft(id, status){ return wfAction(async () => { await wfPost("/api/workflows/draft", {id, status}); return status === "sent" ? "Marked sent; lead moved to CONTACTED." : "Draft discarded."; }); }
async function toggleRunEvents(id){
  if (wfOpenRun === id){ wfOpenRun = null; paintWorkflowPage(); return; }
  wfOpenRun = id;
  wfRunEvents = (await fetch(`/api/workflows/events?run_id=${id}`).then(r => r.json())).events || [];
  paintWorkflowPage();
}

// --- editor (drag-and-drop builder) ------------------------------------------

let sequenceState = null;          // {id, name, nodes, edges, stopOnReply, stopOnConversion}
let sequenceSelectedNode = null;
let sequenceConnectFrom = null;
let sequenceErrors = [];
let sequenceDirty = false;

function renderWorkflowEditorHTML(mode, workflowId){
  setTimeout(() => openSequenceEditor(mode === "new" ? null : workflowId), 0);
  return `<div id="sequence-builder-container"><div class="card empty">Loading builder...</div></div>`;
}

async function openSequenceEditor(id){
  if (id && (!wfData || !wfData.workflows.some(x => x.id === id))) await loadWorkflows();
  const wf = id && wfData && wfData.workflows.find(x => x.id === id);
  sequenceState = wf
    ? {id: wf.id, name: wf.name, stopOnReply: true, stopOnConversion: true, nodes: [], edges: [], ...wf.graph}
    : {id: null, name: "New workflow", stopOnReply: true, stopOnConversion: true, nodes: [], edges: []};
  sequenceErrors = wf ? wf.errors : [];
  sequenceSelectedNode = null; sequenceConnectFrom = null; sequenceDirty = false;
  renderSequenceBuilder();
}

function sequenceChanged(){ sequenceDirty = true; }

async function saveSequence(){
  const {id, name, ...graph} = sequenceState;
  try {
    const out = await wfPost("/api/workflows/save", {id, name, graph});
    sequenceState.id = out.id; sequenceErrors = out.errors; sequenceDirty = false;
    wfSelectedId = out.id; wfData = null;   // the list reloads with the saved graph
    if (!location.hash.endsWith(out.id)) history.replaceState(null, "", `#crm/workflows/${out.id}`);
  } catch(e){ sequenceErrors = ["Save failed: " + e.message]; }
  renderSequenceBuilder();
}

function sequenceAddNode(type, x = 80, y = 80){
  if (!SEQUENCE_NODE_TYPES[type]) return;
  const id = `${type}-${Date.now().toString(36)}`;
  const config = type === "action" ? {channel: "facebook", subject: "", message: ""} :
    type === "delay" ? {amount: 1, unit: "days"} :
    type === "condition" ? {event: "replied"} :
    type === "mutation" ? {tag: "", status: ""} : {stopOnReply: true, stopOnConversion: true};
  sequenceState.nodes.push({id, type, x, y, config, label: SEQUENCE_NODE_TYPES[type].label});
  sequenceSelectedNode = id; sequenceChanged(); renderSequenceBuilder();
}
function sequenceDeleteNode(id){
  sequenceState.nodes = sequenceState.nodes.filter(n => n.id !== id);
  sequenceState.edges = sequenceState.edges.filter(e => e.from !== id && e.to !== id);
  if (sequenceSelectedNode === id) sequenceSelectedNode = null;
  sequenceChanged(); renderSequenceBuilder();
}
function sequenceSelectNode(id){ sequenceSelectedNode = id; renderSequenceBuilder(); }

// Connect: click a node's right dot, then another node's left dot. Out of an
// If/Else the first connection is its Yes exit, the second its No exit.
function sequencePortOut(id, event){
  event.preventDefault(); event.stopPropagation();
  sequenceConnectFrom = sequenceConnectFrom === id ? null : id; renderSequenceBuilder();
}
function sequencePortIn(id, event){
  event.preventDefault(); event.stopPropagation();
  const from = sequenceConnectFrom;
  if (!from || from === id) return;
  const src = sequenceState.nodes.find(n => n.id === from);
  const edge = {from, to: id};
  if (src.type === "condition"){
    const used = sequenceState.edges.filter(e => e.from === from).map(e => e.branch);
    if (used.includes("yes") && used.includes("no")) { sequenceErrors = ["If / Else already has a Yes and a No exit."]; sequenceConnectFrom = null; renderSequenceBuilder(); return; }
    edge.branch = used.includes("yes") ? "no" : "yes";
  } else {
    sequenceState.edges = sequenceState.edges.filter(e => e.from !== from);   // one exit per plain block
  }
  if (!sequenceState.edges.some(e => e.from === from && e.to === id)) sequenceState.edges.push(edge);
  sequenceConnectFrom = null; sequenceChanged(); renderSequenceBuilder();
}
function sequenceDeleteEdge(from, to){
  sequenceState.edges = sequenceState.edges.filter(e => !(e.from === from && e.to === to));
  sequenceChanged(); renderSequenceBuilder();
}
function sequenceUpdateConfig(name, value){
  const node = sequenceState.nodes.find(n => n.id === sequenceSelectedNode);
  if (!node) return;
  node.config[name] = value; sequenceChanged();
  const flag = document.getElementById("sequence-validation");
  if (flag) flag.textContent = "Unsaved changes";
  const summary = document.querySelector(`[data-sequence-node="${node.id}"] .sequence-node-summary`);
  if (summary) summary.textContent = blockSummary(node);
}
function startSequenceNodeDrag(event, id){
  if (event.button !== 0 || event.target.closest(".sequence-node-port, button")) return;
  event.preventDefault();
  const node = sequenceState.nodes.find(n => n.id === id);
  const canvas = document.getElementById("sequence-canvas");
  if (!node || !canvas) return;
  const rect = canvas.getBoundingClientRect();
  const dx = event.clientX - rect.left - node.x, dy = event.clientY - rect.top - node.y;
  const move = e => {
    node.x = Math.max(12, e.clientX - rect.left - dx);
    node.y = Math.max(12, e.clientY - rect.top - dy);
    const el = document.querySelector(`[data-sequence-node="${id}"]`);
    if (el){ el.style.left = `${node.x}px`; el.style.top = `${node.y}px`; }
    const svg = document.querySelector(".sequence-edges g");
    if (svg) svg.innerHTML = sequenceEdgesHTML();
  };
  const up = () => { sequenceChanged(); document.removeEventListener("mousemove", move); document.removeEventListener("mouseup", up); };
  document.addEventListener("mousemove", move); document.addEventListener("mouseup", up);
}
function sequenceEdgesHTML(){
  const byId = Object.fromEntries(sequenceState.nodes.map(n => [n.id, n]));
  return sequenceState.edges.map(e => {
    const a = byId[e.from], b = byId[e.to];
    if (!a || !b) return "";
    const x1 = a.x + 184, y1 = a.y + 44, x2 = b.x, y2 = b.y + 44;
    const tag = e.branch ? `<text class="sequence-edge-label" x="${(x1 + x2) / 2}" y="${(y1 + y2) / 2 - 6}">${e.branch === "yes" ? "Yes" : "No"}</text>` : "";
    return `<line class="sequence-edge" x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" marker-end="url(#sequence-arrow)"
      onclick="sequenceDeleteEdge('${e.from}','${e.to}')"><title>Click to remove</title></line>${tag}`;
  }).join("");
}
function sequenceConfigHTML(node){
  if (!node) return `<div class="sequence-inspector-empty">Select a block to edit it.</div>`;
  const c = node.config;
  const opt = (v, label, cur) => `<option value="${v}" ${cur === v ? "selected" : ""}>${label}</option>`;
  if (node.type === "action") return `
    <label class="fld">Channel<select onchange="sequenceUpdateConfig('channel',this.value)">
      ${[["facebook", "Facebook"], ["email", "Email"], ["linkedin", "LinkedIn"], ["threads", "Threads"], ["youtube", "YouTube reply"]].map(([v, l]) => opt(v, l, c.channel)).join("")}</select></label>
    <label class="fld">Subject (email)<input value="${esc(c.subject || "")}" onchange="sequenceUpdateConfig('subject',this.value)"></label>
    <label class="fld">Message<textarea rows="6" onchange="sequenceUpdateConfig('message',this.value)" placeholder="Chào {name}, mình thấy bạn hỏi...">${esc(c.message || "")}</textarea></label>
    <div class="meta">Fills in {name}, {post}, {post_url}, {channel}. Drafted for you to review; never sent automatically.</div>`;
  if (node.type === "delay") return `
    <label class="fld">Wait<input type="number" min="1" value="${esc(String(c.amount))}" onchange="sequenceUpdateConfig('amount',Number(this.value))"></label>
    <label class="fld">Unit<select onchange="sequenceUpdateConfig('unit',this.value)">${opt("hours", "hours", c.unit)}${opt("days", "days", c.unit)}</select></label>`;
  if (node.type === "condition") return `
    <label class="fld">If the lead has<select onchange="sequenceUpdateConfig('event',this.value)">
      ${opt("replied", "replied (status RESPONDED or WON)", c.event)}${opt("converted", "converted (status WON)", c.event)}</select></label>
    <div class="meta">First connection out = Yes, second = No.</div>`;
  if (node.type === "mutation") return `
    <label class="fld">Set status<select onchange="sequenceUpdateConfig('status',this.value)">
      ${opt("", "(leave as is)", c.status || "")}${LEAD_STATUSES.map(s => opt(s, s, c.status)).join("")}</select></label>
    <label class="fld">Add tag<input value="${esc(c.tag || "")}" onchange="sequenceUpdateConfig('tag',this.value)" placeholder="followed-up"></label>`;
  return `
    <label class="conn-check"><input type="checkbox" ${c.stopOnReply ? "checked" : ""} onchange="sequenceUpdateConfig('stopOnReply',this.checked)"> Stop if the lead replied</label>
    <label class="conn-check"><input type="checkbox" ${c.stopOnConversion ? "checked" : ""} onchange="sequenceUpdateConfig('stopOnConversion',this.checked)"> Stop if converted</label>`;
}
function renderSequenceBuilder(){
  const root = document.getElementById("sequence-builder-container");
  if (!root || !sequenceState) return;
  const s = sequenceState, selected = s.nodes.find(n => n.id === sequenceSelectedNode);
  const nodes = s.nodes.map(n => {
    const info = SEQUENCE_NODE_TYPES[n.type];
    return `<article class="sequence-node ${info.color} ${n.id === sequenceSelectedNode ? "selected" : ""} ${n.id === sequenceConnectFrom ? "connecting" : ""}"
      data-sequence-node="${n.id}" style="left:${n.x}px;top:${n.y}px" onclick="sequenceSelectNode('${n.id}')" onmousedown="startSequenceNodeDrag(event,'${n.id}')">
      <div class="sequence-node-port in" title="Connect here" onclick="sequencePortIn('${n.id}',event)"></div>
      <div class="sequence-node-title"><span class="node-icon">${info.icon}</span>
        <div class="sequence-node-text"><b>${info.label}</b><span class="sequence-node-summary">${esc(blockSummary(n))}</span></div>
        <button type="button" onclick="event.stopPropagation();sequenceDeleteNode('${n.id}')" aria-label="Delete block">×</button></div>
      <div class="sequence-node-port out" title="Start a connection" onclick="sequencePortOut('${n.id}',event)"></div></article>`;
  }).join("");
  root.innerHTML = `
    <div class="sequence-builder-head"><div>
        <input class="sequence-name" value="${esc(s.name)}" onchange="sequenceState.name=this.value;sequenceChanged()">
        <div class="meta"><a href="#crm/workflows">Back to workflows</a></div></div>
      <div class="sequence-builder-actions"><button class="save" onclick="saveSequence()">Save</button></div></div>
    <div class="sequence-builder-layout">
      <aside class="sequence-palette"><h3>Blocks</h3>
        ${Object.entries(SEQUENCE_NODE_TYPES).map(([type, info]) => `<button class="sequence-palette-item ${info.color}" draggable="true"
          ondragstart="event.dataTransfer.setData('text/plain','${type}')" onclick="sequenceAddNode('${type}',${40 + (s.nodes.length % 3) * 240},${40 + Math.floor(s.nodes.length / 3) * 140})">
          <b>${info.icon} ${info.label}</b><span>${info.help}</span></button>`).join("")}
        <div class="sequence-safeguards"><b>Whole workflow</b>
          <label class="conn-check"><input type="checkbox" ${s.stopOnReply ? "checked" : ""} onchange="sequenceState.stopOnReply=this.checked;sequenceChanged()"> Stop when the lead replies</label>
          <label class="conn-check"><input type="checkbox" ${s.stopOnConversion ? "checked" : ""} onchange="sequenceState.stopOnConversion=this.checked;sequenceChanged()"> Stop when converted</label></div>
      </aside>
      <section id="sequence-canvas" class="sequence-canvas" ondragover="event.preventDefault()"
        ondrop="event.preventDefault();sequenceAddNode(event.dataTransfer.getData('text/plain'),event.offsetX,event.offsetY)">
        <svg class="sequence-edges" aria-hidden="true"><defs><marker id="sequence-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10z"/></marker></defs><g>${sequenceEdgesHTML()}</g></svg>
        ${nodes}
        <div class="sequence-canvas-hint">${sequenceConnectFrom ? "Now click the LEFT dot of the next block" : "Drag or click blocks to add · drag to arrange · right dot then left dot to connect · click a line to remove it"}</div>
      </section>
      <aside class="sequence-inspector"><div class="meta">Selected block</div>
        <h3>${selected ? esc(SEQUENCE_NODE_TYPES[selected.type].label) : "None"}</h3>${sequenceConfigHTML(selected)}</aside>
    </div>
    <div id="sequence-validation" class="meta sequence-validation">${sequenceDirty ? "Unsaved changes" :
      sequenceErrors.length ? `<b>Fix before applying:</b> ${sequenceErrors.map(esc).join(" · ")}` : s.id ? "Saved · ready to apply" : "Not saved yet"}</div>`;
}
