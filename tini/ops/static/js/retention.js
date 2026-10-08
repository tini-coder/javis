// tini dashboard — the "Gia hạn" block on the Contact page (spec 033): who is due to renew, and what
// they are worth. Contacts pay monthly; the server works out each one's figures (js/contacts.js
// receives them with the table rows), this file draws them.
//
// The first section is pure (no DOM, no globals except the constants) so it can be run in Node.
// Classic <script>, shared scope; loaded before contacts.js.

const RT_W = 1000, RT_H = 300, RT_PAD = {l: 58, r: 14, t: 18, b: 34};
const RT_MAX_RATIO = 2.5;      // the right edge: 2.5x the usual gap and beyond
const RT_HEX_R = 11;           // hexagon radius in chart units
const RT_DOTS_BELOW = 40;      // fewer contacts than this: a dot each, a hexbin would only show specks
const RT_MIN_DRAG = 10;        // a drag shorter than this (chart units) is a click

// ---- pure helpers ------------------------------------------------------------------------------

function rtMoney(n) {          // 299000 -> "299k", 1200000 -> "1,2tr", 2300000000 -> "2,3tỷ"
  n = Number(n) || 0;
  const short = v => v.toFixed(1).replace(/\.0$/, "").replace(".", ",");
  if (n >= 1e9) return short(n / 1e9) + "tỷ";
  if (n >= 1e6) return short(n / 1e6) + "tr";
  if (n >= 1e3) return Math.round(n / 1e3) + "k";
  return String(n);
}
function rtInitials(name) {    // "Phan Quốc Phúc" -> "QP": the last two words, as Vietnamese given names go
  const w = String(name || "").trim().split(/\s+/).filter(Boolean);
  if (!w.length) return "?";
  return ((w.length > 1 ? w[w.length - 2][0] : "") + w[w.length - 1][0]).toUpperCase();
}
function rtHue(name) { let h = 0; for (const ch of String(name || "")) h = (h * 31 + ch.charCodeAt(0)) % 360; return h; }
function rtDate(iso) { const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || ""); return m ? `${m[3]}/${m[2]}/${m[1]}` : ""; }

// The visible window of the chart: ratio on x, lifetime on y. Everything the chart shows, the table lists
// and the summary counts is "the points inside the window that match the active filter".
function rtFullDomain(points) {
  const lifetimes = points.map(p => p.lifetime);
  const lo = Math.min(...lifetimes) * 0.8;
  return {x0: 0, x1: RT_MAX_RATIO, y0: lo, y1: Math.max(Math.max(...lifetimes) * 1.25, lo * 1.5)};
}

// Map (ratio, lifetime) to chart coordinates: ratio linear, lifetime on a log scale; `unx` / `uny` go back.
function rtScale(points, domain) {
  const d = domain || rtFullDomain(points);
  const l0 = Math.log10(d.y0), span = Math.log10(d.y1) - l0 || 1;
  const innerW = RT_W - RT_PAD.l - RT_PAD.r, innerH = RT_H - RT_PAD.t - RT_PAD.b;
  const x = ratio => RT_PAD.l + (Math.min(Math.max(ratio, d.x0), d.x1) - d.x0) / (d.x1 - d.x0) * innerW;
  const y = life => RT_PAD.t + (1 - (Math.log10(Math.min(Math.max(life, d.y0), d.y1)) - l0) / span) * innerH;
  const unx = px => d.x0 + (px - RT_PAD.l) / innerW * (d.x1 - d.x0);
  const uny = py => Math.pow(10, l0 + (1 - (py - RT_PAD.t) / innerH) * span);
  const steps = span < 1 ? [1, 1.5, 2, 3, 5, 7] : [1, 3];
  const ticks = [];
  for (let e = Math.floor(l0); e <= Math.ceil(l0 + span); e++)
    for (const m of steps) { const v = m * Math.pow(10, e); if (v >= d.y0 && v <= d.y1) ticks.push(v); }
  return {x, y, unx, uny, ticks, domain: d};
}

