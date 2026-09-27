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
  const icons = {
    facebook: "users",
    linkedin: "briefcase-business",
    threads: "at-sign",
    google_maps: "map-pin",
    tiktok: "music-2",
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

async function triggerSocialScan(channelId, btnEl) {
  if (btnEl) {
    btnEl.disabled = true;
    btnEl.innerHTML = `${icon("scan-line")} Quét...`;
  }
  try {
    const res = await fetch("/api/social-leads/scan-now", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ channel_id: channelId })
    });
    const result = await res.json();
    if (result.status === "success") {
      alert(`Quét thành công! Tìm thấy ${result.leads_found} lead mới cho kênh ${channelId.toUpperCase()}`);
      await loadSocialScannerData();
    } else if (result.status === "partial") {
      alert(`Quét một phần: ${result.leads_found} lead đã xác minh. ${result.error || "Một số nguồn không đọc được."}`);
      await loadSocialScannerData();
    } else {
      alert("Có lỗi xảy ra: " + (result.error || "Không thể quét"));
    }
  } catch(e) {
    alert("Lỗi kết nối server: " + e);
  } finally {
    if (btnEl) {
      btnEl.disabled = false;
      btnEl.innerHTML = `${icon("scan-line")} Quét ngay`;
    }
  }
}

let facebookPageData = {channel: null, leads: [], loading: false};

async function loadFacebookPageData() {
  try {
    const [channelsResponse, leadsResponse] = await Promise.all([
      fetch("/api/social-leads/channels"),
      fetch("/api/social-leads/leads?channel_id=facebook"),
    ]);
    const channels = await channelsResponse.json();
    const leads = await leadsResponse.json();
    facebookPageData.channel = (channels.channels || []).find(channel => channel.id === "facebook") || null;
    facebookPageData.leads = leads.leads || [];
    const container = document.getElementById("facebook-page-container");
    if (container) container.innerHTML = renderFacebookPageHTML();
  } catch (error) {
    console.error("Failed to load Facebook Group page:", error);
  }
}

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

async function triggerFacebookGroupScan() {
  const result = await (await fetch("/api/social-leads/scan-now", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({channel_id: "facebook"}),
  })).json();
  if (result.status !== "success" && result.status !== "partial") {
    alert(result.error || "Facebook Group scan failed");
    return;
  }
  alert(`${result.status === "partial" ? "Quét một phần" : "Quét thành công"}: ${result.leads_found} comment mới`);
  await loadFacebookPageData();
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

  const cardsHtml = socialChannelsData.map(ch => {
  
    
    // Segments tags
    const segs = ch.segments || [];
    const maxVisible = 3;
    const visibleSegs = segs.slice(0, maxVisible);
    const overflowCount = segs.length - maxVisible;
    
    const tagsHtml = visibleSegs.map(s => `<span class="social-tag-chip">${icon("folder")} ${esc(s.name)}</span>`).join("") +
      (overflowCount > 0 ? `<span class="social-tag-more">+${overflowCount}</span>` : "");

    // Activity distribution bars (24 hours)
    const act = ch.hourly_activity || [];
    const maxAct = Math.max(...act, 1);
    const barsHtml = act.map(v => {
      const hPct = Math.round((v / maxAct) * 100);
      return `<div class="social-bar-col" style="height:${Math.max(10, hPct)}%" title="${v} leads"></div>`;
    }).join("");

    const channelDescription = ch.id === "threads"
      ? "Chỉ lưu bài Threads có URL, ID và nội dung quan sát được; không dùng dữ liệu mẫu."
      : ch.description;

    return `
      <div class="social-card">
        <div class="social-card-head">
          <div class="social-brand-info">
            <div class="social-icon-box">${socialChannelIcon(ch.id)}</div>
            <div class="social-title-area">
              <h3>${esc(ch.name)}</h3>
            </div>
          </div>
          
        </div>
        
        <div class="social-desc">${esc(channelDescription)}</div>

        <div class="social-metrics-row">
          <div>
            <div class="social-metric-big">
              ${formatNum(ch.total_leads)}
              <span class="social-growth-badge">${icon("trending-up")} +${ch.growth_7d_percent}%</span>
            </div>
            <div class="social-sub-metric">tổng lead · +${formatNum(ch.leads_added_7d)} trong 7 ngày qua</div>
          </div>
          
          <div class="social-chart-container">
            <div class="social-bars">${barsHtml}</div>
            <div class="social-chart-label">giờ đăng bài (14d)</div>
          </div>
        </div>

        <div class="social-tags-wrap">${tagsHtml}</div>

        <div class="social-card-actions">
          <button class="btn-scan-primary" onclick="triggerSocialScan('${ch.id}', this)">${icon("scan-line")} Quét ngay</button>
          <button class="btn-scan-secondary" onclick="openChannelConfigModal('${ch.id}')">⚙️ Cấu hình</button>
        </div>

        <div class="social-card-footer">
          <span>Cập nhật: ${esc(relativeTime(ch.last_scanned_at))}</span>
        </div>

      </div>
    `;
  }).join("");

  // Filter leads
  let filteredLeads = socialLeadsData;
  if (socialIntentFilter !== "all") {
    filteredLeads = filteredLeads.filter(l => (l.intent_level || "").toUpperCase() === socialIntentFilter.toUpperCase());
  }

  

  return `
    <div class="social-card-grid">${cardsHtml}</div>
  `;
}

let crmLeadStatsData = { total: 0, new: 0, contacted: 0, responded: 0, won: 0 };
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

