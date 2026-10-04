// Paired evaluation arena. JEV and the selected baseline see only the same
// state/questions; this is deliberately separate from the tool-using model race.
let jevState = {suite: "support-triage", baseline: "", custom: false, task: "", running: false,
                suites: undefined, results: [], history: undefined, error: null,
                appRunning: false, appResults: [], appReport: null, appError: null};

async function loadJevSuites(){
  try { jevState.suites = (await (await fetch("/api/jev-arena/suites")).json()).suites || []; }
  catch(e){ jevState.suites = []; jevState.error = String(e); }
  editing = false; render();
}
async function loadJevHistory(){
  try { jevState.history = (await (await fetch("/api/jev-arena/history")).json()).runs || []; }
  catch(e){ jevState.history = []; }
  editing = false; render();
}
function setJevSuite(id){ jevState.suite = id; editing = false; render(); }
function setJevBaseline(spec){ jevState.baseline = spec; editing = false; render(); }
function toggleJevCustom(){
  jevState.custom = !jevState.custom;
  if (jevState.custom && !jevState.task) jevState.task = JSON.stringify({
    id:"custom", state:"Customer needs help today.",
    questions:{urgent:{type:"noul", instructions:"The message is urgent."}}, expected:{urgent:1},
  }, null, 2);
  editing = false; render();
}
function setJevTask(value){ jevState.task = value; }

async function runJevArena(){
  if (jevState.running || !jevState.baseline) return;
  let task = null;
  if (jevState.custom){
    try { task = JSON.parse(jevState.task); }
    catch(e){ jevState.error = "Custom task must be valid JSON."; editing = false; render(); return; }
  }
  jevState.running = true; jevState.results = []; jevState.error = null; editing = false; render();
  try {
    const response = await fetch("/api/jev-arena/stream", {method:"POST", headers:{"Content-Type":"application/json"},
      body:JSON.stringify({suite: jevState.custom ? "" : jevState.suite, baseline: jevState.baseline, task})});
    const reader = response.body.getReader(), decoder = new TextDecoder(); let buffer = "";
    while(true){
      const part = await reader.read(); if(part.done) break;
      buffer += decoder.decode(part.value, {stream:true}); const events = buffer.split("\n\n"); buffer = events.pop();
      events.forEach(line => { if(!line.startsWith("data: ")) return; try {
        const event = JSON.parse(line.slice(6));
        if(event.kind === "task") jevState.results.push(event);
        if(event.kind === "done" && event.error) jevState.error = event.error;
      } catch(e){} });
      editing = false; render();
    }
  } catch(e){ jevState.error = String(e); }
  jevState.running = false; editing = false; render(); loadJevHistory();
}
async function runJevAppBenchmark(){
  if (jevState.appRunning) return;
  jevState.appRunning = true; jevState.appResults = []; jevState.appReport = null;
  jevState.appError = null; editing = false; render();
  try {
    const response = await fetch("/api/jev-arena/app-benchmark/stream", {method:"POST"});
    if (!response.ok) {
      let detail = `HTTP ${response.status}`;
      try { detail = (await response.json()).error || detail; } catch(e){}
      throw new Error(detail);
    }
    if (!response.body) throw new Error("Benchmark stream unavailable.");
    const reader = response.body.getReader(), decoder = new TextDecoder(); let buffer = "";
    while(true){
      const part = await reader.read(); if(part.done) break;
      buffer += decoder.decode(part.value, {stream:true});
      const events = buffer.split("\n\n"); buffer = events.pop();
      events.forEach(line => { if(!line.startsWith("data: ")) return; try {
        const event = JSON.parse(line.slice(6));
        if(event.kind === "task") jevState.appResults.push(event);
        if(event.kind === "done") {
          jevState.appReport = event.report || null;
          jevState.appError = event.error || null;
        }
      } catch(e){} });
      editing = false; render();
    }
    if (!jevState.appReport && !jevState.appError) jevState.appError = "Benchmark stream ended without a report.";
  } catch(e){ jevState.appError = String(e); }
  jevState.appRunning = false; editing = false; render();
}
async function clearJevHistory(){
  if (!confirm("Clear JEV benchmark history? This only removes .tini/jev-arena history.")) return;
  jevState.history = (await postJSON("/api/jev-arena/clear", {})).runs || []; editing = false; render();
}
async function deleteJevRun(ts){
  if (!confirm("Delete this JEV benchmark run?")) return;
  jevState.history = (await postJSON("/api/jev-arena/delete-run", {ts})).runs || []; editing = false; render();
}