function rtInDomain(p, d) {
  const r = Math.min(p.ratio, RT_MAX_RATIO);          // contacts beyond 2.5x sit on the right edge
  return r >= d.x0 && r <= d.x1 && p.lifetime >= d.y0 && p.lifetime <= d.y1;
}
function rtMatches(filter, p, over) {
  if (filter === "past_due") return p.status !== "on_time";
  if (filter === "past_due_over") return p.status !== "on_time" && p.lifetime > over;
  return true;
}
function rtNiceFloor(v) {      // 12.3e6 -> 10e6, 27e6 -> 20e6, 60e6 -> 50e6
  const e = Math.pow(10, Math.floor(Math.log10(v))), m = v / e;
  return (m >= 5 ? 5 : m >= 2 ? 2 : 1) * e;
}
function rtOverThreshold(points) {   // the "over N" chip: about the richest quarter of contacts
  const l = points.map(p => p.lifetime).sort((a, b) => a - b);
  return l.length ? rtNiceFloor(l[Math.floor(l.length * 0.75)]) : 0;
}
// The window that frames exactly one quick filter's group (past-due starts at the due line).
function rtFilterDomain(points, filter, over, due) {
  const m = points.filter(p => rtMatches(filter, p, over));
  if (!m.length) return null;
  const lifetimes = m.map(p => p.lifetime);
  const y0 = filter === "past_due_over" ? over : Math.min(...lifetimes) * 0.8;
  return {x0: due, x1: RT_MAX_RATIO, y0, y1: Math.max(Math.max(...lifetimes) * 1.25, y0 * 1.5)};
}
function rtVisible(points, domain, filter, over) {
  return points.filter(p => rtInDomain(p, domain) && rtMatches(filter, p, over));
}
function rtStats(list) {
  return {count: list.length, lifetime: list.reduce((a, p) => a + p.lifetime, 0),
          late: list.filter(p => p.status !== "on_time").length, ids: list.map(p => p.id)};
}

function rtEase(t) { return t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2; }
function rtLerpDomain(a, b, t) {      // x linearly, y on its log scale, so the picture glides evenly
  const lin = (u, v) => u + (v - u) * t, log = (u, v) => Math.pow(10, lin(Math.log10(u), Math.log10(v)));
  return {x0: lin(a.x0, b.x0), x1: lin(a.x1, b.x1), y0: log(a.y0, b.y0), y1: log(a.y1, b.y1)};
}
function rtSameDomain(a, b) {
  const near = (u, v) => Math.abs(u - v) <= 1e-9 * Math.max(1, Math.abs(u), Math.abs(v));
  return near(a.x0, b.x0) && near(a.x1, b.x1) && near(a.y0, b.y0) && near(a.y1, b.y1);
}

function rtXLabel(v) {
  const near = t => Math.abs(v - t) < 1e-6;
  if (near(0)) return "Vừa trả";
  if (near(1)) return "Đến hạn";
  if (near(2)) return "Gấp đôi chu kỳ";
  if (v >= RT_MAX_RATIO - 1e-6) return "2,5 lần trở lên";
  if (v < 1) return Math.round(v * 100) + "% chu kỳ";
  return String(Math.round(v * 10) / 10).replace(".", ",") + " lần chu kỳ";
}
function rtXTicks(d) {         // the window's edges plus the usual marks inside it, not closer than 20% of the width
  const marks = [0, 0.25, 0.5, 0.75, 1, 1.5, 2, 2.5].filter(v => v > d.x0 + 1e-9 && v < d.x1 - 1e-9);
  const gap = (d.x1 - d.x0) * 0.2, out = [];
  for (const v of [d.x0, ...marks, d.x1]) {
    if (!out.length || v - out[out.length - 1] >= gap) out.push(v);
    else if (v === d.x1 && out.length > 1) out[out.length - 1] = v;   // keep the right edge labelled
  }
  return out;
}