async function loadCrmLeadsData() {
  try {
    const sres = await fetch("/api/crm/leads/stats");
    const sdata = await sres.json();
    if (sdata) crmLeadStatsData = sdata;

    const lres = await fetch("/api/social-leads/leads?limit=100");
    const ldata = await lres.json();
    if (ldata.leads) crmLeadsList = ldata.leads;

    const container = document.getElementById("crm-leads-container");
    if (container) container.innerHTML = renderCrmLeadsHTML();
    
    // Do not wipe crm-overview-container here, as it contains the live Vault Graph
  } catch(e) {
    console.error("Failed to load CRM leads data:", e);
  }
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

let signalOverviewData = null;
let signalLoading = false;
let signalRunMessage = "";
let signalIntentFilter = "all";
let signalTrendFilter = "all";
let signalSort = "opportunity_score";
let signalSelectedCluster = null;
let signalPollTimer = null;
let signalMode = "research";
let signalSources = ["youtube"];

function formatNum(value) {
  return String(value == null ? 0 : value).replace(/\B(?=(\d{3})+(?!\d))/g, " ");
}

function signalStatusLabel(status) {
  const labels = {queued: "Queued", running: "Running", completed: "Completed", partial: "Partial", failed: "Failed"};
  return labels[String(status || "").toLowerCase()] || "No run";
}

function signalRunIsStale(run) {
  if (!run || !run.updated_at) return false;
  const updated = new Date(String(run.updated_at).replace(" ", "T"));
  return !Number.isNaN(updated.getTime()) && Date.now() - updated.getTime() > 24 * 60 * 60 * 1000;
}

function filteredSignalOpportunities(opportunities) {
  let filtered = (opportunities || []).filter(item => {
    const intent = Number(item.intent_score || 0);
    const trend = String(item.trend_state || "").toLowerCase();
    const intentOk = signalIntentFilter === "all" || (signalIntentFilter === "high" ? intent >= 70 : signalIntentFilter === "medium" ? intent >= 40 && intent < 70 : intent < 40);
    return intentOk && (signalTrendFilter === "all" || trend === signalTrendFilter);
  });
  filtered.sort((left, right) => Number(right[signalSort] || 0) - Number(left[signalSort] || 0));
  return filtered;
}

function signalFiltersHTML() {
  return `<div class="signal-filters"><label class="fld">Intent<select onchange="signalIntentFilter=this.value;refreshSignalView()"><option value="all" ${signalIntentFilter === "all" ? "selected" : ""}>All intent</option><option value="high" ${signalIntentFilter === "high" ? "selected" : ""}>High</option><option value="medium" ${signalIntentFilter === "medium" ? "selected" : ""}>Medium</option><option value="low" ${signalIntentFilter === "low" ? "selected" : ""}>Low</option></select></label><label class="fld">Trend<select onchange="signalTrendFilter=this.value;refreshSignalView()"><option value="all" ${signalTrendFilter === "all" ? "selected" : ""}>All trend</option><option value="rising" ${signalTrendFilter === "rising" ? "selected" : ""}>Rising</option><option value="emerging" ${signalTrendFilter === "emerging" ? "selected" : ""}>Emerging</option><option value="stable" ${signalTrendFilter === "stable" ? "selected" : ""}>Stable</option><option value="declining" ${signalTrendFilter === "declining" ? "selected" : ""}>Declining</option></select></label><label class="fld">Sort<select onchange="signalSort=this.value;refreshSignalView()"><option value="opportunity_score" ${signalSort === "opportunity_score" ? "selected" : ""}>Opportunity</option><option value="confidence" ${signalSort === "confidence" ? "selected" : ""}>Confidence</option><option value="intent_score" ${signalSort === "intent_score" ? "selected" : ""}>Intent</option><option value="trend_score" ${signalSort === "trend_score" ? "selected" : ""}>Trend</option></select></label><button class="save ghost" type="button" onclick="signalIntentFilter='all';signalTrendFilter='all';refreshSignalView()">Reset</button></div>`;
}

function refreshSignalView() {
  const target = document.getElementById("signal-intelligence-container");
  if (target) {
    target.innerHTML = renderSignalIntelligenceHTML();
    upgradeSignalControls();
  }
}

function upgradeSignalControls() {
  const form = document.querySelector(".signal-run-form");
  if (!form) return;
  const tabs = form.closest(".signal-page")?.querySelector(".signal-mode-toggle");
  if (tabs) {
    tabs.className = "subtabs signal-mode-tabs";
    tabs.setAttribute("role", "tablist");
    tabs.querySelectorAll("button").forEach(button => {
      button.className = `subtab ${button.classList.contains("selected") ? "on" : ""}`;
      button.setAttribute("role", "tab");
      button.setAttribute("aria-selected", button.classList.contains("on") ? "true" : "false");
    });
  }
  document.getElementById("signal-region")?.remove();
  const sourceInput = document.getElementById("signal-sources");
  if (!sourceInput) return;
  if (sourceInput.tagName === "SELECT" && document.getElementById("signal-source-dropdown")) return;
  if (sourceInput.tagName === "SELECT") {
    signalSources = Array.from(sourceInput.selectedOptions).map(option => option.value);
    sourceInput.style.display = "none";
  } else {
    sourceInput.remove();
  }
  const select = sourceInput.tagName === "SELECT" ? sourceInput : document.createElement("select");
  select.id = "signal-sources";
  select.multiple = true;
  select.innerHTML = "";
  [["youtube", "YouTube"], ["youtube_trending", "YouTube Trending"], ["reddit", "Reddit"], ["trends", "Google Trends"], ["pinterest_trends", "Pinterest Trends"], ["exploding_topics", "Exploding Topics"], ["google_discover", "Google Discover"], ["facebook", "Facebook"], ["tiktok", "TikTok"], ["web", "Web"]].forEach(([value, label]) => {
    const option = new Option(label, value, false, signalSources.includes(value));
    select.add(option);
  });
  select.style.display = "none";
  select.onchange = () => { signalSources = Array.from(select.selectedOptions).map(option => option.value); updateSignalSourceDropdown(); };
  form.appendChild(select);
  const dropdown = document.createElement("div");
  dropdown.id = "signal-source-dropdown";
  dropdown.className = "signal-source-dropdown";
  dropdown.innerHTML = `<button type="button" class="signal-source-trigger" aria-expanded="false" onclick="toggleSignalSourceDropdown(event)"><span class="signal-source-label">Sources</span><span id="signal-source-chips" class="signal-source-chips"></span></button><div class="signal-source-menu" role="group" aria-label="Sources"></div>`;
  const submit = form.querySelector("button[type=submit]");
  const controls = submit?.parentElement || form;
  controls.insertBefore(dropdown, submit);
  updateSignalSourceDropdown();
}

function updateSignalSourceDropdown() {
  const select = document.getElementById("signal-sources");
  const menu = document.querySelector(".signal-source-menu");
  const chips = document.getElementById("signal-source-chips");
  if (!select || !menu || !chips) return;
  const selected = new Set(signalSources);
  const selectedOptions = Array.from(select.options).filter(option => selected.has(option.value));
  chips.innerHTML = selectedOptions.length
    ? selectedOptions.map(option => `<span class="signal-source-chip">${esc(option.textContent)}</span>`).join("")
    : `<span class="signal-source-placeholder">Select sources</span>`;
  menu.innerHTML = Array.from(select.options).map(option => `<label><input type="checkbox" value="${esc(option.value)}" ${selected.has(option.value) ? "checked" : ""} onchange="setSignalSource('${esc(option.value)}', this.checked)">${esc(option.textContent)}</label>`).join("");
}

function setSignalSource(source, enabled) {
  signalSources = enabled ? [...new Set([...signalSources, source])] : signalSources.filter(value => value !== source);
  const select = document.getElementById("signal-sources");
  if (select) Array.from(select.options).forEach(option => { option.selected = signalSources.includes(option.value); });
  updateSignalSourceDropdown();
}

function toggleSignalSourceDropdown(event) {
  event?.stopPropagation();
  const dropdown = document.getElementById("signal-source-dropdown");
  if (!dropdown) return;
  const open = dropdown.classList.toggle("open");
  dropdown.querySelector(".signal-source-trigger")?.setAttribute("aria-expanded", open ? "true" : "false");
}

if (typeof window !== "undefined" && !window._signalDropdownListenerAttached) {
  window._signalDropdownListenerAttached = true;
  document.addEventListener("click", event => {
    if (!event.target.closest("#signal-source-dropdown")) document.getElementById("signal-source-dropdown")?.classList.remove("open");
  });
}

function toggleSignalMode(mode) {
  signalMode = mode;
  const form = document.querySelector(".signal-run-form");
  if (form) form.dataset.mode = mode;
  const query = document.getElementById("signal-query");
  if (query) {
    if (mode === "discover") query.value = "";
    query.required = mode === "research";
    query.style.display = mode === "discover" ? "none" : "";
  }
  const label = document.getElementById("signal-mode-label");
  if (label) label.textContent = mode === "discover" ? "Discover emerging opportunities" : "Research a specific topic";
  document.querySelectorAll(".signal-mode-toggle button, .signal-mode-tabs button").forEach(button => {
    const active = button.textContent.includes("Discover") === (mode === "discover");
    button.classList.toggle("on", active);
    button.classList.toggle("selected", active);
    button.setAttribute("aria-selected", active ? "true" : "false");
  });
  const submit = document.querySelector(".signal-run-form button[type=submit]");
  if (submit) submit.textContent = mode === "discover" ? "Discover opportunities" : "Start research";
}

function renderSignalIntelligenceHTML() {
  const data = signalOverviewData;
  if (signalLoading && !data) return `<section class="card"><div class="meta">Loading Signal Intelligence...</div></section>`;
  const run = data && data.run;
  const metrics = (data && data.metrics) || {signals: 0, clusters: 0, high_intent: 0, opportunities: 0};
  const allOpportunities = (data && data.opportunities) || [];
  const opportunities = filteredSignalOpportunities(allOpportunities);
  const sourceResults = (run && run.source_results) || [];
  const stale = signalRunIsStale(run);
  const status = run ? String(run.status || "").toLowerCase() : "empty";
  const metricDefinitions = {
    "Raw signals": "Tổng số quan sát thô đã thu thập từ các nguồn trong research run hiện tại. Một quan sát có thể vẫn chưa trở thành nhu cầu riêng.",
    "Demand clusters": "Số nhóm nhu cầu sau khi các tín hiệu trùng hoặc cùng ngữ nghĩa được gom lại.",
    "High intent": "Số quan sát có intent Evaluation hoặc Purchase, tức đã ở gần bước chọn hoặc mua sản phẩm.",
    "Opportunities": "Số cơ hội được tạo từ demand cluster và có thể giải thích bằng demand, intent, trend, monetization và confidence."
  };
  const metricCards = [["Raw signals", metrics.signals], ["Demand clusters", metrics.clusters], ["High intent", metrics.high_intent], ["Opportunities", metrics.opportunities]]
    .map(([label, value]) => `<article class="card"><div class="meta">${label}<button class="metric-help" type="button" aria-label="Explain ${label}" data-tooltip="${esc(metricDefinitions[label])}">i</button></div><strong style="font-size:24px">${formatNum(value)}</strong></article>`).join("");
  const sourceHtml = sourceResults.length
    ? `<div class="signal-source-list">${sourceResults.map(source => `<span class="pill ${source.status === "unavailable" ? "warn" : ""}">${esc(source.source)} · ${esc(source.status)}${source.count ? ` · ${formatNum(source.count)}` : ""}</span>`).join("")}</div>`
    : `<div class="meta">No source coverage recorded yet.</div>`;
  const opportunityHtml = opportunities.length
    ? opportunities.map(item => `<article class="card signal-opportunity"><div class="signal-opportunity-head"><div><div class="meta">${esc(item.category || "Uncategorized")} · ${esc(item.audience || "Audience not identified")}</div><h3>${esc(item.topic || "Untitled opportunity")}</h3></div><strong>${formatNum(item.opportunity_score || 0)}</strong></div><p>${esc(item.action_rationale || item.confidence_rationale || "Evidence is still being analyzed.")}</p><div class="signal-tags"><span class="pill">Intent ${formatNum(item.intent_score || 0)}</span><span class="pill">Trend ${esc(item.trend_state || "Unknown")}</span><span class="pill">Confidence ${formatNum(item.opportunity_confidence || item.confidence || 0)}%</span></div><div class="meta">Next action: ${esc(item.recommended_action || "Inspect evidence")}</div><button class="save ghost" type="button" onclick="openSignalCluster('${esc(item.cluster_id || item.id)}')">Inspect cluster</button></article>`).join("")
    : `<div class="card empty"><h3>${run ? (allOpportunities.length ? "No opportunities match these filters" : "No qualifying opportunities yet") : "No research runs yet"}</h3><p>Start with a focused topic. Results will show only evidence-backed opportunities.</p></div>`;
  const notice = signalRunMessage ? `<div class="signal-notice" role="status">${esc(signalRunMessage)}</div>` : "";
  const stateNotice = run && (status === "partial" || status === "failed" || stale) ? `<div class="signal-notice" role="status">${stale ? "This run is stale. " : ""}${status === "partial" ? "Some sources were unavailable; successful evidence is preserved." : status === "failed" ? "This run failed before complete coverage." : "Review the run before treating it as current."}</div>` : "";
  const selectedOpportunity = signalSelectedCluster && (signalSelectedCluster.opportunities || [])[0];
  const evidenceHtml = (signalSelectedCluster && signalSelectedCluster.evidence || []).length ? signalSelectedCluster.evidence.map(item => `<article class="signal-evidence"><div class="meta">${esc(item.source)} · ${esc(item.published_at || item.collected_at || "unknown date")}</div><p>${item.access_state === "available" ? esc(item.excerpt || "No excerpt") : "Source content is unavailable; provenance retained."}</p><div class="meta">${esc(item.relationship || "Supporting evidence")}</div></article>`).join("") : `<div class="meta">No evidence records are available for this cluster yet.</div>`;
  const productsHtml = (signalSelectedCluster && signalSelectedCluster.product_matches || []).length ? signalSelectedCluster.product_matches.map(item => `<div class="signal-product"><strong>${esc(item.product_name)}</strong><span class="pill">${esc(item.verification_state)}</span><div class="meta">${esc(item.match_rationale || "No match rationale")}</div></div>`).join("") : `<div class="meta">No product matches have been verified.</div>`;
  const detail = signalSelectedCluster ? `<section class="card signal-detail"><button class="save ghost" type="button" onclick="signalSelectedCluster=null;refreshSignalView()">Back to opportunities</button><h2>${esc(signalSelectedCluster.topic || "Cluster")}</h2><div class="signal-tags"><span class="pill">WHAT</span><span class="pill">${esc(signalSelectedCluster.what_summary || "Not yet identified")}</span><span class="pill">WHY</span><span class="pill">${esc(signalSelectedCluster.why_summary || "Not yet identified")}</span></div><h3>BUY</h3><div class="signal-tags">${Object.entries(signalSelectedCluster.intent_breakdown || {}).map(([key, value]) => `<span class="pill">${esc(key)} ${formatNum(value)}</span>`).join("")}</div><h3>WHEN</h3><p class="meta">${esc(signalSelectedCluster.trend_state || "Unknown")} · ${esc(signalSelectedCluster.trend_window || "No time window")}</p><h3>ACTION</h3><p>${esc(signalSelectedCluster.confidence_rationale || "No rationale available")}</p><div class="signal-evidence-list"><h3>Evidence</h3>${evidenceHtml}</div><div class="signal-products"><h3>Product matches</h3>${productsHtml}</div>${selectedOpportunity ? `<div class="signal-action-row"><button class="save" type="button" onclick="saveSignalContent('${esc(selectedOpportunity.id)}','${esc(signalSelectedCluster.id)}')">Save content brief</button><button class="save ghost" type="button" onclick="handoffSignalOpportunity('${esc(selectedOpportunity.id)}')">Send to lead</button></div>` : ""}</section>` : "";
  return `<div class="signal-page"><header class="page-section-head"><div class="signal-mode-toggle"><button class="save ghost ${signalMode === "research" ? "selected" : ""}" type="button" onclick="toggleSignalMode('research')">Research a topic</button><button class="save ghost ${signalMode === "discover" ? "selected" : ""}" type="button" onclick="toggleSignalMode('discover')">Discover opportunities</button></div><form class="signal-run-form" data-mode="${signalMode}" onsubmit="startSignalResearch(event)"><div style="display: flex; gap:8px; margin-top:16px"><span id="signal-mode-label" class="meta">${signalMode === "discover" ? "Discover emerging opportunities" : "Research a specific topic"}</span><input id="signal-query" ${signalMode === "research" ? "required" : ""} minlength="2" maxlength="200" placeholder="AI tools for freelancers" style="display:${signalMode === "discover" ? "none" : ""}"><input id="signal-category" placeholder="Category, e.g. SaaS"><input id="signal-sources" value="youtube" aria-label="Sources" placeholder="Sources: reddit, youtube"><button class="save" type="submit">${signalMode === "discover" ? "Discover opportunities" : "Start research"}</button></div></form></header>${notice}${stateNotice}<div class="signal-metric-grid">${metricCards}</div><section class="card signal-run-summary"><div class="signal-summary-head"><div><h2>${run ? esc(run.query || (run.mode === "discover" ? "Emerging opportunities" : "Research run")) : "Start your first research run"}</h2><div class="meta">${run ? `${esc(run.mode || "research")} · ${signalStatusLabel(run.status)} · updated ${esc(run.updated_at || "unknown")}` : "Choose Research or Discover mode"}</div></div>${run ? `<span class="pill">${esc(signalStatusLabel(run.status))}</span>` : ""}</div>${sourceHtml}</section><section><div class="section-head"><div><h2>Ranked opportunities</h2><div class="meta">${formatNum(opportunities.length)} of ${formatNum(allOpportunities.length)} opportunities · demand, intent, trend, competition, monetization, and confidence remain separate.</div></div>${signalFiltersHTML()}</div><div class="signal-opportunity-grid">${opportunityHtml}</div></section>${detail}</div>`;
}

async function openSignalCluster(clusterId) {
  try {
    const response = await fetch(`/api/signal-intelligence/clusters/${encodeURIComponent(clusterId)}`);
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Unable to open cluster");
    signalSelectedCluster = data.cluster;
    refreshSignalView();
  } catch (error) {
    signalRunMessage = error.message || "Unable to open cluster";
    refreshSignalView();
  }
}

async function saveSignalContent(opportunityId, clusterId) {
  const angle = window.prompt("Content angle", "Best options for this audience");
  if (!angle) return;
  const response = await fetch(`/api/signal-intelligence/clusters/${encodeURIComponent(clusterId)}/content`, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({opportunity_id: opportunityId, suggested_angle: angle})});
  const data = await response.json();
  signalRunMessage = response.ok ? "Content opportunity saved." : (data.error || "Unable to save content opportunity");
  refreshSignalView();
}

