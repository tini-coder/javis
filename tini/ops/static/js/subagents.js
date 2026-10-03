// tini dashboard — native sub-agent control surface.

let subagentSelected = null;
let subagentAdvancedOpen = false;

function subagentStatus(status){
  const cls = ["completed"].includes(status) ? "pass" : ["failed","timed_out","cancelled"].includes(status) ? "fail" : "live";
  return `<span class="subagent-status ${cls}">${esc(status.replace("_", " "))}</span>`;
}

function subagentAge(run){
  const value = run.finished_at || run.started_at || run.created_at;
  return esc((value || "").replace("T", " ").slice(0, 19));
}

function subagentResult(run){
  if (!run.result) return "";
  const open = subagentSelected === run.run_id ? " open" : "";
  return `<details${open}><summary>Result</summary><pre>${esc(run.result)}</pre></details>`;
}

function subagentCancel(run){
  return ["queued", "running"].includes(run.status)
    ? `<button class="save ghost" onclick="cancelFromDashboard('${esc(run.run_id)}')">Cancel</button>`
    : "";
}

function subagentToolOptions(d){
  const tools = ((d.tools && d.tools.catalog) || [])
    .filter(tool => !["spawn_subagent", "spawn_subagents", "list_subagents", "get_subagent_result", "cancel_subagent"].includes(tool.name));
  return tools.length
    ? tools.map(tool => `<option value="${esc(tool.name)}" selected>${esc(tool.name)} · ${esc(tool.source)}</option>`).join("")
    : `<option disabled>No tools available</option>`;
}

function specialistOptions(s){
  return (s.specialists || []).map(spec =>
    `<option value="${esc(spec.name)}">${esc(spec.name)} · ${esc(spec.capability)}</option>`
  ).join("");
}

function specialistCards(s){
  if (!s.specialists || !s.specialists.length)
    return `<div class="card empty">No specialist registry loaded.</div>`;
  return s.specialists.map(spec => `<article class="card specialist-card">
    <div class="subagent-run-head"><div><b>${esc(spec.name)}</b></div><span class="subagent-status pass">ready</span></div>
    <div class="u">${esc(spec.capability)}</div>
    <div class="meta specialist-config">tools: ${spec.tool_names.length ? spec.tool_names.map(esc).join(", ") : "none"} · timeout: ${Number(spec.timeout_seconds)}s · max iterations: ${Number(spec.max_iterations)}</div>
    <button class="save ghost specialist-config-button" onclick="openSpecialistConfig('${esc(spec.name)}')">Configuration</button>
  </article>`).join("");
}

function specialistConfigModal(s, spec){
  const tools = ((D.tools && D.tools.catalog) || []).filter(tool =>
    !["spawn_subagent", "spawn_subagents", "list_subagents", "get_subagent_result", "cancel_subagent", "orchestrate_specialists", "route_to_specialist"].includes(tool.name));
  const selectedTools = spec.tool_names.length
    ? spec.tool_names.map(tool => `<span class="tool-chip">${esc(tool)}</span>`).join("")
    : `<span class="tool-empty">No tools</span>`;
  return `<div class="specialist-modal-backdrop" onclick="closeSpecialistConfig(event)">
    <section class="specialist-modal card" role="dialog" aria-modal="true" aria-labelledby="specialist-modal-title" onclick="event.stopPropagation()">
      <div class="subagent-toolbar"><h2 id="specialist-modal-title">${esc(spec.name)} configuration</h2><button class="icon-button" title="Close" onclick="closeSpecialistConfig()">×</button></div>
      <label class="fld">Capability<input id="sp-capability" value="${esc(spec.capability)}"></label>
      <label class="fld">Model<input id="sp-model" value="${esc(spec.model)}" placeholder="Default model"></label>
      <div class="subagent-fields">
        <label class="fld">Timeout (seconds)<input id="sp-timeout" type="number" min="1" value="${Number(spec.timeout_seconds)}"></label>
        <label class="fld">Max iterations<input id="sp-iterations" type="number" min="1" value="${Number(spec.max_iterations)}"></label>
      </div>
      <label class="fld">Allowed tools<div class="tool-multiselect" id="sp-tools">
        <button type="button" class="tool-multiselect-toggle" onclick="toggleToolDropdown(event)"><span id="sp-tools-label" class="tool-chip-list">${selectedTools}</span><span aria-hidden="true">&#9662;</span></button>
        <div class="tool-multiselect-menu">${tools.map(tool =>
          `<label class="tool-option"><input type="checkbox" value="${esc(tool.name)}" ${spec.tool_names.includes(tool.name) ? "checked" : ""} onchange="updateToolDropdownLabel()"><span>${esc(tool.name)}</span><small>${esc(tool.source)}</small></label>`).join("")}</div>
      </div></label>
      <label class="fld">System prompt<textarea id="sp-system" class="cmp-input" rows="5">${esc(spec.system)}</textarea></label>
      <label class="fld">Output contract<textarea id="sp-output" class="cmp-input" rows="3">${esc(spec.output_contract)}</textarea></label>
      <div class="specialist-modal-actions"><span class="meta" id="sp-msg"></span><button class="save ghost" onclick="closeSpecialistConfig()">Cancel</button><button class="save" onclick="saveSpecialistConfig('${esc(spec.name)}')">Save</button></div>
    </section>
  </div>`;
}