// Count points into pointy-top hexagons (axial coordinates, cube rounding). A bin is "late" when most
// of its contacts are past their renewal.
function rtHexbin(points, scale, R) {
  const bins = new Map();
  for (const p of points) {
    const px = scale.x(p.ratio) - RT_PAD.l, py = scale.y(p.lifetime) - RT_PAD.t;
    const qf = (Math.sqrt(3) / 3 * px - py / 3) / R, rf = (2 / 3 * py) / R, sf = -qf - rf;
    let q = Math.round(qf), r = Math.round(rf), s = Math.round(sf);
    const dq = Math.abs(q - qf), dr = Math.abs(r - rf), ds = Math.abs(s - sf);
    if (dq > dr && dq > ds) q = -r - s; else if (dr > ds) r = -q - s;
    const key = q + "," + r;
    let bin = bins.get(key);
    if (!bin) { bin = {key, cx: RT_PAD.l + R * Math.sqrt(3) * (q + r / 2), cy: RT_PAD.t + R * 1.5 * r, count: 0, late: 0, lifetime: 0, members: []}; bins.set(key, bin); }
    bin.count++; bin.lifetime += p.lifetime; bin.members.push(p);
    if (p.status !== "on_time") bin.late++;
  }
  return [...bins.values()].map(b => ({...b, isLate: b.late * 2 > b.count, ids: b.members.map(m => m.id)}));
}
function rtHexPoints(cx, cy, r) {
  const out = [];
  for (let i = 0; i < 6; i++) { const a = Math.PI / 180 * (60 * i - 30); out.push((cx + r * Math.cos(a)).toFixed(1) + "," + (cy + r * Math.sin(a)).toFixed(1)); }
  return out.join(" ");
}

// ---- state and interaction ---------------------------------------------------------------------

// What the chart is showing. `view` is the zoom window (null = everything), `filter` a quick filter,
// `pick` a group chosen by clicking one hexagon. `shown` is the window actually on screen, which trails
// `view` while the zoom animates. Whoever owns the page (js/contacts.js) sets the hooks.
const RT_ANIM_MS = 420;
const rtState = {view: null, filter: null, pick: null, payload: null, shown: null, avatars: null,
                 names: new Map(), onChange: () => {}, needNames: () => {}};
let rtLive = null;             // {scale, bins} of the chart on screen, to turn pointer positions into data
let rtAnim = null;

function rtCurrent() {
  const r = rtState.payload, over = rtOverThreshold(r.points);
  const domain = rtState.view || rtFullDomain(r.points);
  const marks = rtVisible(r.points, domain, rtState.filter, over);
  let selected = marks;
  if (rtState.pick) { const ids = new Set(rtState.pick.ids); selected = marks.filter(p => ids.has(p.id)); }
  return {over, domain, marks, visible: marks, selected, stats: rtStats(selected),
          active: !!(rtState.view || rtState.filter || rtState.pick)};
}
function rtSelectionIds() {    // null when nothing is selected, else the ids of who is
  if (!rtState.payload || !rtState.payload.points.length) return null;
  const cur = rtCurrent();
  return cur.active ? cur.stats.ids : null;
}
function rtReset() { rtState.view = null; rtState.filter = null; rtState.pick = null; rtState.avatars = null; rtState.shown = null; }
function rtClear() { rtState.view = null; rtState.filter = null; rtState.pick = null; rtState.avatars = null; rtState.onChange(); }
function rtToggleFilter(filter) {
  const r = rtState.payload;
  if (rtState.filter === filter) { rtClear(); return; }
  const over = rtOverThreshold(r.points);
  const view = rtFilterDomain(r.points, filter, over, r.thresholds ? r.thresholds.due : 1);
  if (!view) return;
  rtState.filter = filter; rtState.view = view; rtState.pick = null; rtState.avatars = null;
  rtState.onChange();
}
function rtPickBin(i) {        // clicking a hexagon: one contact opens the drawer, a group becomes the selection
  const bin = rtLive && rtLive.bins[i];
  if (!bin) return;
  if (bin.count === 1) { crmOpenDrawer(bin.ids[0]); return; }
  if (rtState.pick && rtState.pick.key === bin.key) { rtState.pick = null; rtState.avatars = null; }
  else { rtState.pick = {key: bin.key, ids: bin.ids}; rtState.avatars = null; }
  rtState.onChange();
}

function rtToChart(svg, ev) {  // pointer position in chart units
  const pt = svg.createSVGPoint();
  pt.x = ev.clientX; pt.y = ev.clientY;
  const p = pt.matrixTransform(svg.getScreenCTM().inverse());
  return {x: p.x, y: p.y};
}
function rtInPlot(p) { return p.x >= RT_PAD.l && p.x <= RT_W - RT_PAD.r && p.y >= RT_PAD.t && p.y <= RT_H - RT_PAD.b; }
function rtIntoPlot(p) {
  return {x: Math.min(Math.max(p.x, RT_PAD.l), RT_W - RT_PAD.r), y: Math.min(Math.max(p.y, RT_PAD.t), RT_H - RT_PAD.b)};
}