async function handoffSignalOpportunity(opportunityId) {
  if (!window.confirm("Send this evidence-backed opportunity to CRM?")) return;
  const response = await fetch(`/api/signal-intelligence/opportunities/${encodeURIComponent(opportunityId)}/handoff`, {method: "POST"});
  const data = await response.json();
  if (response.ok) {
    try {
      const statsResponse = await fetch("/api/crm/leads/stats");
      if (statsResponse.ok) {
        crmLeadStatsData = await statsResponse.json();
        const leadCount = document.getElementById("n-leads");
        if (leadCount) leadCount.textContent = Number(crmLeadStatsData.total || 0).toLocaleString();
      }
    } catch (error) {
      // The handoff already succeeded; a stale counter is recoverable on navigation.
    }
    signalRunMessage = data.created === false
      ? `Lead #${data.lead_id} already exists.`
      : `Lead #${data.lead_id} created from this opportunity.`;
  } else {
    signalRunMessage = data.error || "Unable to send opportunity to lead";
  }
  refreshSignalView();
}

async function loadSignalOverview() {
  if (signalLoading) {
    clearTimeout(signalPollTimer);
    signalPollTimer = setTimeout(loadSignalOverview, 500);
    return;
  }
  signalLoading = true;
  const container = document.getElementById("signal-intelligence-container");
  if (container && !signalOverviewData) container.innerHTML = renderSignalIntelligenceHTML();
  try {
    const response = await fetch("/api/signal-intelligence/overview");
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Unable to load research");
    signalOverviewData = data;
  } catch (error) {
    signalRunMessage = error.message || "Unable to load Signal Intelligence";
  } finally {
    signalLoading = false;
    const target = document.getElementById("signal-intelligence-container");
    const queryValue = target?.querySelector("#signal-query")?.value || "";
    const sourcesValue = target?.querySelector("#signal-sources")?.value || "";
    const categoryValue = target?.querySelector("#signal-category")?.value || "";
    if (target) target.innerHTML = renderSignalIntelligenceHTML();
    upgradeSignalControls();
    const queryInput = target?.querySelector("#signal-query");
    const sourcesInput = target?.querySelector("#signal-sources");
    const categoryInput = target?.querySelector("#signal-category");
    if (queryInput && queryValue) queryInput.value = queryValue;
    if (sourcesInput && sourcesValue && sourcesInput.tagName !== "SELECT") sourcesInput.value = sourcesValue;
    if (categoryInput && categoryValue) categoryInput.value = categoryValue;
    const status = String(signalOverviewData?.run?.status || "").toLowerCase();
    if (target && (status === "queued" || status === "running")) {
      clearTimeout(signalPollTimer);
      signalPollTimer = setTimeout(loadSignalOverview, 3000);
    }
  }
}