function jevAnswerRows(side){
  if(side.error) return `<div class="meta" style="color:var(--bad)">${esc(side.error)}</div>`;
  const rows = Object.entries(side.answers || {}).map(([key, answer]) =>
    `<div class="jev-answer"><code>${esc(key)}</code><span>${esc(String(answer.value))}</span>${answer.confidence != null ? `<small>${Math.round(answer.confidence * 100)}% confidence</small>` : ""}</div>`).join("");
  const score = side.score || {}, badge = score.scored ? `<span class="cmp-score ${score.passed === score.scored ? "pass" : "fail"}">${score.passed}/${score.scored} correct</span>` : "";
  return `${side.schema_error ? `<div class="meta" style="color:var(--bad)">schema: ${esc(side.schema_error)}</div>` : ""}
    ${badge}<div class="jev-answers">${rows}</div><div class="cmp-stats"><span class="chip">${secs(side.latency_ms || 0)}</span><span class="chip">${(side.tokens_in || 0) + (side.tokens_out || 0)} tok</span>${side.cost_usd != null ? `<span class="chip money">${money(side.cost_usd)}</span>` : `<span class="chip">cost not configured</span>`}</div>`;
}
function jevTaskCard(row){
  return `<div class="card jev-task"><div class="jev-task-head"><strong>${esc(row.id)}</strong><span class="meta">same state and questions on both sides</span></div>
    <details><summary>State and expected answers</summary><pre>${esc(row.state)}</pre>${Object.keys(row.expected || {}).length ? `<div class="meta">Expected: ${esc(JSON.stringify(row.expected))}</div>` : `<div class="meta">No ground truth: compare agreement only.</div>`}</details>
    <div class="jev-grid"><div class="cmp-col"><div class="cmp-h"><span class="mm-prov">JEV</span><code>${esc(row.jev.model || "jev-latest")}</code></div>${jevAnswerRows(row.jev)}</div>
    <div class="cmp-col"><div class="cmp-h"><span class="mm-prov">Baseline</span><code>${esc(row.baseline.model || jevState.baseline)}</code></div>${jevAnswerRows(row.baseline)}</div></div></div>`;
}
function jevSummary(){
  const rows = jevState.results || [];
  if (!rows.length) return "";
  const metric = side => rows.reduce((out, row) => {
    const result = row[side] || {}, score = result.score || {};
    out.latency += result.latency_ms || 0; out.tokens += (result.tokens_in || 0) + (result.tokens_out || 0);
    out.scored += score.scored || 0; out.passed += score.passed || 0; return out;
  }, {latency:0, tokens:0, scored:0, passed:0});
  const jev = metric("jev"), base = metric("baseline");
  const accuracy = value => value.scored ? `${value.passed}/${value.scored} correct` : "no ground truth";
  return `<div class="card jev-summary"><strong>Run summary</strong><div class="jev-grid"><div><span class="mm-prov">JEV</span><div>${accuracy(jev)}</div><small>${secs(jev.latency)} total · ${jev.tokens} tok</small></div><div><span class="mm-prov">Baseline</span><div>${accuracy(base)}</div><small>${secs(base.latency)} total · ${base.tokens} tok</small></div></div></div>`;
}
function jevHistory(){
  const runs = jevState.history || [];
  return `<section class="card jev-history"><h2>Benchmark history <span class="meta">${runs.length} saved runs</span>${runs.length ? `<a class="reveal" onclick="clearJevHistory()">clear all</a>` : ""}</h2>${runs.length ? runs.map(run => `<div class="pinrow"><span><strong>${esc(run.suite)}</strong> <code>${esc(run.baseline)}</code><small>${esc(run.ts)}</small></span><span>${run.results.length} task${run.results.length === 1 ? "" : "s"} <a class="reveal del" onclick="deleteJevRun('${esc(run.ts)}')">×</a></span></div>`).join("") : `<div class="meta">No saved JEV benchmarks yet.</div>`}</section>`;
}
function jevAppLatency(metric){
  if(!metric || metric.p50 == null || metric.p95 == null) return "unavailable";
  return `p50 ${Number(metric.p50).toFixed(1)} ms · p95 ${Number(metric.p95).toFixed(1)} ms`;
}
function jevAppPercent(value){
  return value == null ? "unavailable" : `${Number(value) > 0 ? "+" : ""}${Number(value).toFixed(1)}%`;
}
function jevAppMs(value){
  return value == null ? "unavailable" : `${Number(value).toFixed(1)} ms`;
}
function jevAppSideSummary(label, side){
  const accuracy = side.accuracy || {};
  const errors = (side.errors || []).map(item =>
    `<div class="meta" style="color:var(--bad)">${esc(item.scenario_id)} · ${esc(item.error_kind || "error")}: ${esc(item.error)}</div>`).join("");
  return `<div class="cmp-col"><div class="cmp-h"><strong>${label}</strong><span class="meta">${side.valid_count || 0} valid · ${side.error_count || 0} errors</span></div>
    <div class="meta">Classifier: ${jevAppLatency(side.classifier_latency_ms)}</div>
    <div class="meta">Quick turn: ${jevAppLatency(side.turn_latency_ms)}</div>
    <div class="meta">Accuracy: ${accuracy.scored ? `${accuracy.correct}/${accuracy.scored} · ${(accuracy.value * 100).toFixed(1)}%` : "unavailable"}</div>
    <div class="meta">Invalid routes: ${side.invalid_route_count || 0} · service errors: ${side.transport_error_count || 0} · schema errors: ${side.schema_error_count || 0}</div>${errors}</div>`;
}
function jevAppBenchmarkView(){
  const report = jevState.appReport;
  const summary = report ? `<div class="card jev-summary"><strong>App quick-path results</strong>
    <div class="meta">${esc(report.suite_id)} · ${report.scenario_count} fixed synthetic scenarios · ${report.valid_pair_count} valid pairs · ${report.error_pair_count} error pairs</div>
    <div class="jev-grid">${jevAppSideSummary("Current classifier", report.current || {})}${jevAppSideSummary("JEV classifier", report.jev || {})}</div>
    <div class="meta">JEV delta vs current: classifier ${jevAppPercent((report.latency_delta_percent || {}).classifier)} · quick turn ${jevAppPercent((report.latency_delta_percent || {}).turn)}</div></div>` : "";
  const rows = jevState.appResults.map(row => {
    const side = (name, result) => `<div class="meta">${name}: ${result.valid ? `${esc(result.route)} · classifier ${jevAppMs(result.classifier_latency_ms)} · turn ${jevAppMs(result.turn_latency_ms)} · ${result.correct ? "correct" : "incorrect"}` : `${esc(result.error_kind || "error")} · ${esc(result.error || "invalid sample")}`}</div>`;
    return `<div class="card jev-task"><strong>${esc(row.scenario_id)}</strong><div class="jev-grid">${side("Current", row.current || {})}${side("JEV", row.jev || {})}</div></div>`;
  }).join("");
  return `<div class="card jev-controls"><div><strong>App quick-path benchmark</strong>
    <div class="meta">Runs fixed synthetic greetings through the current and JEV classifiers on the same triage quick graph. No chat history, tools, or saved benchmark data.</div></div>
    <button class="save cmp-race" onclick="runJevAppBenchmark()" ${jevState.appRunning ? "disabled" : ""}>${jevState.appRunning ? "Running…" : "Run app benchmark"}</button>
    ${jevState.appError ? `<div class="meta" style="color:var(--bad)">${esc(jevState.appError)}</div>` : ""}</div>
    ${jevState.appRunning ? `<div class="meta">Running ${jevState.appResults.length} paired scenario${jevState.appResults.length === 1 ? "" : "s"}…</div>` : ""}${summary}${rows}`;
}
function jevArenaView(d){
  if(jevState.suites === undefined) setTimeout(loadJevSuites, 0);
  if(jevState.history === undefined) setTimeout(loadJevHistory, 0);
  const pinned = (d.settings && d.settings.pinned) || [];
  if(!jevState.baseline && pinned.length) jevState.baseline = `${pinned[0].provider}:${pinned[0].model}`;
  const suiteOptions = (jevState.suites || []).map(s => `<option value="${esc(s.id)}" ${s.id === jevState.suite ? "selected" : ""}>${esc(s.label)} v${s.version}</option>`).join("");
  const models = pinned.map(p => { const spec = `${p.provider}:${p.model}`; return `<option value="${esc(spec)}" ${spec === jevState.baseline ? "selected" : ""}>${esc(spec)}</option>`; }).join("");
  const customExample = JSON.stringify({id:"custom", state:"Customer needs help today.", questions:{urgent:{type:"noul", instructions:"The message is urgent."}}, expected:{urgent:1}}, null, 2);
  return `${jevAppBenchmarkView()}<div class="card jev-controls"><div><strong>JEV vs baseline</strong><div class="meta">Paired state-only evaluation. JEV and the LLM baseline receive the same question schema; no tools or memory run here.</div></div>
    <div class="jev-fields"><label>Task suite <select onchange="setJevSuite(this.value)" ${jevState.custom ? "disabled" : ""}>${suiteOptions}</select></label><label>Baseline model <select onchange="setJevBaseline(this.value)">${models || `<option value="">Pin a model first</option>`}</select></label></div>
    <label class="cmp-judge ${jevState.custom ? "on" : ""}"><input type="checkbox" ${jevState.custom ? "checked" : ""} onchange="toggleJevCustom()"> custom task JSON</label>
    ${jevState.custom ? `<textarea class="cmp-input" rows="11" onfocus="markEditing()" oninput="setJevTask(this.value)">${esc(jevState.task || customExample)}</textarea>` : ""}
    <button class="save cmp-race" onclick="runJevArena()" ${jevState.running || !jevState.baseline ? "disabled" : ""}>${jevState.running ? "Running…" : "Run comparison"}</button>
    ${jevState.error ? `<div class="meta" style="color:var(--bad)">${esc(jevState.error)}</div>` : ""}</div>
    <div class="meta" style="margin:8px 0">${jevState.running ? `Running ${jevState.results.length} task result${jevState.results.length === 1 ? "" : "s"}…` : ""}</div>${jevSummary()}${jevState.results.map(jevTaskCard).join("")}${jevHistory()}`;
}

// compare.js owns the two original Arena branches. Extend it after it loads.
const originalCompareView = VIEWS.compare;
VIEWS.compare = function(d, sub){ return sub === "jev" ? jevArenaView(d) : originalCompareView(d, sub); };
