// tini dashboard — subtab/db helpers, SQL console, Memory/Tools sub-views, VIEWS.
// Split out of app.js: classic <script>, shared global scope (no build
// step, no modules). Load order + rules: static/README.md.

// --- sub-tabs: keep long pages short by splitting them into hash-routed tabs
// (#memory/semantic, #database/facts). Each tab is a plain link, so it's
// bookmarkable and the architecture cards can deep-link straight to one.
function subtabBar(view, tabs, active){
  return `<div class="subtabs">${tabs.map(([key,label,n]) =>
    `<a class="subtab ${key===active?"on":""}" href="#${view}/${key}">${esc(label)}${
      n!=null?`<span class="n">${n}</span>`:""}</a>`).join("")}</div>`;
}

// Every performance number carries its definition at the point of use. A
// dashboard without this turns a convenient-looking percentage into a trap.
function metricHelp(meaning){
  return `<span class="metric-help" tabindex="0" role="img" aria-label="Metric help" data-tooltip="${esc(meaning)}">i</span>`;
}
function metricTile(value, label, meaning, kind="tile", valueClass=""){
  return `<div class="${kind}"><b class="${valueClass}">${value}</b><span>${esc(label)} ${metricHelp(meaning)}</span></div>`;
}

// A raw SQLite table, scrollable, with the column names AS the (indigo) sticky
// headers so the schema lines up over its data instead of floating above it.
function dbTable(t){
  if (!t.sample.length) return `<div class="card empty">empty — no rows yet</div>`;
  const head = t.columns.map(c => `<th class="dbcol">${esc(c)}${
          t.types && t.types[c] ? `<small>${esc(t.types[c].toLowerCase())}</small>` : ""}</th>`).join("");
  const body = t.sample.map(r => `<tr>${t.columns.map(c =>
    `<td class="dbcell">${esc(String(r[c]??"").slice(0,120))}</td>`).join("")}</tr>`).join("");
  return `<div class="scrolly"><table><thead><tr>${head}</tr></thead><tbody>${body}</tbody></table></div>
    <div class="meta" style="margin-top:6px">showing ${t.sample.length} of ${t.count} row${t.count===1?"":"s"} (newest first)</div>`;
}
const DB_DESC = {
  calendar_events: "events the create_event tool wrote (the flagship task)",
  facts: "semantic memory — durable facts (Memory ▸ Semantic)",
  episodes: "episodic memory — dated summaries (Memory ▸ Episodic)",
  chat_log: "every message, tagged by session_id — consolidation reads from here",
};
const QUERY_EXAMPLES = [
  "SELECT role, content FROM chat_log ORDER BY id DESC LIMIT 10",
  "SELECT subject, content FROM facts",
  "SELECT session_id, COUNT(*) FROM chat_log GROUP BY session_id",
];
function dbQueryView(){
  return `<div class="meta" style="margin-bottom:10px">A read-only SQL console over <code>state.db</code>
      (the Supabase-editor idea, scoped down). Only <code>SELECT</code> runs — the file is opened read-only,
      so nothing here can change your data.</div>
    <textarea class="sqlbox" id="sqlbox" spellcheck="false" onfocus="markEditing()" oninput="markEditing()">${esc(QUERY_EXAMPLES[0])}</textarea>
    <div style="margin:8px 0"><button class="save" onclick="runQuery()">Run</button>
      <span class="meta" style="margin-left:12px">try: ${QUERY_EXAMPLES.map(q=>`<span class="qexample" onclick="qFill(this.textContent)">${esc(q)}</span>`).join(" &nbsp; ")}</span></div>
    <div id="qout"></div>`;
}

const TRACE_PAGE_SIZE = 18;
let tracePage = 1;
let versionCompareA = 0, versionCompareB = 1;

function setVersionCompare(side, index){
  if (side === "a") versionCompareA = Number(index);
  else versionCompareB = Number(index);
  render();
}

function versionLabel(run){
  const v = run && run.harness_version;
  return v ? `${v.id} · ${v.model || v.provider}` : "legacy run · no version recorded";
}

function versionComparison(history){
  if (history.length < 2) return `<div class="card empty">Run <code>make gate</code> for at least two harness versions to compare them here.</div>`;
  versionCompareA = Math.min(Math.max(versionCompareA, 0), history.length - 1);
  versionCompareB = Math.min(Math.max(versionCompareB, 0), history.length - 1);
  const base = history[versionCompareA], candidate = history[versionCompareB];
  const select = (side, chosen) => `<select class="fld" style="display:inline-block;width:auto;margin:0" onchange="setVersionCompare('${side}',this.value)">${history.map((run, i) =>
    `<option value="${i}" ${i===chosen?"selected":""}>${esc((run.ran_at||"").replace("T"," ").slice(0,19))} · ${esc(versionLabel(run))}</option>`).join("")}</select>`;
  const counts = run => run && run.suites && run.suites.deterministic || {};
  const rate = run => { const c = counts(run), n = (c.passed||0) + (c.failed||0); return n ? (c.passed / n * 100) : null; };
  const delta = (a, b, suffix="") => a == null || b == null ? "—" : `${b-a>=0?"+":""}${(b-a).toFixed(1)}${suffix}`;
  const versionDetails = run => {
    const v = run.harness_version;
    return v ? `<code>${esc(v.id)}</code> · ${esc(v.provider)} / ${esc(v.model)} · prompt <code>${esc(v.soul_sha)}</code> · top-k ${v.retrieval_top_k}` : `<span class="meta">legacy — rerun gate to capture version identity</span>`;
  };
  return `<div class="card"><div class="compare-picks"><label>Baseline ${select("a", versionCompareA)}</label><label>Candidate ${select("b", versionCompareB)}</label></div>
    <div class="meta" style="margin-top:8px">Baseline: ${versionDetails(base)}<br>Candidate: ${versionDetails(candidate)}</div></div>
    ${table(["metric","baseline","candidate","delta"], [
      `<tr><td>deterministic pass rate ${metricHelp("Tỷ lệ case deterministic pass trong cùng một gate run. Candidate phải giữ 100% trước khi so sánh chất lượng.")}</td><td>${rate(base)==null?"—":`${rate(base).toFixed(1)}%`}</td><td>${rate(candidate)==null?"—":`${rate(candidate).toFixed(1)}%`}</td><td>${delta(rate(base),rate(candidate),"pp")}</td></tr>`,
      `<tr><td>LLM judge verdict ${metricHelp("Judge pass/fail cho mỗi run. Điểm rubric chi tiết chưa được persist, vì vậy đây chưa phải judge-score delta.")}</td><td>${esc(base.judge||"—")}</td><td>${esc(candidate.judge||"—")}</td><td>${base.judge===candidate.judge?"unchanged":"changed"}</td></tr>`,
      `<tr><td>release verdict ${metricHelp("Release chỉ an toàn khi deterministic pass và LLM judge không fail. So sánh này là offline; live A/B metrics cần version được tag trên từng turn.")}</td><td>${esc(base.deterministic||"—")} / ${esc(base.judge||"—")}</td><td>${esc(candidate.deterministic||"—")} / ${esc(candidate.judge||"—")}</td><td>—</td></tr>`,
    ])}
    <div class="meta" style="margin-top:8px">Use this to compare the same frozen eval suite. A model or prompt change is identified by its fingerprint; prompt text itself is never stored in the history.</div>`;
}

function renderHarnessVersionView(d) {
  const v = d.harness_version || {};
  let h = `<div class="card" style="border-color:var(--accent);background:var(--accent-soft)">
    <b>Harness Version Fingerprint & Experiment Identity</b>
    <div class="r" style="margin-top:4px">
      Mỗi thay đổi về Model, SOUL / System prompt, hoặc Retrieval knob sẽ làm thay đổi vân tay (fingerprint) của thí nghiệm. Release gate lưu fingerprint này bên cạnh kết quả đánh giá để bảo đảm không bao giờ so sánh nhầm hai harness khác nhau.
    </div>
  </div>`;

  h += `<h2>Active Harness Configuration <span class="meta" style="font-weight:400">· <code>${esc(v.id || "—")}</code></span></h2>`;
  h += `<div class="tiles" style="grid-template-columns:repeat(auto-fill,minmax(200px,1fr))">${[
    metricTile(`<code>${esc(v.id || "—")}</code>`, "version fingerprint", "Mã băm SHA256 12 ký tự đại diện duy nhất cho cấu hình harness hiện tại.", "box"),
    metricTile(esc(v.provider || "—"), "provider", "LLM Provider đang được cấu hình (ví dụ: openai, openrouter, gemini).", "box"),
    metricTile(esc(v.model || "—"), "primary model", "Model LLM chính được sử dụng cho suy luận.", "box"),
    metricTile(esc(v.small_model || "—"), "small model", "Model phụ nhẹ/nhanh dùng cho triage & quick replies.", "box"),
    metricTile(`<code>${esc(v.soul_sha || "—")}</code>`, "soul prompt sha", "SHA256 fingerprint của tập tin SOUL.md (system prompt).", "box"),
    metricTile(v.retrieval_top_k ?? "—", "retrieval top-k", "Số lượng đoạn văn bản/kỷ niệm truy xuất từ vector store.", "box"),
    metricTile(v.history_turns ?? "—", "history turns", "Số lượt hội thoại tối đa giữ lại trong context window.", "box"),
    metricTile(v.graph_workflows ? "enabled" : "disabled", "graph workflows", "Trạng thái bật/tắt của các quy trình đồ thị (Graph workflows).", "box"),
  ].join("")}</div>`;

  h += `<h2>Version Delta & Comparison History</h2>`;
  h += versionComparison(d.eval_history || []);

  return h;
}
function tracePageNav(total, page, pages){
  if (pages <= 1) return `<div class="meta" style="margin-top:6px">${total} record${total===1?"":"s"}</div>`;
  return `<div style="display:flex;align-items:center;gap:8px;margin-top:8px">
    <button class="save ghost" onclick="tracePageGo(${page-1})" ${page===1?"disabled":""}>Previous</button>
    <span class="meta">page ${page} of ${pages} · ${total} records</span>
    <button class="save ghost" onclick="tracePageGo(${page+1})" ${page===pages?"disabled":""}>Next</button>
  </div>`;
}
function tracePageGo(page){
  tracePage = page;
  render();
}

// --- read-only SQL console (item: "a simple query editor like Supabase")
function qFill(sql){ const b=document.getElementById("sqlbox"); if(b){ b.value=sql; runQuery(); } }
async function runQuery(){
  editing = true;   // keep the 5s refresh from wiping the query + results
  const sql = (document.getElementById("sqlbox")||{}).value || "";
  const out = document.getElementById("qout");
  out.innerHTML = `<div class="meta">running…</div>`;
  const r = await postJSON("/api/query", {sql});
  if (r.error){ out.innerHTML = `<div class="card empty" style="color:var(--bad)">${esc(r.error)}</div>`; return; }
  if (!r.rows.length){ out.innerHTML = `<div class="card empty">0 rows</div>`; return; }
  out.innerHTML = `<div class="scrolly"><table><thead><tr>${
    r.columns.map(c=>`<th class="dbcol">${esc(c)}</th>`).join("")}</tr></thead><tbody>${
    r.rows.map(row=>`<tr>${row.map(v=>`<td class="dbcell">${esc(String(v).slice(0,120))}</td>`).join("")}</tr>`).join("")
    }</tbody></table></div><div class="meta" style="margin-top:6px">${r.rows.length} row(s)</div>`;
}

// --- Memory sub-tabs. Memory is the friendly, per-pillar view of what persists;
// the Data tab shows the SAME rows as raw SQLite tables (see the explainer).
function memOverview(d){
  const s = d.stats;
  const pillars = [
    ["Semantic","semantic",d.facts.length+" facts","durable, distilled facts about you and your people"],
    ["Episodic","episodic",d.episodes.length+" episodes","one dated summary per consolidation — stays small on purpose"],
    ["Procedural","skills",d.skills.length+" skills","SKILL.md files loaded only when relevant — how to act"],
  ].map(([t,sub,n,desc]) => `<div class="box" style="min-width:0" onclick="location.hash='memory/${sub}'">
      <b>${t} <span class="meta" style="font-weight:400">· ${n}</span></b><span>${desc}</span></div>`).join("");
  return `<div class="card" style="border-color:var(--accent);background:var(--accent-soft)">
      <b>Memory vs Database — two views of one file.</b>
      <div class="r">This tab is the curated, per-pillar view of what Tini remembers. The
      <a class="reveal" onclick="location.hash='database'">Database tab</a> shows the exact same
      thing as raw SQLite tables (plus the FTS5 keyword index). Same
      <code>.tini/state.db</code> — different altitude.
      <br><br>Some assistants (Hermes) keep memory as a single <code>MEMORY.md</code> file. Tini keeps
      the queryable source in <code>state.db</code> (facts + episodes, FTS5-searchable) <b>and</b> writes a
      human-readable ${reveal("MEMORY.md","MEMORY.md")} mirror after every turn — so you get both: a real file
      you can open, backed by a sturdy database.</div></div>
    <h2>The three pillars</h2>
    <div class="tiles" style="grid-template-columns:repeat(auto-fill,minmax(220px,1fr))">${pillars}</div>
    <h2>Retrieval gate — does this turn even need memory?</h2>${gateSplit(s)}
    <div class="meta" style="margin-top:8px">A cheap model decides <b>if</b> a turn needs memory at all, before any lookup —
      this is memory <i>retrieval</i>, the hero decision. (The Ops tab charts the same skip/retrieve
      numbers as an operational metric; the decision itself is memory's.)</div>
    <div class="meta" style="margin-top:14px">Files: ${reveal("state.db","state.db")} · ${reveal("MEMORY.md","MEMORY.md")} · ${reveal("SOUL.md","SOUL.md")} · ${reveal("skills","skills/")}</div>`;
}
function memSemantic(d){
  let h = `<div class="meta" style="margin-bottom:8px">backend: <span class="srcpill">${esc(d.facts_source || "sqlite")}</span></div>`;
  if (d.facts_error) h += `<div class="card empty">${esc(d.facts_error)}</div>`;
  h += `<div class="meta" style="margin-bottom:12px">Durable facts distilled from what you tell Tini —
    the smallest, most-reused store. Edit or forget any of them; changes are live next turn.</div>`;
  h += `<div class="card" style="padding:4px 8px"><table><tr><th>subject</th><th>fact</th><th>source</th><th></th></tr>${
    d.facts.map(f => `<tr id="fact-${f.id}">
      <td><code>${esc(f.subject)}</code></td>
      <td class="fc">${esc(f.content)}</td>
      <td class="meta">${esc(f.source)}</td>
      <td style="white-space:nowrap"><a class="reveal" onclick="editFact(${f.id})">edit</a> · <a class="reveal del" onclick="delMem('delete_fact',${f.id})">delete</a></td>
    </tr>`).join("")}</table></div>`;
  return h;
}
function memUsage(d){
  const calls = (d.turns||[]).flatMap(t => t.llm_calls||[])
    .filter(call => call.provider && call.usage).slice(0,50);
  let h = `<div class="meta" style="margin-bottom:12px">LLM calls used while Tini handled recent turns.
    This is the model/provider usage behind the memory and harness activity; the full raw trace remains in Ops.</div>`;
  if (!calls.length) return h + `<div class="card empty">no provider usage recorded yet</div>`;
  h += `<div class="card" style="padding:4px 8px"><table><tr><th>when</th><th>provider</th><th>model</th><th>input tokens</th><th>output tokens</th></tr>${
    calls.map(call => `<tr><td class="meta">${esc((call.ts||"").replace("T"," ").slice(0,19))}</td>
      <td><code>${esc(call.provider)}</code></td><td class="meta">${esc(call.model||"")}</td>
      <td class="meta">${Number(call.usage.in||0).toLocaleString()}</td>
      <td class="meta">${Number(call.usage.out||0).toLocaleString()}</td></tr>`).join("")}</table></div>`;
  return h;
}
function memEpisodic(d){
  const src = d.episodes_source || "sqlite";
  let h = `<div class="meta" style="margin-bottom:8px">backend: <span class="srcpill">${esc(src)}</span></div>`;
  if (d.episodes_error) h += `<div class="card empty">Could not read episodes from Notion: ${esc(d.episodes_error)}</div>`;
  h += `<div class="card" style="background:var(--accent-soft);border-color:var(--line2)">
    <b>Why is this small?</b> <span class="r">Episodic memory holds one <i>distilled</i> summary per
    consolidation, not every message. The raw, blow-by-blow conversation lives in the
    <a class="reveal" onclick="location.hash='database/chat_log'"><code>chat_log</code> table</a>
    (the big one) on the Database tab — episodes are its highlights.</span></div>`;
  h += `<div class="card" style="padding:4px 8px"><table><tr><th>date</th><th>episode</th><th></th></tr>${
    d.episodes.map(e => `<tr><td class="meta">${esc(e.happened_at)}</td><td>${esc(e.summary)}</td>
      <td><a class="reveal del" onclick="delMem('delete_episode','${e.id}')">delete</a></td></tr>`).join("")}</table></div>`;
  return h;
}
function memSkills(d){
  let h = `<div class="meta" style="margin-bottom:12px">Procedural memory — markdown instructions loaded
    only when a message matches. Add your own three ways: teach Tini in chat (it calls
    <code>create_skill</code>), edit a skill below, or drop a <code>SKILL.md</code> into ${reveal("skills","the skills folder")}.</div>`;
  h += d.skills.map((sk,i) => {
    const full = `---
name: ${sk.name}
description: ${sk.description}
---

${sk.body}`;
    return `<div class="card">
      <div class="u"><code>${esc(sk.name)}</code> <span class="meta" style="font-weight:400">· ${esc(sk.description)}</span>
        <span class="srcpill ${sk.editable?"":"apple"}" style="margin-left:6px">${sk.editable?"home":"built-in"}</span></div>
      <textarea class="editor" id="sk-${i}" style="min-height:150px;margin-top:8px" data-path="${esc(sk.path)}"
        oninput="dirty('sksave-${i}')" onfocus="markEditing()">${esc(full)}</textarea>
      <div style="margin-top:8px"><button class="save" id="sksave-${i}" disabled onclick="saveSkill(${i})">Save SKILL.md</button>
        <span class="meta" id="skmsg-${i}" style="margin-left:10px">${esc(sk.rel)}</span></div></div>`;
  }).join("") || `<div class="card empty">no skills loaded</div>`;
  return h;
}
function memSoul(d){
  return `<div class="meta" style="margin-bottom:12px">SOUL.md is Tini's persona — the system prompt it
    loads every turn. Editing it changes who your Tini is. Changes are live next turn.</div>
    <div class="card"><textarea id="soul" class="editor" style="min-height:260px"
      oninput="dirty('soul-save')" onfocus="markEditing()">${esc(d.soul||"")}</textarea>
    <div style="margin-top:8px"><button class="save" id="soul-save" disabled onclick="saveSoul()">Save SOUL.md</button>
      <span class="meta" id="soul-msg" style="margin-left:10px"></span></div></div>
    <div class="meta" style="margin-top:10px">${reveal("SOUL.md","open SOUL.md in your editor")}</div>`;
}
function memConsolidation(d){
  const distilled = d.facts.filter(f => f.source==="consolidation");
  const outcome = d.consolidation || {status:"not_run", selected_rows:0, facts_written:0, error:""};
  let h = `<div class="card"><b>How it works.</b> <span class="r">Every ${d.consolidate_every} exchanges,
    a cheap model reads the unconsolidated ${"<code>chat_log</code>"} and distills it into durable
    <b>facts</b> (semantic) plus one <b>episode</b> (episodic). Batching keeps it cheap and gives the
    summarizer enough context to pick what's worth keeping.</span></div>`;
  h += `<div class="tiles" style="margin-top:12px">
    <div class="tile"><b>${d.chat_pending}</b><span>messages queued</span></div>
    <div class="tile"><b>${d.consolidate_every*2}</b><span>trigger threshold</span></div>
    <div class="tile"><b>${distilled.length}</b><span>facts from consolidation</span></div>
    <div class="tile"><b>${d.episodes.length}</b><span>episodes total</span></div></div>`;
  const statusCopy = {
    not_run: "No consolidation has run since this dashboard started.",
    not_due: "Waiting for enough new exchanges before the next batch.",
    completed: `Completed ${outcome.selected_rows} messages and wrote ${outcome.facts_written} facts.`,
    failed: outcome.error || "Consolidation failed; the batch remains queued for retry."
  }[outcome.status] || "Consolidation status is unavailable.";
  h += `<div class="card ${outcome.status === "failed" ? "empty" : ""}" style="margin-top:12px"><b>Status: ${esc(outcome.status)}</b><div class="r">${esc(statusCopy)}</div><div class="meta">batch limit: ${d.consolidate_batch_rows} messages</div></div>`;
  h += `<h2>Facts it distilled</h2>`;
  h += table(["subject","fact","when"], distilled.map(f =>
    `<tr><td><code>${esc(f.subject)}</code></td><td>${esc(f.content)}</td><td class="meta">${esc((f.created_at||"").slice(0,10))}</td></tr>`));
  h += `<div class="meta" style="margin-top:10px">This is a memory operation, shown here. Each run is also
    <a class="reveal" onclick="location.hash='ops'">traced</a> (Ops) and can be scored by the judge evals.</div>`;
  return h;
}

// Tools ▸ Results: the artifacts tool calls produced (kept distinct from the
// tools themselves — the old tab conflated capability with output).
function toolsResults(d){
  let h = `<div class="meta" style="margin-bottom:10px">What tool calls actually wrote. These are results, not the tools.</div>`;
  h += `<h2>Calendar events <span class="meta" style="font-weight:400">· from create_event</span></h2>`;
  h += table(["event","start","end","with"], d.calendar.map(e =>
    `<tr><td>${esc(e.title)}</td><td class="meta">${esc(e.start)}</td><td class="meta">${esc(e.end)}</td><td>${esc(e.attendees)}</td></tr>`));
  h += `<div class="meta" style="margin-bottom:16px">also written to <code>calendar.ics</code> — ${reveal("calendar.ics","reveal calendar.ics in Finder")} (double-click to import into Calendar.app)</div>`;
  h += `<h2>Outbox — drafted messages <span style="font-weight:400;text-transform:none;letter-spacing:0">· ${reveal("outbox","open the outbox folder")}</span></h2>`;
  h += d.outbox.length ? d.outbox.map(o=>`<div class="card"><span class="u">${esc(o.name)}</span><div class="r">${esc(o.text)}</div></div>`).join("")
                       : `<div class="card empty">no drafted messages</div>`;
  return h;
}
// Tools ▸ MCP: external connectors. Shows live status + a copy-paste config so
// anyone can plug in their own server (scalable, not a one-off).
function toolsMCP(t){
  const m = t.mcp;
  let h = `<div class="card ${m.configured?"":""}" style="border-color:${m.live?"var(--good)":"var(--line2)"}">
    <b>Model Context Protocol${m.live?" — connected":m.configured?" — configured":" — not set up"}.</b>
    <div class="r">MCP lets Tini borrow tools from any external server (files, GitHub, a database, …),
    namespaced <code>&lt;server&gt;_&lt;tool&gt;</code>. ${m.configured
      ? `Configured servers: ${m.servers.map(s=>`<code>${esc(s)}</code>`).join(" ")}${m.live?"":" — start a chat to connect them."}`
      : "None configured yet."}</div></div>`;
  h += `<h2>Connect one (30 seconds)</h2><div class="card">
    <div class="meta">1 — install the extra: <code>pip install -e '.[mcp]'</code></div>
    <div class="meta" style="margin-top:6px">2 — create ${reveal("","the .tini folder")}<code>/mcp.json</code>:</div>
    <pre style="font-family:var(--mono);font-size:11.5px;color:var(--ink2);white-space:pre-wrap;margin-top:8px">{"servers": [
  {"name": "fs", "command": "npx",
   "args": ["-y", "@modelcontextprotocol/server-filesystem", "${esc(D&&D.home||"")}"]}
]}</pre>
    <div class="meta" style="margin-top:8px">3 — restart the dashboard. The server's tools appear above under
      <a class="reveal" onclick="location.hash='tools/available'">Available ▸ MCP servers</a>, callable in chat.</div></div>`;
  h += `<div class="meta" style="margin-top:12px">The same pattern scales: any MCP server (yours or a vendor's)
    plugs in the same way — no code changes to Tini. Skills work the same way — drop a <code>SKILL.md</code>
    in ${reveal("skills","skills/")}.</div>`;
  return h;
}

