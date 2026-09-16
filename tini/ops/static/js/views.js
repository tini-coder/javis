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
    t.types&&t.types[c]?`<small>${esc(t.types[c].toLowerCase())}</small>`:""}</th>`).join("");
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
  let h = `<div class="meta" style="margin-bottom:12px">Durable facts distilled from what you tell Tini —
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
  let h = `<div class="card"><b>How it works.</b> <span class="r">Every ${d.consolidate_every} exchanges,
    a cheap model reads the unconsolidated ${"<code>chat_log</code>"} and distills it into durable
    <b>facts</b> (semantic) plus one <b>episode</b> (episodic). Batching keeps it cheap and gives the
    summarizer enough context to pick what's worth keeping.</span></div>`;
  h += `<div class="tiles" style="margin-top:12px">
    <div class="tile"><b>${d.chat_pending}</b><span>messages queued</span></div>
    <div class="tile"><b>${d.consolidate_every*2}</b><span>trigger threshold</span></div>
    <div class="tile"><b>${distilled.length}</b><span>facts from consolidation</span></div>
    <div class="tile"><b>${d.episodes.length}</b><span>episodes total</span></div></div>`;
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

const CONNECTION_GROUPS = ["Channels", "Productivity", "Memory", "Tools"];
// "Memory", not "Storage". The registry already calls this group "Memory &
// Storage"; the display map was dropping the half that says what these
// actually are. Notion is the episodic store, Supabase the semantic one, and
// every hosted memory service that joins them is semantic too — none of it is
// generic storage, and Memory is one of the four pillars the rest of the
// dashboard is organised around.
const CONNECTION_GROUP_MAP = {
  "Channels": "Channels",
  "Calendar & Productivity": "Productivity",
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
  const fields = item.fields.map(field => connectionField(item.key, field)).join("");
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
      ${(item.install_command || item.setup_url) ? `<div class="connsetup">
        ${item.install_command?`<code>${esc(item.install_command)}</code>`:""}
        ${item.setup_url?`<a href="${esc(item.setup_url)}" target="_blank" rel="noopener noreferrer">Setup guide ↗</a>`:""}
      </div>` : ""}
      <div class="connection-fields">${fields}</div>
      <footer class="connmodal-actions">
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
    btnEl.innerHTML = `⚡ Quét...`;
  }
  try {
    const res = await fetch("/api/social-leads/scan-now", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ channel_id: channelId })
    });
    const result = await res.json();
    if (result.status === "success") {
      alert(`✅ Quét thành công! Tìm thấy ${result.leads_found} lead mới cho kênh ${channelId.toUpperCase()}`);
      await loadSocialScannerData();
    } else {
      alert("❌ Có lỗi xảy ra: " + (result.error || "Không thể quét"));
    }
  } catch(e) {
    alert("❌ Lỗi kết nối server: " + e);
  } finally {
    if (btnEl) {
      btnEl.disabled = false;
      btnEl.innerHTML = `⚡ Quét ngay`;
    }
  }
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
    
    const tagsHtml = visibleSegs.map(s => `<span class="social-tag-chip">📁 ${esc(s.name)}</span>`).join("") +
      (overflowCount > 0 ? `<span class="social-tag-more">+${overflowCount}</span>` : "");

    // Activity distribution bars (24 hours)
    const act = ch.hourly_activity || [];
    const maxAct = Math.max(...act, 1);
    const barsHtml = act.map(v => {
      const hPct = Math.round((v / maxAct) * 100);
      return `<div class="social-bar-col" style="height:${Math.max(10, hPct)}%" title="${v} leads"></div>`;
    }).join("");

    return `
      <div class="social-card">
        <div class="social-card-head">
          <div class="social-brand-info">
            <div class="social-icon-box">${ch.icon || '📱'}</div>
            <div class="social-title-area">
              <h3>${esc(ch.name)}</h3>
            </div>
          </div>
          
        </div>
        
        <div class="social-desc">${esc(ch.description)}</div>

        <div class="social-metrics-row">
          <div>
            <div class="social-metric-big">
              ${formatNum(ch.total_leads)}
              <span class="social-growth-badge">📈 +${ch.growth_7d_percent}%</span>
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
          <button class="btn-scan-primary" onclick="triggerSocialScan('${ch.id}', this)">⚡ Quét ngay</button>
          <button class="btn-scan-secondary" onclick="openChannelConfigModal('${ch.id}')">⚙️ Cấu hình</button>
        </div>

        <div class="social-card-footer">
          <span>Cập nhật: ${esc(ch.last_scanned_at || '')}</span>
        </div>

      </div>
    `;
  }).join("");

  // Filter leads
  let filteredLeads = socialLeadsData;
  if (socialIntentFilter !== "all") {
    filteredLeads = filteredLeads.filter(l => (l.intent_level || "").toUpperCase() === socialIntentFilter.toUpperCase());
  }

  const leadRows = filteredLeads.map(l => {
    const badgeClass = l.intent_level === "HIGH" ? "intent-high" : l.intent_level === "MEDIUM" ? "intent-medium" : "intent-low";
    const chIcon = l.channel_id === "facebook" ? "👥 FB" : l.channel_id === "threads" ? "# Threads" : "🎵 TikTok";
    return `
      <tr>
        <td><b>${chIcon}</b></td>
        <td><b>${esc(l.author_name)}</b></td>
        <td>
          ${l.phone_number ? `<span style="color:var(--good);font-weight:600">📞 ${esc(l.phone_number)}</span><br>` : ""}
          ${l.email ? `<span style="color:var(--accent)">✉️ ${esc(l.email)}</span>` : '<span class="meta">Chưa có SĐT/Email</span>'}
        </td>
        <td style="max-width:320px;white-space:normal;font-size:12.5px">${esc(l.content_snippet)}</td>
        <td><span class="intent-badge ${badgeClass}">${l.intent_level || 'MEDIUM'} (${l.intent_score}pt)</span></td>
        <td class="meta">${esc((l.posted_at || '').slice(0, 16))}</td>
        <td>
          <a class="subtab" style="padding:2px 8px;font-size:11px" href="${esc(l.author_profile_url || '#')}" target="_blank">Xem Profile ↗</a>
        </td>
      </tr>
    `;
  }).join("");

  const leadsTable = filteredLeads.length ? `
    <div class="scrolly" style="margin-top:12px">
      <table>
        <thead>
          <tr>
            <th>Kênh</th>
            <th>Tên tác giả</th>
            <th>Liên hệ (SĐT / Email)</th>
            <th>Nội dung câu hỏi / bình luận</th>
            <th>Ý định mua (Intent)</th>
            <th>Thời gian</th>
            <th>Thao tác</th>
          </tr>
        </thead>
        <tbody>${leadRows}</tbody>
      </table>
    </div>
  ` : `<div class="card empty">Chưa có lead nào khớp với bộ lọc. Hãy bấm "⚡ Quét ngay" trên card kênh!</div>`;

  return `
    <div class="social-card-grid">${cardsHtml}</div>

    <div style="margin-top:32px">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:12px">
        <h2 style="margin:0">Tệp Lead Thu Thập Được (Scanned Lead Pipeline)</h2>
        <div style="display:flex;gap:8px">
          <button class="pill-grey" style="cursor:pointer;${socialChannelFilter==='all'?'background:var(--accent-soft);color:var(--accent)':''}" onclick="filterSocialChannel('all')">Tất cả kênh</button>
          <button class="pill-grey" style="cursor:pointer;${socialChannelFilter==='facebook'?'background:var(--accent-soft);color:var(--accent)':''}" onclick="filterSocialChannel('facebook')">Facebook</button>
          <button class="pill-grey" style="cursor:pointer;${socialChannelFilter==='threads'?'background:var(--accent-soft);color:var(--accent)':''}" onclick="filterSocialChannel('threads')">Threads</button>
          <button class="pill-grey" style="cursor:pointer;${socialChannelFilter==='tiktok'?'background:var(--accent-soft);color:var(--accent)':''}" onclick="filterSocialChannel('tiktok')">TikTok</button>
        </div>
      </div>

      <div style="display:flex;gap:8px;margin-bottom:12px;align-items:center">
        <span class="meta">Lọc theo Intent:</span>
        <button class="pill-grey" style="cursor:pointer;${socialIntentFilter==='all'?'font-weight:700':''}" onclick="filterSocialIntent('all')">Tất cả</button>
        <button class="pill-green" style="cursor:pointer;${socialIntentFilter==='HIGH'?'border:2px solid var(--good)':''}" onclick="filterSocialIntent('HIGH')">High Intent 🔥</button>
        <button class="intent-medium" style="cursor:pointer;${socialIntentFilter==='MEDIUM'?'border:2px solid var(--accent)':''}" onclick="filterSocialIntent('MEDIUM')">Medium Intent</button>
        <button class="intent-low" style="cursor:pointer;${socialIntentFilter==='LOW'?'border:2px solid var(--ink3)':''}" onclick="filterSocialIntent('LOW')">Low Intent</button>
      </div>

      ${leadsTable}
    </div>
  `;
}