async function startSignalResearch(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const mode = form?.dataset.mode || signalMode;
  const query = document.getElementById("signal-query")?.value || "";
  const category = document.getElementById("signal-category")?.value || "all";
  const sourceControl = document.getElementById("signal-sources");
  const sources = sourceControl?.tagName === "SELECT"
    ? Array.from(sourceControl.selectedOptions).map(option => option.value)
    : (sourceControl?.value || "").split(",").map(value => value.trim()).filter(Boolean);
  signalSources = sources;
  signalRunMessage = "Starting research run...";
  const target = document.getElementById("signal-intelligence-container");
  if (target) target.innerHTML = renderSignalIntelligenceHTML();
  upgradeSignalControls();
  try {
    const response = await fetch("/api/signal-intelligence/runs", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({query, sources, mode, category, region: "vietnam", recency_window: "30d"})});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Unable to start research");
    signalOverviewData = {run: data.run, metrics: {signals: 0, clusters: 0, high_intent: 0, opportunities: 0}, opportunities: []};
    signalRunMessage = data.created ? "Research run queued. Sources will report their own coverage." : "An active run for this topic already exists.";
  } catch (error) {
    signalRunMessage = error.message || "Unable to start research";
  }
  if (target) target.innerHTML = renderSignalIntelligenceHTML();
  clearTimeout(signalPollTimer);
  await loadSignalOverview();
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
  const intentLevel = lead.intent_level || "HIGH";
  const intentScore = lead.intent_score || 85;

  modalEl.innerHTML = `
    <div class="crm-modal-back" onclick="if(event.target===this) closeLeadDetailModal()">
      <div class="crm-modal">
        <div class="crm-modal-header">
          <div class="crm-modal-title">
            <div style="width:40px;height:40px;border-radius:50%;background:var(--accent-soft);color:var(--accent);display:grid;place-items:center;font-weight:700;font-size:16px">
              ${(lead.author_name || "L")[0]}
            </div>
            <div>
              <h3>${esc(lead.author_name)}</h3>
              <div style="display:flex;gap:6px;align-items:center;margin-top:2px">
                <span class="channel-pill ${lead.channel_id}">${chIcon}</span>
                <span class="intent-badge intent-${intentLevel.toLowerCase()}">${icon("flame")} ${intentLevel} (${intentScore}/100)</span>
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

function renderCrmLeadsHTML() {
  const formatNum = (n) => String(n || 0).replace(/\B(?=(\d{3})+(?!\d))/g, " ");

  const tilesHtml = `
    <div style="display:grid;grid-template-columns:repeat(auto-fill, minmax(140px, 1fr));gap:16px;margin-bottom:24px">
      <div style="background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px 14px">
        <div style="font-size:19px;font-weight:600;color:var(--ink);margin-bottom:6px">${formatNum(crmLeadStatsData.total)}</div>
           <div style="font-size:11.5px;color:var(--ink2);display:flex;align-items:center;gap:6px">${icon("contact")} Tổng Lead</div>
      </div>
      <div style="background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px 14px">
        <div style="font-size:19px;font-weight:600;color:var(--ink);margin-bottom:6px">${formatNum(crmLeadStatsData.new)}</div>
         <div style="font-size:11.5px;color:var(--ink2);display:flex;align-items:center;gap:6px">${icon("sparkles")} Vừa quét</div>
      </div>
      <div style="background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px 14px">
        <div style="font-size:19px;font-weight:600;color:var(--ink);margin-bottom:6px">${formatNum(crmLeadStatsData.contacted)}</div>
           <div style="font-size:11.5px;color:var(--ink2);display:flex;align-items:center;gap:6px">${icon("phone")} Đã liên hệ</div>
      </div>
      <div style="background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px 14px">
        <div style="font-size: 19px;font-weight:600;color:var(--ink);margin-bottom:6px">${formatNum(crmLeadStatsData.responded)}</div>
         <div style="font-size:11.5px;color:var(--ink2);display:flex;align-items:center;gap:6px">${icon("reply")} Phản hồi</div>
      </div>
      <div style="background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px 14px">
        <div style="font-size:19px;font-weight:600;color:var(--ink);margin-bottom:6px">${formatNum(crmLeadStatsData.won)}</div>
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
          <b style="font-size:13.5px;color:var(--ink);display:block">${esc(l.author_name)}</b>

        </td>
        <td>

        <a href="${postUrl}" target="_blank" rel="noopener" class="post-link-btn" style="margin-top:3px;font-size:11px;"><span class=" ${l.channel_id}">${chIcon}</span></a>
        </td>
        <td style="max-width:320px;white-space:normal;font-size:12.5px;color:var(--ink2)">
          ${esc(l.ai_reason || '✨ ' + l.content_snippet)}
        </td>
        <td>${contactHtml}</td>
        <td>${statusSelect}</td>
        <td><span class="intent-badge intent-${String(l.intent_level || 'MEDIUM').toLowerCase()}" title="Intent score">${esc(l.intent_level || 'MEDIUM')} · ${esc(String(l.intent_score ?? 0))}/100</span></td>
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
            <th>Kênh</th>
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

const SEQUENCE_NODE_TYPES = {
  action: {label: "Action", icon: "↗", color: "blue", help: "Send a message or reply"},
  delay: {label: "Delay", icon: "◷", color: "gold", help: "Wait before the next step"},
  condition: {label: "If / Else", icon: "◇", color: "purple", help: "Branch on lead behavior"},
  mutation: {label: "Tag / Status", icon: "#", color: "green", help: "Update CRM state"},
  safeguard: {label: "Safeguard", icon: "!", color: "red", help: "Stop automation safely"},
};
let sequenceState = null;
let sequenceSelectedNode = null;
let sequenceConnectFrom = null;
let sequenceConnectMode = false;