function connectionField(key, field, prefix="connection"){
  const id = `${prefix}-${key}-${field.name}`;
  const label = `${esc(field.label)}${field.required?" *":""}`;
  const help = field.help ? `<div class="conn-field-help">${esc(field.help)}</div>` : "";
  if (field.kind === "bool") return `<div class="conn-field">
    <label class="conn-check" for="${id}"><input id="${id}" data-field="${esc(field.name)}" type="checkbox" ${field.value?"checked":""}>
      <span>${label}</span></label>${help}</div>`;
  if (field.kind === "choice") return `<div class="conn-field"><label class="fld" for="${id}"><span>${label}</span>
    <select id="${id}" data-field="${esc(field.name)}">${field.options.map(o=>`<option value="${esc(o)}" ${o===field.value?"selected":""}>${esc(o)}</option>`).join("")}</select>
    </label>${help}</div>`;
  const configured = field.secret && field.configured
    ? ` <span class="conn-secret-state">set ····${esc(field.last4)}</span>` : "";
  const clear = field.secret && field.configured
    ? `<label class="conn-clear"><input type="checkbox" data-clear="${esc(field.name)}"> Clear saved value</label>` : "";
  return `<div class="conn-field"><label class="fld" for="${id}"><span>${label}${configured}</span>
    <input id="${id}" data-field="${esc(field.name)}" type="${field.secret?"password":"text"}"
      value="${field.secret?"":esc(field.value)}" placeholder="${field.secret?(field.configured?"Blank keeps the saved value":"Not configured"):""}">
    </label>${clear}${help}</div>`;
}
async function saveConnection(key, force){
  const modal = document.querySelector(`.connmodal[data-connection="${key}"]`), values = {}, clear = [];
  if (!modal) return;
  modal.querySelectorAll("[data-field]").forEach(el => values[el.dataset.field] = el.type === "checkbox" ? (el.checked ? "1" : "") : el.value);
  modal.querySelectorAll("[data-clear]").forEach(el => { if (el.checked) clear.push(el.dataset.clear); });
  const msg = document.getElementById(`connection-msg-${key}`);
  msg.textContent = force ? "saving without a successful test…" : "saving…";
  const r = await postJSON("/api/connections", {key, values, clear, force:!!force});
  if (!r.ok && r.can_force) {
    msg.innerHTML = `${esc(r.error)} <button class="save ghost conn-force" onclick="saveConnection('${esc(key)}',true)">Save anyway</button>`;
  } else if (!r.ok) {
    msg.textContent = r.error || "failed";
  } else {
    closeConnectionModal();
    await refresh();
  }
}
async function connectGmail(){
  const field = document.getElementById("connection-gmail-GOOGLE_GMAIL_CREDENTIALS_FILE");
  const msg = document.getElementById("connection-msg-gmail");
  if (msg) msg.textContent = "Opening Google consent…";
  const r = await postJSON("/api/crm/gmail/connect", {
    credential_file: field ? field.value : "",
  });
  if (!r.ok) {
    if (msg) msg.textContent = r.error || "Gmail connection failed";
    return;
  }
  if (msg) msg.textContent = r.email ? `Connected as ${r.email}` : "Gmail connected";
  closeConnectionModal();
  await refresh();
}
async function disconnectGmail(){
  if (!confirm("Disconnect Gmail and remove the cached OAuth token?")) return;
  const msg = document.getElementById("connection-msg-gmail");
  if (msg) msg.textContent = "Disconnecting…";
  const r = await postJSON("/api/crm/gmail/disconnect", {});
  if (!r.ok) { if (msg) msg.textContent = r.error || "Gmail disconnect failed"; return; }
  closeConnectionModal();
  await refresh();
}
async function connectYouTube(){
  const field = document.getElementById("connection-youtube-YOUTUBE_CREDENTIALS_FILE");
  const msg = document.getElementById("connection-msg-youtube");
  const popup = window.open("about:blank", "youtube-oauth");
  if (msg) msg.textContent = "Preparing Google consent…";
  const r = await postJSON("/api/connections/youtube/connect", {
    credential_file: field ? field.value : "",
  });
  if (!r.ok) {
    popup?.close();
    if (msg) msg.textContent = r.error || "YouTube connection failed";
    return;
  }
  if (popup) popup.location = r.auth_url;
  else window.open(r.auth_url, "youtube-oauth", "noopener,noreferrer");
  if (msg) msg.textContent = "Complete Google consent in the opened browser tab…";
  for (let attempt = 0; attempt < 120; attempt += 1) {
    await new Promise(resolve => setTimeout(resolve, 1000));
    const status = await (await fetch(`/api/connections/youtube/status?session=${encodeURIComponent(r.session_id)}`)).json();
    if (status.status === "connected") {
      if (msg) msg.textContent = "YouTube connected";
      await refresh();
      return;
    }
    if (status.status === "error" || status.status === "not_found") {
      if (msg) msg.textContent = status.error || "YouTube connection failed";
      return;
    }
  }
  if (msg) msg.textContent = "YouTube connection timed out. Try Connect with Google again.";
}
async function disconnectYouTube(){
  if (!confirm("Disconnect YouTube and remove the cached OAuth token?")) return;
  const msg = document.getElementById("connection-msg-youtube");
  if (msg) msg.textContent = "Disconnecting…";
  const r = await postJSON("/api/connections/youtube/disconnect", {});
  if (!r.ok) { if (msg) msg.textContent = r.error || "YouTube disconnect failed"; return; }
  closeConnectionModal();
  await refresh();
}
async function connectThreads(){
  const msg = document.getElementById("connection-msg-threads");
  if (msg) msg.textContent = "Opening Threads browser…";
  const r = await postJSON("/api/connections/threads/connect", {});
  if (!r.ok) {
    if (msg) msg.textContent = r.error || "Threads connection failed";
    return;
  }
  if (msg) msg.textContent = "Log in to Threads in the opened browser window…";
  for (let attempt = 0; attempt < 180; attempt += 1) {
    await new Promise(resolve => setTimeout(resolve, 1000));
    const status = await (await fetch("/api/connections/threads/status")).json();
    if (status.status === "connected") {
      if (msg) msg.textContent = status.message || "Threads connected";
      await refresh();
      return;
    }
    if (status.status === "error") {
      if (msg) msg.textContent = status.message || "Threads connection failed";
      return;
    }
  }
  if (msg) msg.textContent = "Threads connection timed out. Try Connect Threads again.";
}
async function testConnection(key){
  const msg = document.getElementById(`connection-msg-${key}`);
  if (msg) msg.textContent = "testing…";
  const r = await postJSON("/api/connections/test", {key});
  if (!r.status) {
    if (msg) msg.textContent = r.error || "failed";
    return;
  }
  const display = connectionStatusDisplay(r.status);
  const status = document.getElementById("connection-modal-status");
  if (status) {
    status.className = `connstatus ${display.className}`;
    status.innerHTML = `<span class="conndot"></span>${esc(display.label)}`;
  }
  const detail = document.getElementById("connection-modal-status-detail");
  if (detail) detail.textContent = r.status.message || "";
  const checked = document.getElementById("connection-modal-checked");
  if (checked) checked.textContent = r.status.checked_at ? `Last checked ${r.status.checked_at}` : "";
  if (msg) msg.textContent = r.status.message || display.label;
  await refresh();
}
async function saveProvider(provider){
  const info = (D.providers || []).find(x => x.key === provider);
  const field = info && info.fields[0] && document.getElementById(`provider-${provider}-${info.fields[0].name}`);
  const payload = {provider};
  if (field && field.value) payload.key = field.value;
  // Models are global fields for the *current* provider. Switching cards must
  // omit them so apply_provider selects the new provider's own default.
  if (provider === stProvider()) {
    const model = document.getElementById("provider-model"), small = document.getElementById("provider-small-model"), base = document.getElementById("provider-base-url"), custom = document.getElementById("provider-custom-key");
    if (model) payload.model = model.value;
    if (small) payload.small_model = small.value;
    if (base) payload.base_url = base.value;
    if (custom && custom.value) payload.custom_key = custom.value;
    if (document.getElementById("provider-clear-custom-key")?.checked) payload.custom_key = "";
  }
  const r = await postJSON("/api/providers", payload);
  if (!r.ok) alert(r.error || "Provider update failed"); else refresh();
}
function stProvider(){ return (D.settings || {}).provider || "anthropic"; }

const CONNECTION_GROUPS = ["Channels", "Productivity", "CRM", "Memory", "Tools"];
// "Memory", not "Storage". The registry already calls this group "Memory &
// Storage"; the display map was dropping the half that says what these
// actually are. Notion is the episodic store, Supabase the semantic one, and
// every hosted memory service that joins them is semantic too — none of it is
// generic storage, and Memory is one of the four pillars the rest of the
// dashboard is organised around.
const CONNECTION_GROUP_MAP = {
  "Channels": "Channels",
  "Calendar & Productivity": "Productivity",
  "CRM": "CRM",
  "Memory & Storage": "Memory",
  "Search & Observability": "Tools",
  "Analytics & Publishing": "Tools",
};

function connectionDisplayGroup(item){
  if (item.key === "apple_tools") return "Tools";
  return CONNECTION_GROUP_MAP[item.group] || "Tools";
}

function connectionStatusDisplay(status){
  const state = (status && status.state) || "not_configured";
  if (state === "connected") return {label:"connected", className:"connected"};
  if (state === "error") return {label:"error", className:"error"};
  // "configured" means every required field is filled and the extra is
  // installed — it just hasn't been probed. That is not a warning, so it must
  // not wear the amber "needs setup" pill: this state covers most of a working
  // setup on first visit, and colouring it like a problem told every new user
  // their Telegram, Notion and Tavily needed fixing when they were fine.
  if (state === "configured") return {label:"configured · not tested", className:"configured"};
  if (state === "installed_but_unconfigured") return {label:"needs setup", className:"needs-setup"};
  return {label:"not configured", className:"not-configured"};
}

function connectionCard(item){
  const display = connectionStatusDisplay(item.status);
  const action = item.status && item.status.state !== "not_configured" ? "Edit" : "Configure";
  // Say WHY on the card. "needs setup" covers two unrelated fixes — a missing
  // value ("missing NOTION_TOKEN") and a missing package ("missing notion
  // extra", which wants a pip install, not a key) — and the reason used to be
  // hidden until you opened the modal. The message repeats the label for
  // connected/configured, so only show it where it adds something.
  const why = (item.status && item.status.message
    && (item.status.state === "installed_but_unconfigured" || item.status.state === "error"))
    ? `<div class="connwhy">${esc(item.status.message)}</div>` : "";
  return `<article class="provcard conncard" data-connection-card="${esc(item.key)}">
    <img class="provlogo connlogo" src="/static/logos/connections/${esc(item.key)}.svg" alt="">
    <div class="provname">${esc(item.name)}</div>
    <div class="connstatus ${display.className}"><span class="conndot"></span>${esc(display.label)}</div>
    ${why}
    <div class="conndesc">${esc(item.what)}</div>
    <div class="provactions connactions">
      <button class="save ghost" onclick="openConnectionModal('${esc(item.key)}')">${action}</button>
    </div>
  </article>`;
}

function connectionsGrid(items){
  const grouped = Object.fromEntries(CONNECTION_GROUPS.map(group => [group, []]));
  items.forEach(item => grouped[connectionDisplayGroup(item)].push(item));
  return CONNECTION_GROUPS.map(group => `<section class="connsection">
    <h2>${group}</h2>
    <div class="provgrid conngrid">${grouped[group].map(connectionCard).join("")}</div>
  </section>`).join("") + `<div id="connection-modal-root"></div>`;
}

function openConnectionModal(key){
  const item = ((D && D.connections) || []).find(connection => connection.key === key);
  const root = document.getElementById("connection-modal-root");
  if (!item || !root) return;
  markEditing();
  const display = connectionStatusDisplay(item.status);
  const status = item.status || {};
  const visibleFields = item.key === "youtube"
    ? item.fields.filter(field => field.name === "YOUTUBE_CHANNEL_ID")
    : item.fields;
  const fields = visibleFields.map(field => connectionField(item.key, field)).join("");
  root.innerHTML = `<div class="connmodal-back" onclick="closeConnectionModal()" onkeydown="connectionModalKeydown(event)">
    <section class="connmodal" data-connection="${esc(item.key)}" role="dialog" aria-modal="true" aria-labelledby="connection-modal-title" onclick="event.stopPropagation()">
      <header class="connmodal-head">
        <img class="provlogo connlogo" src="/static/logos/connections/${esc(item.key)}.svg" alt="">
        <div class="connmodal-title">
          <h3 id="connection-modal-title">${esc(item.name)}</h3>
          <div class="connstatus ${display.className}" id="connection-modal-status"><span class="conndot"></span>${esc(display.label)}</div>
        </div>
        <button class="connmodal-close" type="button" onclick="closeConnectionModal()" aria-label="Close">Close</button>
      </header>
      <p class="conndesc connmodal-desc">${esc(item.what)}</p>
      <div class="connmodal-meta">
        <span id="connection-modal-status-detail">${esc(status.message || "")}</span>
        <span id="connection-modal-checked">${status.checked_at?`Last checked ${esc(status.checked_at)}`:""}</span>
      </div>
      ${key === "gmail" || key === "youtube" ? `<div class="connsetup">
        ${key === "gmail" ? `<div><b>Connect once with Google</b><div class="conn-field-help">Tini uses a Desktop OAuth client, stores the read-only Gmail token locally, and never sends the token to the browser.</div></div>` : `<div><b>Connect once with Google</b><div class="conn-field-help">Tini reuses <code>.tini/credentials.json</code>, stores and refreshes the token automatically. Channel ID can stay empty to use the channel of the connected account.</div></div>`}
      </div>` : ""}
      ${key === "threads" ? `<div class="connsetup"><b>Connect once in a browser</b><div class="conn-field-help">Tini opens a local browser profile. Log in to Threads manually; credentials and CAPTCHA remain outside Tini.</div></div>` : ""}
      ${(item.install_command || item.setup_url) ? `<div class="connsetup">
        ${item.install_command?`<code>${esc(item.install_command)}</code>`:""}
        ${item.setup_url?`<a href="${esc(item.setup_url)}" target="_blank" rel="noopener noreferrer">Setup guide ↗</a>`:""}
      </div>` : ""}
      <div class="connection-fields">${fields}</div>
      <footer class="connmodal-actions">
        ${key === "gmail" ? `<button class="save" onclick="connectGmail()">Connect Gmail</button>` : ""}
        ${key === "gmail" && status.state === "connected" ? `<button class="save ghost" onclick="disconnectGmail()">Disconnect</button>` : ""}
        ${key === "youtube" ? `<button class="save" onclick="connectYouTube()">Connect with Google</button>` : ""}
        ${key === "youtube" && status.state === "connected" ? `<button class="save ghost" onclick="disconnectYouTube()">Disconnect</button>` : ""}
        ${key === "threads" ? `<button class="save" onclick="connectThreads()">Connect Threads</button>` : ""}
        <button class="save" onclick="saveConnection('${esc(item.key)}')">Save</button>
        <button class="save ghost" onclick="testConnection('${esc(item.key)}')">Test connection</button>
        <span class="connmodal-message" id="connection-msg-${esc(item.key)}" aria-live="polite"></span>
      </footer>
    </section>
  </div>`;
  setTimeout(() => {
    const target = root.querySelector(".connection-fields input, .connection-fields select")
      || root.querySelector(".connmodal-close");
    target?.focus();
  }, 0);
}

function closeConnectionModal(){
  editing = false;
  const root = document.getElementById("connection-modal-root");
  if (root) root.innerHTML = "";
  if (activeView === "connections") render();
}

function connectionModalKeydown(event){
  if (event.key === "Escape") closeConnectionModal();
}

let socialChannelsData = null;
let socialLeadsData = [];
let socialChannelFilter = "all";
let socialIntentFilter = "all";
let socialScannerLoading = false;
function relativeTime(value) {
  if (!value) return "Chưa cập nhật";
  const parsed = new Date(String(value).replace(" ", "T"));
  if (Number.isNaN(parsed.getTime())) return value;
  const elapsedSeconds = Math.max(0, Math.floor((Date.now() - parsed.getTime()) / 1000));
  if (elapsedSeconds < 60) return "vừa xong";
  const minutes = Math.floor(elapsedSeconds / 60);
  if (minutes < 60) return `${minutes} phút trước`;
  const hours = Math.floor(minutes / 60);
  if (hours < 24) return `${hours} giờ trước`;
  return `${Math.floor(hours / 24)} ngày trước`;
}
function socialChannelIcon(channelId) {
  const logos = {facebook: "Facebook", linkedin: "LinkedIn", hn: "Hacker News", github: "GitHub"};
  if (logos[channelId]) return `<img class="ui-icon" src="/static/logos/connections/${channelId}.svg" alt="${logos[channelId]}" style="width:18px;height:18px">`;
  const icons = {
    facebook: "users",
    linkedin: "briefcase-business",
    threads: "at-sign",
    google_maps: "map-pin",
    tiktok: "music-2",
    rss: "rss",
    hn: "newspaper",
    github: "github",
  };
  return icon(icons[channelId] || "message-circle", channelId || "social channel");
}

async function loadSocialScannerData() {
  if (socialScannerLoading) return;
  socialScannerLoading = true;
  try {
    const res = await fetch("/api/social-leads/channels");
    const data = await res.json();
    socialChannelsData = data.channels || [];
    // The server's latest job per channel; a live one resumes its watcher, so a
    // reload or a return visit shows the scan still running.
    for (const ch of socialChannelsData) {
      if (ch.last_job && !(scanWatchers[ch.id] && scanIsActive(socialJobs[ch.id]))) socialJobs[ch.id] = ch.last_job;
      if (scanIsActive(socialJobs[ch.id])) watchScanJob(ch.id, () => loadSocialScannerData());
    }
    
    const url = "/api/social-leads/leads" + (socialChannelFilter !== "all" ? "?channel_id=" + socialChannelFilter : "");
    const lres = await fetch(url);
    const ldata = await lres.json();
    socialLeadsData = ldata.leads || [];
    
    const container = document.getElementById("social-scanner-view-container");
    if (container) {
      container.innerHTML = renderSocialScannerHTML();
    }
  } catch(e) {
    console.error("Failed to load social leads:", e);
  } finally {
    socialScannerLoading = false;
  }
}

// --- scans run on the server; the page watches them ---------------------------
// POST /api/social-leads/scan-now starts a job on a server thread and returns at
// once; we poll /api/social-leads/jobs/<id> and show each step on the channel's
// card, so a 30-60s scan never looks like a dead button. Leaving the page is
// safe: the scan keeps running, and a reload picks the job back up.
const socialJobs = {};               // channelId -> latest job row
const SCAN_ACTIVE = ["RUNNING", "LOGIN_REQUIRED"];
const SCAN_NAMES = {facebook: "Facebook", linkedin: "LinkedIn", threads: "Threads", tiktok: "TikTok"};

function utcDate(value){ return new Date(String(value || "").replace(" ", "T") + "Z"); }
function scanElapsed(job){
  const secs = Math.max(0, Math.floor((Date.now() - utcDate(job.started_at)) / 1000));
  return `${Math.floor(secs / 60)}:${String(secs % 60).padStart(2, "0")}`;
}
function scanIsActive(job){
  // A RUNNING row older than 15 min is a scan the server lost (restart), not a live one.
  return job && SCAN_ACTIVE.includes(job.status) && Date.now() - utcDate(job.started_at) < 15 * 60000;
}

// One line under the channel name: what the last or current scan did. The step list
// lives in its tooltip; the records themselves go to the live feed below the cards.
function scanStatusHTML(channelId){
  const job = socialJobs[channelId];
  if (!job) return `<span class="scan-line idle">Chưa quét lần nào</span>`;
  const steps = job.progress || [];
  const tip = esc(steps.map(st => `${st.at} ${st.step}`).join("\n") + (job.error_message ? "\n" + job.error_message : ""));
  if (scanIsActive(job)) {
    const waitingLogin = job.status === "LOGIN_REQUIRED";
    return `<span class="scan-line running" title="${tip}"><span class="scan-spinner" aria-hidden="true"></span>
      <span class="scan-line-text">${waitingLogin ? "Chờ đăng nhập trên máy chạy Tini" : esc((steps.at(-1) || {}).step || "Đang quét")}</span>
      <span class="meta" data-scan-elapsed="${channelId}">${scanElapsed(job)}</span>
      ${job.id ? `<button class="scan-cancel" type="button" title="Huỷ lượt quét này" aria-label="Huỷ quét"
        onclick="cancelScan('${channelId}')">×</button>` : ""}</span>`;
  }
  const ok = job.status === "COMPLETED" || job.status === "PARTIAL";
  const cancelled = job.status === "CANCELLED";
  const summary = ok ? `${job.leads_found_count} lead mới${job.status === "PARTIAL" ? ", một số nguồn lỗi" : ""}`
                     : cancelled ? "Đã huỷ" : job.status === "LOGIN_REQUIRED" ? "Chưa đăng nhập" : "Thất bại";
  return `<span class="scan-line ${ok ? "ok" : cancelled ? "cancelled" : "failed"}" title="${tip}">
    ${esc(summary)} · ${esc(relativeTime(utcDate(job.completed_at || job.started_at).toISOString()))}</span>`;
}

function paintScanState(channelId){
  const box = document.getElementById(`scan-status-${channelId}`);
  if (box) box.innerHTML = scanStatusHTML(channelId);
  const active = scanIsActive(socialJobs[channelId]);
  document.querySelectorAll(`[data-scan-btn="${channelId}"]`).forEach(btn => {
    btn.disabled = active;
    btn.textContent = active ? "Đang quét" : "Quét";
  });
  const card = document.querySelector(`[data-scan-card="${channelId}"]`);
  if (card) card.classList.toggle("scanning", active);
  feedSync();
}

// Poll one job until it ends; a login pause waits for the login window, then re-scans.
const scanWatchers = {};
async function watchScanJob(channelId, onDone){
  if (scanWatchers[channelId]) return;
  scanWatchers[channelId] = true;
  try {
    for (;;) {
      paintScanState(channelId);
      const job = socialJobs[channelId];
      if (!scanIsActive(job)) break;
      await new Promise(r => setTimeout(r, 1500));
      if (job.status === "LOGIN_REQUIRED") {
        const st = await (await fetch(`/api/social-leads/login-status?channel_id=${channelId}`)).json();
        if (st.state === "connected") { delete scanWatchers[channelId]; return startScan(channelId, onDone); }
        if (st.state === "failed") {
          job.status = "FAILED"; job.error_message = `Đăng nhập chưa xong: ${st.message}`;
          job.completed_at = new Date().toISOString().slice(0, 19).replace("T", " ");
        }
        continue;
      }
      const res = await fetch(`/api/social-leads/jobs/${job.id}`);
      if (res.ok) socialJobs[channelId] = (await res.json()).job;
    }
  } finally {
    delete scanWatchers[channelId];
  }
  paintScanState(channelId);
  if (onDone) onDone(socialJobs[channelId]);
}

async function startScan(channelId, onDone){
  try {
    const out = await (await fetch("/api/social-leads/scan-now", {method: "POST",
      headers: {"Content-Type": "application/json"}, body: JSON.stringify({channel_id: channelId})})).json();
    if (!out.job) throw new Error(out.error || "không bắt đầu được");
    socialJobs[channelId] = out.job;
  } catch (e) {
    socialJobs[channelId] = {status: "FAILED", progress: [], error_message: "Không gửi được lệnh quét: " + e.message,
                             started_at: new Date().toISOString().slice(0, 19).replace("T", " ")};
  }
  return watchScanJob(channelId, onDone);
}

// The x on a running card. The server stops the scan at its next step and
// closes the browser; the watcher keeps polling until the job says CANCELLED.
async function cancelScan(channelId){
  const job = socialJobs[channelId];
  if (!job || !job.id) return;
  try {
    const out = await (await fetch(`/api/social-leads/jobs/${job.id}/cancel`, {method: "POST"})).json();
    if (out.job) socialJobs[channelId] = out.job;
  } catch (e) { /* the watcher's next poll shows the real state */ }
  paintScanState(channelId);
}

function triggerSocialScan(channelId){
  return startScan(channelId, () => loadSocialScannerData());   // refresh counts + leads table
}

// The elapsed clock on running cards ticks without re-rendering anything else.
setInterval(() => {
  document.querySelectorAll("[data-scan-elapsed]").forEach(el => {
    const job = socialJobs[el.dataset.scanElapsed];
    if (scanIsActive(job)) el.textContent = scanElapsed(job);
  });
}, 1000);

async function saveFacebookGroupConfig(scanAfterSave) {
  const source = document.getElementById("facebook-group-url")?.value.trim();
  const keywords = document.getElementById("facebook-keywords")?.value
    .split(",").map(value => value.trim()).filter(Boolean) || [];
  if (!source) return alert("Hãy nhập URL Facebook Group");
  try {
    const response = await fetch("/api/social-leads/config", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({channel_id: "facebook", keywords, sources: [source]}),
    });
    const data = await response.json();
    if (!data.ok) throw new Error(data.error || "Không thể lưu cấu hình");
    if (scanAfterSave) await triggerFacebookGroupScan();
    else alert("Đã lưu cấu hình Facebook Group");
  } catch (error) {
    alert(error.message || "Không thể lưu cấu hình Facebook Group");
  }
}

function triggerFacebookGroupScan() {
  return startScan("facebook", job => {
    if (job.status === "COMPLETED" || job.status === "PARTIAL")
      alert(`${job.status === "PARTIAL" ? "Quét một phần" : "Quét thành công"}: ${job.leads_found_count} lead mới`);
    else alert(job.error_message || "Facebook Group scan failed");
    loadFacebookPageData();
  });
}