// Press on the chart: a drag draws a rectangle that becomes the new window; a click acts on what is under it.
function rtBrushStart(ev) {
  if (ev.button !== 0 || !rtLive) return;
  const svg = ev.currentTarget, from = rtToChart(svg, ev), pressed = ev.target;
  if (pressed.closest && pressed.closest(".rt-avatar-hit")) return;     // avatars handle their own click
  if (!rtInPlot(from)) return;
  ev.preventDefault();
  const rect = document.createElementNS("http://www.w3.org/2000/svg", "rect");
  rect.setAttribute("class", "rt-brush");
  svg.appendChild(rect);
  const draw = to => {
    rect.setAttribute("x", Math.min(from.x, to.x)); rect.setAttribute("y", Math.min(from.y, to.y));
    rect.setAttribute("width", Math.abs(to.x - from.x)); rect.setAttribute("height", Math.abs(to.y - from.y));
  };
  const move = e => { rtHoverEnd(); draw(rtIntoPlot(rtToChart(svg, e))); };
  const up = e => {
    window.removeEventListener("mousemove", move); window.removeEventListener("mouseup", up);
    rect.remove();
    const to = rtIntoPlot(rtToChart(svg, e)), scale = rtLive.scale;
    if (Math.abs(to.x - from.x) < RT_MIN_DRAG || Math.abs(to.y - from.y) < RT_MIN_DRAG) {   // a click
      const hit = pressed.closest && pressed.closest("[data-i],[data-id]");
      if (hit && hit.dataset.i !== undefined) rtPickBin(+hit.dataset.i);
      else if (hit) crmOpenDrawer(+hit.dataset.id);
      else if (rtState.view || rtState.filter || rtState.pick) rtClear();                   // empty space lets go
      return;
    }
    rtState.view = {x0: scale.unx(Math.min(from.x, to.x)), x1: scale.unx(Math.max(from.x, to.x)),
                    y0: scale.uny(Math.max(from.y, to.y)), y1: scale.uny(Math.min(from.y, to.y))};
    rtState.pick = null; rtState.avatars = null;
    rtState.onChange();
  };
  window.addEventListener("mousemove", move); window.addEventListener("mouseup", up);
}

// ---- hover tooltip
const RT_STATUS = {on_time: "Đúng hạn", due: "Đến hạn", drifting: "Trôi đi"};
function rtTip() {
  let tip = document.getElementById("rt-tip");
  if (!tip) { tip = document.createElement("div"); tip.id = "rt-tip"; document.body.appendChild(tip); }
  return tip;
}
function rtHoverEnd() { const tip = document.getElementById("rt-tip"); if (tip) tip.style.display = "none"; }
function rtPersonTip(p) {
  const name = rtState.names.get(p.id) || "Contact #" + p.id;
  return `<b>${esc(name)}</b><br>${rtMoney(p.lifetime)} tổng chi · ${RT_STATUS[p.status] || ""}`;
}
function rtHover(ev) {
  const hit = ev.target.closest && ev.target.closest("[data-i],[data-id]");
  if (!hit || !rtLive) { rtHoverEnd(); return; }
  let html;
  if (hit.dataset.i !== undefined) {
    const b = rtLive.bins[+hit.dataset.i];
    if (!b) { rtHoverEnd(); return; }
    html = b.count === 1 ? rtPersonTip(b.members[0])
      : `<b>${b.count} contact</b> · ${rtMoney(b.lifetime)} tổng chi<br>${b.late} quá hạn, ${b.count - b.late} đúng hạn<br><span class="rt-tip-hint">Bấm để chọn nhóm này</span>`;
  } else {
    const p = (rtLive.byId || new Map()).get(+hit.dataset.id);
    if (!p) { rtHoverEnd(); return; }
    html = rtPersonTip(p) + `<br><span class="rt-tip-hint">Bấm để xem chi tiết</span>`;
  }
  const tip = rtTip();
  tip.innerHTML = html;
  tip.style.display = "block";
  tip.style.left = Math.min(ev.clientX + 14, window.innerWidth - 250) + "px";
  tip.style.top = (ev.clientY + 14) + "px";
}