function sequenceDefaultState() {
  return {name: "New outreach sequence", active: false, stopOnReply: true, stopOnConversion: true,
    nodes: [], edges: [], updatedAt: new Date().toISOString()};
}
function loadSequenceState() {
  if (sequenceState) return sequenceState;
  try { sequenceState = JSON.parse(localStorage.getItem("tini-sequence-builder") || "null"); } catch (error) { sequenceState = null; }
  return sequenceState || (sequenceState = sequenceDefaultState());
}
function saveSequenceState() {
  sequenceState.updatedAt = new Date().toISOString();
  localStorage.setItem("tini-sequence-builder", JSON.stringify(sequenceState));
  const activeWorkflow = workflowManagerState.workflows.find(item => item.id === workflowManagerState.selectedWorkflowId);
  if (activeWorkflow) {
    activeWorkflow.name = sequenceState.name || activeWorkflow.name;
    activeWorkflow.sequenceState = JSON.parse(JSON.stringify(sequenceState));
    localStorage.setItem("tini-workflows-v1", JSON.stringify(workflowManagerState));
  }
}
function sequenceAddNode(type, x = 80, y = 80) {
  const info = SEQUENCE_NODE_TYPES[type];
  const id = `${type}-${Date.now()}-${Math.random().toString(16).slice(2, 6)}`;
  const defaults = type === "action" ? {channel: "email", subject: "", message: ""} :
    type === "delay" ? {amount: 1, unit: "days"} :
    type === "condition" ? {event: "replied"} :
    type === "mutation" ? {tag: "", status: ""} : {stopOnReply: true, stopOnConversion: true};
  sequenceState.nodes.push({id, type, x, y, config: defaults, label: info.label});
  sequenceSelectedNode = id;
  saveSequenceState();
  renderSequenceBuilder();
}
function sequenceDeleteNode(id) {
  sequenceState.nodes = sequenceState.nodes.filter(node => node.id !== id);
  sequenceState.edges = sequenceState.edges.filter(edge => edge.from !== id && edge.to !== id);
  if (sequenceSelectedNode === id) sequenceSelectedNode = null;
  saveSequenceState(); renderSequenceBuilder();
}
function sequenceSelectNode(id) {
  sequenceSelectedNode = id; renderSequenceBuilder();
}
function sequenceStartConnection(id, event) {
  event.preventDefault(); event.stopPropagation();
  sequenceConnectFrom = id; sequenceSelectedNode = id; renderSequenceBuilder();
}
function sequenceFinishConnection(id, event) {
  event.preventDefault(); event.stopPropagation();
  if (!sequenceConnectFrom || sequenceConnectFrom === id) return;
  if (!sequenceState.edges.some(edge => edge.from === sequenceConnectFrom && edge.to === id)) sequenceState.edges.push({from: sequenceConnectFrom, to: id});
  sequenceConnectFrom = null; saveSequenceState(); renderSequenceBuilder();
}
function sequenceDeleteEdge(from, to, event) {
  if (event) { event.preventDefault(); event.stopPropagation(); }
  sequenceState.edges = sequenceState.edges.filter(edge => !(edge.from === from && edge.to === to));
  saveSequenceState(); renderSequenceBuilder();
}
function sequenceCancelConnection() { sequenceConnectFrom = null; renderSequenceBuilder(); }
function sequenceToggleConnect() { sequenceConnectFrom ? sequenceCancelConnection() : enhanceSequenceConnections(); }
function enhanceSequenceConnections() {
  const root = document.getElementById("sequence-builder-container");
  if (!root) return;
  const connectButton = root.querySelector(".sequence-builder-actions .save.ghost");
  if (connectButton) {
    connectButton.textContent = sequenceConnectFrom ? "Cancel connection" : "How to connect";
    connectButton.onclick = sequenceConnectFrom ? sequenceCancelConnection : () => {
      const hint = root.querySelector(".sequence-canvas-hint");
      if (hint) hint.textContent = "Click the right dot on a source, then the left dot on a target";
    };
  }
  root.querySelectorAll(".sequence-node").forEach(node => {
    const id = node.dataset.sequenceNode;
    node.classList.toggle("connecting", id === sequenceConnectFrom);
    const input = node.querySelector(".sequence-node-port.in");
    const output = node.querySelector(".sequence-node-port.out");
    if (input) { input.title = "Connect to this node"; input.onclick = event => sequenceFinishConnection(id, event); }
    if (output) { output.title = "Start connection from this node"; output.onclick = event => sequenceStartConnection(id, event); }
  });
}
function sequenceValidate() {
  const errors = [];
  if (!sequenceState.nodes.length) errors.push("Add at least one node.");
  const targets = new Set(sequenceState.edges.map(edge => edge.to));
  sequenceState.nodes.forEach(node => {
    if (node.type !== "safeguard" && !targets.has(node.id) && sequenceState.nodes.length > 1) errors.push(`${SEQUENCE_NODE_TYPES[node.type].label} node needs an outgoing connection.`);
    if (node.type === "action" && !node.config.message) errors.push("Every Action needs a message.");
    if (node.type === "delay" && Number(node.config.amount) <= 0) errors.push("Delay must be greater than zero.");
  });
  return errors;
}
function sequenceUpdateConfig(name, value) {
  const node = sequenceState.nodes.find(item => item.id === sequenceSelectedNode);
  if (!node) return;
  node.config[name] = value; saveSequenceState();
  const summary = document.getElementById("sequence-validation");
  if (summary) summary.textContent = "Draft saved";
}
function startSequenceNodeDrag(event, id) {
  if (event.button !== 0) return;
  event.preventDefault(); event.stopPropagation();
  const node = sequenceState.nodes.find(item => item.id === id);
  const canvas = document.getElementById("sequence-canvas");
  if (!node || !canvas) return;
  const rect = canvas.getBoundingClientRect();
  const offsetX = event.clientX - rect.left - node.x, offsetY = event.clientY - rect.top - node.y;
  const move = current => {
    node.x = Math.max(12, current.clientX - rect.left - offsetX);
    node.y = Math.max(12, current.clientY - rect.top - offsetY);
    const element = document.querySelector(`[data-sequence-node="${id}"]`);
    if (element) { element.style.left = `${node.x}px`; element.style.top = `${node.y}px`; }
    document.querySelectorAll(".sequence-edge").forEach(edge => { edge.outerHTML = sequenceEdgesHTML(); });
  };
  const up = () => { saveSequenceState(); document.removeEventListener("mousemove", move); document.removeEventListener("mouseup", up); };
  document.addEventListener("mousemove", move); document.addEventListener("mouseup", up);
}
function sequenceEdgesHTML() {
  const byId = Object.fromEntries(sequenceState.nodes.map(node => [node.id, node]));
  return sequenceState.edges.map(edge => {
    const from = byId[edge.from], to = byId[edge.to];
    if (!from || !to) return "";
    const startX = from.x + 184;
    const startY = from.y + 44;
    const endX = to.x;
    const endY = to.y + 44;
    return `<line class="sequence-edge" x1="${startX}" y1="${startY}" x2="${endX}" y2="${endY}" marker-end="url(#sequence-arrow)" onclick="sequenceDeleteEdge('${edge.from}','${edge.to}',event)" title="Click to remove connection"/>`;
  }).join("");
}
function sequenceConfigHTML(node) {
  if (!node) return `<div class="sequence-inspector-empty">Select a node to edit its configuration.</div>`;
  const c = node.config;
  if (node.type === "action") return `<label class="fld">Channel<select onchange="sequenceUpdateConfig('channel',this.value)"><option value="email" ${c.channel === "email" ? "selected" : ""}>Email</option><option value="facebook" ${c.channel === "facebook" ? "selected" : ""}>Facebook DM</option><option value="linkedin" ${c.channel === "linkedin" ? "selected" : ""}>LinkedIn DM</option><option value="threads" ${c.channel === "threads" ? "selected" : ""}>Threads DM</option><option value="youtube" ${c.channel === "youtube" ? "selected" : ""}>YouTube comment reply</option></select></label><label class="fld">Subject<input value="${esc(c.subject || "")}" onchange="sequenceUpdateConfig('subject',this.value)"></label><label class="fld">Message<textarea rows="5" onchange="sequenceUpdateConfig('message',this.value)" placeholder="Write the message…">${esc(c.message || "")}</textarea></label>`;
  if (node.type === "delay") return `<label class="fld">Wait amount<input type="number" min="1" value="${esc(String(c.amount))}" onchange="sequenceUpdateConfig('amount',this.value)"></label><label class="fld">Unit<select onchange="sequenceUpdateConfig('unit',this.value)"><option ${c.unit === "hours" ? "selected" : ""}>hours</option><option ${c.unit === "days" ? "selected" : ""}>days</option></select></label>`;
  if (node.type === "condition") return `<label class="fld">Check event<select onchange="sequenceUpdateConfig('event',this.value)"><option value="opened" ${c.event === "opened" ? "selected" : ""}>Email opened</option><option value="clicked" ${c.event === "clicked" ? "selected" : ""}>Link clicked</option><option value="replied" ${c.event === "replied" ? "selected" : ""}>Lead replied</option></select></label><div class="meta">Connect the true and false exits to different next steps.</div>`;
  if (node.type === "mutation") return `<label class="fld">Add tag<input value="${esc(c.tag || "")}" onchange="sequenceUpdateConfig('tag',this.value)" placeholder="Đã tương tác Step 2"></label><label class="fld">Set status<input value="${esc(c.status || "")}" onchange="sequenceUpdateConfig('status',this.value)" placeholder="Đang đàm phán"></label>`;
  return `<label class="conn-check"><input type="checkbox" ${c.stopOnReply ? "checked" : ""} onchange="sequenceUpdateConfig('stopOnReply',this.checked)"> Stop when lead replies</label><label class="conn-check"><input type="checkbox" ${c.stopOnConversion ? "checked" : ""} onchange="sequenceUpdateConfig('stopOnConversion',this.checked)"> Stop when converted</label>`;
}
function renderSequenceBuilder() {
  const root = document.getElementById("sequence-builder-container");
  if (!root) return;
  setTimeout(enhanceSequenceConnections, 0);
  const state = loadSequenceState(), selected = state.nodes.find(node => node.id === sequenceSelectedNode);
  const errors = sequenceValidate();
  root.innerHTML = `<div class="sequence-builder-head"><div><input class="sequence-name" value="${esc(state.name)}" onchange="sequenceState.name=this.value;saveSequenceState()"><div class="meta">${state.active ? "Active" : "Draft"} · updated ${esc(new Date(state.updatedAt).toLocaleString())}</div></div><div class="sequence-builder-actions"><button class="save ghost" onclick="sequenceToggleConnect()">${sequenceConnectMode ? "Click target node" : "Connect nodes"}</button><button class="save ghost" onclick="alert(sequenceValidate().join('\\n') || 'Sequence is valid and ready to activate.')">Validate</button><button class="save" onclick="const saved = persistWorkflowDraftFromSequence(); if (saved) { if (location.hash.endsWith('/new')) location.hash = '#crm/workflows/' + saved.id; document.getElementById('sequence-validation').textContent = 'Workflow saved'; } else { saveSequenceState(); }">Save draft</button></div></div><div class="sequence-builder-layout"><aside class="sequence-palette"><h3>Blocks</h3>${Object.entries(SEQUENCE_NODE_TYPES).map(([type, info]) => `<button class="sequence-palette-item ${info.color}" draggable="true" ondragstart="event.dataTransfer.setData('text/plain','${type}')"><b>${info.icon} ${info.label}</b><span>${info.help}</span></button>`).join("")}<div class="sequence-safeguards"><b>Safeguards</b><label class="conn-check"><input type="checkbox" ${state.stopOnReply ? "checked" : ""} onchange="sequenceState.stopOnReply=this.checked;saveSequenceState()"> Stop on reply</label><label class="conn-check"><input type="checkbox" ${state.stopOnConversion ? "checked" : ""} onchange="sequenceState.stopOnConversion=this.checked;saveSequenceState()"> Stop on conversion</label></div></aside><section id="sequence-canvas" class="sequence-canvas" ondragover="event.preventDefault()" ondrop="sequenceAddNode(event.dataTransfer.getData('text/plain'),event.offsetX,event.offsetY)"><svg class="sequence-edges" aria-hidden="true"><defs><marker id="sequence-arrow" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0 L10 5 L0 10z"/></marker></defs>${sequenceEdgesHTML()}</svg>${state.nodes.map(node => { const info = SEQUENCE_NODE_TYPES[node.type]; return `<article class="sequence-node ${info.color} ${node.id === sequenceSelectedNode ? "selected" : ""}" data-sequence-node="${node.id}" style="left:${node.x}px;top:${node.y}px" onclick="sequenceSelectNode('${node.id}')" onmousedown="startSequenceNodeDrag(event,'${node.id}')"><div class="sequence-node-port in"></div><div class="sequence-node-title"><span class="node-icon">${info.icon}</span><div class="sequence-node-text"><b>${info.label}</b><span class="sequence-node-summary">${esc(node.type === "action" ? node.config.channel : node.type === "delay" ? `Wait ${node.config.amount} ${node.config.unit}` : node.type === "condition" ? `If ${node.config.event}` : info.help)}</span></div><button type="button" onclick="event.stopPropagation();sequenceDeleteNode('${node.id}')" aria-label="Delete node">×</button></div><div class="sequence-node-port out"></div></article>`; }).join("")}<div class="sequence-canvas-hint">Drag blocks here · drag nodes to arrange · select Connect nodes, then click two nodes</div></section><aside class="sequence-inspector"><div class="meta">Selected block</div><h3>${selected ? esc(SEQUENCE_NODE_TYPES[selected.type].label) : "No block selected"}</h3>${sequenceConfigHTML(selected)}${selected ? `<button class="save ghost sequence-delete" onclick="sequenceDeleteNode('${selected.id}')">Delete block</button>` : ""}</aside></div><div id="sequence-validation" class="meta sequence-validation">${errors.length ? `${errors.length} validation issue${errors.length === 1 ? "" : "s"}` : "Ready to validate"}</div>`;
}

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