function renderFacebookPageHTML() {
  const channel = facebookPageData.channel || {};
  let sources = [];
  try { sources = JSON.parse(channel.target_sources || "[]"); } catch (error) { sources = []; }
  let keywords = [];
  try { keywords = JSON.parse(channel.target_keywords || "[]"); } catch (error) { keywords = []; }
  const rows = facebookPageData.leads.map(lead => `
    <tr>
      <td><b>${esc(lead.author_name || "Không rõ")}</b><br><span class="meta">${lead.source_verified ? "Nguồn đã xác minh" : "Chưa xác minh"}</span></td>
      <td style="max-width:420px;white-space:normal">${esc(lead.content_snippet || "")}</td>
      <td class="meta">${esc(lead.posted_at || lead.scanned_at || "")}</td>
      <td>${lead.post_url ? `<a class="subtab" href="${esc(lead.post_url)}" target="_blank" rel="noopener">Mở nguồn ↗</a>` : "Không có URL"}</td>
    </tr>`).join("");
  return `<div class="card">
    <div style="display:flex;justify-content:space-between;gap:12px;align-items:center;flex-wrap:wrap">
      <div><h2 style="margin:0">Facebook Group</h2><div class="meta">Browser session + Playwright · chỉ lấy comment nhìn thấy từ tài khoản đã đăng nhập</div></div>
      <span class="pill-grey">${channel.status || "Chưa kiểm tra session"}</span>
    </div>
    <div style="display:grid;grid-template-columns:minmax(260px,2fr) minmax(180px,1fr);gap:12px;margin-top:16px">
      <label class="fld">URL Facebook Group<input id="facebook-group-url" value="${esc(sources[0] || "")}" placeholder="https://www.facebook.com/groups/..." /></label>
      <label class="fld">Từ khóa<textarea id="facebook-keywords" rows="2" placeholder="cần mua, báo giá, CRM">${esc(keywords.join(", "))}</textarea></label>
    </div>
    <div class="meta" style="margin-top:10px">Comment thiếu ID thật hoặc URL nguồn sẽ bị bỏ qua. Không dùng dữ liệu mẫu.</div>
    <div style="display:flex;gap:8px;margin-top:14px;flex-wrap:wrap">
      <button class="save ghost" onclick="saveFacebookGroupConfig(false)">Lưu cấu hình</button>
      <button class="save" onclick="saveFacebookGroupConfig(true)">${icon("scan-line")} Lưu & Quét Group</button>
    </div>
  </div>
  <div class="card" style="margin-top:16px"><h3>Comments đã xác minh</h3>
    ${rows ? `<div class="scrolly"><table><thead><tr><th>Người viết</th><th>Nội dung</th><th>Thời gian</th><th>Nguồn</th></tr></thead><tbody>${rows}</tbody></table></div>` : `<div class="empty">Chưa có comment xác minh.</div>`}
  </div>`;
}

function filterSocialChannel(ch) {
  socialChannelFilter = ch;
  loadSocialScannerData();
}

function filterSocialIntent(level) {
  socialIntentFilter = level;
  const container = document.getElementById("social-scanner-view-container");
  if (container) container.innerHTML = renderSocialScannerHTML();
}

function renderSocialScannerHTML() {
  if (!socialChannelsData) {
    return `<div class="card empty">Đang tải dữ liệu Social Lead Scanner...</div>`;
  }

  const formatNum = (n) => String(n).replace(/\B(?=(\d{3})+(?!\d))/g, " ");

  // Switched-off channels go last (the sort is stable, so the rest keep their order).
  // Each channel is one compact row; the space below belongs to the live feed.
  const cardsHtml = [...socialChannelsData].sort((a, b) => Number(!!a.disabled) - Number(!!b.disabled)).map(ch => {
    const off = !!ch.disabled;   // switched off server-side: dimmed and cannot scan
    const active = scanIsActive(socialJobs[ch.id]);
    return `
      <div class="social-card ${active ? "scanning" : ""}${off ? " off" : ""}" data-scan-card="${ch.id}"${off ? ' title="Tạm tắt"' : ""}>
        <div class="social-icon-box">${socialChannelIcon(ch.id)}</div>
        <div class="social-card-body">
          <div class="social-card-name"><b>${esc(ch.name)}</b><span class="meta">${formatNum(ch.total_leads)} lead</span></div>
          <div id="scan-status-${ch.id}" class="social-card-status">${scanStatusHTML(ch.id)}</div>
        </div>
        <button class="btn-scan-icon" title="Cấu hình" aria-label="Cấu hình ${esc(ch.name)}"
          onclick="openChannelConfigModal('${ch.id}')"${off ? " disabled" : ""}>${icon("settings-2")}</button>
        <button class="btn-scan-primary" data-scan-btn="${ch.id}" onclick="triggerSocialScan('${ch.id}')"
          ${off || active ? "disabled" : ""}>${off ? "Tắt" : active ? "Đang quét" : "Quét"}</button>
      </div>`;
  }).join("");

  setTimeout(feedSync, 0);   // the feed host was just re-rendered: put its cards back
  return `
    <div class="social-card-grid">${cardsHtml}</div>
    <section class="scan-feed">
      <div class="scan-feed-head"><h3>Kết quả quét</h3><span class="meta" id="scan-feed-count"></span></div>
      <div class="scan-feed-list" id="scan-feed-list"></div>
      <div class="scan-feed-empty" id="scan-feed-empty"></div>
    </section>
  `;
}

// --- the live feed --------------------------------------------------------------------------
// Each record of the latest scan per channel becomes a card the moment the worker
// publishes it (scan_jobs.items). Three beats, never interleaved:
//   1. every card appears, one after another, its border green for a moment;
//   2. the verdicts land in the same order: a qualified record (HIGH intent) blinks
//      green and stays, the rest show why they lost, fade out and are removed;
//   3. once the scan is over and every verdict is in, a short hold, then the winners
//      fly into their channel's row, where they now count as leads.
// Only scans that run while the page is open are played; there is nothing to replay later.
const feed = {cards: new Map(), queue: [], live: new Set(), gathered: new Set(), timer: null};
const FEED_STEP_MS = 200;
const FEED_HOLD_MS = 2000;

function feedCardHTML(c){
  const it = c.item;
  const scored = it.state !== "found";
  return `<article class="feed-card${c.applied ? " " + c.applied : ""}" data-feed-key="${c.key}">
    <div class="feed-head">${socialChannelIcon(c.ch)}<b>${esc(it.author || "Không rõ")}</b>
      <span class="feed-score">${scored && it.score != null ? `${it.score} · ${esc(it.level || "")}` : ""}</span></div>
    <p class="feed-text">${esc(it.snippet || "")}</p>
    <div class="feed-foot"><span class="feed-state">${c.applied === "qualified" ? "Đạt chuẩn" : "Chờ chấm điểm"}</span>
      ${it.url ? `<a href="${esc(it.url)}" target="_blank" rel="noopener">Mở bài</a>` : ""}</div>
  </article>`;
}

function feedSync(){
  // Only the latest job per channel is on the feed; cards of older jobs leave.
  const current = new Set();
  for (const [ch, job] of Object.entries(socialJobs)) {
    if (!job || !job.id) continue;
    current.add(String(job.id));
    if (scanIsActive(job)) feed.live.add(job.id);
    if (!feed.live.has(job.id)) continue;   // finished before this visit: nothing to play
    (job.items || []).forEach((it, i) => {
      const key = `${job.id}:${i}`;
      let c = feed.cards.get(key);
      if (!c) {
        c = {key, ch, job: job.id, item: it, shown: false, applied: "", verdictQueued: false};
        feed.cards.set(key, c);
        feed.queue.push({type: "appear", key});
      }
      c.item = it;
      if (it.state !== "found" && !c.verdictQueued) {
        c.verdictQueued = true;
        feed.queue.push({type: "verdict", key});
      }
    });
  }
  for (const [key, c] of feed.cards) {
    if (!current.has(key.split(":")[0])) { feed.cards.delete(key); feedEl(key)?.remove(); }
  }
  feedPaint();
  if (!feed.timer && feed.queue.length) feed.timer = setInterval(feedPump, FEED_STEP_MS);
  feedGatherReady();
}

function feedEl(key){ return document.querySelector(`[data-feed-key="${key}"]`); }

// Re-renders of the scan page replace the feed host: put back every card already shown.
function feedPaint(){
  const host = document.getElementById("scan-feed-list");
  if (!host) return;
  for (const c of feed.cards.values()) {
    if (c.shown && !c.removed && !feedEl(c.key)) host.insertAdjacentHTML("beforeend", feedCardHTML(c));
  }
  feedCount();
}

function feedCount(){
  const shown = [...feed.cards.values()].filter(c => c.shown && !c.removed);
  const passed = shown.filter(c => c.applied === "qualified").length;
  const count = document.getElementById("scan-feed-count");
  if (count) count.textContent = shown.length ? `${shown.length} record · ${passed} đạt chuẩn` : "";
  const empty = document.getElementById("scan-feed-empty");
  if (!empty) return;
  const scanning = Object.values(socialJobs).some(scanIsActive);
  empty.textContent = shown.length || feed.queue.length ? ""
    : scanning ? "Đang đọc bài. Mỗi record sẽ hiện ở đây ngay khi thu được."
    : "Bấm Quét ở một kênh. Record hiện ở đây khi đang quét; record đạt chuẩn được gom về thẻ kênh.";
}

function feedPump(){
  // Appearances first, always: the scoring beat starts only when every card is on screen.
  let at = feed.queue.findIndex(a => a.type === "appear");
  if (at < 0) at = feed.queue.findIndex(a => feed.cards.get(a.key)?.shown);
  if (at < 0) { clearInterval(feed.timer); feed.timer = null; feedCount(); feedGatherReady(); return; }
  const [action] = feed.queue.splice(at, 1);
  const c = feed.cards.get(action.key);
  const host = document.getElementById("scan-feed-list");
  if (!c) return;
  if (action.type === "appear") {
    c.shown = true;
    if (host) {
      host.insertAdjacentHTML("beforeend", feedCardHTML(c));
      feedEl(c.key)?.classList.add("fresh");   // no fade: it is there at once, its border green for a moment
    }
  } else {
    const passed = c.item.state === "qualified";
    c.applied = passed ? "qualified" : "";
    c.judgedAt = Date.now();
    const el = feedEl(c.key);
    if (!el) { if (!passed) c.removed = true; feedCount(); return; }
    el.outerHTML = feedCardHTML(c);
    const fresh = feedEl(c.key);
    if (passed) fresh.classList.add("blink");
    else {
      // Show the score and why it lost for a moment, then fade it out and take it off the grid.
      const why = c.item.state === "skipped" ? c.item.reason : "chưa đủ điểm";
      fresh.querySelector(".feed-state").textContent = why ? `Loại: ${why}` : "Loại";
      c.removed = true;
      setTimeout(() => fresh.classList.add("out"), 500);
      setTimeout(() => { fresh.remove(); feedCount(); }, 1400);
    }
  }
  feedCount();
}

// Beat 3: a job is ready to gather when its scan is over and nothing of it is still queued.
function feedGatherReady(){
  for (const job of Object.values(socialJobs)) {
    if (!job || !job.id || !feed.live.has(job.id) || scanIsActive(job) || feed.gathered.has(job.id)) continue;
    const mine = [...feed.cards.values()].filter(c => c.job === job.id);
    if (feed.queue.some(a => feed.cards.get(a.key)?.job === job.id)) continue;
    if (mine.some(c => c.item.state === "found")) continue;   // the last verdicts are still on their way
    feed.gathered.add(job.id);
    const last = Math.max(0, ...mine.map(c => c.judgedAt || 0));
    setTimeout(() => feedGather(job.id), Math.max(0, last + FEED_HOLD_MS - Date.now()));
  }
}

function feedGather(jobId){
  const winners = [...feed.cards.values()].filter(c => c.job === jobId && c.shown && !c.removed);
  if (!winners.length) return;
  const target = document.querySelector(`[data-scan-card="${winners[0].ch}"]`);
  const to = target?.getBoundingClientRect();
  winners.forEach((c, i) => {
    c.removed = true;   // a re-render from here on must not bring it back
    const el = feedEl(c.key);
    if (!el || !to) { el?.remove(); return; }
    const from = el.getBoundingClientRect();
    const dx = to.left + to.width / 2 - (from.left + from.width / 2);
    const dy = to.top + to.height / 2 - (from.top + from.height / 2);
    el.classList.remove("blink");
    el.style.transitionDelay = `${i * 70}ms`;
    el.style.transform = `translate(${dx}px, ${dy}px) scale(.18)`;
    el.classList.add("gather");
  });
  const done = 650 + winners.length * 70;
  setTimeout(() => {
    winners.forEach(c => feedEl(c.key)?.remove());
    const row = document.querySelector(`[data-scan-card="${winners[0].ch}"]`);
    if (row) { row.classList.remove("caught"); void row.offsetWidth; row.classList.add("caught"); }
    feedCount();
  }, done);
}

let crmLeadStatsData = { total: 0, new: 0, contacted: 0, responded: 0, won: 0 };
// Overview loading state (js/overview_fx.js plays it): skeleton until the stats arrive,
// count-up on the first visit only.
// #crm/leads: the stat numbers count up from 0 once per visit, on the first load with data.
let crmLeadsCountPending = false;
let crmStatsLoaded = false, crmOverviewPlayed = false, crmOverviewShownAt = 0;
let crmLeadsList = [];
let crmSearchQuery = "";
let crmStatusFilter = "all";
let crmChannelFilter = "all";
let crmActivePopover = null;
let crmDynamicSegments = [];
let crmActiveDynamicSegment = "";
let crmActionMenuOpenId = null;

function loadCrmDynamicSegments() {
  if (crmDynamicSegments.length) return;
  try { crmDynamicSegments = JSON.parse(localStorage.getItem("tini-crm-dynamic-segments") || "[]"); } catch (error) { crmDynamicSegments = []; }
}

function saveCrmDynamicSegments() {
  localStorage.setItem("tini-crm-dynamic-segments", JSON.stringify(crmDynamicSegments));
}

function createCrmDynamicSegment() {
  loadCrmDynamicSegments();
  const root = document.getElementById("crm-dynamic-segment-modal");
  if (root) root.remove();
  const channels = [...new Set(crmLeadsList.map(lead => lead.channel_id).filter(Boolean))];
  const channelOptions = channels.map(channel => `<option value="${esc(channel)}">${esc(channel)}</option>`).join("");
  const modal = document.createElement("div");
  modal.id = "crm-dynamic-segment-modal";
  modal.innerHTML = `<div class="crm-modal-back" onclick="if(event.target===this)this.parentElement.remove()"><section class="crm-modal dynamic-segment-modal" onclick="event.stopPropagation()"><div class="crm-modal-header"><div><h3>Tạo nhóm Lead động</h3><div class="meta">Các điều kiện được kết hợp bằng AND.</div></div><button class="crm-modal-close" onclick="this.closest('#crm-dynamic-segment-modal').remove()">×</button></div><label class="fld">Tên nhóm<input id="dynamic-segment-name" placeholder="YouTube intent cao"></label><div id="dynamic-segment-conditions" class="dynamic-segment-conditions"></div><button class="save ghost" type="button" onclick="addCrmSegmentCondition()">+ Thêm điều kiện</button><div class="connmodal-actions"><button class="save ghost" onclick="this.closest('#crm-dynamic-segment-modal').remove()">Hủy</button><button class="save" onclick="saveCrmDynamicSegment()">Tạo nhóm</button></div></section></div>`;
  document.body.appendChild(modal);
  window._dynamicSegmentChannels = channelOptions || '<option value="">Chưa có nguồn</option>';
  addCrmSegmentCondition("source", channels[0] || "");
  addCrmSegmentCondition("intent", "80");
  addCrmSegmentCondition("video", "");
}

function addCrmSegmentCondition(kind = "source", value = "") {
  const container = document.getElementById("dynamic-segment-conditions");
  if (!container) return;
  const id = `dynamic-condition-${Date.now()}-${Math.random().toString(16).slice(2, 5)}`;
  const field = kind === "source" ? `<select data-condition-field><option value="source">Nguồn</option><option value="intent">Chỉ số Intent >=</option><option value="video">Đã xem Video</option></select><select data-condition-value>${window._dynamicSegmentChannels || ""}</select>`
    : kind === "intent" ? `<select data-condition-field><option value="source">Nguồn</option><option value="intent" selected>Chỉ số Intent >=</option><option value="video">Đã xem Video</option></select><input data-condition-value type="number" min="0" max="100" value="${esc(value || "80")}" placeholder="80">`
    : `<select data-condition-field><option value="source">Nguồn</option><option value="intent">Chỉ số Intent >=</option><option value="video" selected>Đã xem Video</option></select><input data-condition-value value="${esc(value)}" placeholder="Video A hoặc video ID">`;
  const row = document.createElement("div");
  row.className = "dynamic-segment-condition";
  row.id = id;
  row.innerHTML = `${field}<button type="button" class="dynamic-condition-remove" onclick="document.getElementById('${id}').remove()" aria-label="Remove condition">×</button>`;
  container.appendChild(row);
  const selector = row.querySelector("[data-condition-field]");
  selector.addEventListener("change", () => { const next = selector.value; row.remove(); addCrmSegmentCondition(next); });
  const valueInput = row.querySelector("[data-condition-value]");
  if (valueInput && kind === "source") valueInput.value = value;
}

function saveCrmDynamicSegment() {
  const name = (document.getElementById("dynamic-segment-name")?.value || "").trim();
  const conditions = [...document.querySelectorAll("#dynamic-segment-conditions .dynamic-segment-condition")].map(row => ({field: row.querySelector("[data-condition-field]")?.value, value: row.querySelector("[data-condition-value]")?.value || ""})).filter(condition => condition.field && condition.value !== "");
  if (!name || !conditions.length) { alert("Nhập tên nhóm và ít nhất một điều kiện."); return; }
  loadCrmDynamicSegments();
  const segment = {id: `dynamic-${Date.now()}`, name, conditions};
  crmDynamicSegments.push(segment); crmActiveDynamicSegment = segment.id; saveCrmDynamicSegments();
  document.getElementById("crm-dynamic-segment-modal")?.remove();
  const container = document.getElementById("crm-leads-container");
  if (container) container.innerHTML = renderCrmLeadsHTML();
}

function selectCrmDynamicSegment(id) {
  crmActiveDynamicSegment = id;
  crmActivePopover = null;
  const container = document.getElementById("crm-leads-container");
  if (container) container.innerHTML = renderCrmLeadsHTML();
}

function matchesCrmDynamicSegment(lead, segment) {
  return segment.conditions.every(condition => {
    if (condition.field === "source") return String(lead.channel_id || lead.source || "").toLowerCase() === condition.value.toLowerCase();
    if (condition.field === "intent") return Number(lead.intent_score || 0) >= Number(condition.value);
    const needle = condition.value.toLowerCase();
    return [lead.video_title, lead.video_id, lead.watched_video, lead.content_snippet].some(value => String(value || "").toLowerCase().includes(needle));
  });
}

function toggleCrmPopover(name, event) {
  if (event) event.stopPropagation();
  crmActivePopover = crmActivePopover === name ? null : name;
  const container = document.getElementById("crm-leads-container");
  if (container) container.innerHTML = renderCrmLeadsHTML();
}

function clearCrmFilter(name, event) {
  if (event) event.stopPropagation();
  if (name === "status") crmStatusFilter = "all";
  if (name === "channel") crmChannelFilter = "all";
  crmActivePopover = null;
  const container = document.getElementById("crm-leads-container");
  if (container) container.innerHTML = renderCrmLeadsHTML();
}

function selectCrmFilter(name, val) {
  if (name === "status") crmStatusFilter = val;
  if (name === "channel") crmChannelFilter = val;
  crmActivePopover = null;
  const container = document.getElementById("crm-leads-container");
  if (container) container.innerHTML = renderCrmLeadsHTML();
}

function toggleLeadActionMenu(leadId, event) {
  if (event) event.stopPropagation();
  crmActionMenuOpenId = crmActionMenuOpenId === leadId ? null : leadId;
  const container = document.getElementById("crm-leads-container");
  if (container) container.innerHTML = renderCrmLeadsHTML();
}

function closeLeadActionMenu() {
  if (!crmActionMenuOpenId) return;
  crmActionMenuOpenId = null;
  const container = document.getElementById("crm-leads-container");
  if (container) container.innerHTML = renderCrmLeadsHTML();
}

if (typeof window !== "undefined" && !window._crmPopoverListenerAttached) {
  window._crmPopoverListenerAttached = true;
  document.addEventListener("click", (e) => {
    if (crmActivePopover && !e.target.closest(".filter-pill-wrapper")) {
      crmActivePopover = null;
      const container = document.getElementById("crm-leads-container");
      if (container) container.innerHTML = renderCrmLeadsHTML();
    }
    if (crmActionMenuOpenId && !e.target.closest(".crm-action-menu-wrap")) {
      closeLeadActionMenu();
    }
  });
}

// "HIGH (85/100)" only for a lead that was actually scored. A missing score is shown as
// unscored: it used to default to HIGH / 85, and because the default used a falsy-or, a real
// score of 0 was shown as 85 too.
function crmIntentBadge(lead, withFlame = false) {
  const hasScore = lead.intent_score !== null && lead.intent_score !== undefined && lead.intent_level;
  if (!hasScore) return `<span class="intent-badge" title="Chưa được chấm điểm">Chưa chấm</span>`;
  const level = String(lead.intent_level).toUpperCase();
  const label = withFlame ? `${icon("flame")} ${esc(level)} (${esc(String(lead.intent_score))}/100)`
                          : `${esc(level)} · ${esc(String(lead.intent_score))}/100`;
  return `<span class="intent-badge intent-${level.toLowerCase()}" title="Intent score">${label}</span>`;
}

async function loadCrmLeadsData() {
  try {
    const sres = await fetch("/api/crm/leads/stats");
    const sdata = await sres.json();
    if (sdata) {
      crmLeadStatsData = sdata;
      if (D && D.crm_counts) { D.crm_counts.leads = sdata.total; D.crm_counts.new = sdata.new; paintCrmCounts(); }
    }

    const lres = await fetch("/api/social-leads/leads?limit=100");
    const ldata = await lres.json();
    if (ldata.leads) crmLeadsList = ldata.leads;

    const container = document.getElementById("crm-leads-container");
    if (container) {
      container.innerHTML = renderCrmLeadsHTML();
      if (crmLeadsCountPending) {
        crmLeadsCountPending = false;
        container.querySelectorAll(".fx-num[data-to]").forEach(el => fxCountUp(el, {plain: true, format: crmFormatNum}));
      }
    }

    // Do not wipe crm-overview-container here, as it contains the live Vault Graph;
    // repaint only the cards that depend on the leads: stats, funnel and the trend card.
    await finishCrmOverviewLoading();
    const trend = document.getElementById("crm-lead-trend");
    if (trend) trend.innerHTML = crmLeadTrendHTML();
  } catch(e) {
    console.error("Failed to load CRM leads data:", e);
    await finishCrmOverviewLoading();   // show zeros rather than a skeleton that never ends
  }
}

// Swap the overview's skeleton for real numbers. The first time, hold the skeleton for a
// beat so it reads as a loading state instead of a flash, then let overview_fx.js count up.
async function finishCrmOverviewLoading() {
  const first = !crmStatsLoaded;
  if (first && crmOverviewShownAt) {
    const wait = 550 - (Date.now() - crmOverviewShownAt);
    if (wait > 0) await new Promise(r => setTimeout(r, wait));
  }
  crmStatsLoaded = true;
  const summary = document.getElementById("crm-ov-summary");
  const funnel = document.getElementById("crm-ov-funnel");
  if (summary) summary.innerHTML = crmOverviewSummaryHTML();
  if (funnel) funnel.innerHTML = crmFunnelHTML();
  if (summary || funnel) fxPlayOverview();
}

async function changeLeadStatus(leadId, newStatus) {
  try {
    await fetch("/api/crm/leads/update-status", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ lead_id: leadId, status: newStatus })
    });
    const lead = crmLeadsList.find(l => l.id === leadId);
    if (lead) lead.status = newStatus;
    loadCrmLeadsData();
  } catch(e) {
    alert("Lỗi khi cập nhật trạng thái: " + e);
  }
}

function filteredCrmLeads() {
  loadCrmDynamicSegments();
  let filtered = crmLeadsList;
  if (crmSearchQuery) {
    const q = crmSearchQuery.toLowerCase();
    filtered = filtered.filter(l =>
      (l.author_name || "").toLowerCase().includes(q) ||
      (l.phone_number || "").toLowerCase().includes(q) ||
      (l.email || "").toLowerCase().includes(q) ||
      (l.ai_reason || l.content_snippet || "").toLowerCase().includes(q)
    );
  }
  if (crmStatusFilter !== "all") filtered = filtered.filter(l => l.status === crmStatusFilter);
  if (crmChannelFilter !== "all") filtered = filtered.filter(l => l.channel_id === crmChannelFilter);
  const dynamic = crmDynamicSegments.find(segment => segment.id === crmActiveDynamicSegment);
  if (dynamic) filtered = filtered.filter(lead => matchesCrmDynamicSegment(lead, dynamic));
  return filtered;
}

async function exportCrmLeadsToDrive() {
  const popup = window.open("about:blank", "_blank");
  try {
    const response = await fetch("/api/crm/leads/export/drive", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ leads: filteredCrmLeads() }),
    });
    const data = await response.json();
    if (!response.ok || !data.drive_url) {
      popup?.close();
      alert(data.error || "Không thể lưu file lên Google Drive");
      return;
    }
    if (popup) popup.location = data.drive_url;
    else window.open(data.drive_url, "_blank", "noopener,noreferrer");
  } catch (error) {
    popup?.close();
    alert("Không thể kết nối Google Drive. Bạn vẫn có thể dùng Xuất Excel để tải file local.");
  }
}