// ---- zoom animation: the window glides from what is shown to where it should be
function rtPaintChart(domain, final) {
  const el = document.querySelector("#rt-block .rt-chart, #rt-block .rt-none");
  if (el && rtState.payload) el.outerHTML = rtChartHTML(rtState.payload, rtCurrent(), domain, final);
}
function rtAnimateToCurrent() {
  if (!rtState.payload || !rtState.payload.points.length) return;
  if (rtAnim) rtAnim.cancel();
  const to = rtCurrent().domain, from = rtState.shown || rtFullDomain(rtState.payload.points);
  const land = () => { rtState.shown = to; rtPaintChart(to, true); };
  if (rtSameDomain(from, to) || window.matchMedia("(prefers-reduced-motion: reduce)").matches) { land(); return; }
  const t0 = performance.now();
  let done = false, raf = 0, fallback = 0;
  const finish = () => { if (done) return; done = true; cancelAnimationFrame(raf); clearTimeout(fallback); rtAnim = null; land(); };
  const step = now => {
    if (done) return;
    const p = Math.min(1, (now - t0) / RT_ANIM_MS);
    if (p >= 1) { finish(); return; }
    rtState.shown = rtLerpDomain(from, to, rtEase(p));
    rtPaintChart(rtState.shown, false);
    raf = requestAnimationFrame(step);
  };
  raf = requestAnimationFrame(step);
  fallback = setTimeout(finish, RT_ANIM_MS + 120);       // a hidden tab pauses frames: still land on the final picture
  rtAnim = {cancel: () => { done = true; cancelAnimationFrame(raf); clearTimeout(fallback); rtAnim = null; }};
}

// ---- drawing -----------------------------------------------------------------------------------

