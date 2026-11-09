// tini dashboard — render/refresh loop, resizers/chrome, voice, bootstrap (LOADS LAST).
// Split out of app.js: classic <script>, shared global scope (no build
// step, no modules). Load order + rules: static/README.md.

let activeView = null, activeSub = null;
// The hash keys stay as they are — #settings is linked from graph.js, views.js,
// the README and DEMO-CHECKLIST, and from anyone's bookmark. Only the LABEL
// moved: after the Connections registry took keys, providers and integrations
// out of that page, what remained was two switches that change how a turn runs,
// which is a behaviour, not a setting.
const TITLES = {chat:"Chat & watch", ops:"LLM Ops",
                crm:"CRM — Overview",
                "crm/overview":"CRM — Overview",
                "crm/scan":"CRM — Scan Social Leads",
                "crm/leads":"CRM — Quản lý tệp Lead",
                "crm/contacts":"CRM — Contact",
                "crm/signals":"CRM — Content Radar",
                "crm/workflows":"CRM — Workflows",
                "crm/workflows/new":"CRM — New workflow",
                "crm/knowledge":"Memory — Knowledge sources",
                "crm/knowledge/sequence":"Sequence Builder",
                "crm/facebook":"SOCIAL — Facebook Group",
                "crm/youtube":"SOCIAL — YouTube",
                "crm/affiliate":"SOCIAL — Affiliate",
                "ops/evals":"LLM Ops — Offline evals",
                "ops/live":"LLM Ops — Live turn data",
                "ops/feedback":"LLM Ops — User feedback",
                "ops/harness":"LLM Ops — Harness version",
                graph:"Graph workflows — structure around the loop",
                // Keyed by view AND sub for the Arena, now that the sidebar
                // names the two races separately. A single title covering both
                // was right while they hid behind sub-tabs; with two nav rows
                // it reads as a page that does not know which one you clicked.
                compare:"Arena — race models and memory through the same loop",
                "compare/models":"Model race — ten brains, one harness",
                "compare/memory":"Memory race — one brain, five places to put facts",
                "compare/jev":"JEV vs baseline — the same evaluation, two methods",
                settings:"Behaviour — how a turn runs",
                knowledge:"Memory — Knowledge sources",
                roles:"Roles & access",
                users:"Users",
                database:"Database — everything Tini stores (state.db)"};