function openChannelConfigModal(channelId) {
  const channel = (socialChannelsData || []).find(c => c.id === channelId) || {
    id: channelId,
    name: channelId.toUpperCase(),
    icon: '',
    target_keywords: '["cần mua", "báo giá", "tư vấn", "CRM", "lead scanner", "chatbot"]',
    target_sources: '["https://www.facebook.com/groups/congdongstartup"]'
  };

  let kwsStr = "";
  try {
    const parsedKws = typeof channel.target_keywords === 'string' ? JSON.parse(channel.target_keywords || "[]") : (channel.target_keywords || []);
    kwsStr = parsedKws.join(", ");
  } catch(e) {
    kwsStr = "cần mua, báo giá, tư vấn, CRM, lead scanner, chatbot, phần mềm";
  }
  if (!kwsStr) kwsStr = "cần mua, báo giá, tư vấn, CRM, lead scanner, chatbot, phần mềm";

  let srcsStr = "";
  try {
    const parsedSrcs = typeof channel.target_sources === 'string' ? JSON.parse(channel.target_sources || "[]") : (channel.target_sources || []);
    srcsStr = parsedSrcs.join("\n");
  } catch(e) {
    srcsStr = "https://www.facebook.com/groups/congdongstartup";
  }
  const isLinkedIn = channelId === "linkedin";
  const isTikTok = channelId === "tiktok";
  const isThreads = channelId === "threads";
  const isKeywordSearch = isLinkedIn || isTikTok;
  if (isLinkedIn && !srcsStr.startsWith("https://www.linkedin.com/")) srcsStr = "";

  let modalEl = document.getElementById("social-channel-config-modal");
  if (!modalEl) {
    modalEl = document.createElement("div");
    modalEl.id = "social-channel-config-modal";
    document.body.appendChild(modalEl);
  }

  modalEl.innerHTML = `
    <div class="crm-modal-back" onclick="if(event.target===this) closeChannelConfigModal()">
      <div class="crm-modal" style="width:min(580px, 94vw)">
        <div class="crm-modal-header">
          <div class="crm-modal-title">
            <div style="font-size:24px">${socialChannelIcon(channel.id)}</div>
            <div>
              <h3>Cấu hình tiêu chí tìm kiếm: ${esc(channel.name)}</h3>
              <div style="font-size:12px;color:var(--ink3)">Thiết lập từ khoá & nguồn quét bài đăng/bình luận</div>
            </div>
          </div>
          <button class="crm-modal-close" onclick="closeChannelConfigModal()">${icon("x")}</button>
        </div>

        <div style="display:flex;flex-direction:column;gap:14px">
          <div>
            <label style="font-size:12.5px;font-weight:600;color:var(--ink);display:block;margin-bottom:6px">
              ${icon("search")} Từ khoá lọc bài viết & comment (Keywords):
            </label>
            <textarea id="cfg-keywords" class="fld" style="width:100%;height:80px;border-radius:10px;padding:10px;font-size:13px;line-height:1.4" placeholder="Nhập các từ khoá cách nhau bởi dấu phẩy, ví dụ: cần mua, báo giá, phần mềm CRM, chatbot...">${esc(kwsStr)}</textarea>
            <div style="font-size:11.5px;color:var(--ink3);margin-top:4px">${icon("lightbulb")} Hệ thống sẽ lọc bài viết/comment chứa ít nhất một trong các từ khoá này.</div>
          </div>

          ${isKeywordSearch ? "" : `<div>
            <label style="font-size:12.5px;font-weight:600;color:var(--ink);display:block;margin-bottom:6px">
              ${icon("target")} ${isTikTok ? "URL video TikTok công khai:" : isThreads ? "URL bài đăng Threads công khai (tuỳ chọn):" : "Nguồn quét mục tiêu (Group URLs, Pages, Hashtags):"}
            </label>
            <textarea id="cfg-sources" class="fld" style="width:100%;height:90px;border-radius:10px;padding:10px;font-size:13px;font-family:var(--mono);line-height:1.4" placeholder="${isTikTok ? "https://www.tiktok.com/@user/video/... (mỗi URL một dòng)" : isThreads ? "https://www.threads.net/@user/post/... (mỗi URL một dòng)" : "Nhập các đường link nhóm hoặc trang Facebook (mỗi link một dòng)..."}">${esc(srcsStr)}</textarea>
            <div style="font-size:11.5px;color:var(--ink3);margin-top:4px">${icon("globe")} ${isTikTok ? "Chỉ lưu video có metadata công khai và canonical URL khớp video thật; không tạo kết quả từ keyword nếu không có nguồn." : isThreads ? "Để trống để tìm theo keyword bằng Threads browser profile đã đăng nhập; URL bài đăng vẫn được hỗ trợ để quét trực tiếp." : "Crawlee & Playwright sẽ truy cập các nhóm/trang này để thu thập bài viết mới."}</div>
          </div>`}

          <div style="background:var(--accent-soft);color:var(--accent);padding:12px;border-radius:10px;font-size:12.5px;line-height:1.45">
            ${icon("zap")} Khi bấm <b>"Lưu & Quét ngay"</b>, ${isLinkedIn ? "connector LinkedIn sẽ tìm hồ sơ theo từ khoá và chỉ lưu kết quả có URL LinkedIn thật." : isTikTok ? "Playwright sẽ quét kết quả TikTok công khai theo từ khoá. Nếu TikTok yêu cầu đăng nhập hoặc CAPTCHA, hệ thống sẽ dừng để bạn xử lý thủ công." : isThreads ? "Threads sẽ tìm theo keyword bằng browser profile đã đăng nhập nếu không có URL; nếu gặp login wall hoặc CAPTCHA, scan sẽ báo lỗi thay vì tạo lead mẫu." : "worker sẽ chạy Playwright quét các nguồn trên theo danh sách từ khoá bạn đã thiết lập và tự động phân loại <b>Software Leads</b> vào database."}
          </div>
        </div>

        <div style="display:flex;gap:10px;justify-content:flex-end;margin-top:10px;padding-top:12px;border-top:1px solid var(--line)">
          <button class="save" style="background:var(--bg);color:var(--ink);border:1px solid var(--line2);border-radius:8px;padding:8px 16px" onclick="closeChannelConfigModal()">Hủy</button>
          <button class="save" style="background:var(--panel);color:var(--ink);border:1px solid var(--line2);border-radius:8px;padding:8px 16px" onclick="saveChannelConfig('${channel.id}', false)">${icon("save")} Lưu cấu hình</button>
          <button class="btn-scan-primary" style="border-radius:8px;padding:8px 18px" onclick="saveChannelConfig('${channel.id}', true)">${icon("zap")} Lưu & Quét ngay</button>
        </div>
      </div>
    </div>
  `;
}

function closeChannelConfigModal() {
  const modalEl = document.getElementById("social-channel-config-modal");
  if (modalEl) modalEl.remove();
}

async function saveChannelConfig(channelId, triggerScanAfter) {
  const kwEl = document.getElementById("cfg-keywords");
  const srcEl = document.getElementById("cfg-sources");
  if (!kwEl) return;

  const rawKws = kwEl.value.split(",").map(s => s.trim()).filter(Boolean);
  const rawSrcs = srcEl ? srcEl.value.split("\n").map(s => s.trim()).filter(Boolean) : [];
  try {
    const res = await fetch("/api/social-leads/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        channel_id: channelId,
        keywords: rawKws,
        sources: rawSrcs
      })
    });
    const data = await res.json();
    if (data.ok) {
      const ch = (socialChannelsData || []).find(c => c.id === channelId);
      if (ch) {
        ch.target_keywords = JSON.stringify(rawKws);
        ch.target_sources = JSON.stringify(rawSrcs);
      }
      closeChannelConfigModal();
      // show the new keyword chips on the card right away
      const scanPage = document.getElementById("social-scanner-view-container");
      if (scanPage) scanPage.innerHTML = renderSocialScannerHTML();
      if (triggerScanAfter) {
        triggerSocialScan(channelId, null);
      } else {
        alert("Đã lưu cấu hình tìm kiếm cho kênh " + channelId);
      }
    } else {
      alert("Lỗi khi lưu cấu hình: " + (data.error || "Unknown"));
    }
  } catch(e) {
    alert("Lỗi kết nối server: " + e);
  }
}

function getLeadPostUrl(l) {
  // Priority 1: Real post URL saved during crawl
  if (l.post_url && l.post_url.startsWith("http")) {
    return l.post_url;
  }
  // Priority 2: Real author profile URL (excluding mock fb_user_)
  if (l.author_profile_url && l.author_profile_url.startsWith("http") && !l.author_profile_url.includes("fb_user_")) {
    return l.author_profile_url;
  }
  // Priority 3: Fallback live search on platform for exact post text snippet to avoid 404 broken links
  const query = encodeURIComponent((l.content_snippet || l.author_name || "").slice(0, 40));
  if (l.channel_id === "facebook") return `https://www.facebook.com/search/posts/?q=${query}`;
  if (l.channel_id === "threads") return `https://www.threads.net/search?q=${query}`;
  if (l.channel_id === "tiktok") return `https://www.tiktok.com/search?q=${query}`;
  if (l.channel_id === "linkedin") return `https://www.linkedin.com/search/results/all/?keywords=${query}`;
  if (l.channel_id === "google_maps") return `https://maps.google.com/?q=${encodeURIComponent(l.author_name || 'Business')}`;
  return `https://www.facebook.com/search/posts/?q=${query}`;
}

function openLeadDetailModal(leadId) {
  const lead = crmLeadsList.find(l => l.id === leadId);
  if (!lead) return;

  let modalEl = document.getElementById("crm-lead-modal");
  if (!modalEl) {
    modalEl = document.createElement("div");
    modalEl.id = "crm-lead-modal";
    document.body.appendChild(modalEl);
  }

  let chIcon = `${socialChannelIcon("facebook")} Facebook`;
  if (lead.channel_id === "linkedin") { chIcon = `${socialChannelIcon("linkedin")} LinkedIn`; }
  else if (lead.channel_id === "threads") { chIcon = `${socialChannelIcon("threads")} Threads`; }
  else if (lead.channel_id === "google_maps") { chIcon = `${socialChannelIcon("google_maps")} Google Maps`; }
  else if (lead.channel_id === "tiktok") { chIcon = `${socialChannelIcon("tiktok")} TikTok`; }

  const postUrl = getLeadPostUrl(lead);

  modalEl.innerHTML = `
    <div class="crm-modal-back" onclick="if(event.target===this) closeLeadDetailModal()">
      <div class="crm-modal">
        <div class="crm-modal-header">
          <div class="crm-modal-title">
            <div style="width:40px;height:40px;border-radius:50%;background:var(--accent-soft);color:var(--accent);display:grid;place-items:center;font-weight:700;font-size:16px">
              ${(lead.author_name || "L")[0]}
            </div>
            <div>
              <h3>${esc(lead.author_name)}${lead.is_demo ? ' <span class="pill" title="Dữ liệu mẫu, không tính vào thống kê">demo</span>' : ""}</h3>
              <div style="display:flex;gap:6px;align-items:center;margin-top:2px">
                <span class="channel-pill ${lead.channel_id}">${chIcon}</span>
                ${crmIntentBadge(lead, true)}
              </div>
            </div>
          </div>
            <button class="crm-modal-close" onclick="closeLeadDetailModal()">${icon("x")}</button>
        </div>

        <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;background:var(--bg);padding:12px;border-radius:10px;border:1px solid var(--line)">
          <div>
            <div style="font-size:11px;color:var(--ink3);margin-bottom:2px">SỐ ĐIỆN THOẠI</div>
            <div style="font-size:13.5px;font-weight:600;color:var(--ink)">
              ${lead.phone_number ? `${icon("phone")} ${esc(lead.phone_number)}` : '<span style="color:var(--ink3);font-weight:400">Chưa có SĐT</span>'}
            </div>
          </div>
          <div>
            <div style="font-size:11px;color:var(--ink3);margin-bottom:2px">EMAIL LIÊN HỆ</div>
            <div style="font-size:13.5px;font-weight:600;color:var(--accent)">
              ${lead.email ? `${icon("mail")} ${esc(lead.email)}` : '<span style="color:var(--ink3);font-weight:400">Chưa có Email</span>'}
            </div>
          </div>
        </div>

        <div style="display:flex;gap:10px;flex-wrap:wrap">
          <a href="${postUrl}" target="_blank" rel="noopener" class="post-link-btn" style="flex:1;justify-content:center;padding:8px 14px;font-size:13px">
            ${icon("external-link")} Mở bài đăng gốc trên ${lead.channel_id.toUpperCase()}
          </a>
          <button class="save" style="background:var(--bg);color:var(--ink);border:1px solid var(--line2);border-radius:8px;padding:8px 14px;font-size:12.5px" onclick="navigator.clipboard.writeText('${esc(postUrl)}');alert('Đã copy link bài đăng!')">
            ${icon("copy")} Copy Link
          </button>
        </div>

        <div>
          <div style="font-size:12px;font-weight:600;color:var(--ink);margin-bottom:4px">${icon("bot")} Phân tích AI Intent & Nhu cầu Lead:</div>
          <div style="background:var(--accent-soft);color:var(--accent);padding:10px 12px;border-radius:8px;font-size:13px;font-weight:500;line-height:1.4">
            ${esc(lead.ai_reason || '✨ ' + lead.content_snippet)}
          </div>
        </div>

        <div>
          <div style="font-size:12px;font-weight:600;color:var(--ink);margin-bottom:4px">${icon("message-square")} Nội dung bài viết / bình luận thu được:</div>
          <div style="background:var(--bg);border:1px solid var(--line);padding:12px;border-radius:10px;font-size:13px;color:var(--ink2);white-space:pre-wrap;max-height:160px;overflow-y:auto;line-height:1.5">
            ${esc(lead.content_snippet)}
          </div>
        </div>

        <div style="display:flex;align-items:center;justify-content:space-between;gap:12px;padding-top:12px;border-top:1px solid var(--line);font-size:12px;color:var(--ink3)">
          <div>Tệp: <b style="color:var(--ink)">${esc(lead.segment_name || 'Social Leads')}</b></div>
          <div>Ngày đăng: <b>${esc(lead.posted_at || 'Mới nhất')}</b></div>
        </div>
      </div>
    </div>
  `;
}

function closeLeadDetailModal() {
  const modalEl = document.getElementById("crm-lead-modal");
  if (modalEl) modalEl.remove();
}