function renderCrmOverviewHTML() {
  const total = Number(crmLeadStatsData.total || 0);
  const newCount = Number(crmLeadStatsData.new || 0);
  const contacted = Number(crmLeadStatsData.contacted || 0);
  const responded = Number(crmLeadStatsData.responded || 0);
  const won = Number(crmLeadStatsData.won || 0);
  const openDeals = Math.max(contacted + responded, 0);
  const totalContacts = Math.max(contacted + responded, 0);

  const next14DaysTasks = [
    { title: "Review Tini dashboard mockups", type: "linear", id: "TIN-102", date: "Today" },
    { title: "Client onboarding call - Alex", type: "email", id: "Action required", date: "Tomorrow" },
    { title: "Update CRM pipeline stages", type: "linear", id: "TIN-105", date: "In 3 days" },
    { title: "Draft Q3 marketing plan", type: "email", id: "Follow up", date: "In 7 days" },
    { title: "Sync with design team", type: "linear", id: "TIN-112", date: "In 10 days" }
  ];

  const next14DaysHTML = `
    <section style="background:transparent;border:none;padding:12px 0 24px;display:flex; flex-direction:column;">
      <div style="display:flex; align-items:center; justify-content:space-between; margin-bottom:16px;">
        <div style="font-size:12px;color:#6b7280;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;">Next 14 days</div>
        <div style="font-size:11px; font-weight:600; padding:2px 8px; border-radius:99px; background:#eef0fb; color:#5e6ad2;">${next14DaysTasks.length} tasks</div>
      </div>
      <div style="display:flex;flex-direction:column;gap:8px; overflow-y:auto; flex:1;">
        ${next14DaysTasks.map(task => `
          <div style="display:flex; gap:16px; padding:8px 0; cursor:pointer; align-items:flex-start;">
            <div style="width: 75px; font-size:13px; font-weight:600; color:#8b8a91; flex-shrink:0; margin-top:1px;">
              ${task.date}
            </div>
            <div style="flex:1; font-size:14.5px; color:#111827; line-height:1.5; font-weight:500;">
              ${task.title}
              <span style="display:inline-block; font-size:9.5px; font-weight:700; letter-spacing:0.04em; padding:2px 6px; border-radius:4px; margin-left:6px; vertical-align:middle; background:${task.type === 'linear' ? '#eef0fb' : '#faeceb'}; color:${task.type === 'linear' ? '#5e6ad2' : '#e5655a'}; text-transform:uppercase;">${task.type}</span>
            </div>
          </div>
        `).join("")}
      </div>
    </section>
  `;

  const trendValues = (() => {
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
  })();

  const revenueSeries = trendValues.map((item, index) => Math.max(30 + (item.count * 55) + (index * 18), 14));
  const dealsSeries = trendValues.map((item, index) => Math.max(18 + (item.count * 38) + (index * 12), 10));
  const maxChartValue = Math.max(...revenueSeries, ...dealsSeries, 100);

  const makeLinePath = (values, offset = 0) => {
    const width = 420;
    const height = 150;
    const left = 14;
    const top = 18;
    const step = (width - left * 2) / (values.length - 1 || 1);

    return values.map((value, index) => {
      const x = left + (index * step);
      const y = top + height - ((value / maxChartValue) * height) + offset;
      return `${index === 0 ? "M" : "L"}${x},${y}`;
    }).join(" ");
  };

  const revenueLine = makeLinePath(revenueSeries, 0);
  const dealsLine = makeLinePath(dealsSeries, 6);

  const previousTotal = trendValues.length > 1 ? trendValues[trendValues.length - 2].count : total;
  const totalDelta = previousTotal > 0 ? ((total - previousTotal) / previousTotal) * 100 : (total > 0 ? 100 : 0);
  const totalDeltaLabel = `${totalDelta >= 0 ? "+" : ""}${totalDelta.toFixed(1)}%`;

  const statCards = [
    {
      label: "Total Leads",
      value: total.toLocaleString(),
      delta: `${totalDelta >= 0 ? "↑" : "↓"} ${Math.abs(totalDelta).toFixed(1)}% this month`,
      accent: "#5b63d9",
      bg: "rgba(91,99,217,0.10)",
      icon: "👥"
    },
    {
      label: "Total Contacts",
      value: totalContacts.toLocaleString(),
      delta: "↑ 8.1% this month",
      accent: "#3aa98b",
      bg: "rgba(58,169,139,0.12)",
      icon: "👤"
    },
    {
      label: "Open Deals",
      value: openDeals.toLocaleString(),
      delta: "↑ 15.3% this month",
      accent: "#d9a441",
      bg: "rgba(217,164,65,0.15)",
      icon: "$"
    },
    {
      label: "Revenue (This Month)",
      value: `$${Math.max((won + Math.max(openDeals, 0)) * 650, 0).toLocaleString()}`,
      delta: "↑ 20.4% this month",
      accent: "#7a5cf3",
      bg: "rgba(122,92,243,0.10)",
      icon: "↗"
    }
  ];

  const funnelStages = [
    { name: "New Leads", value: newCount, fill: "#5e6ad2" },
    { name: "Contacted", value: contacted, fill: "#5b9ef7" },
    { name: "Qualified", value: responded, fill: "#60c7b1" },
    { name: "Proposal", value: Math.max(Math.min(won + Math.max(contacted - responded, 0), 100), 0), fill: "#f3c76a" },
    { name: "Won", value: won, fill: "#f1a4a4" }
  ];

  const funnelWidths = [312, 252, 190, 126, 72];
  const funnelSvg = funnelStages.map((stage, index) => {
    const value = Math.max(stage.value || 0, 0);
    const width = funnelWidths[index] || 70;
    const xCenter = 220;
    const topY = 18 + index * 36;
    const blockH = 28;
    const left = xCenter - width / 2;
    const right = xCenter + width / 2;
    const lowerLeft = xCenter - (width * 0.46);
    const lowerRight = xCenter + (width * 0.46);
    const points = `${left},${topY} ${right},${topY} ${lowerRight},${topY + blockH} ${lowerLeft},${topY + blockH}`;

    return `
      <g>
        <polygon points="${points}" fill="${stage.fill}" opacity="0.96" />
        <text x="${xCenter}" y="${topY + 18}" text-anchor="middle" fill="#fff" font-size="10.5" font-weight="700">${value.toLocaleString()}</text>
        <text x="8" y="${topY + 18}" fill="#1f2937" font-size="11" font-weight="600">${esc(stage.name)}</text>
      </g>
    `;
  }).join("");

  const pipelineTotal = funnelStages.reduce((sum, stage) => sum + stage.value, 0);

  return `
    <div style="display:grid;grid-template-columns:5fr 14fr 5fr;gap:24px; padding:4px 0 0;">
      <div style="grid-column: 1; display:flex; flex-direction:column;">
        <div style="margin: 12px 0 24px;"> 
          <div style="font-size:12px;color:#6b7280;font-weight:600;letter-spacing:0.06em;text-transform:uppercase;">Welcome back  <span style="font-size:16px;font-weight:700;color:#111827;margin-top:2px;">Alex!👋</span></div>
          <div style="font-size:12px;color:#4b5563;margin-top:2px;">Here's what's happening with your business today.</div>
        </div>

        ${next14DaysHTML}
        
        <section style="background:transparent;border:none;padding:12px 0;display:flex; flex-direction:column;">
          <div style="font-size:12px;color:#6b7280;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;margin-bottom:16px;">Summary</div>
          <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;">
            ${statCards.map((card) => `
              <div style="background:#fff;border:1px solid #e7e5e4;border-radius:12px;padding:12px 12px 10px;box-shadow:0 8px 18px rgba(15,23,42,0.03);">
                <div style="display:flex;align-items:center;justify-content:space-between;">
                  <div style="font-size:10.5px;color:#6b7280;font-weight:600;letter-spacing:0.02em;">${esc(card.label)}</div>
                  <div style="display:grid;place-items:center;width:24px;height:24px;border-radius:8px;background:${card.bg};color:${card.accent};font-size:13px;line-height:1;flex-shrink:0;">${card.icon}</div>
                </div>
                <div style="margin-top:10px;font-size:22px;line-height:1.1;font-weight:700;color:#1f2937;letter-spacing:-0.04em;">${esc(card.value)}</div>
                <div style="margin-top:6px;display:flex;align-items:center;gap:4px;font-size:10.5px;color:#1f7a4d;font-weight:600;">
                  <span style="display:inline-flex;align-items:center;justify-content:center;width:12px;height:12px;border-radius:50%;background:rgba(31,122,77,0.12);font-size:8px;">↗</span>
                  ${esc(card.delta)}
                </div>
              </div>
            `).join("")}
          </div>
        </section>

        <section style="background:transparent;border:none;padding:12px 0;">
          <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:12px;">
            <div style="font-size:12px;color:#6b7280;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;">Deals Pipeline</div>
            <div style="display:flex;align-items:center;gap:8px;padding:6px 10px;border-radius:8px;border:1px solid #e5e7eb;background:#f9fafb;color:#374151;font-size:12px;">
              <span>All Pipelines</span>
              <span>▾</span>
            </div>
          </div>
          <svg viewBox="0 0 420 220" width="100%" height="220" aria-label="Deals pipeline chart" xmlns="http://www.w3.org/2000/svg" style="display:block;margin-top:8px;">
            ${funnelSvg}
          </svg>
          <div style="display:flex;align-items:baseline;justify-content:space-between;margin-top:8px;border-top:1px solid #f0f0ee;padding-top:14px;">
            <div style="font-size:11px;color:#6b7280;text-transform:uppercase;letter-spacing:0.06em;">Total Pipeline Value</div>
            <div style="font-size:18px;font-weight:700;color:#111827;">$${Math.max((won + responded + contacted) * 250, 0).toLocaleString()}</div>
          </div>
        </section>
      </div>
      
      <div style="grid-column: 2; display:flex; flex-direction:column; gap:18px;">
        <div style="display:flex; justify-content: flex-end; margin-top: 12px;">
          <div style="display:flex;align-items:center;gap:8px;flex-wrap:wrap;">
            <button type="button" style="border:1px solid #dfe3ea;background:#fff;color:#111827;border-radius:10px;padding:7px 12px;font-size:12px;font-weight:600;cursor:pointer;">Today</button>
            <button type="button" style="border:1px solid #dfe3ea;background:#fff;color:#111827;border-radius:10px;padding:7px 12px;font-size:12px;font-weight:600;cursor:pointer;">Last 7 days</button>
            <button type="button" style="border:1px solid #dfe3ea;background:#fff;color:#111827;border-radius:10px;padding:7px 12px;font-size:12px;font-weight:600;cursor:pointer;">Last 30 days</button>
          </div>
        </div>
        ${typeof renderVaultViewHTML === 'function' ? renderVaultViewHTML() : '<div class="card empty">Vault Graph not loaded</div>'}
      </div>

      <div style="grid-column: 3; display:flex; flex-direction:column; gap:20px; margin-top: 24px;">
        <!-- NEEDS PAV -->
        <section style="background:transparent;border:none;display:flex; flex-direction:column; margin-bottom:12px;">
          <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:16px;">
            <div style="font-size:12px;color:#6b7280;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;display:flex;align-items:center;gap:6px;">
              <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M4 4h16c1.1 0 2 .9 2 2v12c0 1.1-.9 2-2 2H4c-1.1 0-2-.9-2-2V6c0-1.1.9-2 2-2z"></path><polyline points="22,6 12,13 2,6"></polyline></svg>
              NEEDS PAV
            </div>
            <div style="font-size:10px;color:#9ca3af;font-weight:600;letter-spacing:0.05em;text-transform:lowercase;font-family:monospace;">
              pipeline · overdue
            </div>
          </div>
          <div style="display:flex;align-items:flex-start;gap:8px;margin-bottom:20px;">
            <div style="font-size:42px;line-height:0.8;font-weight:800;color:#e53e3e;letter-spacing:-0.04em;">3</div>
            <div style="font-size:10px;line-height:1.2;color:#6b7280;font-weight:700;text-transform:uppercase;letter-spacing:0.06em;padding-top:4px;">
              Overdue<br>Actions
            </div>
          </div>
          
          <div style="display:flex;flex-direction:column;gap:16px;margin-bottom:24px;">
            <!-- Item 1 -->
            <div style="display:flex;gap:12px;">
              <div style="color:#ed8936;margin-top:2px;">
                <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M4 15s1-1 4-1 5 2 8 2 4-1 4-1V3s-1 1-4 1-5-2-8-2-4 1-4 1z"></path><line x1="4" y1="22" x2="4" y2="15"></line></svg>
              </div>
              <div style="flex:1;">
                <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:4px;">
                  <div style="font-size:14px;color:#111827;font-weight:700;">
                    Rob M. <span style="font-size:10px;font-weight:600;color:#a0aec0;font-family:monospace;margin-left:4px;">warm</span>
                  </div>
                  <div style="font-size:11px;color:#718096;font-weight:600;">2d</div>
                </div>
                <div style="font-size:13px;color:#4a5568;line-height:1.5;">
                  Call rebooked for Tuesday 22.09; the one-page brief is still to send - a brief, not a re-pitch.
                </div>
              </div>
            </div>
            <!-- Item 2 -->
            <div style="display:flex;gap:12px;">
              <div style="color:#ed8936;margin-top:2px;">
                <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M4 15s1-1 4-1 5 2 8 2 4-1 4-1V3s-1 1-4 1-5-2-8-2-4 1-4 1z"></path><line x1="4" y1="22" x2="4" y2="15"></line></svg>
              </div>
              <div style="flex:1;">
                <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:4px;">
                  <div style="font-size:14px;color:#111827;font-weight:700;">
                    Kartick S. <span style="font-size:10px;font-weight:600;color:#a0aec0;font-family:monospace;margin-left:4px;">dm</span>
                  </div>
                  <div style="font-size:11px;color:#718096;font-weight:600;">1d</div>
                </div>
                <div style="font-size:13px;color:#4a5568;line-height:1.5;">
                  Two-week check-in: CV / capability deck has been with them since 04.09, no update since.
                </div>
              </div>
            </div>
            <!-- Item 3 -->
            <div style="display:flex;gap:12px;">
              <div style="color:#ed8936;margin-top:2px;">
                <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"><path d="M4 15s1-1 4-1 5 2 8 2 4-1 4-1V3s-1 1-4 1-5-2-8-2-4 1-4 1z"></path><line x1="4" y1="22" x2="4" y2="15"></line></svg>
              </div>
              <div style="flex:1;">
                <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:4px;">
                  <div style="font-size:14px;color:#111827;font-weight:700;">
                    Demo pipeline seed <span style="font-size:10px;font-weight:600;color:#a0aec0;font-family:monospace;margin-left:4px;">cold</span>
                  </div>
                  <div style="font-size:11px;color:#718096;font-weight:600;">1d</div>
                </div>
                <div style="font-size:13px;color:#4a5568;line-height:1.5;">
                  Cold sequence rewrite: last batch's reply rate was flat - rework the hook before the next send.
                </div>
              </div>
            </div>
          </div>
          
          <!-- Progress bar -->
          <div style="display:flex;height:4px;gap:4px;margin-bottom:8px;">
            <div style="flex:1;background:#ed8936;border-radius:2px;"></div>
            <div style="flex:1;background:#e2e8f0;border-radius:2px;"></div>
            <div style="flex:1;background:#e2e8f0;border-radius:2px;"></div>
          </div>
          <div style="display:flex;gap:12px;font-size:10px;font-weight:700;color:#a0aec0;letter-spacing:0.08em;font-family:monospace;">
            <span>1 WARM</span>
            <span>1 DM</span>
            <span>1 COLD</span>
          </div>
        </section>

        <section style="background:transparent;border:none;padding:12px 0;">
          <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:12px;">
            <div style="font-size:12px;color:#6b7280;font-weight:700;letter-spacing:0.08em;text-transform:uppercase;">Sales Overview</div>
            <div style="display:flex;align-items:center;gap:14px;font-size:12px;color:#6b7280;">
              <div style="display:flex;align-items:center;gap:8px;">
                <span style="display:inline-block;width:8px;height:8px;border-radius:50%;background:#6366f1;"></span>
                <span>Revenue</span>
              </div>
            </div>
          </div>
          <div style="height:170px;position:relative;border-radius:10px;background:linear-gradient(180deg, rgba(99,102,241,0.04), rgba(255,255,255,0) 38%);padding:8px 8px 0;">
            <svg viewBox="0 0 440 170" width="100%" height="170" aria-label="Revenue and deals chart" xmlns="http://www.w3.org/2000/svg">
              <path d="${revenueLine}" fill="none" stroke="#5b63d9" stroke-width="3" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
          </div>
          <div style="display:grid;grid-template-columns:1fr;gap:14px;margin-top:18px;">
            <div>
              <div style="font-size:11px;color:#6b7280;text-transform:uppercase;letter-spacing:0.06em;margin-bottom:4px;">Total Revenue</div>
              <div style="display:flex;align-items:baseline;gap:8px;">
                <span style="font-size:17px;font-weight:700;color:#111827;">$78,500</span>
                <span style="font-size:11px;color:#1f7a4d;font-weight:600;">↑ 20.4%</span>
              </div>
            </div>
          </div>
        </section>
              </div>
            </div>
          </div>
        </section>
      </div>
    </div>
  `;
}