let crmLeadStatsData = { total: 0, new: 0, contacted: 0, responded: 0, won: 0 };
let crmLeadsList = [];
let crmSearchQuery = "";
let crmStatusFilter = "all";
let crmChannelFilter = "all";
let crmActivePopover = null;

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

if (typeof window !== "undefined" && !window._crmPopoverListenerAttached) {
  window._crmPopoverListenerAttached = true;
  document.addEventListener("click", (e) => {
    if (crmActivePopover && !e.target.closest(".filter-pill-wrapper")) {
      crmActivePopover = null;
      const container = document.getElementById("crm-leads-container");
      if (container) container.innerHTML = renderCrmLeadsHTML();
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
    alert("❌ Lỗi khi cập nhật trạng thái: " + e);
  }
}

function exportCrmLeadsToCSV() {
  const headers = ["STT", "Tên khách hàng", "Kênh", "Lý do AI", "SĐT", "Email", "Trạng thái", "Tệp khách hàng"];
  const rows = crmLeadsList.map((l, i) => [
    i + 1,
    `"${l.author_name || ''}"`,
    `"${l.channel_id || ''}"`,
    `"${(l.ai_reason || l.content_snippet || '').replace(/"/g, '""')}"`,
    `"${l.phone_number || ''}"`,
    `"${l.email || ''}"`,
    `"${l.status || 'NEW'}"`,
    `"${l.segment_name || ''}"`
  ]);

  const csvContent = "data:text/csv;charset=utf-8,\uFEFF" + [headers.join(","), ...rows.map(e => e.join(","))].join("\n");
  const encodedUri = encodeURI(csvContent);
  const link = document.createElement("a");
  link.setAttribute("href", encodedUri);
  link.setAttribute("download", `CRM_Leads_Export_${new Date().toISOString().slice(0, 10)}.csv`);
  document.body.appendChild(link);
  link.click();
  document.body.removeChild(link);
}

function openChannelConfigModal(channelId) {
  const channel = (socialChannelsData || []).find(c => c.id === channelId) || {
    id: channelId,
    name: channelId.toUpperCase(),
    icon: '📱',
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
            <div style="font-size:24px">${channel.icon || '📱'}</div>
            <div>
              <h3>Cấu hình tiêu chí tìm kiếm: ${esc(channel.name)}</h3>
              <div style="font-size:12px;color:var(--ink3)">Thiết lập từ khoá & nguồn quét bài đăng/bình luận</div>
            </div>
          </div>
          <button class="crm-modal-close" onclick="closeChannelConfigModal()">✕</button>
        </div>

        <div style="display:flex;flex-direction:column;gap:14px">
          <div>
            <label style="font-size:12.5px;font-weight:600;color:var(--ink);display:block;margin-bottom:6px">
              🔍 Từ khoá lọc bài viết & comment (Keywords):
            </label>
            <textarea id="cfg-keywords" class="fld" style="width:100%;height:80px;border-radius:10px;padding:10px;font-size:13px;line-height:1.4" placeholder="Nhập các từ khoá cách nhau bởi dấu phẩy, ví dụ: cần mua, báo giá, phần mềm CRM, chatbot...">${esc(kwsStr)}</textarea>
            <div style="font-size:11.5px;color:var(--ink3);margin-top:4px">💡 Hệ thống sẽ lọc bài viết/comment chứa ít nhất một trong các từ khoá này.</div>
          </div>

          <div>
            <label style="font-size:12.5px;font-weight:600;color:var(--ink);display:block;margin-bottom:6px">
              🎯 Nguồn quét mục tiêu (Group URLs, Pages, Hashtags):
            </label>
            <textarea id="cfg-sources" class="fld" style="width:100%;height:90px;border-radius:10px;padding:10px;font-size:13px;font-family:var(--mono);line-height:1.4" placeholder="Nhập các đường link nhóm hoặc trang Facebook (mỗi link một dòng)...">${esc(srcsStr)}</textarea>
            <div style="font-size:11.5px;color:var(--ink3);margin-top:4px">🌐 Crawlee & Playwright sẽ truy cập các nhóm/trang này để thu thập bài viết mới.</div>
          </div>

          <div style="background:var(--accent-soft);color:var(--accent);padding:12px;border-radius:10px;font-size:12.5px;line-height:1.45">
            ⚡ Khi bấm <b>"Lưu & Quét ngay"</b>, worker sẽ chạy Playwright quét các nguồn trên theo danh sách từ khoá bạn đã thiết lập và tự động phân loại <b>Software Leads</b> vào database.
          </div>
        </div>

        <div style="display:flex;gap:10px;justify-content:flex-end;margin-top:10px;padding-top:12px;border-top:1px solid var(--line)">
          <button class="save" style="background:var(--bg);color:var(--ink);border:1px solid var(--line2);border-radius:8px;padding:8px 16px" onclick="closeChannelConfigModal()">Hủy</button>
          <button class="save" style="background:var(--panel);color:var(--ink);border:1px solid var(--line2);border-radius:8px;padding:8px 16px" onclick="saveChannelConfig('${channel.id}', false)">💾 Lưu cấu hình</button>
          <button class="btn-scan-primary" style="border-radius:8px;padding:8px 18px" onclick="saveChannelConfig('${channel.id}', true)">⚡ Lưu & Quét ngay</button>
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
  if (!kwEl || !srcEl) return;

  const rawKws = kwEl.value.split(",").map(s => s.trim()).filter(Boolean);
  const rawSrcs = srcEl.value.split("\n").map(s => s.trim()).filter(Boolean);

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
        alert("✅ Đã lưu cấu hình tìm kiếm cho kênh " + channelId);
      }
    } else {
      alert("❌ Lỗi khi lưu cấu hình: " + (data.error || "Unknown"));
    }
  } catch(e) {
    alert("❌ Lỗi kết nối server: " + e);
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

  let chIcon = "👥 Facebook";
  if (lead.channel_id === "linkedin") { chIcon = "💼 LinkedIn"; }
  else if (lead.channel_id === "threads") { chIcon = "# Threads"; }
  else if (lead.channel_id === "google_maps") { chIcon = "📍 Google Maps"; }
  else if (lead.channel_id === "tiktok") { chIcon = "🎵 TikTok"; }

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
                <span class="intent-badge intent-${intentLevel.toLowerCase()}">🔥 ${intentLevel} (${intentScore}/100)</span>
              </div>
            </div>
          </div>
          <button class="crm-modal-close" onclick="closeLeadDetailModal()">✕</button>
        </div>

        <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;background:var(--bg);padding:12px;border-radius:10px;border:1px solid var(--line)">
          <div>
            <div style="font-size:11px;color:var(--ink3);margin-bottom:2px">SỐ ĐIỆN THOẠI</div>
            <div style="font-size:13.5px;font-weight:600;color:var(--ink)">
              ${lead.phone_number ? `📞 ${esc(lead.phone_number)}` : '<span style="color:var(--ink3);font-weight:400">Chưa có SĐT</span>'}
            </div>
          </div>
          <div>
            <div style="font-size:11px;color:var(--ink3);margin-bottom:2px">EMAIL LIÊN HỆ</div>
            <div style="font-size:13.5px;font-weight:600;color:var(--accent)">
              ${lead.email ? `✉️ ${esc(lead.email)}` : '<span style="color:var(--ink3);font-weight:400">Chưa có Email</span>'}
            </div>
          </div>
        </div>

        <div style="display:flex;gap:10px;flex-wrap:wrap">
          <a href="${postUrl}" target="_blank" rel="noopener" class="post-link-btn" style="flex:1;justify-content:center;padding:8px 14px;font-size:13px">
            🔗 Mở bài đăng gốc trên ${lead.channel_id.toUpperCase()} ↗
          </a>
          <button class="save" style="background:var(--bg);color:var(--ink);border:1px solid var(--line2);border-radius:8px;padding:8px 14px;font-size:12.5px" onclick="navigator.clipboard.writeText('${esc(postUrl)}');alert('Đã copy link bài đăng!')">
            📋 Copy Link
          </button>
        </div>

        <div>
          <div style="font-size:12px;font-weight:600;color:var(--ink);margin-bottom:4px">🤖 Phân tích AI Intent & Nhu cầu Lead:</div>
          <div style="background:var(--accent-soft);color:var(--accent);padding:10px 12px;border-radius:8px;font-size:13px;font-weight:500;line-height:1.4">
            ${esc(lead.ai_reason || '✨ ' + lead.content_snippet)}
          </div>
        </div>

        <div>
          <div style="font-size:12px;font-weight:600;color:var(--ink);margin-bottom:4px">💬 Nội dung bài viết / bình luận thu được:</div>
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

function renderCrmLeadsHTML() {
  const formatNum = (n) => String(n || 0).replace(/\B(?=(\d{3})+(?!\d))/g, " ");

  const tilesHtml = `
    <div style="display:grid;grid-template-columns:repeat(auto-fill, minmax(140px, 1fr));gap:16px;margin-bottom:24px">
      <div style="background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px 14px">
        <div style="font-size:19px;font-weight:600;color:var(--ink);margin-bottom:6px">${formatNum(crmLeadStatsData.total)}</div>
         <div style="font-size:11.5px;color:var(--ink2);display:flex;align-items:center;gap:6px">📇 Tổng Lead</div>
      </div>
      <div style="background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px 14px">
        <div style="font-size:19px;font-weight:600;color:var(--ink);margin-bottom:6px">${formatNum(crmLeadStatsData.new)}</div>
         <div style="font-size:11.5px;color:var(--ink2);display:flex;align-items:center;gap:6px">🆕 Vừa quét</div>
      </div>
      <div style="background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px 14px">
        <div style="font-size:19px;font-weight:600;color:var(--ink);margin-bottom:6px">${formatNum(crmLeadStatsData.contacted)}</div>
         <div style="font-size:11.5px;color:var(--ink2);display:flex;align-items:center;gap:6px">📞 Đã liên hệ</div>
      </div>
      <div style="background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px 14px">
        <div style="font-size: 19px;font-weight:600;color:var(--ink);margin-bottom:6px">${formatNum(crmLeadStatsData.responded)}</div>
         <div style="font-size:11.5px;color:var(--ink2);display:flex;align-items:center;gap:6px">↩️ Phản hồi</div>
      </div>
      <div style="background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px 14px">
        <div style="font-size:19px;font-weight:600;color:var(--ink);margin-bottom:6px">${formatNum(crmLeadStatsData.won)}</div>
         <div style="font-size:11.5px;color:var(--ink2);display:flex;align-items:center;gap:6px">🥇 Thành công</div>
      </div>
    </div>
  `;

  // Filter Lead List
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
  if (crmStatusFilter !== "all") {
    filtered = filtered.filter(l => l.status === crmStatusFilter);
  }
  if (crmChannelFilter !== "all") {
    filtered = filtered.filter(l => l.channel_id === crmChannelFilter);
  }

  const tableRows = filtered.map((l, idx) => {
    let chIcon = "👥";
    if (l.channel_id === "linkedin") { chIcon = "💼 LinkedIn"; }
    else if (l.channel_id === "threads") { chIcon = "# Threads"; }
    else if (l.channel_id === "google_maps") { chIcon = "📍 Google Maps"; }
    else if (l.channel_id === "tiktok") { chIcon = "🎵 TikTok"; }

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
        <td>
          <div style="display:flex;align-items:center;gap:6px; flex-wrap:wrap">
            
            ${l.email ? `<span style="color:var(--accent);font-weight:500"> ${esc(l.email)}</span>` : ""} 
            <button title="Gửi tin nhắn" onclick="alert('Gửi tin nhắn Zalo/SMS cho ${esc(l.author_name)}')" style="background:none;border:none;cursor:pointer;opacity:.6">💬</button><br>
            ${l.phone_number ? `<span style="color:var(--ink);font-weight:600"> ${esc(l.phone_number)}</span>` : ""}
            <button title="Copy contact" onclick="navigator.clipboard.writeText('${esc(l.phone_number||l.email)}')" style="background:none;border:none;cursor:pointer;opacity:.6">📋</button>
            
          </div>
        </td>
        <td>${statusSelect}</td>
        <td><span class="segment-tag-pill">${esc(l.segment_name || 'Social Leads')}</span></td>
        <td>
          <div style="display:flex;gap:6px;align-items:center">
            <button class="btn-detail-view" onclick="openLeadDetailModal(${l.id})" title="Xem chi tiết lead">👁️</button>
            <button title="Sửa" onclick="alert('Chỉnh sửa lead #${l.id}')" style="background:none;border:none;cursor:pointer;color:var(--accent)">✏️</button>
            <button title="Xoá" onclick="alert('Xoá lead #${l.id}')" style="background:none;border:none;cursor:pointer;color:var(--bad)">🗑️</button>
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
    facebook: "👥 Facebook",
    linkedin: "💼 LinkedIn",
    threads: "# Threads",
    google_maps: "📍 Google Maps",
    tiktok: "🎵 TikTok"
  };

  const isStatusActive = crmStatusFilter !== "all";
  const statusPillHtml = `
    <div class="filter-pill-wrapper">
      <div class="filter-pill ${isStatusActive ? 'active' : ''}" onclick="toggleCrmPopover('status', event)">
        <span class="pill-label">Trạng thái:</span>
        <span class="pill-val">${statusMap[crmStatusFilter] || crmStatusFilter}</span>
        ${isStatusActive ? `<span class="pill-clear" title="Xoá bộ lọc" onclick="clearCrmFilter('status', event)">✕</span>` : `<span class="pill-arrow">▾</span>`}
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
        ${isChannelActive ? `<span class="pill-clear" title="Xoá bộ lọc" onclick="clearCrmFilter('channel', event)">✕</span>` : `<span class="pill-arrow">▾</span>`}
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

  return `
    ${tilesHtml}

    <div class="crm-filter-bar">
      <div class="crm-filter-left">
        <div class="crm-search-box">
          <span class="crm-search-icon">🔍</span>
          <input class="crm-search-input" placeholder="Tìm tên, SĐT/email, nội dung..." value="${esc(crmSearchQuery)}" oninput="crmSearchQuery=this.value;document.getElementById('crm-leads-container').innerHTML=renderCrmLeadsHTML()">
        </div>

        <div class="crm-pill-group">
          ${statusPillHtml}
          ${channelPillHtml}
        </div>
      </div>

      <div>
        <button class="filter-pill" style="font-weight:600;background:var(--panel)" onclick="exportCrmLeadsToCSV()">
          📥 Xuất Excel (${filtered.length})
        </button>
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
            <th>Tệp khách hàng</th>
            <th style="width:120px">Thao tác</th>
          </tr>
        </thead>
        <tbody>${tableRows}</tbody>
      </table>
    </div>
  `;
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
  } catch (error) {
    container.innerHTML = `<div class="card empty">Unable to load knowledge sources.</div>`;
    console.error("Failed to load knowledge sources:", error);
  }
}

function openKnowledgeUploadModal() {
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
      </section>
    </div>
  `;
  setTimeout(() => {
    const firstInput = root.querySelector("#knowledge-file") || root.querySelector(".connmodal-close");
    firstInput?.focus();
  }, 0);
}

function closeKnowledgeUploadModal() {
  editing = false;
  const root = document.getElementById("knowledge-modal-root");
  if (root) root.innerHTML = "";
  if (activeView === "crm") render();
}

function setKnowledgeViewMode(mode) {
  if (mode !== "table" && mode !== "map") return;
  knowledgeViewMode = mode;
  const container = document.getElementById("knowledge-sources-container");
  if (container) container.innerHTML = renderKnowledgeHTML();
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
  const content = knowledgeViewMode === "map" ? renderKnowledgeMap(filtered) : renderKnowledgeTable(filtered);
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
        ${renderKnowledgeGroups()}
        <button class="save" style="white-space:nowrap" onclick="openKnowledgeUploadModal()">Add source</button>
      </div>
    </div>
    ${content}
    <div id="knowledge-modal-root"></div>
  `;
}

const VIEWS = {
  crm(d, sub){
    const activeSub = sub || "scan";
    const subtabs = subtabBar("crm", [["scan", "SCAN"], ["leads", "LEAD"], ["knowledge", "KNOWLEDGE"]], activeSub);

    if (activeSub === "leads") {
      setTimeout(loadCrmLeadsData, 50);
      return subtabs + `<div id="crm-leads-container">${renderCrmLeadsHTML()}</div>`;
    }
    if (activeSub === "knowledge") {
      setTimeout(loadKnowledgeData, 50);
      return subtabs + `<div id="knowledge-sources-container">${renderKnowledgeHTML()}</div>`;
    }

    setTimeout(loadSocialScannerData, 50);
    return subtabs + `<div id="social-scanner-view-container">${renderSocialScannerHTML()}</div>`;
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
      ["usage","LLM usage",(d.turns||[]).flatMap(t => t.llm_calls||[]).filter(call => call.provider && call.usage).length]];
    let h = subtabBar("memory", tabs, sub);
    if (sub==="semantic") return h + memSemantic(d);
    if (sub==="usage") return h + memUsage(d);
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
