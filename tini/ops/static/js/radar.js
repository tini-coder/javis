// tini dashboard — CRM > Signals: the Content Radar page.
// One button runs `tini radar` on the server (tini/ops/radar.py, in the
// background — a run takes a minute or more); the list below is every saved
// report in .tini/radar/, newest first. Classic <script>, shared global scope.

let radarData = null;          // {running, error, started_at, reports:[{date, content}]}
let radarOpen = null;          // date of the report shown in full
let radarPoll = null;

function renderRadarHTML(){
  if (!radarData) return `<div class="card empty">Loading content radar...</div>`;
  const {running, error, started_at, reports} = radarData;
  const status = running
    ? `Running since ${esc(started_at)} - scanning YouTube, Hacker News, GitHub and your channel...`
    : error ? `Last run: ${esc(error)}`
    : reports.length ? `${reports.length} report(s) saved` : "No reports yet";
  const open = reports.find(r => r.date === radarOpen) || reports[0];
  const list = reports.map(r => `
      <div class="radar-item ${open && r.date === open.date ? "on" : ""}" onclick="openRadarReport('${esc(r.date)}')">
        <b>${esc(r.date)}</b><span>${esc(radarFirstIdea(r.content))}</span>
      </div>`).join("");
  return `<div class="radar-page">
    <div class="radar-head">
      <div>
        <h2>Content Radar</h2>
        <p class="radar-status ${error && !running ? "err" : ""}">${status}</p>
      </div>
      <button class="btn-scan-primary" onclick="runRadar()" ${running ? "disabled" : ""}>
        ${running ? "Running..." : "Run content radar"}</button>
    </div>
    ${reports.length ? `<div class="radar-body">
      <div class="radar-list">${list}</div>
      <div class="card radar-report">${radarLinkify(renderMarkdown(open.content))}</div>
    </div>` : `<div class="card empty">No reports yet. Press "Run content radar" to make the first one.</div>`}
  </div>`;
}

// Reports cite sources as bare URLs; renderMarkdown only links [text](url).
// Runs on escaped HTML; a URL must follow space, "(" or a tag's ">", so one
// already inside href="..." (preceded by a quote) is left alone.
function radarLinkify(html){
  return html.replace(/(^|[\s(>])(https?:\/\/[^\s<)]+)/g,
    (m, pre, url) => `${pre}<a href="${url}" target="_blank" rel="noopener">${url}</a>`);
}

// The first idea's title, as a one-line preview in the list.
function radarFirstIdea(md){
  const m = /^###\s+(.+)$/m.exec(md || "");
  return m ? m[1] : "";
}

function paintRadar(){
  const el = document.getElementById("radar-container");
  if (el) el.innerHTML = renderRadarHTML();
}

async function loadRadar(){
  try {
    const res = await fetch("/api/radar");
    radarData = res.ok ? await res.json()
      : {running:false, error:`HTTP ${res.status}`, reports:[]};
  } catch(e){ radarData = {running:false, error:String(e), reports:[]}; }
  paintRadar();
  // Poll only while a run is in flight; stop as soon as it lands.
  clearTimeout(radarPoll);
  if (radarData.running) radarPoll = setTimeout(loadRadar, 3000);
}

async function runRadar(){
  try {
    await fetch("/api/radar/run", {method:"POST", headers:{"Content-Type":"application/json"}, body:"{}"});
  } catch(e){ /* loadRadar below shows the server's state either way */ }
  radarOpen = null;   // show the new report when it arrives
  loadRadar();
}

function openRadarReport(date){
  radarOpen = date;
  paintRadar();
}