function rtEnsureStyle() {
  if (document.getElementById("rt-style")) return;
  const el = document.createElement("style");
  el.id = "rt-style";
  el.textContent = `
.rt{border:1px solid var(--line);border-radius:10px;background:var(--panel);margin-bottom:20px}
.rt-head{display:flex;align-items:center;gap:10px;width:100%;padding:12px 16px;background:none;border:0;cursor:pointer;color:var(--ink);font:inherit;font-weight:650;text-align:left}
.rt-head .meta{font-weight:400;color:var(--ink3);font-size:12px}
.rt-caret{display:inline-block;transition:transform .15s;font-size:10px;color:var(--ink3)}.rt.open .rt-caret{transform:rotate(90deg)}
.rt-body{border-top:1px solid var(--line);padding:14px 16px 8px}
.rt-headline{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:12px;font-size:13px}
.rt-av{width:22px;height:22px;border-radius:50%;display:inline-flex;align-items:center;justify-content:center;font-size:9.5px;font-weight:700;color:#fff;flex-shrink:0}
.rt-avs{display:inline-flex}.rt-avs .rt-av+.rt-av{margin-left:-6px;box-shadow:0 0 0 2px var(--panel)}
.rt-chip{background:#f8ecd2;color:#8a5a12;border-radius:6px;padding:2px 8px;font-size:12px;font-weight:600}
.rt-titlerow{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:10px}
.rt-title{font-weight:650;font-size:14px}
.rt-count{background:var(--bg);color:var(--ink2);border-radius:99px;padding:1px 9px;font-size:11.5px}
.rt-grow{flex:1}
.rt-dots i{display:inline-block;width:8px;height:8px;border-radius:50%;margin:0 5px 0 12px;vertical-align:baseline}
.rt-sel{display:inline-flex;align-items:baseline;gap:8px;font-size:13px}.rt-sel b{font-weight:650}
.rt-link{background:none;border:0;padding:0;color:var(--ink);font:inherit;font-weight:600;cursor:pointer}.rt-link:hover{color:var(--accent)}
.rt-chips{display:flex;align-items:center;gap:8px;flex-wrap:wrap;margin-bottom:10px}
.rt-fchip{background:var(--panel);border:1px solid var(--line2);border-radius:8px;padding:5px 11px;font:inherit;font-size:12.5px;color:var(--ink);cursor:pointer}
.rt-fchip:hover{border-color:var(--accent)}.rt-fchip.on{background:var(--accent-soft);border-color:var(--accent);color:var(--accent);font-weight:600}
.rt-hint{margin-left:auto;font-size:12px;color:var(--ink3)}
.rt-sub2{display:flex;justify-content:space-between;align-items:center;gap:12px;font-size:12px;color:var(--ink2);margin-bottom:4px}
.rt-legend{display:inline-flex;align-items:center;gap:6px}.rt-legend svg{display:block}
.rt svg.rt-chart{width:100%;height:auto;display:block;cursor:crosshair;user-select:none}
.rt-hex.ok,.rt-dot.ok{fill:#3b6bf0}.rt-hex.late,.rt-dot.late{fill:#a9774a}
.rt-hex,.rt-dot{cursor:pointer}.rt-hex:hover,.rt-dot:hover{stroke:var(--ink);stroke-width:1.4}
.rt-hex.picked{stroke:var(--ink);stroke-width:2.2}
.rt-grid{stroke:var(--line);stroke-width:1}.rt-axis{stroke:var(--ink3);stroke-width:1}
.rt-lbl{fill:var(--ink3);font-size:11px}
.rt-due{stroke:var(--ink);stroke-width:1.2}.rt-duelbl{fill:#8a5a12;font-size:11.5px;font-weight:600}
.rt-avatar-hit{cursor:pointer}.rt-avatar-hit:hover .rt-avatar-ring{stroke-width:3}
.rt-avatar-ring{fill:var(--panel);stroke-width:2}
.rt-brush{fill:rgba(59,107,240,.08);stroke:#3b6bf0;stroke-width:1.2;stroke-dasharray:5 4;pointer-events:none}
.rt-none{padding:60px 0;text-align:center;color:var(--ink3);font-size:13px}
#rt-tip{position:fixed;display:none;z-index:40;max-width:240px;background:#1f2430;color:#fff;font-size:12px;line-height:1.45;padding:7px 10px;border-radius:7px;pointer-events:none;box-shadow:0 4px 14px rgba(0,0,0,.25)}
#rt-tip .rt-tip-hint{opacity:.65;font-size:11px}
.rt-tool{display:flex;align-items:center;gap:14px;flex-wrap:wrap;padding:8px 0 4px;font-size:12px;color:var(--ink2)}
.rt-empty{padding:18px 4px;color:var(--ink2);font-size:13px}
.rt-st{display:inline-flex;align-items:center;gap:6px;font-weight:600;font-size:12.5px}
.rt-st i{width:7px;height:7px;border-radius:50%;display:inline-block}
.rt-st.on_time i{background:#3b6bf0}.rt-st.due i{background:var(--ink)}.rt-st.drifting i{background:#a9774a}.rt-st.drifting{color:#8a5a12}
.rt-sub{color:var(--ink3);font-size:11.5px;font-weight:400}.rt-late{color:#8a5a12}
.rt-demo{font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.04em;padding:1px 6px;border-radius:99px;border:1px solid var(--line2);color:var(--ink3);margin-left:6px}
tr.rt-row{cursor:pointer}tr.rt-row:hover td{background:var(--accent-soft)}
.rt-drawer{position:fixed;top:0;bottom:0;width:340px;background:var(--panel);border-left:1px solid var(--line);box-shadow:-8px 0 30px rgba(0,0,0,.14);z-index:25;overflow:auto;padding:18px 20px}
.rt-drawer h3{margin:0;font-size:16px}.rt-drawer .rt-x{position:absolute;top:12px;right:14px;background:none;border:0;font-size:20px;color:var(--ink3);cursor:pointer}
.rt-drawer .rt-sec{border-top:1px solid var(--line);margin-top:14px;padding-top:12px}
.rt-drawer .rt-k{display:grid;grid-template-columns:repeat(3,1fr);gap:8px;margin-top:14px}
.rt-drawer .rt-k b{display:block;font-size:16px}.rt-drawer .rt-k span{font-size:11.5px;color:var(--ink3)}
.rt-pay{display:flex;justify-content:space-between;font-size:12.5px;padding:3px 0}
`;
  document.head.appendChild(el);
}

function rtAvatar(name) {
  return `<span class="rt-av" style="background:hsl(${rtHue(name)},45%,42%)" title="${esc(name)}">${esc(rtInitials(name))}</span>`;
}

// "Ít hơn [swatches] nhiều contact hơn", with swatches only for the groups on screen.
function rtLegendHTML(visible) {
  const group = (cls, color) => visible.some(p => (p.status === "on_time") === (cls === "ok"))
    ? [0.25, 0.45, 0.7, 1].map(o => `<svg width="11" height="12" viewBox="0 0 11 12"><polygon points="5.5,0.5 10.2,3.2 10.2,8.8 5.5,11.5 0.8,8.8 0.8,3.2" fill="${color}" fill-opacity="${o}"/></svg>`).join("") : "";
  return `<span class="rt-legend">Ít hơn ${group("ok", "#3b6bf0")}${group("late", "#a9774a")} nhiều contact hơn</span>`;
}