function openDeleteLeadModal(leadId) {
  const lead = crmLeadsList.find(l => l.id === leadId);
  if (!lead) return;

  let modalEl = document.getElementById("crm-lead-delete-modal");
  if (!modalEl) {
    modalEl = document.createElement("div");
    modalEl.id = "crm-lead-delete-modal";
    document.body.appendChild(modalEl);
  }

  modalEl.innerHTML = `
    <div class="crm-modal-back" role="presentation" onclick="if(event.target===this) closeDeleteLeadModal()">
      <section class="crm-modal" role="alertdialog" aria-modal="true" aria-labelledby="crm-delete-lead-title" onclick="event.stopPropagation()" style="width:min(460px, 94vw)">
        <div class="crm-modal-header">
          <div class="crm-modal-title">
            <div style="color:var(--bad);display:grid;place-items:center">${icon("alert-triangle")}</div>
            <div>
              <h3 id="crm-delete-lead-title">Xoá lead vĩnh viễn?</h3>
              <div style="font-size:12px;color:var(--ink3)">Hành động này không thể hoàn tác.</div>
            </div>
          </div>
          <button class="crm-modal-close" type="button" onclick="closeDeleteLeadModal()" title="Đóng">${icon("x")}</button>
        </div>
        <p style="margin:0;color:var(--ink2);font-size:13px;line-height:1.5">Lead <b style="color:var(--ink)">${esc(lead.author_name || `#${leadId}`)}</b> sẽ bị xoá khỏi dữ liệu CRM.</p>
        <div style="display:flex;justify-content:flex-end;gap:8px">
          <button class="filter-pill" type="button" onclick="closeDeleteLeadModal()">Huỷ</button>
          <button class="save" type="button" style="background:var(--bad)" onclick="deleteCrmLead(${leadId}, this)">OK, xoá vĩnh viễn</button>
        </div>
      </section>
    </div>
  `;
}

function closeDeleteLeadModal() {
  const modalEl = document.getElementById("crm-lead-delete-modal");
  if (modalEl) modalEl.remove();
}

async function deleteCrmLead(leadId, button) {
  if (button) button.disabled = true;
  try {
    const response = await fetch("/api/crm/leads/delete", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ lead_id: leadId })
    });
    const data = await response.json().catch(() => ({}));
    if (!response.ok || !data.ok) throw new Error(data.error || "Không thể xoá lead");
    closeDeleteLeadModal();
    await loadCrmLeadsData();
  } catch (error) {
    if (button) button.disabled = false;
    alert(error.message || "Không thể xoá lead");
  }
}

const crmFormatNum = (n) => String(n || 0).replace(/\B(?=(\d{3})+(?!\d))/g, " ");

function renderCrmLeadsHTML() {
  // While a count-up is pending the tiles show 0, so the numbers never flash their final value first.
  const formatNum = (n) => crmLeadsCountPending ? "0" : crmFormatNum(n);

  const tilesHtml = `
    <div style="display:grid;grid-template-columns:repeat(auto-fill, minmax(140px, 1fr));gap:16px;margin-bottom:24px">
      <div style="background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px 14px">
        <div class="fx-num" data-to="${Number(crmLeadStatsData.total) || 0}" style="font-size:19px;font-weight:600;color:var(--ink);margin-bottom:6px">${formatNum(crmLeadStatsData.total)}</div>
           <div style="font-size:11.5px;color:var(--ink2);display:flex;align-items:center;gap:6px">${icon("contact")} Tổng Lead</div>
      </div>
      <div style="background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px 14px">
        <div class="fx-num" data-to="${Number(crmLeadStatsData.new) || 0}" style="font-size:19px;font-weight:600;color:var(--ink);margin-bottom:6px">${formatNum(crmLeadStatsData.new)}</div>
         <div style="font-size:11.5px;color:var(--ink2);display:flex;align-items:center;gap:6px">${icon("sparkles")} Vừa quét</div>
      </div>
      <div style="background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px 14px">
        <div class="fx-num" data-to="${Number(crmLeadStatsData.contacted) || 0}" style="font-size:19px;font-weight:600;color:var(--ink);margin-bottom:6px">${formatNum(crmLeadStatsData.contacted)}</div>
           <div style="font-size:11.5px;color:var(--ink2);display:flex;align-items:center;gap:6px">${icon("phone")} Đã liên hệ</div>
      </div>
      <div style="background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px 14px">
        <div class="fx-num" data-to="${Number(crmLeadStatsData.responded) || 0}" style="font-size:19px;font-weight:600;color:var(--ink);margin-bottom:6px">${formatNum(crmLeadStatsData.responded)}</div>
         <div style="font-size:11.5px;color:var(--ink2);display:flex;align-items:center;gap:6px">${icon("reply")} Phản hồi</div>
      </div>
      <div style="background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px 14px">
        <div class="fx-num" data-to="${Number(crmLeadStatsData.won) || 0}" style="font-size:19px;font-weight:600;color:var(--ink);margin-bottom:6px">${formatNum(crmLeadStatsData.won)}</div>
           <div style="font-size:11.5px;color:var(--ink2);display:flex;align-items:center;gap:6px">${icon("trophy")} Thành công</div>
      </div>
    </div>
  `;

  // Filter Lead List
  const filtered = filteredCrmLeads();

  const tableRows = filtered.map((l, idx) => {
    const chIcon = socialChannelIcon(l.channel_id);
    const email = String(l.email || "").trim();
    const phoneNumber = String(l.phone_number || "").trim();
    const contactHtml = email || phoneNumber ? `
      <div style="display:flex;align-items:center;gap:6px; flex-wrap:wrap">
        ${email ? `<span style="color:var(--accent);font-weight:500">${icon("mail")} ${esc(email)}</span>` : ""}
        <button title="Gửi tin nhắn" onclick="alert('Gửi tin nhắn Zalo/SMS cho ${esc(l.author_name)}')" style="background:none;border:none;cursor:pointer;opacity:.6">${icon("message-circle")}</button><br>
        ${phoneNumber ? `<span style="color:var(--ink);font-weight:600">${icon("phone")} ${esc(phoneNumber)}</span>` : ""}
        <button title="Copy contact" onclick="navigator.clipboard.writeText('${esc(phoneNumber || email)}')" style="background:none;border:none;cursor:pointer;opacity:.6">${icon("copy")}</button>
      </div>
    ` : `<span style="color:var(--ink3)">-</span>`;

    const statusOptions = [
      ["NEW", "Vừa quét"],
      ["CONTACTED", "Đã liên hệ"],
      ["RESPONDED", "Phản hồi"],
      ["WON", "Thành công"],
      ["CANCELLED", "Đã huỷ"],
    ];

    const currentStatus = l.status || "NEW";
    const postUrl = getLeadPostUrl(l);
    const statusSelect = `
      <select class="status-select ${currentStatus.toLowerCase()}" onchange="changeLeadStatus(${l.id}, this.value)" style="border:none;border-radius:99px;padding:4px 10px;font-size:12px;font-weight:600;cursor:pointer">
        ${statusOptions.map(([val, lbl]) => `<option value="${val}" ${val===currentStatus?'selected':''}>${lbl} </option>`).join("")}
      </select>
    `;

    const actionMenuOpen = crmActionMenuOpenId === l.id;

    return `
      <tr>
        <td style="color:var(--ink3);font-size:12px">${idx + 1}</td>
        <td>
          <a href="${postUrl}" target="_blank" rel="noopener" class="crm-name-cell"><span class="${l.channel_id}">${chIcon}</span><b style="font-size:13.5px;color:var(--ink)">${esc(l.author_name)}</b>${l.is_demo ? ' <span class="pill" title="Dữ liệu mẫu, không tính vào thống kê">demo</span>' : ""}</a>
        </td>
        <td style="max-width:320px;white-space:normal;font-size:12.5px;color:var(--ink2)">
          ${esc(l.ai_reason || '✨ ' + l.content_snippet)}
        </td>
        <td>${contactHtml}</td>
        <td>${statusSelect}</td>
        <td>${crmIntentBadge(l)}</td>
        <td>
          <div class="crm-action-col">
            <div class="crm-action-menu-wrap ${actionMenuOpen ? 'open' : ''}">
              <button class="crm-action-trigger" type="button" onclick="toggleLeadActionMenu(${l.id}, event)" aria-label="More actions" aria-expanded="${actionMenuOpen ? 'true' : 'false'}" title="Thao tác">
                ${icon("more-horizontal")}
              </button>
              <div class="crm-action-menu" role="menu" aria-label="Lead actions">
                <button class="crm-action-item" type="button" onclick="openLeadDetailModal(${l.id}); closeLeadActionMenu();" role="menuitem">${icon("eye")} Xem</button>
                <button class="crm-action-item" type="button" onclick="alert('Chỉnh sửa lead #${l.id}'); closeLeadActionMenu();" role="menuitem">${icon("pencil")} Sửa</button>
                <button class="crm-action-item danger" type="button" onclick="openDeleteLeadModal(${l.id}); closeLeadActionMenu();" role="menuitem">${icon("trash-2")} Xoá</button>
              </div>
            </div>
          </div>
        </td>
      </tr>
    `;
  }).join("");

  const statusMap = {
    all: "Tất cả trạng thái",
    NEW: "Vừa quét",
    CONTACTED: "Đã liên hệ",
    RESPONDED: "Phản hồi",
    WON: "Thành công",
    CANCELLED: "Đã huỷ"
  };

  const channelMap = {
    all: "Tất cả kênh",
    facebook: `${socialChannelIcon("facebook")} Facebook`,
    linkedin: `${socialChannelIcon("linkedin")} LinkedIn`,
    threads: "# Threads",
    google_maps: `${socialChannelIcon("google_maps")} Google Maps`,
    tiktok: `${socialChannelIcon("tiktok")} TikTok`
  };

  const isStatusActive = crmStatusFilter !== "all";
  const statusPillHtml = `
    <div class="filter-pill-wrapper">
      <div class="filter-pill ${isStatusActive ? 'active' : ''}" onclick="toggleCrmPopover('status', event)">
        <span class="pill-label">Trạng thái:</span>
        <span class="pill-val">${statusMap[crmStatusFilter] || crmStatusFilter}</span>
        ${isStatusActive ? `<span class="pill-clear" title="Xoá bộ lọc" onclick="clearCrmFilter('status', event)">${icon("x")}</span>` : `<span class="pill-arrow">▾</span>`}
      </div>
      ${crmActivePopover === 'status' ? `
        <div class="filter-popover" onclick="event.stopPropagation()">
          ${Object.entries(statusMap).map(([val, lbl]) => `
            <div class="filter-popover-item ${crmStatusFilter === val ? 'selected' : ''}" onclick="selectCrmFilter('status', '${val}')">
              <span>${crmStatusFilter === val ? '✓' : '◦'}</span>
              <span>${lbl}</span>
            </div>
          `).join('')}
        </div>
      ` : ''}
    </div>
  `;

  const isChannelActive = crmChannelFilter !== "all";
  const channelPillHtml = `
    <div class="filter-pill-wrapper">
      <div class="filter-pill ${isChannelActive ? 'active' : ''}" onclick="toggleCrmPopover('channel', event)">
        <span class="pill-label">Kênh:</span>
        <span class="pill-val">${channelMap[crmChannelFilter] || crmChannelFilter}</span>
        ${isChannelActive ? `<span class="pill-clear" title="Xoá bộ lọc" onclick="clearCrmFilter('channel', event)">${icon("x")}</span>` : `<span class="pill-arrow">▾</span>`}
      </div>
      ${crmActivePopover === 'channel' ? `
        <div class="filter-popover" onclick="event.stopPropagation()">
          ${Object.entries(channelMap).map(([val, lbl]) => `
            <div class="filter-popover-item ${crmChannelFilter === val ? 'selected' : ''}" onclick="selectCrmFilter('channel', '${val}')">
              <span>${crmChannelFilter === val ? '✓' : '◦'}</span>
              <span>${lbl}</span>
            </div>
          `).join('')}
        </div>
      ` : ''}
    </div>
  `;
  loadCrmDynamicSegments();
  const activeDynamic = crmDynamicSegments.find(segment => segment.id === crmActiveDynamicSegment);
  const dynamicSegmentHtml = `
    <div class="filter-pill-wrapper dynamic-segment-wrapper">
      <button class="filter-pill dynamic-segment-menu-button ${activeDynamic ? 'active' : ''}" type="button" title="Dynamic Segment" onclick="toggleCrmPopover('dynamic', event)">
        <span class="dynamic-segment-dots">⋮</span>${activeDynamic ? `<span class="pill-val">${esc(activeDynamic.name)}</span>` : ""}
      </button>
      ${crmActivePopover === 'dynamic' ? `<div class="filter-popover dynamic-segment-popover" onclick="event.stopPropagation()">
        <div class="dynamic-segment-popover-title">Nhóm Lead động</div>
        <button class="filter-popover-item dynamic-segment-create" type="button" onclick="createCrmDynamicSegment()">＋ Tạo nhóm Lead động</button>
        ${crmDynamicSegments.map(segment => `<button class="filter-popover-item ${segment.id === crmActiveDynamicSegment ? 'selected' : ''}" type="button" onclick="selectCrmDynamicSegment('${esc(segment.id)}')"><span>${segment.id === crmActiveDynamicSegment ? '✓' : '◦'}</span><span>${esc(segment.name)}</span></button>`).join("") || `<div class="meta dynamic-segment-empty">Chưa có nhóm động</div>`}
      </div>` : ""}
    </div>
  `;

  return `
    ${tilesHtml}

    <div class="crm-page-head">
      <h2>Lead</h2>
      <p>Khách hàng tiềm năng quét được từ các kênh, kèm trạng thái và ý định mua.</p>
    </div>
    <div class="crm-filter-bar">
      <div class="crm-filter-left">
        <div class="crm-search-box">
          <span class="crm-search-icon">${icon("search")}</span>
          <input class="crm-search-input" placeholder="Tìm tên, SĐT/email, nội dung..." value="${esc(crmSearchQuery)}" oninput="crmSearchQuery=this.value;document.getElementById('crm-leads-container').innerHTML=renderCrmLeadsHTML()">
        </div>

        <div class="crm-pill-group">
          ${statusPillHtml}
          ${channelPillHtml}
          ${dynamicSegmentHtml}
        </div>
      </div>

      <div>
        <div style="display:flex;gap:8px;flex-wrap:wrap">
          <button class="filter-pill" style="font-weight:600;background:var(--panel)" onclick="exportCrmLeadsToDrive()" title="Lưu file lên Google Drive">
            ☁️ Lưu vào Drive
          </button>
        </div>
      </div>
    </div>

    <div class="scrolly" style="max-height:65vh">
      <table>
        <thead>
          <tr>
            <th style="width:40px">STT</th>
            <th>Tên khách hàng</th>
            <th>Comment / AI Intent</th>
            <th>Liên hệ</th>
            <th>Trạng thái</th>
            <th>Ý định mua</th>
            <th style="width:120px">Thao tác</th>
          </tr>
        </thead>
        <tbody>${tableRows}</tbody>
      </table>
    </div>
  `;
}

let youtubeChannelData = null;
let youtubeComments = [];
let youtubeLoading = false;

async function loadYoutubeOverview() {
  try {
    const response = await fetch("/api/youtube/overview");
    const data = await response.json();
    youtubeChannelData = data.ok ? data.channel : {error: data.error};
    const container = document.getElementById("youtube-social-container");
    if (container) container.innerHTML = renderYoutubeHTML();
  } catch (error) {
    youtubeChannelData = {error: error.message};
  }
}

async function syncYoutubeComments() {
  if (youtubeLoading) return;
  youtubeLoading = true;
  const container = document.getElementById("youtube-social-container");
  if (container) container.innerHTML = renderYoutubeHTML();
  try {
    const response = await fetch("/api/youtube/comments/sync", {method: "POST"});
    const data = await response.json();
    if (!response.ok || !data.ok) throw new Error(data.error || "Unable to sync comments");
    youtubeComments = data.comments || [];
  } catch (error) {
    youtubeComments = [{error: error.message}];
  } finally {
    youtubeLoading = false;
    if (container) container.innerHTML = renderYoutubeHTML();
  }
}

async function exportYoutubeCommentsToDrive() {
  if (!youtubeComments.length || youtubeComments.every(comment => comment.error)) return;
  const popup = window.open("about:blank", "youtube-comments-drive");
  try {
    const response = await fetch("/api/youtube/comments/export/drive", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ comments: youtubeComments }),
    });
    const data = await response.json().catch(() => ({error: `Google Drive export returned HTTP ${response.status}` }));
    if (!response.ok || !data.drive_url) throw new Error(data.error || "Unable to save comments to Google Drive");
    if (popup) popup.location = data.drive_url;
    else window.open(data.drive_url, "_blank", "noopener,noreferrer");
  } catch (error) {
    popup?.close();
    alert(error.message || "Không thể lưu comments lên Google Drive");
  }
}

function renderYoutubeHTML() {
  const channel = youtubeChannelData || {};
  if (channel.error) return `<div class="card empty">${esc(channel.error)}<br><a class="reveal" href="#connections">Connect YouTube in Connections</a></div>`;
  if (!youtubeChannelData) return `<div class="card empty">Loading YouTube channel…</div>`;
  const stats = channel.statistics || {};
  const tiles = [["Subscribers", stats.subscriberCount || "0"], ["Views", stats.viewCount || "0"], ["Videos", stats.videoCount || "0"], ["Synced comments", youtubeComments.filter(comment => !comment.error).length.toString()]]
    .map(([label, value]) => `<div class="box"><b>${esc(value)}</b><span>${label}</span></div>`).join("");
  const rows = youtubeComments.map(comment => comment.error
    ? `<div class="card empty">${esc(comment.error)}</div>`
    : `<article class="youtube-comment-row">
        <div class="youtube-comment-head"><b>${esc(comment.author || "Unknown author")}</b><span class="meta">${comment.is_reply ? "Reply" : "Top-level"} · ${esc(comment.published_at || "")}</span></div>
        <div class="youtube-comment-text">${esc(comment.text)}</div>
        <div class="youtube-comment-meta"><span>Video: <b>${esc(comment.video_title)}</b></span><span>Likes: ${esc(String(comment.like_count))}</span><span>Updated: ${esc(comment.updated_at || "")}</span><span>Comment ID: <code>${esc(comment.comment_id)}</code></span><span>Thread ID: <code>${esc(comment.thread_id)}</code></span>${comment.parent_id ? `<span>Parent: <code>${esc(comment.parent_id)}</code></span>` : ""}</div>
      </article>`).join("");
  const hasSyncedComments = youtubeComments.some(comment => !comment.error);
  return `<div class="card youtube-channel-card"><div class="youtube-channel-title"><div><h2>${esc(channel.title)}</h2><div class="meta">Channel ID: <code>${esc(channel.channel_id)}</code></div></div><button class="save" onclick="syncYoutubeComments()" ${youtubeLoading ? "disabled" : ""}><i data-lucide="refresh-cw" class="ui-icon" aria-hidden="true"></i> ${youtubeLoading ? "Syncing…" : "Sync comments"}</button></div><p class="meta">${esc(channel.description || "")}</p></div><div class="tiles youtube-metrics">${tiles}</div><div class="youtube-comments-heading"><h2>Comments</h2><div style="display:flex;align-items:center;gap:10px"><span class="meta">${youtubeComments.length ? `${youtubeComments.length} comments and replies` : "No comments synced yet"}</span>${hasSyncedComments ? `<button class="save ghost" onclick="exportYoutubeCommentsToDrive()" title="Save all comments to Google Drive">Save all to Google Drive</button>` : ""}</div></div><div class="youtube-comment-list">${rows || `<div class="card empty">Click Sync all comments to fetch every video comment and reply.</div>`}</div>`;
}

let knowledgeSources = [];
let knowledgeGroups = [];
let knowledgeQuery = "";
let knowledgeViewMode = "map";
let knowledgeEditSourceId = "";
let knowledgeEditOriginalContent = "";

async function loadKnowledgeData() {
  const container = document.getElementById("knowledge-sources-container");
  if (!container) return;
  try {
    const [sourcesResponse, groupsResponse] = await Promise.all([
      fetch("/api/knowledge/sources"),
      fetch("/api/knowledge/groups")
    ]);
    const sources = await sourcesResponse.json();
    const groups = await groupsResponse.json();
    knowledgeSources = sources.sources || [];
    knowledgeGroups = groups.groups || [];
    container.innerHTML = renderKnowledgeHTML();
    if (knowledgeViewMode === "vault" && typeof renderVaultGraphCanvas === "function") {
      setTimeout(() => renderVaultGraphCanvas(), 20);
    }
  } catch (error) {
    container.innerHTML = `<div class="card empty">Unable to load knowledge sources.</div>`;
    console.error("Failed to load knowledge sources:", error);
  }
}

function openKnowledgeUploadModal(initialTab = "upload") {
  const root = document.getElementById("knowledge-modal-root");
  if (!root) return;
  markEditing();
  root.innerHTML = `
    <div class="knowledge-modal-back" onclick="closeKnowledgeUploadModal()" onkeydown="knowledgeModalKeydown(event)">
      <section class="knowledge-modal" role="dialog" aria-modal="true" aria-labelledby="knowledge-modal-title" onclick="event.stopPropagation()">
        <header class="connmodal-head">
          <div class="connmodal-title">
            <h3 id="knowledge-modal-title">Add knowledge source</h3>
          </div>
          <button class="connmodal-close" type="button" onclick="closeKnowledgeUploadModal()" aria-label="Close">Close</button>
        </header>
        <div class="knowledge-modal-tabs knowledge-source-add-group" role="group" aria-label="Add knowledge source">
          <button class="knowledge-modal-tab knowledge-add-button ${initialTab === "upload" ? "active" : ""}" type="button" data-tab="upload" title="Upload a .txt or .md file">
            <svg class="knowledge-button-icon" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 16V4m0 0L7 9m5-5 5 5M5 15v4h14v-4"/></svg>
            <span>Upload file</span>
          </button>
          <button class="knowledge-modal-tab knowledge-add-button knowledge-drive-button ${initialTab === "drive" ? "active" : ""}" type="button" data-tab="drive" title="Import a document from Google Drive">
            <img class="knowledge-button-drive-icon" src="/static/logos/connections/google_drive.svg" alt="">
            <span>Import from Google Drive</span>
          </button>
        </div>
        <div class="knowledge-modal-tab-content" id="knowledge-tab-upload" style="display:${initialTab === "upload" ? "block" : "none"};">
          <div style="display:grid;gap:10px;margin-top:16px">
            <label class="fld" style="margin:0">
              <span class="meta">File</span>
              <input id="knowledge-file" class="fld" type="file" accept=".txt,.md,text/plain,text/markdown" onchange="markEditing();document.getElementById('knowledge-file-name').textContent=this.files[0]?this.files[0].name:'No file selected'">
            </label>
            <div id="knowledge-file-name" class="meta">No file selected</div>
            <label class="fld" style="margin:0">
              <span class="meta">Group</span>
              <select id="knowledge-group" class="fld" onfocus="markEditing()">
                <option value="">Ungrouped</option>
                ${knowledgeGroups.map(group => `<option value="${esc(group.id)}">${esc(group.name)}</option>`).join("")}
              </select>
            </label>
            <label class="fld" style="margin:0">
              <span class="meta">Expires (optional)</span>
              <input id="knowledge-expires-at" class="fld" type="datetime-local" onfocus="markEditing()">
            </label>
            <div class="connmodal-actions" style="margin-top:4px;padding-top:10px">
              <button class="save" onclick="createKnowledgeSource()">Add source</button>
              <button class="save ghost" type="button" onclick="closeKnowledgeUploadModal()">Cancel</button>
            </div>
          </div>
        </div>
        <div class="knowledge-modal-tab-content" id="knowledge-tab-drive" style="display:${initialTab === "drive" ? "block" : "none"};">
          <div style="display:grid;gap:10px;margin-top:16px">
            <label class="fld" style="margin:0">
              <span class="meta">Google Drive File ID</span>
              <input id="knowledge-drive-file-id" class="fld" type="text" placeholder="Enter Google Drive File ID" onfocus="markEditing()">
            </label>
            <label class="fld" style="margin:0">
              <span class="meta">Group</span>
              <select id="knowledge-drive-group" class="fld" onfocus="markEditing()">
                <option value="">Ungrouped</option>
                ${knowledgeGroups.map(group => `<option value="${esc(group.id)}">${esc(group.name)}</option>`).join("")}
              </select>
            </label>
            <label class="fld" style="margin:0">
              <span class="meta">Expires (optional)</span>
              <input id="knowledge-drive-expires-at" class="fld" type="datetime-local" onfocus="markEditing()">
            </label>
            <div class="connmodal-actions" style="margin-top:4px;padding-top:10px">
              <button class="save" onclick="importKnowledgeFromDrive()">Import from Drive</button>
              <button class="save ghost" type="button" onclick="closeKnowledgeUploadModal()">Cancel</button>
            </div>
          </div>
        </div>
      </section>
    </div>
  `;
  setTimeout(() => {
    const firstInput = root.querySelector("#knowledge-file") || root.querySelector(".connmodal-close");
    firstInput?.focus();
  }, 0);
  const tabs = root.querySelectorAll(".knowledge-modal-tab");
  tabs.forEach(tab => {
    tab.addEventListener("click", () => {
      tabs.forEach(t => t.classList.remove("active"));
      tab.classList.add("active");
      const tabId = tab.getAttribute("data-tab");
      document.getElementById("knowledge-tab-upload").style.display = tabId === "upload" ? "block" : "none";
      document.getElementById("knowledge-tab-drive").style.display = tabId === "drive" ? "block" : "none";
    });
  });
}

function closeKnowledgeUploadModal() {
  editing = false;
  const root = document.getElementById("knowledge-modal-root");
  if (root) root.innerHTML = "";
  if (activeView === "crm") render();
}

function setKnowledgeViewMode(mode) {
  if (mode !== "table" && mode !== "map" && mode !== "vault") return;
  knowledgeViewMode = mode;
  const container = document.getElementById("knowledge-sources-container");
  if (container) {
    container.innerHTML = renderKnowledgeHTML();
    if (mode === "vault" && typeof renderVaultGraphCanvas === "function") {
      setTimeout(() => renderVaultGraphCanvas(), 20);
    }
  }
}

function knowledgeModalKeydown(event) {
  if (event.key === "Escape") closeKnowledgeUploadModal();
}

async function createKnowledgeSource() {
  const file = document.getElementById("knowledge-file");
  const group = document.getElementById("knowledge-group");
  if (!file || !file.files[0]) {
    alert("Choose a .txt or .md file first.");
    return;
  }
  const form = new FormData();
  form.append("file", file.files[0]);
  form.append("group_id", group && group.value ? group.value : "");
  const expiresAt = document.getElementById("knowledge-expires-at");
  form.append("expires_at", expiresAt && expiresAt.value ? expiresAt.value : "");
  const response = await fetch("/api/knowledge/sources", {
    method: "POST",
    body: form
  });
  const data = await response.json();
  if (!response.ok) {
    alert(data.error || "Unable to create source");
    return;
  }
  file.value = "";
  const fileName = document.getElementById("knowledge-file-name");
  if (fileName) fileName.textContent = "No file selected";
  closeKnowledgeUploadModal();
  await loadKnowledgeData();
}

function googleDriveFileId(value) {
  const input = (value || "").trim();
  if (!input) return "";
  const match = input.match(/\/d\/([a-zA-Z0-9_-]+)/) || input.match(/[?&]id=([a-zA-Z0-9_-]+)/);
  return match ? match[1] : input;
}

async function importKnowledgeFromDrive() {
  const fileInput = document.getElementById("knowledge-drive-file-id");
  const groupInput = document.getElementById("knowledge-drive-group");
  const expiresInput = document.getElementById("knowledge-drive-expires-at");
  const fileId = googleDriveFileId(fileInput && fileInput.value);
  if (!fileId) {
    alert("Enter a Google Drive File ID or file URL first.");
    fileInput?.focus();
    return;
  }
  const response = await fetch("/api/knowledge/drive/sync", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      file_id: fileId,
      group_id: groupInput && groupInput.value ? groupInput.value : null,
      expires_at: expiresInput && expiresInput.value ? expiresInput.value : null,
    }),
  });
  const data = await response.json();
  if (!response.ok) {
    alert(data.error || "Unable to import Google Drive file");
    return;
  }
  closeKnowledgeUploadModal();
  await loadKnowledgeData();
}

async function prepareKnowledgeSource(sourceId) {
  const response = await fetch(`/api/knowledge/sources/${encodeURIComponent(sourceId)}/action`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action: "retry" })
  });
  const data = await response.json();
  if (!response.ok) alert(data.error || "Unable to prepare source");
  await loadKnowledgeData();
}

async function toggleKnowledgeSource(sourceId, action) {
  const response = await fetch(`/api/knowledge/sources/${encodeURIComponent(sourceId)}/action`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ action })
  });
  const data = await response.json();
  if (!response.ok) alert(data.error || "Unable to update source");
  await loadKnowledgeData();
}

async function saveKnowledgeSource() {
  const sourceId = knowledgeEditSourceId;
  const title = document.getElementById("knowledge-edit-title");
  const content = document.getElementById("knowledge-edit-content");
  const group = document.getElementById("knowledge-edit-group");
  const expires = document.getElementById("knowledge-edit-expires");
  if (!sourceId || !title || !content) return;
  const payload = {
    title: title.value,
    group_id: group ? group.value : "",
    expires_at: expires ? expires.value : "",
  };
  if (content.value !== knowledgeEditOriginalContent) payload.content = content.value;
  const response = await fetch(`/api/knowledge/sources/${encodeURIComponent(sourceId)}`, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload)
  });
  const data = await response.json();
  if (!response.ok) {
    alert(data.error || "Unable to save source");
    return;
  }
  closeKnowledgeSourceModal();
  await loadKnowledgeData();
}

async function removeKnowledgeSource() {
  if (!knowledgeEditSourceId || !confirm("Remove this knowledge source?")) return;
  await toggleKnowledgeSource(knowledgeEditSourceId, "remove");
  closeKnowledgeSourceModal();
}

function closeKnowledgeSourceModal() {
  knowledgeEditSourceId = "";
  knowledgeEditOriginalContent = "";
  editing = false;
  const root = document.getElementById("knowledge-modal-root");
  if (root) root.innerHTML = "";
}

async function saveKnowledgeGroup(action, groupId = "") {
  const name = document.getElementById(`knowledge-group-name-${groupId}`);
  const description = document.getElementById(`knowledge-group-description-${groupId}`);
  const payload = { action, group_id: groupId, name: name ? name.value : "", description: description ? description.value : "" };
  const response = await fetch("/api/knowledge/groups", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload)
  });
  const data = await response.json();
  if (!response.ok) {
    alert(data.error || "Unable to update group");
    return;
  }
  await loadKnowledgeData();
}

function openKnowledgeGroupsModal() {
  const root = document.getElementById("knowledge-modal-root");
  if (!root) return;
  markEditing();
  root.innerHTML = `<div class="knowledge-modal-back" onclick="closeKnowledgeGroupsModal()">
    <section class="knowledge-modal knowledge-groups-modal" role="dialog" aria-modal="true" aria-labelledby="knowledge-groups-modal-title" onclick="event.stopPropagation()">
      <header class="connmodal-head"><div class="connmodal-title"><h3 id="knowledge-groups-modal-title">Manage groups</h3><div class="meta">A group can be removed only when it has no documents.</div></div>
        <button class="connmodal-close" type="button" onclick="closeKnowledgeGroupsModal()" aria-label="Close">Close</button></header>
      <div class="knowledge-group-create knowledge-group-form">
        <input id="knowledge-group-name-" placeholder="New group name" aria-label="New group name">
        <input id="knowledge-group-description-" placeholder="Description" aria-label="New group description">
        <button class="save" type="button" onclick="saveKnowledgeGroup('create')">Add group</button>
      </div>
      <div class="knowledge-groups-list">${knowledgeGroups.map(group => {
        const count = Number(group.source_count || 0);
        return `<div class="knowledge-group-row">
          <div class="knowledge-group-fields"><input id="knowledge-group-name-${esc(group.id)}" value="${esc(group.name)}" aria-label="Group name">
          <input id="knowledge-group-description-${esc(group.id)}" value="${esc(group.description || "")}" aria-label="Group description"></div>
          <span class="meta knowledge-group-count">${count} document${count === 1 ? "" : "s"}</span>
          <button class="save ghost" type="button" onclick="saveKnowledgeGroup('update','${esc(group.id)}')">Save</button>
          <button class="save ghost" type="button" ${count ? "disabled title=\"Move all documents out of this group first\"" : ""} onclick="saveKnowledgeGroup('delete','${esc(group.id)}')">Remove</button>
        </div>`;
      }).join("") || `<div class="meta">No groups yet.</div>`}</div>
    </section>
  </div>`;
  setTimeout(() => root.querySelector("#knowledge-group-name-")?.focus(), 0);
}

function closeKnowledgeGroupsModal() {
  editing = false;
  const root = document.getElementById("knowledge-modal-root");
  if (root) root.innerHTML = "";
}

function renderKnowledgeGroups() {
  if (!AUTH || !AUTH.user || !AUTH.user.permissions.includes("admin.roles")) return "";
  return `<button class="save ghost" style="white-space:nowrap" onclick="openKnowledgeGroupsModal()">Manage Group</button>`;
}

async function openKnowledgeSource(sourceId) {
  const response = await fetch(`/api/knowledge/sources/${encodeURIComponent(sourceId)}`);
  const data = await response.json();
  if (!response.ok || !data.source) {
    alert(data.error || "Unable to load source");
    return;
  }
  const source = data.source;
  const root = document.getElementById("knowledge-modal-root");
  if (!root) return;
  knowledgeEditSourceId = source.id;
  knowledgeEditOriginalContent = source.content || "";
  markEditing();
  root.innerHTML = `<div class="knowledge-modal-back" onclick="closeKnowledgeSourceModal()">
    <section class="knowledge-modal knowledge-source-modal" role="dialog" aria-modal="true" aria-labelledby="knowledge-source-modal-title" onclick="event.stopPropagation()">
      <header class="connmodal-head"><div class="connmodal-title"><h3 id="knowledge-source-modal-title">${esc(source.title)}</h3><div class="meta">${esc(source.status)} · active v${esc(source.version_number || "-")}${source.pending_version_number ? ` · pending v${esc(source.pending_version_number)}` : ""}</div></div>
        <button class="connmodal-close" type="button" onclick="closeKnowledgeSourceModal()" aria-label="Close">Close</button></header>
      <div class="knowledge-source-edit-grid">
        <label class="fld">Title<input id="knowledge-edit-title" value="${esc(source.title)}"></label>
        <label class="fld">Group<select id="knowledge-edit-group"><option value="">Ungrouped</option>${knowledgeGroups.map(group => `<option value="${esc(group.id)}" ${group.id === source.group_id ? "selected" : ""}>${esc(group.name)}</option>`).join("")}</select></label>
        <label class="fld">Expires (optional)<input id="knowledge-edit-expires" type="datetime-local" value="${esc((source.expires_at || "").slice(0, 16))}"></label>
        <label class="fld knowledge-source-content-field">Content<textarea id="knowledge-edit-content" rows="12">${esc(source.content || "")}</textarea></label>
      </div>
      <div class="knowledge-source-history"><b>Preparation history</b><div class="meta">${(data.preparation_runs || []).map(run => `${esc(run.status)} · ${esc(run.started_at || "")} ${run.error_message ? `· ${esc(run.error_message)}` : ""}`).join("<br>") || "No preparation runs"}</div></div>
      <footer class="connmodal-actions knowledge-source-modal-actions"><button class="save" type="button" onclick="saveKnowledgeSource()">Save changes</button><button class="save ghost" type="button" onclick="removeKnowledgeSource()">Remove</button></footer>
    </section>
  </div>`;
  setTimeout(() => root.querySelector("#knowledge-edit-title")?.focus(), 0);
}

function knowledgeSourceActions(source) {
  return `<div class="knowledge-source-actions">
    <button class="save" onclick="openKnowledgeSource('${esc(source.id)}')">View</button>
    ${source.status === "PENDING" || source.status === "FAILED" ? `<button class="save" onclick="prepareKnowledgeSource('${esc(source.id)}')">Prepare</button>` : ""}
    ${source.status === "READY" ? `<button class="save" onclick="toggleKnowledgeSource('${esc(source.id)}', 'disable')">Disable</button>` : ""}
    ${source.status === "DISABLED" ? `<button class="save" onclick="toggleKnowledgeSource('${esc(source.id)}', 'enable')">Enable</button>` : ""}
  </div>`;
}

function knowledgeSourceMeta(source) {
  return `<span class="knowledge-source-type">${esc(source.source_type)}</span>
    <span class="segment-tag-pill">${esc(source.status)}</span>`;
}

function renderKnowledgeTable(filtered) {
  const rows = filtered.map(source => `
    <tr>
      <td><b>${esc(source.title)}</b><div class="meta">${esc(source.origin || "User source")} · v${esc(source.version_number || "-")}</div></td>
      <td>${esc(source.source_type)}</td>
      <td><span class="segment-tag-pill">${esc(source.status)}</span></td>
      <td>${esc(source.updated_at || "")}<div class="meta">${source.expires_at ? `expires ${esc(source.expires_at)}` : "no expiry"}</div></td>
      <td>${knowledgeSourceActions(source)}</td>
    </tr>
  `).join("");
  return `<div class="scrolly">
    <table>
      <thead><tr><th>Title</th><th>Type</th><th>Status</th><th>Updated</th><th>Actions</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="5"><div class="card empty">No knowledge sources found.</div></td></tr>`}</tbody>
    </table>
  </div>`;
}

