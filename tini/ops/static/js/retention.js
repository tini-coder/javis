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

// ---- pure helpers ------------------------------------------------------------------------------

function rtMoney(n) {          // 299000 -> "299k", 1200000 -> "1,2tr"
  n = Number(n) || 0;
  if (n >= 1e6) return (n / 1e6).toFixed(1).replace(/\.0$/, "").replace(".", ",") + "tr";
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

// Map (ratio, lifetime) to chart coordinates: ratio linear on [0, 2.5], lifetime on a log scale.
function rtScale(points) {
  const lifetimes = points.map(p => p.lifetime);
  const lo = Math.min(...lifetimes) * 0.8, hi = Math.max(Math.max(...lifetimes) * 1.25, lo * 1.5);
  const l0 = Math.log10(lo), span = Math.log10(hi) - l0;
  const innerW = RT_W - RT_PAD.l - RT_PAD.r, innerH = RT_H - RT_PAD.t - RT_PAD.b;
  const x = ratio => RT_PAD.l + Math.min(Math.max(ratio, 0), RT_MAX_RATIO) / RT_MAX_RATIO * innerW;
  const y = life => RT_PAD.t + (1 - (Math.log10(Math.max(life, lo)) - l0) / span) * innerH;
  const ticks = [];
  for (let e = Math.floor(l0); e <= Math.ceil(l0 + span); e++)
    for (const m of [1, 3]) { const v = m * Math.pow(10, e); if (v >= lo && v <= hi) ticks.push(v); }
  return {x, y, ticks};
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
    if (!bin) { bin = {cx: RT_PAD.l + R * Math.sqrt(3) * (q + r / 2), cy: RT_PAD.t + R * 1.5 * r, count: 0, late: 0}; bins.set(key, bin); }
    bin.count++;
    if (p.status !== "on_time") bin.late++;
  }
  return [...bins.values()].map(b => ({...b, isLate: b.late * 2 > b.count}));
}
function rtHexPoints(cx, cy, r) {
  const out = [];
  for (let i = 0; i < 6; i++) { const a = Math.PI / 180 * (60 * i - 30); out.push((cx + r * Math.cos(a)).toFixed(1) + "," + (cy + r * Math.sin(a)).toFixed(1)); }
  return out.join(" ");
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
.rt-top{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap;font-size:12px;color:var(--ink2);margin-bottom:6px}
.rt-top i{display:inline-block;width:8px;height:8px;border-radius:50%;margin:0 5px 0 12px;vertical-align:baseline}
.rt svg.rt-chart{width:100%;height:auto;display:block}
.rt-hex.ok,.rt-dot.ok{fill:#3b6bf0}.rt-hex.late,.rt-dot.late{fill:#a9774a}
.rt-grid{stroke:var(--line);stroke-width:1}.rt-axis{stroke:var(--ink3);stroke-width:1}
.rt-lbl{fill:var(--ink3);font-size:11px}
.rt-due{stroke:var(--ink);stroke-width:1.2}.rt-duelbl{fill:#8a5a12;font-size:11.5px;font-weight:600}
.rt-avatar-ring{fill:var(--panel);stroke-width:2}
.rt-tool{display:flex;align-items:center;gap:14px;flex-wrap:wrap;padding:8px 0 4px;font-size:12px;color:var(--ink2)}
.rt-empty{padding:18px 4px;color:var(--ink2);font-size:13px}
.rt-st{display:inline-flex;align-items:center;gap:6px;font-weight:600;font-size:12.5px}
.rt-st i{width:7px;height:7px;border-radius:50%;display:inline-block}
.rt-st.on_time i{background:#3b6bf0}.rt-st.due i{background:var(--ink)}.rt-st.drifting i{background:#a9774a}.rt-st.drifting{color:#8a5a12}
.rt-sub{color:var(--ink3);font-size:11.5px;font-weight:400}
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

function rtChartHTML(r) {
  const pts = r.points || [];
  if (!pts.length) return "";
  const s = rtScale(pts), innerH = RT_H - RT_PAD.t - RT_PAD.b, base = RT_PAD.t + innerH;
  const dots = pts.length < RT_DOTS_BELOW;
  let marks = "";
  if (dots) {
    marks = pts.map(p => `<circle class="rt-dot ${p.status === "on_time" ? "ok" : "late"}" cx="${s.x(p.ratio).toFixed(1)}" cy="${s.y(p.lifetime).toFixed(1)}" r="5" fill-opacity=".85"></circle>`).join("");
  } else {
    const bins = rtHexbin(pts, s, RT_HEX_R), peak = Math.max(...bins.map(b => b.count));
    marks = bins.map(b => `<polygon class="rt-hex ${b.isLate ? "late" : "ok"}" points="${rtHexPoints(b.cx, b.cy, RT_HEX_R * 0.94)}" fill-opacity="${(0.18 + 0.82 * Math.pow(b.count / peak, 0.6)).toFixed(2)}"></polygon>`).join("");
  }
  const grid = s.ticks.map(v => `<line class="rt-grid" x1="${RT_PAD.l}" x2="${RT_W - RT_PAD.r}" y1="${s.y(v).toFixed(1)}" y2="${s.y(v).toFixed(1)}"></line>
      <text class="rt-lbl" x="${RT_PAD.l - 8}" y="${(s.y(v) + 4).toFixed(1)}" text-anchor="end">${rtMoney(v)}</text>`).join("");
  const xs = [[0, "Vừa trả", "start"], [1, "Đến hạn", "middle"], [2, "Gấp đôi chu kỳ", "middle"], [RT_MAX_RATIO, "2,5 lần trở lên", "end"]];
  const xlabels = xs.map(([v, t, anchor]) => `<text class="rt-lbl" x="${s.x(v).toFixed(1)}" y="${base + 20}" text-anchor="${anchor}">${t}</text>`).join("");
  const dueX = s.x(r.thresholds ? r.thresholds.due : 1);
  const people = new Map(pts.map(p => [p.id, p]));
  const avatars = (r.avatars || []).filter(a => people.has(a.id)).map(a => {
    const p = people.get(a.id), cx = s.x(p.ratio), cy = s.y(p.lifetime);
    return `<g><title>${esc(a.name)}</title><circle class="rt-avatar-ring" cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="12" stroke="${a.status === "on_time" ? "#3b6bf0" : "#a9774a"}"></circle>
      <circle cx="${cx.toFixed(1)}" cy="${cy.toFixed(1)}" r="10" fill="hsl(${rtHue(a.name)},45%,42%)"></circle>
      <text x="${cx.toFixed(1)}" y="${(cy + 3.5).toFixed(1)}" text-anchor="middle" font-size="9.5" font-weight="700" fill="#fff">${esc(rtInitials(a.name))}</text></g>`;
  }).join("");
  return `<svg class="rt-chart" viewBox="0 0 ${RT_W} ${RT_H}" role="img" aria-label="Contact theo mức chi tiêu và độ trễ gia hạn">
    ${grid}<line class="rt-axis" x1="${RT_PAD.l}" x2="${RT_W - RT_PAD.r}" y1="${base}" y2="${base}"></line>
    ${marks}
    <line class="rt-due" x1="${dueX.toFixed(1)}" x2="${dueX.toFixed(1)}" y1="${RT_PAD.t - 6}" y2="${base}"></line>
    <text class="rt-duelbl" x="${(dueX + 6).toFixed(1)}" y="${RT_PAD.t + 4}">Quá hạn</text>
    ${avatars}${xlabels}</svg>`;
}

// The whole block. `state` = {open, demo} from contacts.js; `r` = the payload's retention object.
function renderRetentionHTML(r, state) {
  rtEnsureStyle();
  if (!r) return "";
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
      const h = r.headline;
      const headline = h ? `<div class="rt-headline"><span class="rt-avs">${h.names.map(rtAvatar).join("")}</span>
          <span><b>${esc(h.names.join(" và "))}</b> đang trôi đi</span><span class="rt-chip">${esc(h.average_text)}</span></div>` : "";
      body = `${headline}
        <div class="rt-top"><span>Tổng chi từ trước đến nay (thang log) theo độ trễ gia hạn</span>
          <span><i style="background:#3b6bf0"></i>${t.on_time} đúng hạn<i style="background:#a9774a"></i>${t.past_due} quá hạn</span></div>
        ${rtChartHTML(r)}`;
    }
    body += `<div class="rt-tool">${demoTools}${t.without_history ? `<span>${t.without_history} contact chưa có lịch sử gia hạn</span>` : ""}</div>`;
  }
  return `<section class="rt ${state.open ? "open" : ""}" id="rt-block">
    <button class="rt-head" type="button" onclick="crmToggleRetention()"><span class="rt-caret">&#9656;</span>Gia hạn <span class="meta">${esc(summary)}</span></button>
    ${state.open ? `<div class="rt-body">${body}</div>` : ""}</section>`;
}
