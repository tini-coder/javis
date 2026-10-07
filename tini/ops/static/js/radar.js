// tini dashboard — CRM > Signals: the Content Radar page.
// One button runs `tini radar` on the server (tini/ops/radar.py, in the background: a run
// takes a minute or more). Every scan is its own section, newest first, and each idea in it
// is its own card: flag an idea to pin it under "Flagged" at the top, or delete it.
// Data comes from GET /api/radar (tini/ops/radar_ideas.py); flag/delete POST /api/radar/idea.
// Classic <script>, shared global scope.

let radarData = null;   // {running, error, started_at, flagged:[idea], runs:[{id, created_at, notes, ideas:[idea]}]}
let radarPoll = null;

(function injectRadarStyle(){
  const el = document.createElement("style");
  el.id = "radar-style";
  el.textContent = `
.radar-run,.radar-pinned{margin-top:22px}
.radar-run h3,.radar-pinned h3{margin:0 0 10px;font-size:13px;font-weight:650;display:flex;align-items:baseline;gap:8px}
.radar-run h3 span,.radar-pinned h3 span{font-size:11.5px;font-weight:500;color:var(--ink3)}
.radar-ideas{display:flex;flex-direction:column;gap:10px}
.radar-idea{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:14px 16px}
.radar-idea.flagged{border-color:var(--accent);background:var(--accent-soft)}
.radar-idea-head{display:flex;align-items:flex-start;justify-content:space-between;gap:12px}
.radar-idea-head h4{margin:0;font-size:14px;line-height:1.4;font-weight:650}
.radar-idea-actions{display:flex;gap:4px;flex-shrink:0}
.radar-act{background:none;border:1px solid transparent;border-radius:7px;padding:5px 6px;cursor:pointer;color:var(--ink3);display:grid;place-items:center}
.radar-act:hover{background:var(--bg);border-color:var(--line);color:var(--ink)}
.radar-act.flag.on{color:var(--accent)}
.radar-act.flag.on svg{fill:currentColor}
.radar-act.del:hover{color:var(--bad)}
.radar-fields{margin:10px 0 0;display:grid;grid-template-columns:max-content 1fr;gap:6px 14px;font-size:12.5px;line-height:1.5}
.radar-fields dt{color:var(--ink3);font-size:11px;font-weight:650;text-transform:uppercase;letter-spacing:.04em;padding-top:2px}
.radar-fields dd{margin:0;color:var(--ink);overflow-wrap:anywhere}
.radar-from{margin-top:8px;font-size:11px;color:var(--ink3)}
.radar-notes{margin-top:10px;font-size:12.5px}
.radar-notes summary{cursor:pointer;color:var(--ink2)}
.radar-notes .card{margin-top:8px}
@media (max-width:640px){.radar-fields{grid-template-columns:1fr}.radar-fields dt{padding-top:0}}`;
  document.head.appendChild(el);
})();

// 2026-10-03 18:20:11 -> 03/10/2026 18:20
function radarWhen(iso){
  const m = /^(\d{4})-(\d{2})-(\d{2})[ T](\d{2}):(\d{2})/.exec(iso || "");
  return m ? `${m[3]}/${m[2]}/${m[1]} ${m[4]}:${m[5]}` : (iso || "");
}

// Reports cite sources as bare URLs; renderMarkdown only links [text](url).
// Runs on escaped HTML; a URL must follow space, "(" or a tag's ">", so one
// already inside href="..." (preceded by a quote) is left alone.
function radarLinkify(html){
  return html.replace(/(^|[\s(>])(https?:\/\/[^\s<)]+)/g,
    (m, pre, url) => `${pre}<a href="${url}" target="_blank" rel="noopener">${url}</a>`);
}

function radarIdeaHTML(idea, pinned){
  const fields = (idea.fields || []).map(f => `
      <dt>${esc(f.label || "")}</dt><dd>${radarLinkify(esc(f.text || ""))}</dd>`).join("");
  return `<article class="radar-idea ${idea.flagged ? "flagged" : ""}" data-idea="${idea.id}">
    <div class="radar-idea-head">
      <h4>${esc(idea.title)}</h4>
      <div class="radar-idea-actions">
        <button class="radar-act flag ${idea.flagged ? "on" : ""}" type="button"
          title="${idea.flagged ? "Unflag" : "Flag: pin to the top"}"
          onclick="radarIdeaAction(${idea.id}, '${idea.flagged ? "unflag" : "flag"}')">${icon("flag")}</button>
        <button class="radar-act del" type="button" title="Delete idea"
          onclick="radarIdeaAction(${idea.id}, 'delete')">${icon("trash-2")}</button>
      </div>
    </div>
    ${fields ? `<dl class="radar-fields">${fields}</dl>` : ""}
    ${pinned ? `<div class="radar-from">from the scan of ${esc(radarWhen(idea.run_at))}</div>` : ""}
  </article>`;
}