// Scan / Lead / Contact badges. The numbers arrive with /api/data (D.crm_counts), so they show on
// every page without a request of their own; a page that changes them (status change, new contact)
// updates D.crm_counts and calls this instead of waiting for the next poll.
function paintCrmCounts(){
  const c = (D && D.crm_counts) || {};
  [["n-crm", c.new], ["n-leads", c.leads], ["n-contacts", c.contacts]].forEach(([id, n]) => {
    const el = document.getElementById(id);
    if (el) el.textContent = Number(n || 0).toLocaleString();
  });
}
// The Signals link shows the Content Radar's state wherever you are: a spinner while a run is going,
// a check when it finished, an alert when it failed. Opening Signals acknowledges a finished run.
// The state is kept here, not read from D, so a dashboard poll that lacks it (a server that predates
// the field, or a slow reply) cannot wipe it, and a run seen ending is a finished run even when the
// server sent no timestamp.
const RADAR_ICONS = ["run", "done", "fail"].reduce((icons, kind) => {
  const body = {run: '<path d="M21 12a9 9 0 1 1-6.219-8.56"/>',
                done: '<circle cx="12" cy="12" r="10"/><path d="m9 12 2 2 4-4"/>',
                fail: '<circle cx="12" cy="12" r="10"/><path d="M12 8v4M12 16h.01"/>'}[kind];
  icons[kind] = `<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">${body}</svg>`;
  return icons;
}, {});
let radarState = {running: false, error: "", finished_at: ""};
function setRadarState(next){
  if (!next) return;
  const wasRunning = radarState.running;
  radarState = {running: !!next.running, error: next.error || "", finished_at: next.finished_at || ""};
  if (wasRunning && !radarState.running && !radarState.finished_at) radarState.finished_at = new Date().toISOString();
}
function paintRadarBadge(acknowledge = false){
  const el = document.getElementById("n-signals");
  if (!el) return;
  const r = radarState;
  let seen = "";
  try { seen = localStorage.getItem("tini-radar-seen") || ""; } catch (e) { /* storage off: badge just stays */ }
  if (acknowledge && r.finished_at && !r.running) {
    seen = r.finished_at;
    try { localStorage.setItem("tini-radar-seen", seen); } catch (e) { /* ignore */ }
  }
  const kind = r.running ? "run" : (r.finished_at && r.finished_at !== seen) ? (r.error ? "fail" : "done") : "";
  // Touch the DOM only when something changed: replacing the svg every poll made the spinner restart (a blink).
  const sig = kind + "|" + (kind === "fail" ? r.error : "");
  if (el.dataset.sig === sig) return;
  el.dataset.sig = sig;
  el.className = "n nav-status" + (kind ? " " + kind : "");
  el.innerHTML = kind ? RADAR_ICONS[kind] : "";
  el.title = {run: "Content radar đang chạy", done: "Content radar đã chạy xong", fail: r.error || ""}[kind] || "";
}
function render(){
  if (!D) return;
  const routeParts = (location.hash||"#overview").slice(1).split("/");
  let v = routeParts.shift();
  let subRaw = routeParts.join("/");
  // Preserve shared links and old bookmarks while keeping all operational
  // metrics under one Ops surface.
  if (v === "feedback") { v = "ops"; subRaw = "feedback"; }
  if (v === "knowledge") { v = "crm"; subRaw = "knowledge"; }
  if (v === "crm" && subRaw === "knowledge") { v = "memory"; subRaw = "knowledge"; }
  if (v === "crm" && (subRaw === "gmail" || !subRaw)) { subRaw = "overview"; }
  const sub = subRaw || null;
  const view = VIEWS[v] ? v : "overview";
  const effSub = sub || (view === "compare" ? "models" : view === "ops" ? "live" : null);
  const subChanged = effSub !== activeSub || view !== activeView;
  activeView = view; activeSub = effSub;
  // Two nav rows can share a view, so a row that names a sub only lights up
  // for that sub. Without the fallback, landing on bare #compare would light
  // NEITHER race and the sidebar would show no current page at all.
  document.querySelectorAll("nav a").forEach(a=>a.classList.toggle("on",
    a.dataset.v === view && (!a.dataset.sub || a.dataset.sub === effSub)));
  const pageHead = document.querySelector(".pagehead");
  const isOverviewShell = view === "crm" && effSub === "overview";
  if (pageHead) pageHead.style.display = isOverviewShell ? "none" : "";
  document.getElementById("title").textContent =
    TITLES[`${view}/${effSub}`] || (String(effSub || "").startsWith("workflows/") && "CRM — Edit workflow")
    || TITLES[view] || view[0].toUpperCase()+view.slice(1);
  if (view === "overview" || view === "graph"){
    // don't rebuild mid-animation or the glowing SVG gets wiped
    if (activeView !== view || !animating){ document.getElementById("view").innerHTML = VIEWS[view](D); }
  } else if ((view === "roles" || view === "users") && !subChanged){
    // Role forms contain several controls and must survive the 5s data poll.
  } else if ((view === "memory" || view === "settings" || view === "database" || view === "compare" || view === "models" || view === "connections" || view === "tools" || view === "crm") && editing && !subChanged){
    // don't wipe an in-progress edit on the 5s refresh — but DO switch sub-tabs
  } else if (view === "crm" && effSub === "signals" && !subChanged && document.getElementById("radar-container")){
    // Preserve the open report and run status while the dashboard refreshes data.
  } else if (view === "crm" && String(effSub || "").startsWith("workflows") && !subChanged
             && document.querySelector("#workflow-page, #sequence-builder-container")){
    // Keep the builder canvas and ticked leads; js/workflows.js repaints itself.
  } else if (view === "crm" && effSub === "leads" && !subChanged && document.getElementById("crm-leads-container")){
    // Preserve open lead filters and menus while the dashboard refreshes data.
  } else if (view === "crm" && effSub === "contacts" && !subChanged && document.getElementById("crm-contacts-container")){
    // Keep the contact search text while the dashboard refreshes data.
  } else if (view === "crm" && effSub === "knowledge" && !subChanged && typeof knowledgeViewMode !== "undefined" && knowledgeViewMode === "vault"){
    // Preserve the interactive markdown vault graph and its animation loop
  } else if (view === "crm" && effSub === "overview" && !subChanged && document.getElementById("crm-overview-container")){
    // Preserve the overview and its embedded interactive vault graph on 5s poll
  } else {
    editing = false;
    // Rebuilding #view innerHTML resets the scroll. On a same-view refresh (the
    // 5s poll, a sort click) keep the reader where they were — only jump to top
    // on an actual navigation (subChanged), where top is correct.
    const main = document.querySelector("main");
    const keepScroll = !subChanged && main;
    const y = keepScroll ? main.scrollTop : 0;
    document.getElementById("view").innerHTML = VIEWS[view](D, effSub);
    if (keepScroll) main.scrollTop = y;
  }
  if (view === "roles" && (subChanged || !document.getElementById("role-list")?.dataset.loaded)) loadRoles();
  if (view === "users" && (subChanged || !document.getElementById("user-list")?.dataset.loaded)) loadUsers();
  // Nav group visibility: a class on <html> (set early from the cache in
  // index.html <head>), updated here from the real settings and re-cached.
  const groups = {system: !(D.settings && D.settings.show_system === false),
                  arena: !(D.settings && D.settings.show_arena === false)};
  document.documentElement.classList.toggle("hide-system", !groups.system);
  document.documentElement.classList.toggle("hide-arena", !groups.arena);
  try { localStorage.setItem("tini-nav-groups", JSON.stringify(groups)); } catch (e) { /* storage off */ }
  refreshIcons();

  document.getElementById("model").textContent = `${D.provider} · ${D.model}`;
  paintCrmCounts();
  setRadarState(D.radar);
  paintRadarBadge(view === "crm" && effSub === "signals" && subChanged);
  document.getElementById("n-gw").textContent = (D.chat_log||[]).length;
  document.getElementById("n-loop").textContent = D.stats.turns;
  document.getElementById("n-graph").textContent =
    (D.graph && (D.graph.stats.quick + D.graph.stats.full + (D.graph.stats.hard || 0))) || "";
  document.getElementById("n-mem").textContent = D.facts.length + D.episodes.length;
  document.getElementById("n-tools").textContent = D.calendar.length + D.outbox.length;
  document.getElementById("n-db").textContent = (D.db && D.db.all_tables.length) || "";
  document.getElementById("n-ops").textContent = D.stats.tool_errors || (D.eval_report ? "" : "!");
}
let lastFetch = Date.now();
let lastCompareLoad = 0;   // throttle the Compare scoreboard self-heal to ~5s
function tickLive(){
  if (!D) return;
  const ago = Math.round((Date.now()-lastFetch)/1000);
  document.getElementById("sub").innerHTML =
    `<span class="live"><span class="dot"></span>live</span> · updated ${ago}s ago`;
}
let dockRestored = false;
async function restoreDock(){
  // On page load the dock is empty even though the current thread has messages
  // — restore them so a refresh never looks like it lost the chat.
  dockRestored = true;
  const sid = D && D.current_session;
  if (!sid) return;
  if (!liveView) liveView = sid;
  if (!SESSION || SESSION === "default") SESSION = sid;
  if (!CHAT.length) await loadThreadInto(sid, {setSession: true});
}
async function refresh(){
  if (!AUTH){ await authState(); }
  if (!AUTH || !AUTH.user) return;
  try {
    D = await (await fetch("/api/data")).json();
    lastFetch = Date.now();
    render(); tickLive();
    syncModelChip();  // keep the dock's model pill in sync with the active brain
    applyTele();      // reflect the stats on/off choice (default on)
    if (canUseChat()) {
      if (!liveView && D && D.current_session) liveView = D.current_session;
      syncLiveView();   // live-update the active conversation (e.g. new phone messages)
      if (!dockRestored) restoreDock();
    } else if (!dockRestored) {
      dockRestored = true;
      showChatPermissionMessage();
    }
    // Self-heal the Compare scoreboard: it otherwise only loads on tab-open and
    // after a race, so a slow/interrupted race (or a server blip) can leave it
    // showing a partial set. Re-pull the server totals while viewing the tab —
    // but never mid-race (that's the live fold's job) or mid-edit, and at most
    // every ~5s so we don't hammer the endpoint on the faster render ticks.
    if (activeView === "compare" && !compareState.running && !editing
        && Date.now() - lastCompareLoad > 5000){
      lastCompareLoad = Date.now();
      loadCompareHistory();
    }
  } catch(e){ /* server restarting — keep showing last data */ }
}
// --- resizable columns: drag the thin handle between nav|main and main|dock.
// Width lives in a CSS var + localStorage, so it survives refreshes.
function wireResizer(id, cssVar, key, fromRight, min, max){
  const el = document.getElementById(id);
  if (!el) return;
  el.onmousedown = e => {
    e.preventDefault();
    document.body.classList.add("resizing");
    const move = ev => {
      let w = fromRight ? (window.innerWidth - ev.clientX) : ev.clientX;
      w = Math.max(min, Math.min(max, w));
      document.documentElement.style.setProperty(cssVar, w + "px");
      localStorage.setItem(key, w);
    };
    const up = () => { document.body.classList.remove("resizing");
      document.removeEventListener("mousemove", move); document.removeEventListener("mouseup", up); };
    document.addEventListener("mousemove", move);
    document.addEventListener("mouseup", up);
  };
}
function wireChrome(){
  // restore saved widths
  const nw = localStorage.getItem("navW"); if (nw) document.documentElement.style.setProperty("--nav-w", nw+"px");
  const dw = localStorage.getItem("dockW"); if (dw) document.documentElement.style.setProperty("--dock-w", dw+"px");
  wireResizer("nav-resizer", "--nav-w", "navW", false, 150, 380);
  wireResizer("dock-resizer", "--dock-w", "dockW", true, 260, 680);
  // hide / show the sidebar
  const setNav = v => { document.body.classList.toggle("nav-hidden", v); localStorage.setItem("navHidden", v?"1":"0"); };
  const nt = document.getElementById("nav-toggle"), nr = document.getElementById("nav-reopen");
  if (nt) nt.onclick = () => setNav(true);
  if (nr) nr.onclick = () => setNav(false);
  setNav(localStorage.getItem("navHidden") === "1");
}