// The chart for `domain` (which trails the real window while a zoom animates; `final` = it has arrived).
function rtChartHTML(r, cur, domain, final) {
  const d = domain || cur.domain;
  const vis = rtVisible(r.points, d, rtState.filter, cur.over);
  if (!vis.length) { rtLive = null; return `<div class="rt-none">Không có contact nào trong vùng này. Bấm “Bỏ chọn” hoặc kéo một vùng khác.</div>`; }
  const s = rtScale(r.points, d), base = RT_H - RT_PAD.b;
  const picked = rtState.pick && rtState.pick.key;
  let marks = "", bins = [];
  if (vis.length < RT_DOTS_BELOW) {
    marks = vis.map(p => `<circle class="rt-dot ${p.status === "on_time" ? "ok" : "late"}" data-id="${p.id}" cx="${s.x(p.ratio).toFixed(1)}" cy="${s.y(p.lifetime).toFixed(1)}" r="5.5" fill-opacity=".85"></circle>`).join("");
    if (final) rtState.needNames(vis.map(p => p.id));
  } else {
    bins = rtHexbin(vis, s, RT_HEX_R);
    const peak = Math.max(...bins.map(b => b.count));
    marks = bins.map((b, i) => `<polygon class="rt-hex ${b.isLate ? "late" : "ok"} ${b.key === picked ? "picked" : ""}" data-i="${i}" points="${rtHexPoints(b.cx, b.cy, RT_HEX_R * 0.94)}" fill-opacity="${(0.18 + 0.82 * Math.pow(b.count / peak, 0.6)).toFixed(2)}"></polygon>`).join("");
  }
  rtLive = {scale: s, bins, byId: new Map(vis.map(p => [p.id, p]))};
  const grid = s.ticks.map(v => `<line class="rt-grid" x1="${RT_PAD.l}" x2="${RT_W - RT_PAD.r}" y1="${s.y(v).toFixed(1)}" y2="${s.y(v).toFixed(1)}"></line>
      <text class="rt-lbl" x="${RT_PAD.l - 8}" y="${(s.y(v) + 4).toFixed(1)}" text-anchor="end">${rtMoney(v)}</text>`).join("");
  const xt = rtXTicks(d);
  const xlabels = xt.map((v, i) => `<text class="rt-lbl" x="${s.x(v).toFixed(1)}" y="${base + 20}" text-anchor="${i === 0 ? "start" : i === xt.length - 1 ? "end" : "middle"}">${rtXLabel(v)}</text>`).join("");
  const due = r.thresholds ? r.thresholds.due : 1;
  const dueLine = due >= d.x0 - 1e-9 && due <= d.x1 + 1e-9
    ? `<line class="rt-due" x1="${s.x(due).toFixed(1)}" x2="${s.x(due).toFixed(1)}" y1="${RT_PAD.t - 6}" y2="${base}"></line>
       <text class="rt-duelbl" x="${(s.x(due) + 6).toFixed(1)}" y="${RT_PAD.t + 4}">Quá hạn</text>` : "";
  // Avatars belong to whoever is richest INSIDE the window, so after a zoom they are the selection's top
  // contacts (named by the table request), not the richest overall.
  const seen = rtLive.byId;
  const avatars = !final ? "" : (rtState.avatars || r.avatars || []).filter(a => seen.has(a.id)).slice(0, 6).map(a => {
    const p = seen.get(a.id), cx = s.x(p.ratio), cy = s.y(p.lifetime);
    return `<g class="rt-avatar-hit" onclick="crmOpenDrawer(${a.id})"><title>${esc(a.name)}</title>
      <circle class="rt-avatar-ring" cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="12" stroke="${p.status === "on_time" ? "#3b6bf0" : "#a9774a"}"></circle>
      <circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="10" fill="hsl(${rtHue(a.name)},45%,42%)"></circle>
      <text x="${cx.toFixed(1)}" y="${(cy + 3.5).toFixed(1)}" text-anchor="middle" font-size="9.5" font-weight="700" fill="#fff">${esc(rtInitials(a.name))}</text></g>`;
  }).join("");
  return `<svg class="rt-chart" viewBox="0 0 ${RT_W} ${RT_H}" role="img" aria-label="Contact theo mức chi tiêu và độ trễ gia hạn" onmousedown="rtBrushStart(event)" onmousemove="rtHover(event)" onmouseleave="rtHoverEnd()">
    ${grid}<line class="rt-axis" x1="${RT_PAD.l}" x2="${RT_W - RT_PAD.r}" y1="${base}" y2="${base}"></line>
    ${marks}${dueLine}${avatars}${xlabels}</svg>`;
}