function renderKnowledgeMap(filtered) {
  const groups = new Map();
  const groupNames = new Map(knowledgeGroups.map(group => [group.id, group.name]));
  filtered.forEach(source => {
    const groupId = source.group_id || "ungrouped";
    if (!groups.has(groupId)) groups.set(groupId, []);
    groups.get(groupId).push(source);
  });
  if (!groups.size) return `<div class="knowledge-map-empty card empty">No knowledge sources found.</div>`;

  const clusters = [...groups.entries()].map(([groupId, sources]) => `
    <section class="knowledge-map-cluster">
      <div class="knowledge-map-group-node">
        <span class="knowledge-map-kicker">GROUP</span>
        <b>${esc(groupNames.get(groupId) || "Ungrouped")}</b>
        <span class="meta">${sources.length} source${sources.length === 1 ? "" : "s"}</span>
      </div>
      <div class="knowledge-map-source-list">
        ${sources.map(source => `<article class="knowledge-map-source-node">
          <div class="knowledge-map-node-head"><b>${esc(source.title)}</b><span class="knowledge-map-dot"></span></div>
          <div class="knowledge-map-node-meta">${knowledgeSourceMeta(source)}</div>
          <div class="meta">${esc(source.origin || "User source")} · ${esc(source.updated_at || "")}</div>
          ${knowledgeSourceActions(source)}
        </article>`).join("")}
      </div>
    </section>
  `).join("");

  return `<div class="knowledge-map-shell">
    <div class="knowledge-map-intro"><span class="knowledge-map-kicker">KNOWLEDGE MAP</span><span class="meta">Groups anchor the sources Tini can use.</span></div>
    <div class="knowledge-map-canvas">${clusters}</div>
  </div>`;
}

function renderKnowledgeHTML() {
  const query = knowledgeQuery.trim().toLowerCase();
  const filtered = knowledgeSources.filter(source => !query ||
    `${source.title} ${source.origin || ""}`.toLowerCase().includes(query));
  const content = (typeof activeVaultGraph !== "undefined" && knowledgeViewMode === "vault" && typeof renderVaultViewHTML === "function")
    ? renderVaultViewHTML()
    : (knowledgeViewMode === "map" ? renderKnowledgeMap(filtered) : renderKnowledgeTable(filtered));
  return `
    <div class="card" style="margin-bottom:16px">
      <h2 style="margin:0 0 8px">Knowledge sources</h2>
      <div class="meta">Manage the information Tini may use when answering questions.</div>
    </div>
    <div class="crm-filter-bar">
      <div class="crm-search-box" style="flex:1"><input class="crm-search-input" placeholder="Search sources" value="${esc(knowledgeQuery)}" onfocus="markEditing()" oninput="markEditing();knowledgeQuery=this.value;document.getElementById('knowledge-sources-container').innerHTML=renderKnowledgeHTML()"></div>
      <div class="knowledge-toolbar-actions">
        <div class="knowledge-view-toggle" role="group" aria-label="Knowledge view">
          <button type="button" class="knowledge-view-button ${knowledgeViewMode === "table" ? "active" : ""}" aria-pressed="${knowledgeViewMode === "table"}" onclick="setKnowledgeViewMode('table')">Table</button>
          <button type="button" class="knowledge-view-button ${knowledgeViewMode === "map" ? "active" : ""}" aria-pressed="${knowledgeViewMode === "map"}" onclick="setKnowledgeViewMode('map')">Map</button>
        </div>
        <button class="save ghost ${knowledgeViewMode === "vault" ? "active" : ""}" type="button" style="white-space:nowrap" onclick="setKnowledgeViewMode('vault')">Vault Graph</button>
        <button class="save ghost" type="button" style="white-space:nowrap" onclick="openLocalVaultFolder()">Open Folder</button>
        <input type="file" id="vault-folder-input" webkitdirectory="" directory="" mozdirectory="" multiple style="display:none" onchange="handleVaultFolderInput(event)">
        ${renderKnowledgeGroups()}
        <button class="save" type="button" style="white-space:nowrap" onclick="openKnowledgeUploadModal()">Add source</button>
      </div>
    </div>
    ${content}
    <div id="knowledge-modal-root"></div>
  `;
}

// The workflow builder and manager live in js/workflows.js.
let gmailInboxState = {
  connected: false,
  email: "",
  labels: [],
  messages: [],
  nextPageToken: null,
  q: "",
  labelId: "",
  loading: false,
  error: "",
  selectedId: null,
  selectedMessage: null,
  customFolders: [],
  newFolderColor: "#8b5cf6",
  folderMenuOpen: false,
  folderSelection: [],
  selectedEmailIds: [],
  assignments: {},
};
let gmailSearchTimer = null;

function addGmailFolder(){
  const input = document.getElementById("gmail-new-folder-name");
  const colorInput = document.getElementById("gmail-new-folder-color");
  if (!input || !colorInput) return;
  const name = input.value.trim();
  if (!name) {
    input.focus();
    return;
  }
  const duplicate = gmailInboxState.customFolders.some(folder => folder.name.toLowerCase() === name.toLowerCase());
  if (!duplicate) {
    gmailInboxState.customFolders.push({
      id: `custom-${Date.now()}`,
      name,
      color: colorInput.value || gmailInboxState.newFolderColor,
      count: 0,
    });
  }
  input.value = "";
  gmailInboxState.newFolderColor = colorInput.value || "#8b5cf6";
  const container = document.getElementById("gmail-inbox-container");
  if (container) container.innerHTML = renderGmailInboxHTML();
}

function toggleGmailSelection(messageId){
  const ids = gmailInboxState.selectedEmailIds || [];
  const next = ids.includes(messageId) ? ids.filter(id => id !== messageId) : [...ids, messageId];
  gmailInboxState.selectedEmailIds = next;
  const container = document.getElementById("gmail-inbox-container");
  if (container) container.innerHTML = renderGmailInboxHTML();
}

function toggleGmailFolderMenu(){
  gmailInboxState.folderMenuOpen = !gmailInboxState.folderMenuOpen;
  const container = document.getElementById("gmail-inbox-container");
  if (container) container.innerHTML = renderGmailInboxHTML();
}

function applyGmailFolderAssignment(){
  const selected = (gmailInboxState.selectedEmailIds || []).length
    ? gmailInboxState.selectedEmailIds
    : (gmailInboxState.selectedId ? [gmailInboxState.selectedId] : []);
  if (!selected.length) return;
  const checked = Array.from(document.querySelectorAll(".gmail-folder-option input:checked")).map(el => el.value);
  if (!checked.length) return;
  selected.forEach((id) => {
    const message = gmailInboxState.messages.find(item => item.id === id);
    if (!message) return;
    const existing = gmailInboxState.assignments[id] || [];
    gmailInboxState.assignments[id] = Array.from(new Set([...existing, ...checked]));
  });
  gmailInboxState.folderMenuOpen = false;
  gmailInboxState.folderSelection = checked;
  const container = document.getElementById("gmail-inbox-container");
  if (container) container.innerHTML = renderGmailInboxHTML();
}