// --- voice on the dashboard: record in the browser, transcribe on the server
// with the SAME local Whisper `make voice` uses. Text lands in the input for
// you to review, then Send — nothing leaves the machine.
// Voice capture records WAV (uncompressed PCM) via the Web Audio API — NOT
// MediaRecorder's WebM/Opus, which faster-whisper/PyAV often can't decode
// ("transcription failed [Errno …]"). WAV is trivially decodable server-side.
let micCtx = null, micStream = null, micNode = null, micBuf = [], micOn = false;
const micHint = (msg) => { const i = document.getElementById("dmsg");
  if (i){ i.placeholder = msg; setTimeout(()=>{ i.placeholder = "Message Tini…"; }, 8000); } };

async function toggleMic(){
  const btn = document.getElementById("mic");
  if (micOn){ await stopMic(); return; }
  if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia){
    micHint("voice needs a normal browser tab at localhost:9000 — not the IDE preview pane");
    return;
  }
  try {
    micStream = await navigator.mediaDevices.getUserMedia({audio:true});
    micCtx = new (window.AudioContext || window.webkitAudioContext)();
    const source = micCtx.createMediaStreamSource(micStream);
    micNode = micCtx.createScriptProcessor(4096, 1, 1);
    micBuf = [];
    micNode.onaudioprocess = e => micBuf.push(new Float32Array(e.inputBuffer.getChannelData(0)));
    source.connect(micNode); micNode.connect(micCtx.destination);
    micOn = true; btn.classList.add("rec");
  } catch(e){
    console.warn("mic error:", e);
    micHint(e && e.name === "NotAllowedError"
      ? "mic blocked — click the lock icon in the address bar → allow Microphone → reload (macOS: also System Settings ▸ Privacy ▸ Microphone ▸ your browser)"
      : "mic unavailable: " + (e && e.message || e));
  }
}