function toggleToolDropdown(event){
  event.stopPropagation();
  const root = document.getElementById("sp-tools");
  if (root) root.classList.toggle("open");
}

function updateToolDropdownLabel(){
  const root = document.getElementById("sp-tools");
  const label = document.getElementById("sp-tools-label");
  if (!root || !label) return;
  const count = root.querySelectorAll("input[type=checkbox]:checked").length;
  const selected = [...root.querySelectorAll("input[type=checkbox]:checked")]
    .map(input => `<span class="tool-chip">${esc(input.value)}</span>`).join("");
  label.innerHTML = selected || `<span class="tool-empty">No tools</span>`;
}

function subagentViewError(d){
  return d.subagents && !d.subagents.enabled
    ? `<div class="card empty">Native sub-agents are off. Enable them in <a class="reveal" href="#settings">Behaviour</a>, set <code>TINI_EXPERIMENTAL=1</code>, and restart the dashboard.</div>`
    : "";
}

let subagentPollTimer = null;

function subagentsView(d){
  const s = d.subagents || {enabled:false, runs:[], orchestrations:[], specialists:[], max_workers:0, max_depth:0};
  let h = subagentViewError(d);
  // Scheduled background agents (js/agents.js, spec 031) sit above the on-demand ones.
  h += `<div id="bg-agents">${typeof bgAgentsHTML === "function" ? bgAgentsHTML() : ""}</div>`;
  
  // Auto-poll if any run is active
  const hasActive = s.runs && s.runs.some(r => ["queued", "running"].includes(r.status));
  if (hasActive && activeView === "tools" && activeSub === "subagents") {
    if (subagentPollTimer) clearTimeout(subagentPollTimer);
    subagentPollTimer = setTimeout(() => refreshSubagents(), 2000);
  }

  // Everything below is the in-turn machinery (specialists the main agent can
  // delegate to, manual spawns, their runs). Day to day, background agents above
  // are what matters, so this is collapsed; the open state survives the 5s poll.
  const runCount = (s.runs || []).length;
  h += `<details class="subagent-advanced" ${subagentAdvancedOpen ? "open" : ""}
      ontoggle="subagentAdvancedOpen = this.open">
    <summary><b>Nâng cao: agent con trong lượt chat</b>
      <span class="meta">${s.specialists.length} specialists · ${runCount} lượt chạy · agent chính tự giao việc khi cần</span></summary>`;
  h += `<section class="subagent-specialists">
    <div class="subagent-toolbar"><h2 style="margin:0">Specialists</h2><span class="meta">${s.specialists.length} registered capabilities</span></div>
    <div class="specialist-grid">${specialistCards(s)}</div>
  </section>
  <div class="subagent-layout">
    <section class="card subagent-spawn">
      <div class="u">Delegate work</div>
      <div class="meta" style="margin-top:4px">Main Agent orchestrates sub-tasks. Each child gets a fresh session & clean context window.</div>
      <label class="fld">Specialist<select id="sa-specialist" onchange="applySpecialistConfig()">
        <option value="">Manual child agent</option>${specialistOptions(s)}
      </select></label>
      <label class="fld">Task<textarea id="sa-task" class="cmp-input" rows="5" onfocus="markEditing()" oninput="markEditing()" placeholder="Inspect retry behavior and report findings."></textarea></label>
      <div class="subagent-fields">
        <label class="fld">Label<input id="sa-label" onfocus="markEditing()" oninput="markEditing()" placeholder="research"></label>
        <label class="fld">Model<select id="sa-model" onfocus="markEditing()" onchange="markEditing()">
          <option value="">Default model (${esc(d.model || "harness")})</option>
          ${d.small_model ? `<option value="${esc(d.small_model)}">Small model (${esc(d.small_model)})</option>` : ""}
        </select></label>
        <label class="fld">Timeout (seconds)<input id="sa-timeout" onfocus="markEditing()" oninput="markEditing()" type="number" min="1" value="300"></label>
      </div>
      <label class="fld">Tool allowlist <small class="meta">(mặc định chọn tất cả tool an toàn)</small><select id="sa-tools" class="subagent-tools" multiple size="6" onfocus="markEditing()" onchange="markEditing()">${subagentToolOptions(d)}</select></label>
      <button class="save" onclick="spawnFromDashboard()" ${s.enabled?"":"disabled"}>Spawn</button>
      <span class="meta" id="sa-msg"></span>
    </section>
    <section class="subagent-runs">
      <div class="subagent-toolbar"><h2 style="margin:0">Runs</h2><button class="save ghost" onclick="refreshSubagents()">Refresh</button></div>
      <div class="meta" style="margin-bottom:10px">${s.enabled ? `${s.runs.length} tracked · ${s.max_workers} concurrent workers · depth ${s.max_depth} · ${s.orchestrations.length} orchestration plans` : "manager unavailable"}</div>`;
  if (s.orchestrations.length)
    h += `<div class="card"><b>Orchestration history</b>${s.orchestrations.slice().reverse().slice(0,5).map(plan =>
      `<div class="meta" style="margin-top:6px"><code>${esc(plan.orchestration_id)}</code> · ${plan.tasks.length} tasks · ${plan.findings.length} findings · ${plan.failures.length} failures${plan.partial ? " · partial" : ""}</div>`).join("")}</div>`;
  if (!s.runs.length) h += `<div class="card empty">No native child runs yet.</div>`;
  else h += s.runs.slice().reverse().map(run => `<article class="card subagent-run ${run.status}">
      <div class="subagent-run-head"><div><b>${esc(run.label)}</b> <code>${esc(run.run_id)}</code></div>${subagentStatus(run.status)}</div>
      <div class="meta">${esc(run.parent_session_id)} · ${subagentAge(run)} · ${Number((run.usage||{}).in||0).toLocaleString()} in / ${Number((run.usage||{}).out||0).toLocaleString()} out</div>
      ${run.error ? `<div class="subagent-error">${esc(run.error)}</div>` : ""}
      ${subagentResult(run)}
      ${subagentCancel(run)}
    </article>`).join("");
  if (window.specialistConfigName) {
    const spec = s.specialists.find(item => item.name === window.specialistConfigName);
    if (spec) h += specialistConfigModal(s, spec);
  }
  return h + `</section></div></details>`;
}