const workflowManagerState = {
  workflows: [
    {
      id: "wf-reengage",
      name: "Re-engagement",
      description: "Nurture new leads by sending a first action, waiting, then stopping if they reply or convert.",
      trigger: "new lead",
      steps: [
        {type: "action", label: "Send first action", status: "ready"},
        {type: "delay", label: "Schedule 1 day delay", status: "pending"},
        {type: "safeguard", label: "Stop on safeguard", status: "watch"}
      ]
    },
    {
      id: "wf-vip",
      name: "VIP follow-up",
      description: "High intent leads get a stronger message, then stop if the user replies.",
      trigger: "high intent",
      steps: [
        {type: "action", label: "Send first action", status: "done"},
        {type: "delay", label: "Schedule 2 day delay", status: "scheduled"},
        {type: "safeguard", label: "Stop on safeguard", status: "watch"}
      ]
    }
  ],
  runs: [
    {id: "run-101", workflowId: "wf-reengage", leadName: "Northstar Finance", status: "running", currentStep: 0, lastEvent: "First action sent"},
    {id: "run-102", workflowId: "wf-vip", leadName: "Mina Studio", status: "scheduled", currentStep: 1, lastEvent: "Delay armed for 2 days"}
  ],
  selectedWorkflowId: "wf-reengage",
  selectedLeadId: null,
  menuOpenId: null
};

function saveWorkflowManagerState() {
  localStorage.setItem("tini-workflows-v1", JSON.stringify(workflowManagerState));
}

function restoreWorkflowManagerState() {
  try {
    const raw = localStorage.getItem("tini-workflows-v1");
    if (!raw) return;
    const parsed = JSON.parse(raw);
    if (!parsed || !Array.isArray(parsed.workflows)) return;
    workflowManagerState.workflows = parsed.workflows;
    workflowManagerState.runs = Array.isArray(parsed.runs) ? parsed.runs : [];
    workflowManagerState.selectedWorkflowId = parsed.selectedWorkflowId || workflowManagerState.selectedWorkflowId;
    workflowManagerState.selectedLeadId = parsed.selectedLeadId || null;
  } catch (error) {
    console.warn("workflow storage restore failed", error);
  }
}

function ensureWorkflowManagerState() {
  restoreWorkflowManagerState();
  if (!workflowManagerState.workflows || !workflowManagerState.workflows.length) {
    workflowManagerState.workflows = [
      { id: "wf-reengage", name: "Re-engagement", description: "Follow up on a fresh lead.", trigger: "new lead", steps: [
        {type: "action", label: "Send first action", status: "ready"},
        {type: "delay", label: "Schedule 1 day delay", status: "pending"},
        {type: "safeguard", label: "Stop on safeguard", status: "watch"}
      ], sequenceState: sequenceDefaultState() }
    ];
    workflowManagerState.selectedWorkflowId = workflowManagerState.workflows[0].id;
    saveWorkflowManagerState();
  }
  if (!workflowManagerState.runs) workflowManagerState.runs = [];
  return workflowManagerState;
}

function persistWorkflowDraftFromSequence() {
  const state = ensureWorkflowManagerState();
  const workflowId = workflowManagerState.selectedWorkflowId === "new" ? null : workflowManagerState.selectedWorkflowId;
  const sourceState = sequenceState || loadSequenceState();
  if (!sourceState) return null;
  sourceState.name = sourceState.name || "New workflow";
  let workflow = workflowId ? state.workflows.find(item => item.id === workflowId) : null;
  if (!workflow) {
    const id = workflowId || `wf-${Date.now()}`;
    workflow = {id, name: sourceState.name, description: "Workflow draft", trigger: "manual", steps: [], sequenceState: sourceState};
    state.workflows.unshift(workflow);
  }
  workflow.name = sourceState.name;
  workflow.description = workflow.description || "Workflow draft";
  workflow.trigger = workflow.trigger || "manual";
  workflow.sequenceState = JSON.parse(JSON.stringify(sourceState));
  workflow.steps = sourceState.nodes.map((node, index) => ({
    type: node.type,
    label: `${SEQUENCE_NODE_TYPES[node.type]?.label || "Step"} ${index + 1}`,
    status: index === 0 ? "ready" : "pending"
  }));
  workflowManagerState.selectedWorkflowId = workflow.id;
  saveWorkflowManagerState();
  return workflow;
}