// The whole block. `state` = {open, demo} from contacts.js; `r` = the payload's retention object.
function renderRetentionHTML(r, state) {
  rtEnsureStyle();
  if (!r) return "";
  rtState.payload = r;
  (r.avatars || []).forEach(a => rtState.names.set(a.id, a.name));
  const t = r.totals || {};
  const summary = r.has_payments ? `${t.contacts} contact · ${t.on_time} đúng hạn · ${t.past_due} quá hạn` : "chưa có dữ liệu";
  const demoTools = `<label class="rt-tool" style="padding:0"><span class="vault-switch"><input type="checkbox" ${state.demo ? "checked" : ""} onchange="crmSetDemo(this.checked)"><span></span></span> Hiện dữ liệu mẫu</label>
      ${r.has_demo ? `<button class="save ghost" type="button" onclick="crmClearDemo()">Xoá dữ liệu mẫu</button>`
                   : `<button class="save ghost" type="button" onclick="crmCreateDemo()">Tạo dữ liệu mẫu</button>`}`;
  let body = "";
  if (state.open) {
    if (!r.has_payments) {
      body = `<div class="rt-empty">Chưa có contact nào có lịch sử gia hạn hàng tháng. ${
        r.has_demo ? "Bật “Hiện dữ liệu mẫu” để xem biểu đồ." : "Tạo dữ liệu mẫu để xem biểu đồ hoạt động ra sao."}</div>`;
    } else {
      const cur = rtCurrent(), st = cur.stats, h = r.headline;
      const headline = h ? `<div class="rt-headline"><span class="rt-avs">${h.names.map(rtAvatar).join("")}</span>
          <span><b>${esc(h.names.join(" và "))}</b> đang trôi đi</span><span class="rt-chip">${esc(h.average_text)}</span></div>` : "";
      const right = cur.active
        ? `<span class="rt-sel"><b>${st.count.toLocaleString("vi-VN")}</b> đã chọn <span class="rt-sub">${rtMoney(st.lifetime)} · ${st.late} quá hạn</span><button class="rt-link" type="button" onclick="rtClear()">Bỏ chọn</button></span>`
        : `<span class="rt-dots" style="font-size:12px;color:var(--ink2)"><i style="background:#3b6bf0"></i>${t.on_time} đúng hạn<i style="background:#a9774a"></i>${t.past_due} quá hạn</span>`;
      body = `${headline}
        <div class="rt-titlerow"><span class="rt-title">Ai sắp đến hạn, và họ đáng giá bao nhiêu</span><span class="rt-count">${t.contacts} contact</span><span class="rt-grow"></span>${right}</div>
        <div class="rt-chips">
          <button class="rt-fchip ${rtState.filter === "past_due" ? "on" : ""}" type="button" onclick="rtToggleFilter('past_due')">Quá hạn</button>
          <button class="rt-fchip ${rtState.filter === "past_due_over" ? "on" : ""}" type="button" onclick="rtToggleFilter('past_due_over')">Quá hạn, trên ${rtMoney(cur.over)}</button>
          <span class="rt-hint">Kéo để zoom · bấm một ô để chọn nhóm</span></div>
        <div class="rt-sub2"><span>Tổng chi từ trước đến nay (thang log)</span>${rtLegendHTML(cur.marks)}</div>
        ${rtChartHTML(r, cur, rtState.shown || cur.domain, !rtAnim)}`;
    }
    body += `<div class="rt-tool">${demoTools}${t.without_history ? `<span>${t.without_history} contact chưa có lịch sử gia hạn</span>` : ""}</div>`;
  }
  return `<section class="rt ${state.open ? "open" : ""}" id="rt-block">
    <button class="rt-head" type="button" onclick="crmToggleRetention()"><span class="rt-caret">&#9656;</span>Gia hạn <span class="meta">${esc(summary)}</span></button>
    ${state.open ? `<div class="rt-body">${body}</div>` : ""}</section>`;
}