function openSpecialistConfig(name){
  window.specialistConfigName = name;
  editing = false;
  render();
}

function closeSpecialistConfig(event){
  if (event && event.target !== event.currentTarget) return;
  window.specialistConfigName = null;
  editing = false;
  render();
}

async function saveSpecialistConfig(name){
  const msg = document.getElementById("sp-msg");
  const picker = document.getElementById("sp-tools");
  const result = await postJSON("/api/subagents", {
    action: "update_specialist",
    name,
    capability: document.getElementById("sp-capability").value,
    model: document.getElementById("sp-model").value,
    timeout_seconds: Number(document.getElementById("sp-timeout").value),
    max_iterations: Number(document.getElementById("sp-iterations").value),
    tool_names: [...picker.querySelectorAll("input[type=checkbox]:checked")].map(input => input.value),
    system: document.getElementById("sp-system").value,
    output_contract: document.getElementById("sp-output").value,
  });
  if (result.error) { if (msg) msg.textContent = result.error; return; }
  window.specialistConfigName = null;
  editing = false;
  await refreshSubagents();
}

function applySpecialistConfig(){
  const select = document.getElementById("sa-specialist");
  const spec = (D.subagents && D.subagents.specialists || []).find(item => item.name === select.value);
  if (!spec) return;
  const label = document.getElementById("sa-label");
  const model = document.getElementById("sa-model");
  const timeout = document.getElementById("sa-timeout");
  const picker = document.getElementById("sa-tools");
  if (label) label.value = spec.name;
  if (model && spec.model) model.value = spec.model;
  if (timeout) timeout.value = spec.timeout_seconds;
  if (picker) [...picker.options].forEach(option => { option.selected = spec.tool_names.includes(option.value); });
}

async function refreshSubagents(){
  try { D.subagents = await (await fetch("/api/subagents")).json(); editing = false; render(); }
  catch(e){ const msg = document.getElementById("sa-msg"); if (msg) msg.textContent = "refresh failed"; }
}

async function spawnFromDashboard(){
  const task = document.getElementById("sa-task");
  const msg = document.getElementById("sa-msg");
  if (!task || !task.value.trim()) { if (msg) msg.textContent = "Task is required"; return; }
  editing = true; if (msg) msg.textContent = "spawning…";
  const picker = document.getElementById("sa-tools");
  const selectedTools = [...(picker ? picker.selectedOptions : [])].map(option => option.value);
  const selectedModel = (document.getElementById("sa-model")||{}).value || "";
  const r = await postJSON("/api/subagents", {
    action: "spawn",
    task: task.value,
    label: (document.getElementById("sa-label")||{}).value || "subagent",
    model: selectedModel,
    timeout_seconds: Number((document.getElementById("sa-timeout")||{}).value || 300),
    tool_names: selectedTools
  });
  if (r.error) { if (msg) msg.textContent = r.error; return; }
  editing = false; await refreshSubagents();
}

async function cancelFromDashboard(runId){
  const r = await postJSON("/api/subagents", {action:"cancel", run_id:runId});
  if (r.error) alert(r.error);
  await refreshSubagents();
}