function radarRunHTML(run){
  const n = run.ideas.length;
  const notes = run.notes
    ? `<details class="radar-notes"><summary>${n ? "Worth watching, new repos and notes" : "Report"}</summary>
        <div class="card radar-report">${radarLinkify(renderMarkdown(run.notes))}</div></details>` : "";
  return `<section class="radar-run">
    <h3>Scan ${esc(radarWhen(run.created_at))} <span>${n} idea${n === 1 ? "" : "s"}</span></h3>
    ${n ? `<div class="radar-ideas">${run.ideas.map(i => radarIdeaHTML(i, false)).join("")}</div>` : ""}
    ${notes}
  </section>`;
}

function renderRadarHTML(){
  if (!radarData) return `<div class="card empty">Loading content radar...</div>`;
  const {running, error, started_at, flagged = [], runs = []} = radarData;
  const ideaCount = runs.reduce((n, r) => n + r.ideas.length, 0) + flagged.length;
  const status = running
    ? `Running since ${esc(started_at)} - scanning YouTube, Hacker News, GitHub and your channel...`
    : error ? `Last run: ${esc(error)}`
    : runs.length || flagged.length ? `${runs.length} scan(s), ${ideaCount} idea(s)` : "No reports yet";
  const pinned = flagged.length
    ? `<section class="radar-pinned"><h3>${icon("flag")} Flagged <span>${flagged.length}</span></h3>
        <div class="radar-ideas">${flagged.map(i => radarIdeaHTML(i, true)).join("")}</div></section>` : "";
  return `<div class="radar-page">
    <div class="radar-head">
      <div>
        <h2>Content Radar</h2>
        <p class="radar-status ${error && !running ? "err" : ""}">${status}</p>
      </div>
      <button class="btn-scan-primary" onclick="runRadar()" ${running ? "disabled" : ""}>
        ${running ? "Running..." : "Run content radar"}</button>
    </div>
    ${pinned}
    ${runs.map(radarRunHTML).join("")}
    ${!runs.length && !flagged.length ? `<div class="card empty">No reports yet. Press "Run content radar" to make the first one.</div>` : ""}
  </div>`;
}

function paintRadar(){
  const el = document.getElementById("radar-container");
  if (el) el.innerHTML = renderRadarHTML();
}

async function loadRadar(){
  try {
    const res = await fetch("/api/radar");
    radarData = res.ok ? await res.json()
      : {running:false, error:`HTTP ${res.status}`, flagged:[], runs:[]};
  } catch(e){ radarData = {running:false, error:String(e), flagged:[], runs:[]}; }
  paintRadar();
  if (D) {   // keep the sidebar badge in step without waiting for the next dashboard poll
    D.radar = {running: radarData.running, error: radarData.error, started_at: radarData.started_at,
               finished_at: radarData.finished_at};
    paintRadarBadge();
  }
  // Poll only while a run is in flight; stop as soon as it lands.
  clearTimeout(radarPoll);
  if (radarData.running) radarPoll = setTimeout(loadRadar, 3000);
}

async function runRadar(){
  try {
    await fetch("/api/radar/run", {method:"POST", headers:{"Content-Type":"application/json"}, body:"{}"});
  } catch(e){ /* loadRadar below shows the server's state either way */ }
  loadRadar();
}

// flag | unflag | delete one idea, then repaint from the server's state.
async function radarIdeaAction(id, action){
  if (action === "delete" && !confirm("Delete this idea? This cannot be undone.")) return;
  try {
    const res = await fetch("/api/radar/idea", {method:"POST", headers:{"Content-Type":"application/json"},
      body: JSON.stringify({id, action})});
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
  } catch(e){
    alert("Could not update the idea: " + e.message);
  }
  loadRadar();
}