async function stopMic(){
  const btn = document.getElementById("mic"), input = document.getElementById("dmsg");
  micOn = false; btn.classList.remove("rec");
  try { micNode.disconnect(); } catch(e){}
  micStream.getTracks().forEach(t => t.stop());
  const rate = micCtx.sampleRate;
  micCtx.close();
  const wav = encodeWAV(micBuf, rate);
  const hold = input.placeholder; input.placeholder = "transcribing…";
  let r; try { r = await (await fetch("/api/voice", {method:"POST", body:wav})).json(); }
  catch(e){ r = {error:String(e)}; }
  input.placeholder = hold;
  if (r.error){ input.value = ""; micHint("voice: " + r.error); return; }
  if (r.text){ input.value = r.text; input.focus(); }
}

// float32 chunks → 16-bit PCM mono WAV blob
function encodeWAV(chunks, rate){
  let n = 0; chunks.forEach(c => n += c.length);
  const pcm = new Float32Array(n); let off = 0; chunks.forEach(c => { pcm.set(c, off); off += c.length; });
  const buf = new ArrayBuffer(44 + pcm.length * 2), view = new DataView(buf);
  const str = (o, s) => { for (let i=0;i<s.length;i++) view.setUint8(o+i, s.charCodeAt(i)); };
  str(0,"RIFF"); view.setUint32(4, 36 + pcm.length*2, true); str(8,"WAVE"); str(12,"fmt ");
  view.setUint32(16,16,true); view.setUint16(20,1,true); view.setUint16(22,1,true);
  view.setUint32(24,rate,true); view.setUint32(28,rate*2,true); view.setUint16(32,2,true); view.setUint16(34,16,true);
  str(36,"data"); view.setUint32(40, pcm.length*2, true);
  let o = 44; for (let i=0;i<pcm.length;i++){ const s = Math.max(-1, Math.min(1, pcm[i])); view.setInt16(o, s<0 ? s*0x8000 : s*0x7FFF, true); o += 2; }
  return new Blob([view], {type:"audio/wav"});
}
function wireMic(){ const b = document.getElementById("mic"); if (b) b.onclick = toggleMic; }

