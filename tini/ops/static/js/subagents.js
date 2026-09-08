// tini dashboard — native sub-agent control surface.

let subagentSelected = null;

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

function subagentViewError(d){
  return d.subagents && !d.subagents.enabled
    ? `<div class="card empty">Native sub-agents are off. Enable them in <a class="reveal" href="#settings">Behaviour</a>, set <code>TINI_EXPERIMENTAL=1</code>, and restart the dashboard.</div>`
    : "";
}

let subagentPollTimer = null;

function subagentsView(d){
  const s = d.subagents || {enabled:false, runs:[], max_workers:0, max_depth:0};
  let h = subagentViewError(d);
  
  // Auto-poll if any run is active
  const hasActive = s.runs && s.runs.some(r => ["queued", "running"].includes(r.status));
  if (hasActive && activeView === "tools" && activeSub === "subagents") {
    if (subagentPollTimer) clearTimeout(subagentPollTimer);
    subagentPollTimer = setTimeout(() => refreshSubagents(), 2000);
  }

  h += `<div class="subagent-layout">
    <section class="card subagent-spawn">
      <div class="u">Delegate work</div>
      <div class="meta" style="margin-top:4px">Main Agent orchestrates sub-tasks. Each child gets a fresh session & clean context window.</div>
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
      <div class="meta" style="margin-bottom:10px">${s.enabled ? `${s.runs.length} tracked · ${s.max_workers} concurrent workers · depth ${s.max_depth}` : "manager unavailable"}</div>`;
  if (!s.runs.length) h += `<div class="card empty">No native child runs yet.</div>`;
  else h += s.runs.slice().reverse().map(run => `<article class="card subagent-run ${run.status}">
      <div class="subagent-run-head"><div><b>${esc(run.label)}</b> <code>${esc(run.run_id)}</code></div>${subagentStatus(run.status)}</div>
      <div class="meta">${esc(run.parent_session_id)} · ${subagentAge(run)} · ${Number((run.usage||{}).in||0).toLocaleString()} in / ${Number((run.usage||{}).out||0).toLocaleString()} out</div>
      ${run.error ? `<div class="subagent-error">${esc(run.error)}</div>` : ""}
      ${subagentResult(run)}
      ${subagentCancel(run)}
    </article>`).join("");
  return h + `</section></div>`;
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