function renderGmailInboxHTML(){
  const s = gmailInboxState;
  if (!s.connected) {
    return `<div class="card" style="border-color:var(--accent);background:var(--accent-soft)">
      <h2>Gmail chưa kết nối</h2>
      <div class="r">Kết nối Gmail trong <a class="reveal" href="#connections">Settings → Connections</a> để tải email thật vào Inbox.</div>
    </div>`;
  }
  const labelName = Object.fromEntries((s.labels || []).map(label => [label.id, label.name]));
  const realFolderCounts = {};
  (s.labels || []).forEach(label => {
    const key = (label.id || "").toUpperCase();
    const count = Number(label.messagesTotal || label.threadsTotal || 0);
    if (key && count > 0) realFolderCounts[key] = count;
  });
  const folderPreset = [
    {id: "WORK", name: "Work", color: "#8b5cf6", count: realFolderCounts.WORK || 0},
    {id: "DESIGN", name: "Design", color: "#22c55e", count: realFolderCounts.DESIGN || 0},
    {id: "SUBSCRIPTION", name: "Subscription", color: "#60a5fa", count: realFolderCounts.SUBSCRIPTION || 0},
    {id: "IMPORTANT", name: "IMPORTANT!", color: "#f97316", count: realFolderCounts.IMPORTANT || 0},
    {id: "PERSONAL", name: "Personal", color: "#f43f5e", count: realFolderCounts.PERSONAL || 0},
    {id: "BLOG_WORK", name: "Blog work", color: "#f59e0b", count: realFolderCounts.BLOG_WORK || 0},
    {id: "TO_ANSWER", name: "To answer", color: "#14b8a6", count: realFolderCounts.TO_ANSWER || 0},
    {id: "OTHERS", name: "Others", color: "#6b7280", count: realFolderCounts.OTHERS || 0},
  ];
  const customFolderRows = (gmailInboxState.customFolders || []).map((folder, idx) => {
    const count = Number(folder.count || 0);
    if (count > 0) {
      return `<div class="gmail-folder-row ${idx === 0 ? "selected" : ""}"><span class="gmail-folder-dot" style="background:${folder.color}"></span>${esc(folder.name)}<span class="gmail-folder-count">${count.toLocaleString()}</span></div>`;
    }
    return `<div class="gmail-folder-row ${idx === 0 ? "selected" : ""}"><span class="gmail-folder-dot" style="background:${folder.color}"></span>${esc(folder.name)}</div>`;
  }).join("");
  const folderRows = [...folderPreset.filter(item => Number(item.count || 0) > 0).map((item, idx) => {
    return `<div class="gmail-folder-row ${idx === 0 ? "selected" : ""}"><span class="gmail-folder-dot" style="background:${item.color}"></span>${esc(item.name)}<span class="gmail-folder-count">${Number(item.count || 0).toLocaleString()}</span></div>`;
  }), customFolderRows].join("");
  const visibleSidebarLabels = folderRows ? folderPreset.filter(item => Number(item.count || 0) > 0) : [];
  const folderChoices = [
    {id: "Work", name: "Work", color: "#8b5cf6"},
    {id: "Design", name: "Design", color: "#22c55e"},
    {id: "Subscription", name: "Subscription", color: "#60a5fa"},
    {id: "Important", name: "Important", color: "#f97316"},
    {id: "Personal", name: "Personal", color: "#f43f5e"},
    {id: "Blog work", name: "Blog work", color: "#f59e0b"},
    {id: "To answer", name: "To answer", color: "#14b8a6"},
    ...((gmailInboxState.customFolders || []).map(folder => ({id: folder.name, name: folder.name, color: folder.color})))
  ];
  const folderMenu = gmailInboxState.folderMenuOpen ? `<div class="gmail-folder-menu">
    <div class="gmail-folder-menu-title">Add to folder</div>
    <div class="gmail-folder-menu-list">${folderChoices.map(folder => `<label class="gmail-folder-option"><input type="checkbox" value="${esc(folder.name)}" ${((gmailInboxState.folderSelection || []).includes(folder.name) ? "checked" : "")} /><span class="gmail-folder-dot small" style="background:${folder.color}"></span>${esc(folder.name)}</label>`).join("")}</div>
    <div class="gmail-folder-menu-actions"><button class="save ghost" type="button" onclick="gmailInboxState.folderMenuOpen = false; const container = document.getElementById('gmail-inbox-container'); if (container) container.innerHTML = renderGmailInboxHTML();">Cancel</button><button class="save" type="button" onclick="applyGmailFolderAssignment()">Apply</button></div>
  </div>` : "";
  const rows = s.messages.map(message => {
    const active = message.id === s.selectedId ? "gmail-row active" : "gmail-row";
    const sender = (message.from || "").split("<")[0].replace(/"/g, "").trim() || "Unknown sender";
    return `<button type="button" class="${active}" onclick="openGmailMessage('${esc(message.id)}')">
      <div class="gmail-row-head">
        <div class="gmail-avatar">${esc((sender || "?").charAt(0).toUpperCase())}</div>
        <div class="gmail-row-copy">
          <div class="gmail-row-meta"><strong>${esc(sender || "Unknown sender")}</strong><span>${esc(message.date || "")}</span></div>
          <div class="gmail-row-subject">${esc(message.subject || "(no subject)")}</div>
          <div class="gmail-row-snippet">${esc(message.snippet || "")}</div>
        </div>
      </div>
      ${(message.labelIds || []).slice(0, 2).map(id => `<span class="gmail-tag">${esc(labelName[id] || id)}</span>`).join(" ")}
    </button>`;
  }).join("");
  const selected = s.selectedMessage || s.messages[0] || null;
  const detail = selected ? `<div class="gmail-thread">
      <div class="gmail-thread-head">
        <div class="gmail-thread-title-wrap">
          <div class="gmail-thread-title">${esc(selected.subject || "(no subject)")}</div>
          <div class="gmail-thread-toolbar">
            <button type="button" class="gmail-action-btn" title="Reply" aria-label="Reply">${icon("reply")}</button>
            <button type="button" class="gmail-action-btn" title="Forward" aria-label="Forward">${icon("forward")}</button>
            <button type="button" class="gmail-action-btn" title="Archive" aria-label="Archive">${icon("archive")}</button>
            <button type="button" class="gmail-action-btn" title="Delete" aria-label="Delete">${icon("trash-2")}</button>
            <button type="button" class="gmail-action-btn" title="Add to folder" aria-label="Add to folder" onclick="toggleGmailFolderMenu()">${icon("folder")}</button>
          </div>
        </div>
        <div class="gmail-thread-actions"><span class="gmail-badge">${esc((selected.from || "Unknown sender").split("<")[0].replace(/"/g, "").trim() || "Unknown sender")}</span></div>
      </div>
      ${folderMenu}
      <div class="gmail-thread-meta">From: ${esc(selected.from || "")}${selected.date ? ` · ${esc(selected.date)}` : ""}</div>
      <div class="gmail-thread-body">${esc(selected.body || selected.snippet || "")}</div>
    </div>` : `<div class="card empty">Select an email to preview.</div>`;
  const content = s.loading && !s.messages.length
    ? `<div class="card empty">Loading Gmail messages…</div>`
    : s.error ? `<div class="card empty" style="color:var(--bad)">${esc(s.error)}</div>`
    : rows ? `<div class="gmail-list-scroll">${rows}</div>`
    : `<div class="card empty">Không có email nào</div>`;
  return `<div class="gmail-mailbox">
    <aside class="gmail-sidebar">
      
      <div class="gmail-menu">
        <div class="gmail-menu-item active"><span>Inbox</span>${s.messages.length > 0 ? `<span class="gmail-menu-count">${s.messages.length.toLocaleString()}</span>` : ""}</div>
      </div>
      <div class="gmail-folders">
        <div class="gmail-folders-header">Folders</div>
        ${folderRows || `<div class="gmail-folder-empty">No folders yet.</div>`}
        <div class="gmail-folder-input-wrap">
          <input id="gmail-new-folder-name" class="gmail-folder-input" type="text" placeholder="Type here name" aria-label="Create folder" onkeydown="if (event.key === 'Enter') addGmailFolder();" />
          <input id="gmail-new-folder-color" class="gmail-folder-color" type="color" value="${esc(gmailInboxState.newFolderColor || '#8b5cf6')}" aria-label="Folder color" oninput="gmailInboxState.newFolderColor = this.value" />
          <button class="gmail-folder-add" type="button" aria-label="Add folder" onclick="addGmailFolder()">+</button>
        </div>
      </div>
    </aside>
    <section class="gmail-list-panel">
      <div class="gmail-toolbar">
        <div class="crm-search-box">
          <span class="crm-search-icon">${icon("search")}</span>
          <input class="crm-search-input" placeholder="Search for message, attachment…" value="${esc(s.q)}" oninput="scheduleGmailSearch(this.value)">
        </div>
        <select class="gmail-select" onchange="gmailInboxState.labelId=this.value;loadGmailInboxData()"><option value="">All labels</option>${(s.labels || []).map(label => `<option value="${esc(label.id)}" ${s.labelId === label.id ? "selected" : ""}>${esc(label.name)}</option>`).join("")}</select>
      </div>
      ${content}
      ${s.nextPageToken ? `<div class="gmail-load-more"><button class="save ghost" onclick="loadGmailInboxData({append:true})">Load more</button></div>` : ""}
    </section>
    <aside class="gmail-detail-panel">${detail}</aside>
  </div>`;
}

async function loadGmailInboxData({append = false} = {}){
  const container = document.getElementById("gmail-inbox-container");
  if (!container || gmailInboxState.loading) return;
  gmailInboxState.loading = true;
  gmailInboxState.error = "";
  if (!append) gmailInboxState.nextPageToken = null;
  container.innerHTML = renderGmailInboxHTML();
  try {
    if (!gmailInboxState.connected) {
      const status = await (await fetch("/api/crm/gmail/status")).json();
      gmailInboxState.connected = !!status.connected;
      gmailInboxState.email = status.email || "";
      if (!gmailInboxState.connected) return;
    }
    if (!gmailInboxState.labels.length) {
      const labels = await (await fetch("/api/crm/gmail/labels")).json();
      gmailInboxState.labels = labels.labels || [];
    }
    const params = new URLSearchParams({maxResults: "50"});
    if (gmailInboxState.q) params.set("q", gmailInboxState.q);
    if (gmailInboxState.labelId) params.append("labelIds", gmailInboxState.labelId);
    if (append && gmailInboxState.nextPageToken) params.set("pageToken", gmailInboxState.nextPageToken);
    const response = await fetch(`/api/crm/gmail/messages?${params}`);
    const data = await response.json();
    if (!response.ok || data.error) throw new Error(data.error || "Gmail messages could not be loaded");
    const nextMessages = data.messages || [];
    gmailInboxState.messages = append ? gmailInboxState.messages.concat(nextMessages) : nextMessages;
    gmailInboxState.nextPageToken = data.nextPageToken || null;
    if (!gmailInboxState.selectedId && gmailInboxState.messages.length) {
      gmailInboxState.selectedId = gmailInboxState.messages[0].id;
      gmailInboxState.selectedMessage = gmailInboxState.messages[0];
    }
  } catch (error) {
    gmailInboxState.error = error.message || "Gmail messages could not be loaded";
  } finally {
    gmailInboxState.loading = false;
    if (container) container.innerHTML = renderGmailInboxHTML();
  }
}

function scheduleGmailSearch(value){
  gmailInboxState.q = value;
  clearTimeout(gmailSearchTimer);
  gmailSearchTimer = setTimeout(() => loadGmailInboxData(), 400);
}

async function openGmailMessage(messageId){
  gmailInboxState.selectedId = messageId;
  const message = gmailInboxState.messages.find(item => item.id === messageId) || null;
  gmailInboxState.selectedMessage = message;
  const container = document.getElementById("gmail-inbox-container");
  if (container) container.innerHTML = renderGmailInboxHTML();
  try {
    const response = await fetch(`/api/crm/gmail/messages/${encodeURIComponent(messageId)}`);
    const detail = await response.json();
    if (!response.ok || detail.error) throw new Error(detail.error || "Message could not be loaded");
    gmailInboxState.selectedMessage = detail;
  } catch (error) {
    gmailInboxState.selectedMessage = gmailInboxState.selectedMessage || { subject: "Message error", snippet: error.message || "Message could not be loaded" };
    gmailInboxState.selectedMessage.body = error.message || "Message could not be loaded";
  }
  if (container) container.innerHTML = renderGmailInboxHTML();
}

// "Next 14 days": real items from GET /api/crm/upcoming (tini/ops/upcoming.py) —
// calendar events, workflow steps coming due, drafts waiting to be sent.
let crmUpcoming = null;
let crmUpcomingAt = 0;
const UPCOMING_TAGS = {calendar: ["calendar", "var(--accent-soft)", "var(--accent)"], google: ["google", "var(--accent-soft)", "var(--accent)"],
                       workflow: ["workflow", "#eaf6ee", "#2f8a52"], draft: ["to send", "#faeceb", "#e5655a"]};
function upcomingDayLabel(iso){
  const day = new Date(iso); if (isNaN(day)) return esc(iso);
  const diff = Math.round((new Date(day.toDateString()) - new Date(new Date().toDateString())) / 86400000);
  return diff <= 0 ? "Today" : diff === 1 ? "Tomorrow" : `In ${diff} days`;
}
function crmUpcomingRowsHTML(){
  if (!crmUpcoming) return `<div class="ov-empty">Đang tải...</div>`;
  if (!crmUpcoming.length) return `<div class="ov-empty">Chưa có gì. Lịch, workflow sắp chạy và tin nhắn nháp sẽ hiện ở đây.</div>`;
  return crmUpcoming.map(item => {
    const [tag, bg, fg] = UPCOMING_TAGS[item.kind] || [item.kind, "var(--accent-soft)", "var(--accent)"];
    const go = item.kind === "workflow" || item.kind === "draft" ? ` onclick="location.hash='#crm/workflows'"` : "";
    return `<div class="ov-item${go ? " link" : ""}"${go} title="${esc(item.detail || "")}">
      <span class="ov-when">${upcomingDayLabel(item.when)}</span>
      <span class="ov-main"><span class="ov-text">${esc(item.title)}</span>
        <span class="ov-tag" style="background:${bg};color:${fg}">${tag}</span></span>
    </div>`;
  }).join("");
}
async function loadCrmUpcoming(){
  if (Date.now() - crmUpcomingAt < 60000) return;   // the overview re-renders often; fetch at most once a minute
  crmUpcomingAt = Date.now();
  try { crmUpcoming = (await (await fetch("/api/crm/upcoming")).json()).items || []; }
  catch(e){ crmUpcoming = []; }
  const list = document.getElementById("crm-upcoming"), count = document.getElementById("crm-upcoming-count");
  if (list) list.innerHTML = crmUpcomingRowsHTML();
  if (count) count.textContent = String(crmUpcoming.length);
}

// "Overdue Actions": late Linear tasks + emails you have not answered, from
// GET /api/crm/overdue (tini/ops/overdue.py). Each source says why it is missing.
let crmOverdue = null;
let crmOverdueAt = 0;
function crmOverdueHTML(){
  loadCrmOverdue();
  if (!crmOverdue) return `<div class="ov-empty">Đang kiểm tra Linear và Gmail...</div>`;
  const items = crmOverdue.items || [];
  const counts = {linear: items.filter(i => i.kind === "linear").length, email: items.filter(i => i.kind === "email").length};
  const missing = Object.values(crmOverdue.sources || {}).filter(s => !s.ok).map(s => s.error);
  const rows = items.slice(0, 6).map(i => `
    <a class="ov-item link" href="${esc(i.url)}" target="_blank" rel="noopener">
      <span class="ov-when late">${i.days}d trễ</span>
      <span class="ov-main"><span class="ov-text">${esc(i.title)}</span>
        <span class="ov-tag" style="background:${i.kind === "linear" ? "var(--accent-soft);color:var(--accent)" : "#fdf4dc;color:#a8670a"}">${i.kind === "linear" ? "linear" : "email"}</span>
        <span class="ov-meta">${esc(i.who)} · ${esc(i.detail)}</span></span>
    </a>`).join("");
  return `
    <div class="ov-list">
      ${rows || `<div class="ov-empty">Không có việc nào trễ hạn.</div>`}
      ${items.length > 6 ? `<div class="ov-empty">+${items.length - 6} việc khác</div>` : ""}
    </div>
    <div class="ov-foot">
      <span class="ov-badge ${items.length ? "alert" : ""}">${items.length}</span>
      <span>${counts.linear} linear · ${counts.email} email</span>
      <a href="#" onclick="event.preventDefault();loadCrmOverdue(true)">làm mới ${esc(crmOverdue.checked_at || "")}</a>
    </div>
    ${missing.length ? `<div class="ov-missing">${missing.map(esc).join(" · ")} · <a href="#connections">Connections</a></div>` : ""}`;
}
async function loadCrmOverdue(refresh = false){
  if (!refresh && Date.now() - crmOverdueAt < 60000) return;   // re-renders are frequent
  crmOverdueAt = Date.now();
  try { crmOverdue = await (await fetch("/api/crm/overdue" + (refresh ? "?refresh=1" : ""))).json(); }
  catch (e) { crmOverdue = {items: [], sources: {x: {ok: false, error: "Không tải được"}}}; }
  const box = document.getElementById("crm-overdue");
  if (box) box.innerHTML = crmOverdueHTML();
  refreshCrmOpsTabs();
}

function crmLeadTrend() {   // leads per month, last 6 months, from crmLeadsList
  const months = [];
  const monthNames = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const now = new Date();

  for (let i = 5; i >= 0; i -= 1) {
    const d = new Date(now.getFullYear(), now.getMonth() - i, 1);
    const key = `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}`;
    months.push({ key, label: monthNames[d.getMonth()], count: 0 });
  }

  for (const lead of crmLeadsList) {
    const raw = lead.scanned_at || lead.posted_at || lead.created_at || "";
    const stamp = raw && raw.includes("T") ? raw : raw.replace(" ", "T");
    const date = new Date(stamp);
    if (!Number.isFinite(date.getTime())) continue;
    const key = `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}`;
    const month = months.find(item => item.key === key);
    if (month) month.count += 1;
  }

  return months;
}

function crmLeadTrendHTML() {
  // One series over six months: a headline (this month + change) and quiet
  // columns. Only the current month is labelled and drawn in full accent; the
  // rest are tinted, and every column has a hover tooltip.
  const months = crmLeadTrend();
  const max = Math.max(1, ...months.map(m => m.count));
  const now = months.at(-1), prev = months.at(-2);
  const delta = prev.count ? Math.round((now.count - prev.count) / prev.count * 100) : null;
  const deltaText = delta === null ? (now.count ? "mới so với tháng trước" : "chưa có lead")
    : `${delta >= 0 ? "↑" : "↓"} ${Math.abs(delta)}% so với ${prev.label}`;
  const total = months.reduce((n, m) => n + m.count, 0);
  return `<div class="lt-head"><span class="lt-title">Lead 6 tháng</span><span class="lt-total">${total} tổng</span></div>
    <div class="lt-hero"><b>${now.count}</b><span>lead tháng này</span>
      <span class="lt-delta ${delta === null ? "" : delta >= 0 ? "up" : "down"}">${esc(deltaText)}</span></div>
    <div class="lt-chart" role="img" aria-label="Lead mỗi tháng: ${months.map(m => `${m.label} ${m.count}`).join(", ")}">
      ${months.map((m, i) => `<div class="lt-col${i === months.length - 1 ? " now" : ""}" data-tip="${m.label}: ${m.count} lead">
        ${i === months.length - 1 && m.count ? `<span class="lt-val">${m.count}</span>` : ""}
        <span class="lt-bar" style="height:${m.count ? Math.max(4, Math.round(m.count / max * 100)) : 0}%"></span>
      </div>`).join("")}
    </div>
    <div class="lt-axis">${months.map(m => `<span>${m.label}</span>`).join("")}</div>`;
}

// "Cần xử lý" and "Agents chạy ngầm" share one card as two tabs. Both panels are always
// rendered (their loaders fill them by id); the card's data-tab attribute shows one, and
// the chosen tab is remembered per browser.
function crmOpsTab(){
  try { return localStorage.getItem("crmOpsTab") === "agents" ? "agents" : "todo"; } catch (e) { return "todo"; }
}
function setCrmOpsTab(tab){
  try { localStorage.setItem("crmOpsTab", tab); } catch (e) {}
  const card = document.querySelector(".ov-tabbed");
  if (card) card.dataset.tab = tab;
  refreshCrmOpsTabs();
}
function crmOpsTabsHTML(){
  const tab = crmOpsTab();
  const todo = crmOverdue ? (crmOverdue.items || []).length : null;
  // Agents tab counts what needs a look: warning, urgent or failed runs from the last 24h.
  const since = Date.now() - 864e5;
  const flagged = crmAgentRuns ? (crmAgentRuns.runs || []).filter(r =>
    (r.status === "failed" || r.level === "warning" || r.level === "urgent")
    && Date.parse((r.started_at || "").replace(" ", "T")) >= since).length : null;
  const btn = (key, label, n) => `<button type="button" role="tab" aria-selected="${tab === key}"
      class="ov-tab${tab === key ? " on" : ""}" onclick="setCrmOpsTab('${key}')">${label}${
      n ? `<span class="ov-tab-n">${n}</span>` : ""}</button>`;
  return btn("todo", "Cần xử lý", todo) + btn("agents", "Agents chạy ngầm", flagged);
}
function refreshCrmOpsTabs(){
  const bar = document.getElementById("crm-ops-tabs");
  if (bar) bar.innerHTML = crmOpsTabsHTML();
}

// "Agents chạy ngầm": the latest background-agent runs (spec 031), newest first,
// from GET /api/agents. Refreshed every 30s while the overview is open.
let crmAgentRuns = null;
let crmAgentRunsAt = 0;
let crmAgentRunsTimer = null;
function crmAgentRunsHTML(){
  loadCrmAgentRuns();
  if (!crmAgentRuns) return `<div class="ov-empty">Đang tải...</div>`;
  const {agents = [], runs = []} = crmAgentRuns;
  const on = agents.filter(a => a.enabled).length;
  const running = agents.filter(a => a.running).map(a => a.name);
  // A vertical timeline: a status icon per run joined by a line, name and what it found on
  // the left, when it ran on the right. Icon colour carries the level (red urgent/failed, amber warning).
  const rows = runs.slice(0, 6).map(r => {
    const failed = r.status === "failed";
    // A normal run shows its agent's own icon, bare. Only the other kinds (warning, urgent, failed)
    // swap to an alert icon on a tinted disc, and say which in the subtitle.
    const lvl = failed ? ["lỗi", "bad", "circle-alert"] : r.level === "urgent" ? ["urgent", "bad", "circle-alert"]
      : r.level === "warning" ? ["warning", "warn", "triangle-alert"] : null;
    const m = /^\d{4}-(\d{2})-(\d{2})[T ](\d{2}:\d{2})/.exec(r.started_at || "");
    const when = m ? `${m[2]}/${m[1]}<br>${m[3]}` : "";   // two short lines: the column is narrow
    const text = failed ? (r.result || "").slice(0, 90) : (r.title || "")
      + (r.notified ? " · đã báo vào chat" : r.note === "deduped" ? " · trùng, không báo" : "");
    const sub = (lvl ? `<em class="${lvl[1]}">${lvl[0]}</em>${text ? " · " : ""}` : "") + esc(text);
    return `<a class="ov-tl-row" href="#tools/subagents" title="${esc((r.result || "").slice(0, 300))}">
      <span class="ov-tl-icon${lvl ? " " + lvl[1] : ""}">${icon(lvl ? lvl[2] : r.agent_icon || "bot")}</span>
      <span class="ov-tl-main"><b>${esc(r.agent_name || r.agent_id)}</b><span>${sub || "&nbsp;"}</span></span>
      <span class="ov-tl-when">${when}</span>
    </a>`;
  }).join("");
  return `<div class="ov-tl">${rows || `<div class="ov-empty">Chưa có lần chạy nào. Bật agent ở Tools · Agents.</div>`}</div>
    <div class="ov-foot"><span class="ov-badge">${on}</span><span>agent đang bật${running.length ? ` · đang chạy: ${esc(running.join(", "))}` : ""}</span>
    <a href="#tools/subagents">quản lý</a></div>`;
}
async function loadCrmAgentRuns(){
  if (Date.now() - crmAgentRunsAt < 30000) return;
  crmAgentRunsAt = Date.now();
  try {
    const res = await fetch("/api/agents");
    crmAgentRuns = res.ok ? await res.json() : {agents: [], runs: []};
  } catch (e) { crmAgentRuns = {agents: [], runs: []}; }
  const box = document.getElementById("crm-agent-runs");
  if (box) box.innerHTML = crmAgentRunsHTML();
  refreshCrmOpsTabs();
  // keep it live while the overview is on screen (the page itself is not rebuilt on polls)
  clearTimeout(crmAgentRunsTimer);
  crmAgentRunsTimer = setTimeout(() => { if (document.getElementById("crm-agent-runs")) loadCrmAgentRuns(); }, 30500);
}

// What the overview's stat cards and funnel show, from the loaded stats.
function crmOverviewModel() {
  const total = Number(crmLeadStatsData.total || 0);
  const newCount = Number(crmLeadStatsData.new || 0);
  const contacted = Number(crmLeadStatsData.contacted || 0);
  const responded = Number(crmLeadStatsData.responded || 0);
  const won = Number(crmLeadStatsData.won || 0);
  const openDeals = Math.max(contacted + responded, 0);
  const totalContacts = Math.max(contacted + responded, 0);
  const trendValues = crmLeadTrend();
  const previousTotal = trendValues.length > 1 ? trendValues[trendValues.length - 2].count : 0;
  const pct = (part, whole) => whole > 0 ? Math.round((part / whole) * 100) : 0;

  // Every number here is computed from the leads table. There is no revenue or month-over-month
  // history for contacts and deals, so those cards show shares of the real counts instead.
  // `trend` set = a real change vs last month (arrow shown); otherwise a neutral note.
  const monthDelta = previousTotal > 0 ? ((total - previousTotal) / previousTotal) * 100 : null;
  const statCards = [
    {
      label: "Total Leads",
      to: total,
      delta: monthDelta === null ? `${newCount.toLocaleString()} new, not contacted`
        : `${Math.abs(monthDelta).toFixed(1)}% vs last month`,
      trend: monthDelta === null ? "" : monthDelta >= 0 ? "up" : "down",
      accent: "var(--accent)",
      bg: "var(--accent-soft)",
      icon: "👥"
    },
    {
      label: "Total Contacts",
      to: totalContacts,
      delta: `${responded.toLocaleString()} replied`,
      accent: "#3aa98b",
      bg: "rgba(58,169,139,0.12)",
      icon: "👤"
    },
    {
      label: "Open Deals",
      to: openDeals,
      delta: `${pct(openDeals, total)}% of all leads`,
      accent: "#d9a441",
      bg: "rgba(217,164,65,0.15)",
      icon: "$"
    },
    {
      label: "Won Deals",
      to: won,
      delta: `${pct(won, total)}% win rate`,
      accent: "#7a5cf3",
      bg: "rgba(122,92,243,0.10)",
      icon: "↗"
    }
  ];

  // Funnel: each band is a trapezoid whose top edge meets the band above, with
  // its label inside, so no separate legend is needed. Text colour is a dark
  // shade of each pastel fill (white on the strong blue top band).
  const funnelStages = [
    { name: "New Lead", value: newCount, fill: "#4c6ef5", ink: "#ffffff" },
    { name: "Contacted", value: contacted, fill: "#c5dafb", ink: "#1e3a5f" },
    { name: "Qualified", value: responded, fill: "#b9e4c9", ink: "#1e5631" },
    { name: "Proposal", value: Math.max(Math.min(won + Math.max(contacted - responded, 0), 100), 0), fill: "#fbd38d", ink: "#7a4a0f" },
    { name: "Won", value: won, fill: "#c9a9f2", ink: "#4c2a85" }
  ];
  return { statCards, funnelStages };
}

// True while the page should still play its first-visit count-up.
const crmOverviewPlaying = () => crmStatsLoaded && !crmOverviewPlayed && !FX_REDUCED;

// Right column: hidden while the stats load, then revealed in a parallax by fxPlayOverview.
// A column already revealed (or reduced motion) gets no class and renders plainly.
function crmOverviewColClass() {
  if (FX_REDUCED || crmOverviewPlayed) return "";
  return crmStatsLoaded ? " fx-par" : " fx-par-wait";
}

// A number the count-up animates: starts at 0 and is driven by overview_fx.js, or is final.
function crmFxNum(to, i, prefix = "") {
  if (!crmOverviewPlaying()) return `${prefix}${to.toLocaleString()}`;
  return `<span class="fx-num" data-to="${to}" data-prefix="${prefix}" data-delay="${i * 90}">${prefix}0</span>`;
}

function crmOverviewSummaryHTML() {
  const loading = !crmStatsLoaded;
  const playing = crmOverviewPlaying();
  if (loading) crmOverviewShownAt = crmOverviewShownAt || Date.now();
  return crmOverviewModel().statCards.map((card, i) => `
    <div ${playing ? `class="fx-card" style="--i:${i};` : `style="`}background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:12px 12px 10px;box-shadow:0 8px 18px rgba(15,23,42,0.03);" ${loading ? 'aria-busy="true"' : ""}>
      <div style="display:flex;align-items:center;justify-content:space-between;">
        <div style="font-size:10.5px;color:var(--ink2);font-weight:600;letter-spacing:0.02em;">${esc(card.label)}</div>
        <div style="display:grid;place-items:center;width:24px;height:24px;border-radius:8px;background:${card.bg};color:${card.accent};font-size:13px;line-height:1;flex-shrink:0;">${card.icon}</div>
      </div>
      <div style="margin-top:10px;font-size:22px;line-height:1.1;font-weight:700;color:var(--ink);letter-spacing:-0.04em;">${loading ? `<span class="fx-skel">${card.prefix || ""}00,000</span>` : crmFxNum(card.to, i, card.prefix || "")}</div>
      <div style="margin-top:6px;display:flex;align-items:center;gap:4px;font-size:10.5px;color:${card.trend === "up" ? "var(--good)" : card.trend === "down" ? "var(--bad)" : "var(--ink2)"};font-weight:600;">
        ${card.trend ? `<span style="display:inline-flex;align-items:center;justify-content:center;width:12px;height:12px;border-radius:50%;background:${card.trend === "up" ? "rgba(31,122,77,0.12)" : "var(--bad-soft)"};font-size:8px;${loading ? "visibility:hidden" : ""}">${card.trend === "up" ? "↗" : "↘"}</span>` : ""}
        ${loading ? '<span class="fx-skel sm">↑ 00.0% this month</span>' : esc(card.delta)}
      </div>
    </div>
  `).join("");
}

function crmFunnelHTML() {
  const loading = !crmStatsLoaded;
  const playing = crmOverviewPlaying();
  if (loading) crmOverviewShownAt = crmOverviewShownAt || Date.now();
  const xCenter = 130, bandH = 34, gap = 5, topW = 252, step = 16;   // step: half-width lost per band
  const bands = crmOverviewModel().funnelStages.map((stage, index) => {
    const value = Math.max(stage.value || 0, 0);
    const y = index * (bandH + gap);
    const half = topW / 2 - index * step, halfBot = half - step * bandH / (bandH + gap);
    const pts = [[xCenter - half, y], [xCenter + half, y], [xCenter + halfBot, y + bandH], [xCenter - halfBot, y + bandH]]
      .map(([px, py]) => `${px.toFixed(1)},${py}`).join(" ");
    const attrs = playing ? `class="fx-band" style="--i:${index};--c:${stage.fill}"` : "";
    if (loading) return `
      <g>
        <polygon class="fx-ghost" points="${pts}" stroke="var(--line)" stroke-width="4" stroke-linejoin="round" />
        <text x="${xCenter}" y="${y + 21.5}" text-anchor="middle" fill="var(--ink3)" font-size="12" font-weight="500">${esc(stage.name)}</text>
      </g>`;
    return `
      <g ${attrs}>
        <title>${esc(stage.name)}: ${value.toLocaleString()}</title>
        <polygon points="${pts}" fill="${stage.fill}" stroke="${stage.fill}" stroke-width="4" stroke-linejoin="round" />
        <text x="${xCenter}" y="${y + 21.5}" text-anchor="middle" fill="${stage.ink}" font-size="12" font-weight="500" style="font-variant-numeric:tabular-nums">${esc(stage.name)} (${playing ? `<tspan class="fx-num" data-to="${value}" data-delay="${index * 130 + 250}">0</tspan>` : value.toLocaleString()})</text>
      </g>`;
  }).join("");
  const sweep = `<defs>
      <linearGradient id="fxSweep" gradientUnits="userSpaceOnUse" x1="-260" y1="0" x2="0" y2="0">
        <stop offset="0" stop-color="var(--line)"/><stop offset=".5" stop-color="var(--accent-soft)"/><stop offset="1" stop-color="var(--line)"/>
        <animateTransform attributeName="gradientTransform" type="translate" from="0 0" to="520 0" dur="1.5s" repeatCount="indefinite"/>
      </linearGradient>
    </defs>`;
  return `<svg viewBox="0 -3 260 200" width="100%" style="display:block;max-width:360px;margin:0 auto;height:auto;" preserveAspectRatio="xMidYMin meet" aria-label="Deals pipeline chart" ${loading ? 'aria-busy="true"' : ""} xmlns="http://www.w3.org/2000/svg">
    ${sweep}${bands}
  </svg>`;
}

function renderCrmOverviewHTML() {
  const next14DaysHTML = `
    <section class="ov-card">
      <div class="ov-card-head">
        <span class="ov-title">14 ngày tới</span>
        <span id="crm-upcoming-count" class="ov-badge">${crmUpcoming ? crmUpcoming.length : "..."}</span>
      </div>
      <div id="crm-upcoming" class="ov-list">${crmUpcomingRowsHTML()}</div>
    </section>
  `;
  loadCrmUpcoming();

  // First visit with data: count-up and funnel reveal run once the markup is in the DOM.
  if (crmOverviewPlaying()) setTimeout(fxPlayOverview, 80);


  return `
    <div style="display:grid;grid-template-columns:minmax(220px,5fr) minmax(0,13fr) minmax(280px,6fr);gap:24px; padding:4px 0 0;">
      <div style="grid-column: 1; display:flex; flex-direction:column;">
        <div style="margin: 12px 0 24px;"> 
          <div style="font-size:12px;color:var(--ink2);font-weight:600;letter-spacing:0.06em;text-transform:uppercase;">Welcome back  <span style="font-size:16px;font-weight:700;color:var(--ink);margin-top:2px;">Kane!👋</span></div>
          <div style="font-size:12px;color:#4b5563;margin-top:2px;">Here's what's happening with your business today.</div>
        </div>
        
        <section style="background:transparent;border:none;padding:12px 0;display:flex; flex-direction:column;">
          <div style="font-size:12px;color:var(--ink2);font-weight:700;letter-spacing:0.08em;text-transform:uppercase;margin-bottom:16px;">Summary</div>
          <div id="crm-ov-summary" style="display:grid;grid-template-columns:1fr 1fr;gap:12px;">${crmOverviewSummaryHTML()}</div>
        </section>

        <section style="background:transparent;border:none;padding:12px 0;">
          <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:12px;">
            <div style="font-size:12px;color:var(--ink2);font-weight:700;letter-spacing:0.08em;text-transform:uppercase;">Deals Pipeline</div>
            
          </div>
          <div id="crm-ov-funnel">${crmFunnelHTML()}</div>
          
        </section>
        <section class="lt-card" id="crm-lead-trend">${crmLeadTrendHTML()}</section>
      </div>
      
      <div style="grid-column: 2; display:flex; flex-direction:column; gap:18px;">
        <div style="display:flex; justify-content: center; margin-top: 12px;">
          <div style="display:flex;align-items:center;background:var(--bg);border-radius:8px;padding:4px;gap:4px;">
            ${(typeof VAULT_MODES !== "undefined" ? VAULT_MODES : ["galaxy", "cosmos", "grid", "orbit"]).map(mode => {
              // Active button = the mode the graph is in (or will open in: the saved default),
              // not always Galaxy. setVaultGraphMode restyles these when the mode changes.
              const current = (typeof activeVaultGraph !== "undefined" && activeVaultGraph) ? vaultGraphMode
                : (typeof vaultSettings !== "undefined" ? vaultSettings.defaultMode : "galaxy");
              const on = mode === current;
              return `<button type="button" onclick="setVaultGraphMode('${mode}')" id="btn-graph-mode-${mode}" style="border:none;background:${on ? "var(--panel)" : "transparent"};color:${on ? "var(--ink)" : "var(--ink2)"};border-radius:6px;padding:6px 12px;font-size:11px;font-weight:600;cursor:pointer;${on ? "box-shadow:0 1px 2px rgba(0,0,0,0.05);" : ""}transition:all 0.2s;">${mode[0].toUpperCase() + mode.slice(1)}</button>`;
            }).join("")}
          </div>
        </div>
        ${typeof renderVaultViewHTML === 'function' ? renderVaultViewHTML() : '<div class="card empty">Vault Graph not loaded</div>'}
      </div>

      <div class="ov-col${crmOverviewColClass()}">
        <section class="ov-card ov-tabbed" data-tab="${crmOpsTab()}">
          <div class="ov-card-head">
            <div class="ov-tabs" role="tablist" id="crm-ops-tabs">${crmOpsTabsHTML()}</div>
          </div>
          <div id="crm-overdue" class="ov-for-todo" role="tabpanel">${crmOverdueHTML()}</div>
          <div id="crm-agent-runs" class="ov-for-agents" role="tabpanel">${crmAgentRunsHTML()}</div>
        </section>

        ${next14DaysHTML}
      </div>
    </div>
  `;
}

const VIEWS = {
  crm(d, sub){
    const activeSub = sub || "overview";
    if (activeSub === "overview") {
      setTimeout(() => {
        loadCrmLeadsData();
        if (typeof renderVaultGraphCanvas === "function") renderVaultGraphCanvas();
      }, 50);
      return `<div id="crm-overview-container">${renderCrmOverviewHTML()}</div>`;
    }
    if (activeSub === "workflows") {
      return renderWorkflowManagerHTML();
    }
    if (activeSub === "workflows/new") {
      return renderWorkflowEditorHTML("new", "new");
    }
    if (activeSub.startsWith("workflows/")) {
      const workflowId = activeSub.replace(/^workflows\//, "");
      if (workflowId && workflowId !== "new") return renderWorkflowEditorHTML("edit", workflowId);
    }
    if (activeSub === "knowledge/sequence") return renderWorkflowEditorHTML("new", "new");
    if (activeSub === "youtube") {
      setTimeout(loadYoutubeOverview, 50);
      return `<div id="youtube-social-container">${renderYoutubeHTML()}</div>`;
    }
    if (activeSub === "affiliate") {
      setTimeout(loadAffiliate, 50);   // js/affiliate.js
      return `<div id="affiliate-container">${renderAffiliateHTML()}</div>`;
    }
    if (activeSub === "facebook") {
      setTimeout(loadFacebookPageData, 50);
      return `<div id="facebook-page-container">${renderFacebookPageHTML()}</div>`;
    }
    if (activeSub === "gmail") {
      setTimeout(loadGmailInboxData, 50);
      return `<div id="gmail-inbox-container">${renderGmailInboxHTML()}</div>`;
    }
    if (activeSub === "leads") {
      crmLeadsCountPending = true;
      setTimeout(loadCrmLeadsData, 50);
      return `<div id="crm-leads-container">${renderCrmLeadsHTML()}</div>`;
    }
    if (activeSub === "contacts") {
      setTimeout(loadCrmContacts, 50);   // js/contacts.js
      return `<div id="crm-contacts-container">${renderCrmContactsHTML()}</div>`;
    }
    if (activeSub === "signals") {
      setTimeout(loadRadar, 50);   // js/radar.js
      return `<div id="radar-container">${renderRadarHTML()}</div>`;
    }
    setTimeout(loadSocialScannerData, 50);
    return `<div id="social-scanner-view-container">${renderSocialScannerHTML()}</div>`;
  },
  models(d){
    // Provider card grid (logo / status dot / edit / enable-disable). Editing
    // happens in a modal opened from a card; both live in js/models.js.
    return modelsGrid(d);
  },
  connections(d){
    const items = d.connections || [];
    return items.length ? connectionsGrid(items) : `<div class="card empty">No integrations registered.</div>`;
  },
  // Gateway: ONE unified conversation across every channel (dashboard, telegram,
  // voice, cli) — the same loop + memory answer all of them. Each message is
  // tagged with where it came in, Hermes-style. You type in the dock on the right.
  // Gateway = an INBOX of conversations (like Slack/Intercom): one row per
  // conversation, tagged with its channel(s). Click one to open it in the chat
  // dock (the active thread). No longer a flat stream that duplicates the dock.
  gateway(d){
    const sessions = d.sessions || [];
    let h = `<div class="meta" style="margin-bottom:14px">Every conversation across every channel —
      web, phone (Telegram), voice, terminal — answered by the same brain. Click one to open it in the
      chat dock &rarr;. This is the inbox; the dock is the open thread.</div>`;
    if (!sessions.length)
      return h + `<div class="card empty">no conversations yet — say something in the chat dock &rarr;</div>`;
    h += sessions.map(s => {
      const tags = gwTags(s);
      const on = s.id === SESSION;
      return `<div class="toolcard" style="cursor:pointer${on?';border-color:var(--accent)':''}" onclick="openConversation('${esc(s.id)}')">
        <div class="tn" style="display:flex;justify-content:space-between;align-items:baseline;gap:10px">
          <span>${esc(s.title||s.id)} ${tags}</span>
          <span class="meta" style="font-weight:400;white-space:nowrap">${sessionMeta(s)}</span></div>
        <div class="td">${esc(s.last||"")}</div></div>`;
    }).join("");
    return h;
  },
  overview(d){
    const s = d.stats;
    const u = d.usage || {total_cost:0};
    const tiles = [
        [money(u.total_cost),"spent · all-time","money"],[secs(s.latency_avg),"avg turn",""],
        [s.turns,"turns",""],[s.tool_calls,"tool calls",""],
        [d.facts.length,"facts",""],[d.calendar.length,"events",""],
      ].map(([v,l,c])=>`<div class="tile"><b class="${c}">${v}</b><span>${l}</span></div>`).join("");
    return `<div class="tiles">${tiles}</div>
    <h2>Retrieval gate — the hero decision</h2>${gateSplit(s)}
    <h2 style="margin-top:26px">Architecture — click any box <span class="arch-status"></span></h2>
    ${archSVG(d)}
    <h2>Graph workflows — when a turn needs shape</h2>
    ${graphPanel(d)}
    <h2>Latest turn</h2>${d.turns.length?turnCard(d.turns[0]):'<div class="card empty">no turns yet — talk to Tini first</div>'}`;
  },
  loop(d){
    return d.turns.length ? d.turns.map(turnCard).join("") : `<div class="card empty">no turns yet</div>`;
  },
  // Graph workflows: the loop's sibling. The chart is rendered from the
  // engine's own describe() (served in d.graph.workflows) so it can never
  // show a shape the engine doesn't run. Nothing here is a mode switch —
  // the harness routes every message itself; this tab just tells the story.
  graph(d){
    const g = d.graph || {enabled:false, workflows:[], stats:{quick:0, full:0}};
    let h = `<div class="meta" style="margin-bottom:14px">The loop is one agent turn: the model picks tools until
      it stops. Some work has <b>shape</b> — steps that can run at the same time, and explicit "if this, go
      there" routing. A <b>graph workflow</b> makes that shape first-class: nodes (each does one job) connected
      by edges (what happens next). The loop did not change one line — the <code>full_agent</code> node below
      IS the same loop, running as one step. The harness routes every message itself — and workflows you
      can also call BY NAME from the chat box: type <code>/graphs</code> to see them.</div>`;
    if (!g.enabled)
      h += `<div class="card"><b>Off</b> — every turn currently runs the classic loop.
        <div class="meta" style="margin-top:6px">Switch on <b>graph workflows</b> in
        <a class="reveal" onclick="location.hash='settings'">Behaviour</a>, or set
        <code>TINI_GRAPH_WORKFLOWS=1</code> in <code>.env</code>. Any failure anywhere fails open to the
        plain loop — this can never lose a reply, only save time and tokens.</div></div>`;
    // The two workflows are two different JOBS with different triggers, which is
    // the thing the page has to make obvious — otherwise two stacked charts read
    // like two options you pick between.
    const NOTE = {
      triage: `<b>Runs itself, on every message.</b> Gated by the graph-workflows flag.
        Solid arrows = always, dashed = the router's choice. <code>full_agent</code> is the
        ordinary loop running as one node — a graph does not replace the loop, it arranges calls to it.`,
      gather: `<b>Runs when you start it</b> — <code>make gather</code> or the button below — and
        ignores the flag entirely. The four scans have no dependencies on each other, so the engine
        runs them in ONE WAVE: together, not in turn. It proposes and never acts; the digest lands
        in the outbox for you to read.`,
    };
    (g.workflows || []).forEach(w => {
      if (!w) return;
      h += `<h2>${esc(w.name)} — live topology <span class="arch-status"></span></h2>`;
      const tot = g.stats.quick + g.stats.full;
      const extra = w.name === "triage" && tot
        ? ` · ${g.stats.quick} quick / ${g.stats.full} full so far` : "";
      h += `<div class="card">${graphSVG(w)}
        <div class="meta" style="margin-top:8px">${NOTE[w.name] || ""}${extra} ·
        drawn from the engine's own <code>describe()</code>, so this picture cannot drift from the code</div></div>`;
      if (w.name === "gather") h += graphRunPanel();
    });
    const gturns = (d.turns||[]).filter(t => t.graph && t.graph.route);
    h += `<h2>Graph turns</h2>`;
    h += gturns.length
      ? gturns.slice(0,20).map(t => `<div class="card">
          <div class="u">${esc(t.user_message)}</div>
          <div class="meta" style="margin-top:4px"><span class="badge ${t.graph.route==="quick"?"":"retrieve"}">graph · ${esc(t.graph.route)}</span>
            <span class="meta" style="margin:0">${esc(t.graph.reason||"")}</span></div>
          <div class="r">${renderMarkdown(t.reply||"")}</div></div>`).join("")
      : `<div class="card empty">no graph turns yet — ${g.enabled
          ? 'say "thanks!" in the chat and watch it take the quick door'
          : "switch the flag on first"}</div>`;
    return h;
  },
  subagents(d){ return subagentsView(d); },
  memory(d, sub){
    sub = sub || "overview";
    const tabs = [["overview","Overview"],["semantic","Semantic",d.facts.length],
      ["episodic","Episodic",d.episodes.length],["skills","Skills",d.skills.length],
      ["soul","SOUL"],["consolidation","Consolidation",d.chat_pending],
      ["knowledge","Knowledge"]];
    let h = subtabBar("memory", tabs, sub);
    if (sub==="semantic") return h + memSemantic(d);
    if (sub==="knowledge") {
      setTimeout(loadKnowledgeData, 50);
      return h + `<div id="knowledge-sources-container">${renderKnowledgeHTML()}</div>`;
    }
    if (sub==="episodic") return h + memEpisodic(d);
    if (sub==="skills") return h + memSkills(d);
    if (sub==="soul") return h + memSoul(d);
    if (sub==="consolidation") return h + memConsolidation(d);
    return h + memOverview(d);
  },
  settings(d){
    const st = d.settings || {providers:[]};
    return `<h2>Sidebar sections</h2><div class="card">
      <div class="meta" style="margin-bottom:8px">Bật hoặc tắt hiển thị các nhóm mục trên sidebar bên trái.</div>
      <label class="fld">Hiển thị nhóm System (Overview, Gateway, Loop, Graph, Memory, Tools, Database, Ops)
        <select id="set-show-system" onfocus="markEditing()">
          <option value="1" ${st.show_system ? "selected" : ""}>on — hiển thị (mặc định)</option>
          <option value="" ${!st.show_system ? "selected" : ""}>off — ẩn mục System</option>
        </select>
      </label>
      <label class="fld" style="margin-top:10px">Hiển thị nhóm Arena (Model race, Memory race)
        <select id="set-show-arena" onfocus="markEditing()">
          <option value="1" ${st.show_arena ? "selected" : ""}>on — hiển thị (mặc định)</option>
          <option value="" ${!st.show_arena ? "selected" : ""}>off — ẩn mục Arena</option>
        </select>
      </label>
      <div style="margin-top:12px"><button class="save" onclick="saveSettings()">Save</button>
        <span class="meta" id="set-msg" style="margin-left:10px"></span></div>
    </div>
    <h2>Experimental tools</h2><div class="card">
      <div class="meta" style="margin-bottom:8px">Opt in to local coding delegation for chat.</div>
      <label class="fld">Sub-agent delegation<select id="set-experimental" onfocus="markEditing()">
        <option value="" ${!st.experimental?"selected":""}>off</option>
        <option value="1" ${st.experimental?"selected":""}>on</option>
      </select></label>
      <button class="save" onclick="saveSettings()">Save</button></div>
    <h2>Graph workflows</h2><div class="card">
      <div class="meta" style="margin-bottom:8px">Off by default. When on, <b>every</b> message is triaged
        through a graph first: a small model classifies it while today's calendar loads in parallel — trivial
        messages get a fast small-model reply, real tasks run the exact same loop as a node. This flag governs
        the AUTOMATIC door only — workflows you call by name (<code>/gather</code>) run either way. Any
        failure fails open to the plain loop. Watch it live on the
        <a class="reveal" onclick="location.hash='graph'">Graph</a> tab.</div>
      <label class="fld">Triage-first turns
        <select id="set-graph-workflows" onfocus="markEditing()">
          <option value="" ${!st.graph_workflows?"selected":""}>off — every turn runs the classic loop (default)</option>
          <option value="1" ${st.graph_workflows?"selected":""}>on — triage graph routes each message</option>
        </select></label>
      <div style="margin-top:12px"><button class="save" onclick="saveSettings()">Save &amp; switch</button>
        <span class="meta" style="margin-left:10px">rebuilds the agent in-process — no restart</span></div>
    </div>
    <h2>JEV triage</h2><div class="card">
      <div class="meta" style="margin-bottom:8px">Use TypeSafe JEV to classify new turns before choosing quick or full.
        If JEV is unavailable or returns an invalid answer, the current classifier is used and the fallback is
        recorded on the turn. This can enable the triage graph while Graph workflows remains off.</div>
      <label class="fld">JEV classifier
        <select id="set-jev-enabled" onfocus="markEditing()">
          <option value="" ${!st.jev_enabled?"selected":""}>off — use the current classifier</option>
          <option value="1" ${st.jev_enabled?"selected":""}>on — use JEV for triage</option>
        </select>
      </label>
      <div class="meta" style="margin-top:8px">Saved status: ${st.jev_enabled ? "enabled" : "disabled"}</div>
      <div style="margin-top:12px"><button class="save" onclick="saveSettings()">Save JEV setting</button>
        <span class="meta" id="set-jev-msg" style="margin-left:10px"></span></div>
    </div>`;
  },
  tools(d, sub){
    const t = d.tools || {catalog:[], mcp:{configured:false,servers:[],live:false}, apple_on:false};
    sub = sub || "available";
    const tabs = [["available","Available",t.catalog.length],["results","Results"],
      ["mcp","MCP",t.mcp.servers.length||null],
      ["subagents","Agents",(typeof bgAgents !== "undefined" && bgAgents
        ? (bgAgents.agents || []).filter(a => a.enabled).length : 0) || null],
      ["graph","Graph",(typeof kgProposals !== "undefined" && kgProposals.length) || null]];
    let h = subtabBar("tools", tabs, sub);
    if (sub === "results") return h + toolsResults(d);
    if (sub === "mcp") return h + toolsMCP(t);
    if (sub === "subagents") return h + subagentsView(d);
    if (sub === "graph") return h + kgraphView();   // js/kgraph.js
    // Available: what the agent CAN do (grouped by origin), not just what it did.
    h += `<div class="meta" style="margin-bottom:12px">The capabilities the agent can call this turn.
      A tool is a name + description the model reads, a JSON schema, and a Python function — that's it.
      ${t.apple_on?"":"Apple tools are off (set <code>TINI_APPLE_TOOLS=1</code>). "}Connect more via
      <a class="reveal" onclick="location.hash='tools/mcp'">MCP</a>.</div>`;
    const SRC = [["flagship","Flagship task — scheduling"],["web","Web search"],
      ["self-management","Self-management — it edits its own memory"],
      ["apple","Apple ecosystem"],["mcp","MCP servers"],["other","Other"]];
    SRC.forEach(([key,label]) => {
      const items = t.catalog.filter(c => c.source === key);
      if (!items.length) return;
      h += `<h2>${label}</h2>`;
      h += items.map(c => `<div class="toolcard">
        <div class="tn">${esc(c.name)}<span class="srcpill ${key==="mcp"?"mcp":key==="apple"?"apple":""}">${esc(key)}</span></div>
        <div class="td">${esc(c.description)}</div></div>`).join("");
    });
    // Roadmap: whiteboard boxes not wired in yet — set expectations, don't over-promise.
    if ((t.planned||[]).length){
      h += `<h2>Coming soon <span class="meta" style="font-weight:400">· on the architecture chart, not wired in yet (opt in with <code>TINI_EXPERIMENTAL=1</code>)</span></h2>`;
      h += t.planned.map(p => `<div class="toolcard" style="opacity:.7">
        <div class="tn">${esc(p.name)}<span class="srcpill apple">soon · ${esc(p.box)}</span></div>
        <div class="td">${esc(p.description)}</div></div>`).join("");
    }
    return h;
  },
  database(d, sub){
    // The persistence layer itself — one SQLite file, real tables, FTS5 index.
    // "Data" in the nav (plainer than "state.db"), but we keep saying state.db
    // because that's literally the filename you can open.
    const db = d.db || {tables:[], all_tables:[], fts:[], size:0, path:""};
    const tables = db.tables || [];
    sub = sub || "overview";
    const tabs = [["overview","Overview"],
      ...tables.map(t => [t.name, t.name, t.count]),
      ["query","SQL console"]];
    let h = subtabBar("database", tabs, sub);
    if (sub === "query") return h + dbQueryView();
    if (sub !== "overview"){
      const t = tables.find(x => x.name === sub);
      if (!t) return h + `<div class="card empty">no such table</div>`;
      const notionNote = (t.name === "episodes" && d.episodes_source === "notion")
        ? `<div class="meta" style="margin-bottom:10px">Episodes currently live in Notion — see
            <a class="reveal" onclick="location.hash='memory/episodic'">Memory ▸ Episodic</a>.
            The rows below are the old local copy in state.db.</div>` : "";
      return h + notionNote + `<div class="meta" style="margin-bottom:10px">${DB_DESC[t.name]||""}</div>` + dbTable(t);
    }
    const kb = (db.size/1024).toFixed(1);
    h += `<div class="card" style="border-color:var(--accent);background:var(--accent-soft)">
      <b>Database vs Memory.</b> <span class="r">This is the raw persistence layer — the literal SQLite
      tables. The <a class="reveal" onclick="location.hash='memory'">Memory tab</a> is the friendly
      view of the same rows (facts, episodes, skills, persona). One file, two altitudes. Where Hermes
      uses a <code>MEMORY.md</code> file, Tini uses these queryable tables — and mirrors them to a
      readable <code>MEMORY.md</code> too.</span></div>`;
    h += `<div class="card">
      <div class="u" style="font-family:var(--mono);font-size:12.5px;word-break:break-all">${esc(db.path)}</div>
      <div class="meta">${kb} KB on disk · SQLite + FTS5 · open it yourself: <code>sqlite3 .tini/state.db</code></div>
      <div class="meta" style="margin-top:8px">${reveal("state.db","reveal state.db in Finder")} &nbsp;·&nbsp; ${reveal("","open the .tini folder")}</div></div>`;
    h += `<h2>Tables — click a tab above, or a row here</h2>`;
    h += table(["table","rows","what it holds"], tables.map(t =>
      `<tr><td><a class="reveal" onclick="location.hash='database/${esc(t.name)}'"><code>${esc(t.name)}</code></a></td>
        <td class="meta">${t.count}</td><td class="meta">${DB_DESC[t.name]||""}</td></tr>`));
    h += `<h2>FTS5 — the keyword index</h2><div class="card">The <code>*_fts</code> virtual tables (and their
      <code>*_fts_data</code>/<code>*_fts_idx</code> shadows) make memory searchable by keyword — no embeddings,
      no vector DB. This is the "keyword top-k" the retrieval gate queries.
      <div class="meta" style="margin-top:8px">all ${db.all_tables.length} tables: ${db.all_tables.map(t=>`<code>${esc(t)}</code>`).join(" ")}</div></div>`;
    return h;
  },
  ops(d, sub){
    const tab = ["evals", "live", "feedback", "harness"].includes(sub) ? sub : "live";
    let h = subtabBar("ops", [
      ["evals", "Offline evals"],
      ["live", "Live turn data"],
      ["feedback", "User feedback"],
      ["harness", "Harness version"],
    ], tab);

    if (tab === "feedback") return h + renderFeedbackView(d);
    if (tab === "harness") return h + renderHarnessVersionView(d);

    const s = d.stats;
    const performance = d.performance || {};
    const u = d.usage || {calls:0,total_in:0,total_out:0,total_cost:0,by_day:[],by_provider:[]};
    if (tab === "evals") {
      const evals = performance.evals || {};
      h += `<div class="card" style="border-color:var(--accent);background:var(--accent-soft)">
        <b>Offline release checks</b><div class="r" style="margin-top:4px">Run <code>make gate</code> before release. Deterministic evals protect exact behaviour; LLM-as-judge evaluates answer quality when an API key is configured.</div>
      </div>`;
      h += `<h2>Release gate <span class="meta" style="font-weight:400">· the ship/no-ship check</span></h2>`;
      h += `<div class="tiles">${[
        metricTile(`${evals.gate_pass_rate||0}%`, "gate pass rate", "Tỷ lệ các lần make gate được mở: deterministic pass và judge không fail. Dùng để phát hiện regression giữa các lần release."),
        metricTile(evals.gate_runs||0, "recorded gate runs", "Số lần release gate đã được ghi trong eval history. Dùng để đánh giá độ bao phủ kiểm tra trước release."),
        metricTile(evals.dataset_cases||0, "regression cases", "Kiểm tra tính thoái hóa, số case trong evals/dataset.jsonl, gồm các lỗi đã được chuyển thành bài kiểm tra. Dùng để theo dõi độ lớn regression suite."),
        metricTile("—", "judge score trend", "Điểm rubric theo từng lần chạy chưa được lưu trong eval_runs.jsonl. Cần persist score chi tiết để theo dõi chất lượng judge qua thời gian."),
      ].join("")}</div>`;
      h += d.eval_report ? `<div class="card">
          <span class="pill ${d.eval_report.deterministic}">deterministic · ${d.eval_report.deterministic}</span>
          <span class="pill ${d.eval_report.judge==="pass"?"pass":d.eval_report.judge==="fail"?"fail":"skip"}" style="margin-left:8px">llm-judge · ${d.eval_report.judge}</span>
          <div class="meta">last run ${esc(d.eval_report.ran_at)} — re-run with <code>make gate</code></div></div>`
        : `<div class="card empty">never run yet — run <code>make gate</code> to populate this</div>`;
      if ((d.eval_history||[]).length){
        const cnt = suite => suite ? `${suite.passed||0} pass · ${suite.failed||0} fail` : "—";
        h += `<h2>Eval history</h2>`;
        h += table([
          "when",
          `deterministic ${metricHelp("Kiểm tra hành vi có đáp án rõ ràng: tool, state và routing phải đúng. Kết quả là pass/fail và không nhờ LLM chấm.")}`,
          `llm-judge ${metricHelp("LLM chấm chất lượng câu trả lời theo rubric và ngưỡng điểm.Hallucination, Tone & Style, Irrelevance. Kết quả fail nghĩa là chất lượng không đạt threshold; not run/skipped thường là chưa có API key.")}`,
          "counts",
        ], d.eval_history.map(r =>
          `<tr><td class="meta">${esc((r.ran_at||"").replace("T"," ").slice(0,19))}</td>
           <td><span class="pill ${r.deterministic}">${esc(r.deterministic)}</span></td>
           <td><span class="pill ${r.judge==="pass"?"pass":r.judge==="fail"?"fail":"skip"}">${esc(r.judge)}</span></td>
           <td class="meta">det ${cnt(r.suites&&r.suites.deterministic)} · judge ${cnt(r.suites&&r.suites.judge)}</td></tr>`));
      }
      return h;
    }

    const live = performance.live || {};
    h += `<div class="tiles">${[
      metricTile("—", "task success", "Chưa có outcome chuẩn theo loại task, nên harness không thể khẳng định task thành công. Cần instrument success/failure cho calendar, search và các tool khác trước khi dùng KPI này."),
      metricTile(`${live.turn_completion_rate||0}%`, "turn completion", "Tỷ lệ turn có turn_end trace; đo harness có chạy xong hay bị treo, không khẳng định task đã đúng."),
      metricTile(`${live.tool_success_rate||0}%`, "tool success", "Tỷ lệ tool call không trả trạng thái error. Dùng cùng error breakdown để ưu tiên sửa integration không ổn định."),
      metricTile(secs(live.latency_p50||0), "p50 turn latency", "Median thời gian của các turn đã có trace. Một nửa turn nhanh hơn giá trị này; dùng làm trải nghiệm điển hình."),
      metricTile(secs(live.latency_p95||0), "p95 turn latency", "95% turn hoàn thành không chậm hơn mức này. Dùng làm SLO và phát hiện tail latency."),
      metricTile(money(live.cost_per_turn||0), "cost / turn", "Tổng chi phí LLM ước tính chia cho các turn quan sát được. Dùng để so sánh model hoặc cấu hình.", "tile", "money"),
      metricTile(money(live.cost_per_completed_turn||0), "cost / completed turn", "Tổng chi phí chia cho turn đã hoàn tất. Dùng để thấy chi phí của retry hoặc hang, nhưng chưa phải cost per successful task.", "tile", "money"),
      metricTile(`${live.retrieval_rate||0}%`, "retrieval rate", "Tỷ lệ retrieval gate chọn retrieve trong các quyết định đã ghi. Dùng để phát hiện thay đổi hành vi memory; không đo retrieval có hữu ích hay không."),
      metricTile("—", "retrieval usefulness", "Chưa có nhãn hoặc judge per-turn cho context memory có giúp câu trả lời không. Dùng offline retrieval eval để đánh giá chỉ số này trước."),
      metricTile(s.tool_errors, "tool errors", "Số tool call trả lỗi trong trace. Xem bảng breakdown bên dưới để biết tool nào gây lỗi."),
    ].join("")}</div>`;

    h += `<h2>Spend <span class="meta" style="font-weight:400">· permanent ledger — survives a demo reset</span></h2>`;
    h += `<div class="card"><span class="r">Every LLM call's tokens are logged to
      <code>.tini/usage.jsonl</code> (append-only, never wiped). Dollar cost is estimated from tokens
      × current pricing — the tokens are the ground truth. ${reveal("usage.jsonl","open usage.jsonl")}</span></div>`;
    if ((u.by_provider||[]).length){
      h += table(["provider","LLM calls","tokens in","tokens out","cost (est)"], u.by_provider.map(p =>
        `<tr><td><code>${esc(p.provider)}</code></td><td class="meta">${p.calls}</td>
          <td class="meta">${p.in.toLocaleString()}</td><td class="meta">${p.out.toLocaleString()}</td>
          <td class="meta">${money(p.cost)}</td></tr>`));
    }
    if ((u.by_day||[]).length){
      h += `<h2>Spend per day</h2>`;
      h += table(["day","LLM calls","tokens in","tokens out","cost (est)"], u.by_day.map(r =>
        `<tr><td class="meta">${esc(r.date)}</td><td class="meta">${r.calls}</td>
          <td class="meta">${r.in.toLocaleString()}</td><td class="meta">${r.out.toLocaleString()}</td>
          <td class="meta">${money(r.cost)}</td></tr>`));
    }

    h += `<h2>Retrieval gate — which turns used memory</h2>${gateSplit(s)}`;
    const decided = d.turns.filter(t => t.gate);
    if (decided.length){
      h += `<div class="meta" style="margin:8px 0">The actual decisions (what was skipped vs retrieved), most recent first:</div>`;
      h += table(["turn","decision","why"], decided.slice(0,10).map(t =>
        `<tr><td>${esc((t.user_message||"").slice(0,44))} </td>
          <td><span class="pill ${t.gate.decision==="skip"?"skip":"pass"}">${esc(t.gate.decision)}</span></td>
          <td class="meta">${esc(t.gate.reason||"")}</td></tr>`));
    }

    const toolErrors = Object.entries(live.tool_error_breakdown || {});
    h += `<h2>Tool errors by integration ${metricHelp("Phân rã tool error theo tên tool. Dùng để xác định integration cần retry, validation hoặc sửa quyền truy cập.")}</h2>`;
    h += toolErrors.length ? table(["tool", "errors"], toolErrors.map(([tool, count]) =>
      `<tr><td><code>${esc(tool)}</code></td><td class="meta">${count}</td></tr>`))
      : `<div class="card empty">no tool errors in observed turns</div>`;

    h += `<h2>Slowest turns</h2>`;
    const slow = [...d.turns].filter(t=>t.latency_ms!=null).sort((a,b)=>b.latency_ms-a.latency_ms).slice(0,6);
    h += table(["turn","latency","cost","tools"], slow.map(t =>
      `<tr><td>${esc((t.user_message||"").slice(0,48))}</td><td class="meta">${secs(t.latency_ms)}</td><td class="meta">${money(t.cost||0)}</td><td class="meta">${(t.tools||[]).map(x=>x.tool).join(", ")||"—"}</td></tr>`));

    h += `<h2>Tracing <span class="meta" style="font-weight:400">· every turn as JSONL, always on</span></h2>`;
    if ((d.trace_errors||[]).length){
      h += d.trace_errors.map(e => `<div class="card"><span class="pill fail">trace encoding error</span>
        <div class="meta" style="margin-top:8px"><code>${esc(e.file)}</code> — ${esc(e.error)}</div></div>`).join("");
    }
    h += `<div class="card"><span class="r">${s.trace_files} trace file(s) in <code>traces/</code>${
      d.trace_file?` (newest: <code>${esc(d.trace_file)}</code>)`:""}. ${reveal("traces","open the traces folder")}.
      A trace is just "what happened, in order" — here are the most recent lines:</span></div>`;
    const traceRows = d.trace_tail||[];
    const tracePages = Math.max(1, Math.ceil(traceRows.length / TRACE_PAGE_SIZE));
    tracePage = Math.min(Math.max(tracePage, 1), tracePages);
    const traceStart = (tracePage - 1) * TRACE_PAGE_SIZE;
    const visibleTraceRows = traceRows.slice(traceStart, traceStart + TRACE_PAGE_SIZE);
    h += traceRows.length ? table(["event","detail","usage","when"], visibleTraceRows.map(e => {
      const usage = e.provider && e.usage
        ? `${e.provider}${e.model?` · ${e.model}`:""} · ${e.usage.in||0} in / ${e.usage.out||0} out`
        : "";
      return `<tr><td><code>${esc(e.type)}</code></td><td class="meta">${esc(String(e.detail).slice(0,60))}</td>
         <td class="meta">${esc(usage)}</td>
          <td class="meta">${esc((e.ts||"").replace("T"," ").slice(0,19))}</td></tr>`;
    })) + tracePageNav(traceRows.length, tracePage, tracePages)
      : `<div class="card empty">no trace lines yet — talk to Tini</div>`;
    h += `<div class="meta" style="margin-top:8px">Span waterfalls: <code>make trace</code> + <code>OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4317</code>.</div>`;

    if (d.wake_scans.length){
      h += `<h2>Voice — wake near-misses</h2>`;
      h += table(["heard","when"], d.wake_scans.map(w =>
        `<tr><td>${esc(w.heard)}</td><td class="meta">${esc((w.ts||"").replace("T"," ").slice(0,19))}</td></tr>`));
    }
    return h;
  },
};