// Attach: the file goes to .tini/inbox/ and the composer gets a ready request,
// so the human still reads (and can edit) what they are asking for before sending.
function wireAttach(){
  const btn = document.getElementById("dattach"), picker = document.getElementById("dattach-file");
  if (!btn || !picker) return;
  btn.onclick = () => picker.click();
  picker.onchange = async () => {
    const file = picker.files && picker.files[0]; picker.value = "";
    if (!file) return;
    let r; try {
      r = await (await fetch("/api/records/inbox?name=" + encodeURIComponent(file.name),
                             {method: "POST", body: file})).json();
    } catch(e){ r = {error: String(e)}; }
    if (r.error){ micHint("attach: " + r.error); return; }
    const input = document.getElementById("dmsg");
    input.value = `Create records from the file "${r.name}"`; input.focus();
  };
}

window.addEventListener("hashchange", render);
window.addEventListener("focus", () => refresh());
window.__hold = (v)=>{ animating = v; };   // test hook: freeze the diagram
let alertStream = null;
let dockNewEventCount = 0;
function dedupeAlerts(list){
  if (!Array.isArray(list)) return [];
  const seen = new Set();
  return list.filter(alert => {
    const key = JSON.stringify({
      source: alert?.source,
      event_type: alert?.event_type,
      priority: alert?.priority,
      summary: alert?.summary || alert?.payload?.subject || alert?.payload?.message,
      occurred_at: alert?.occurred_at || alert?.payload?.timestamp || alert?.payload?.time,
    });
    if (!key || seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}
function updateDockReopenBadge(){
  const btn = document.getElementById("dock-reopen");
  if (!btn) return;
  const badge = btn.querySelector(".dock-reopen-badge");
  if (!badge) return;
  const isClosed = document.body.classList.contains("dock-closed");
  const hasCount = isClosed && dockNewEventCount > 0;
  badge.hidden = !hasCount;
  badge.textContent = hasCount ? (dockNewEventCount > 99 ? "99+" : String(dockNewEventCount)) : "";
  btn.classList.toggle("has-badge", hasCount);
}
function clearDockReopenBadge(){
  dockNewEventCount = 0;
  updateDockReopenBadge();
}
function bindAlertStream(){
  if (!("EventSource" in window)) return;
  if (alertStream) alertStream.close();
  alertStream = new EventSource("/api/alerts/stream");
  alertStream.onmessage = (ev) => {
    try {
      const msg = JSON.parse(ev.data);
      if (!msg || msg.type !== "alert" || !msg.event) return;
      D = D || { alerts: [] };
      const next = [msg.event, ...(Array.isArray(D.alerts) ? D.alerts : [])];
      D.alerts = dedupeAlerts(next);
      if (document.body.classList.contains("dock-closed")) {
        dockNewEventCount += 1;
        updateDockReopenBadge();
      }
      if (typeof syncChatLogs === "function") syncChatLogs();
      if (typeof render === "function") render();
      // A background agent or watcher also wrote its report into the active thread:
      // pull it in now instead of on the next page load.
      if (String(msg.event.event_type || "").startsWith("agent.") && !CHAT.some(m => m.pending))
        loadThreadInto(liveView || SESSION, {guard: true, snapshot: CHAT.slice()});
    } catch (e) {
      console.warn("alert stream parse failed", e);
    }
  };
  alertStream.onerror = () => {
    if (alertStream) {
      alertStream.close();
      setTimeout(bindAlertStream, 2000);
    }
  };
}
wireDock(); wireChrome(); wireMic(); wireAttach();
bindAlertStream();
refresh();
if (!location.hash.startsWith("#connections")) {
  setInterval(refresh, 5000);   // slow dashboard poll: overview data only, no busy loop
}
setInterval(tickLive, 1000);
pollEvents(); setInterval(pollEvents, 5000);   // keep API events polling at the legacy 5s cadence