function openWorkflowStarterForLead(leadId) {
  workflowManagerState.selectedLeadId = leadId;
  location.hash = "#crm/workflows";
  render();
}

function createWorkflowDraft() {
  const state = ensureWorkflowManagerState();
  const id = `wf-${Date.now()}`;
  const name = `Workflow ${state.workflows.length + 1}`;
  const sequence = sequenceDefaultState();
  sequence.name = name;
  state.workflows.push({id, name, description: "New workflow", trigger: "manual", steps: [
    {type: "action", label: "Send first action", status: "ready"},
    {type: "delay", label: "Schedule delay", status: "pending"},
    {type: "safeguard", label: "Stop on safeguard", status: "watch"}
  ], sequenceState: sequence});
  state.selectedWorkflowId = id;
  saveWorkflowManagerState();
  location.hash = `#crm/workflows/${id}`;
  render();
}

function openWorkflowEditor(workflowId) {
  ensureWorkflowManagerState();
  if (workflowId) {
    workflowManagerState.selectedWorkflowId = workflowId;
    location.hash = `#crm/workflows/${workflowId}`;
  } else {
    workflowManagerState.selectedWorkflowId = "new";
    location.hash = "#crm/workflows/new";
  }
  saveWorkflowManagerState();
  render();
}

function selectWorkflowForManager(id) {
  workflowManagerState.selectedWorkflowId = id;
  workflowManagerState.menuOpenId = null;
  saveWorkflowManagerState();
  render();
}

function toggleWorkflowMenu(id, event) {
  if (event) {
    event.preventDefault();
    event.stopPropagation();
  }
  workflowManagerState.menuOpenId = workflowManagerState.menuOpenId === id ? null : id;
  render();
}

function startWorkflowForLead() {
  const state = ensureWorkflowManagerState();
  const workflow = state.workflows.find(item => item.id === state.selectedWorkflowId);
  const lead = crmLeadsList.find(item => item.id === Number(state.selectedLeadId || 0));
  if (!workflow) return;
  const runId = `run-${Date.now()}`;
  state.runs.unshift({
    id: runId,
    workflowId: workflow.id,
    leadName: lead ? (lead.author_name || "Lead") : "Selected lead",
    status: "queued",
    currentStep: 0,
    lastEvent: "Workflow started"
  });
  state.selectedLeadId = lead ? lead.id : null;
  render();
}

function runWorkflowAction() {
  const state = ensureWorkflowManagerState();
  const run = state.runs[0];
  if (!run) return;
  run.status = "running";
  run.currentStep = 0;
  run.lastEvent = "First action is running";
  render();
}

function scheduleWorkflowDelay() {
  const state = ensureWorkflowManagerState();
  const run = state.runs[0];
  if (!run) return;
  run.status = "scheduled";
  run.currentStep = 1;
  run.lastEvent = "Delay scheduled for 1 day";
  render();
}

function stopWorkflowSafeguard() {
  const state = ensureWorkflowManagerState();
  const run = state.runs[0];
  if (!run) return;
  run.status = "stopped";
  run.currentStep = 2;
  run.lastEvent = "Stopped on safeguard";
  render();
}

function renderWorkflowManagerHTML() {
  const state = ensureWorkflowManagerState();
  const selectedWorkflow = state.workflows.find(item => item.id === state.selectedWorkflowId) || state.workflows[0];
  const leadOptions = crmLeadsList.slice(0, 6).map(lead => `<option value="${lead.id}" ${String(state.selectedLeadId || "") === String(lead.id) ? "selected" : ""}>${esc(lead.author_name || "Lead")}</option>`).join("") || `<option value="">No lead available</option>`;

  return `
    <div class="workflow-manager">
      <div class="workflow-grid">
        <aside class="workflow-list-panel">
          <div class="workflow-list-header">
            <div class="section-title">Workflow list</div>
            <button class="workflow-list-add" type="button" onclick="createWorkflowDraft()" aria-label="Create workflow">+</button>
          </div>
          ${state.workflows.map(workflow => `
            <div class="workflow-card ${workflow.id === selectedWorkflow.id ? 'active' : ''}" onclick="selectWorkflowForManager('${workflow.id}')">
              <div class="workflow-card-head">
                <span>${esc(workflow.name)}</span>
                <div class="workflow-card-actions">
                  <button class="workflow-card-menu-btn" type="button" aria-label="Workflow actions" onclick="toggleWorkflowMenu('${workflow.id}', event)">⋯</button>
                  ${workflowManagerState.menuOpenId === workflow.id ? `
                    <div class="workflow-card-menu" onclick="event.stopPropagation()">
                      <button type="button" onclick="selectWorkflowForManager('${workflow.id}'); toggleWorkflowMenu('${workflow.id}', event)">Open</button>
                      <button type="button" onclick="openWorkflowEditor('${workflow.id}'); toggleWorkflowMenu('${workflow.id}', event)">Edit</button>
                    </div>
                  ` : ""}
                </div>
              </div>
              <div class="workflow-card-copy">${esc(workflow.description)}</div>
              <div class="workflow-card-tagline"><span class="workflow-badge">${esc(workflow.trigger)}</span></div>
            </div>
          `).join("")}
        </aside>

        <section class="workflow-detail-panel">
          <div class="workflow-detail-head">
            <div>
              <div class="meta">Selected workflow</div>
              <h3>${esc(selectedWorkflow.name)}</h3>
            </div>
            <span class="workflow-badge muted">${esc(selectedWorkflow.trigger)}</span>
          </div>

          <div class="workflow-step-list">
            ${selectedWorkflow.steps.map((step, index) => `
              <div class="workflow-step ${step.status === 'done' || step.status === 'running' || step.status === 'scheduled' ? 'done' : ''}">
                <div class="workflow-step-index">${index + 1}</div>
                <div class="workflow-step-copy">
                  <strong>${esc(step.label)}</strong>
                  <span>${step.status === 'done' ? 'Completed' : step.status === 'running' ? 'Running now' : step.status === 'scheduled' ? 'Scheduled' : step.status === 'watch' ? 'Watching safeguard' : 'Ready'}</span>
                </div>
              </div>
            `).join("")}
          </div>

          <div class="workflow-run-controls">
            <label class="fld">Start on lead
              <select onchange="workflowManagerState.selectedLeadId = this.value; render();">
                <option value="">Choose a lead</option>
                ${leadOptions}
              </select>
            </label>
            <div class="workflow-run-actions">
              <button class="save" type="button" onclick="startWorkflowForLead()">Start workflow on lead</button>
              <button class="save ghost" type="button" onclick="runWorkflowAction()">Run first action</button>
              <button class="save ghost" type="button" onclick="scheduleWorkflowDelay()">Schedule delay</button>
              <button class="save ghost danger" type="button" onclick="stopWorkflowSafeguard()">Stop on safeguard</button>
            </div>
          </div>

          <div class="workflow-run-panel">
            <div class="section-title">Recent runs</div>
            ${state.runs.length ? state.runs.map(run => `
              <div class="workflow-run-item">
                <div class="workflow-run-head">
                  <strong>${esc(run.leadName)}</strong>
                  <span class="workflow-status ${run.status}">${esc(run.status)}</span>
                </div>
                <div class="meta">${esc(run.lastEvent)}</div>
              </div>
            `).join("") : `<div class="card empty">No runs yet. Start a workflow to create the first run.</div>`}
          </div>
        </section>
      </div>
    </div>
  `;
}

function renderWorkflowEditorHTML(mode, workflowId) {
  const state = ensureWorkflowManagerState();
  const isNew = mode === "new" || !workflowId || workflowId === "new";
  const workflow = isNew ? {
    id: "new",
    name: "New workflow",
    description: "Create a workflow from the builder",
    trigger: "manual",
    steps: [],
    sequenceState: sequenceDefaultState()
  } : state.workflows.find(item => item.id === workflowId) || state.workflows[0];

  if (!workflow) return `<div class="card empty">No workflow selected.</div>`;

  const nextSequenceState = workflow.sequenceState || sequenceDefaultState();
  nextSequenceState.name = workflow.name || nextSequenceState.name || "New workflow";
  workflow.sequenceState = nextSequenceState;
  sequenceState = nextSequenceState;
  workflowManagerState.selectedWorkflowId = workflow.id;
  saveWorkflowManagerState();
  setTimeout(renderSequenceBuilder, 0);

  return `<div id="sequence-builder-container"></div>`;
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
    if (activeSub === "knowledge/sequence") {
      setTimeout(renderSequenceBuilder, 0);
      return `<div id="sequence-builder-container"></div>`;
    }
    if (activeSub === "youtube") {
      setTimeout(loadYoutubeOverview, 50);
      return `<div id="youtube-social-container">${renderYoutubeHTML()}</div>`;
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
      setTimeout(loadCrmLeadsData, 50);
      return `<div id="crm-leads-container">${renderCrmLeadsHTML()}</div>`;
    }
    if (activeSub === "signals") {
      setTimeout(() => {
        upgradeSignalControls();
        loadSignalOverview();
      }, 50);
      return `<div id="signal-intelligence-container">${renderSignalIntelligenceHTML()}</div>`;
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
    </div>`;
  },
  tools(d, sub){
    const t = d.tools || {catalog:[], mcp:{configured:false,servers:[],live:false}, apple_on:false};
    sub = sub || "available";
    const tabs = [["available","Available",t.catalog.length],["results","Results"],
      ["mcp","MCP",t.mcp.servers.length||null],
      ["subagents","Sub-agents",(d.subagents && d.subagents.runs || []).length || null]];
    let h = subtabBar("tools", tabs, sub);
    if (sub === "results") return h + toolsResults(d);
    if (sub === "mcp") return h + toolsMCP(t);
    if (sub === "subagents") return h + subagentsView(d);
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
