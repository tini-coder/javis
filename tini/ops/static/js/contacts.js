// tini dashboard — Contact on #crm/contacts: the leads that became customers, and (spec 033) the
// "Gia hạn" block above them: who is due to renew and what they are worth (js/retention.js).
// One request, GET /api/crm/contacts, carries the table rows and the chart data.

let crmContacts = [];
let crmContactTotal = 0;
let crmRetention = null;
let crmContactQuery = "";
let crmContactPage = 1, crmContactOffset = 0, crmPageSize = 25;   // the server says the page size (retention.PAGE_ROWS)
let crmContactsLoaded = false;
let crmContactDemo = (() => { try { return localStorage.getItem("tini-contacts-demo"); } catch (e) { return null; } })();   // "1" | "0" | null
let crmRetentionOpen = (() => { try { return localStorage.getItem("tini-retention-open") !== "0"; } catch (e) { return true; } })();
let crmSearchTimer = null;
let crmSelRows = null;          // table rows for the chart selection ({contacts, total}), or null when nothing is selected
let crmSelTimer = null, crmSelToken = 0;

function crmStore(key, value) { try { localStorage.setItem(key, value); } catch (e) { /* storage off: lasts until reload */ } }

async function loadCrmContacts(opts = {}) {
  try {
    const params = new URLSearchParams({demo: crmContactDemo === "1" ? "1" : "0"});
    if (crmContactQuery.trim()) params.set("q", crmContactQuery.trim());
    params.set("page", crmContactPage);
    if (opts.rowsOnly) params.set("rows", "1");   // turning a page or searching: the chart data stays as it is
    const data = await (await fetch("/api/crm/contacts?" + params)).json();
    crmContacts = data.contacts || [];
    crmContactOffset = data.offset || 0;
    if (data.limit) crmPageSize = data.limit;
    crmContacts.forEach(c => rtState.names.set(c.id, c.name));
    crmContactTotal = data.total || 0;
    if (data.retention) { crmRetention = data.retention; rtReset(); crmSelRows = null; }   // new data: back to the whole picture
    if (D && D.crm_counts && typeof data.real_total === "number") { D.crm_counts.contacts = data.real_total; paintCrmCounts(); }
    // First visit with no real payments but sample contacts on file: show the samples instead of an empty chart.
    if (crmContactDemo === null && crmRetention && !crmRetention.has_payments && crmRetention.has_demo) {
      crmContactDemo = "1";
      return loadCrmContacts(opts);
    }
  } catch (e) {
    console.error("Failed to load contacts:", e);
  }
  crmContactsLoaded = true;
  if (opts.rowsOnly) paintCrmContactRows(); else paintCrmContacts();
}

function paintCrmContacts() {
  const box = document.getElementById("crm-contacts-container");
  if (box) { box.innerHTML = renderCrmContactsHTML(); refreshIcons(); }
}
function paintCrmContactRows() {   // search results: only the table body, so the search box keeps focus
  const body = document.getElementById("crm-contacts-body");
  if (body) body.innerHTML = crmContactRowsHTML();
  const foot = document.getElementById("crm-contacts-foot");
  if (foot) foot.innerHTML = crmContactFootHTML();
}

function crmRepaintBlock() {
  const el = document.getElementById("rt-block");
  if (el && crmRetention) el.outerHTML = renderRetentionHTML(crmRetention, {open: crmRetentionOpen, demo: crmContactDemo === "1"});
}
// The chart's window, filter or picked group changed: redraw the block, glide the chart to its new window,
// and fetch the table rows (and avatar names) of whoever is selected.
function crmRetentionChanged() {
  crmRepaintBlock();
  rtAnimateToCurrent();
  const ids = rtSelectionIds();
  clearTimeout(crmSelTimer);
  const token = ++crmSelToken;
  if (!ids) { crmSelRows = null; paintCrmContactRows(); return; }
  crmSelTimer = setTimeout(() => crmLoadSelection(ids, 1, token), 120);
}
async function crmLoadSelection(ids, page, token = ++crmSelToken) {
    try {
      const body = {ids, offset: (page - 1) * crmPageSize, limit: crmPageSize};
      const data = await (await fetch("/api/crm/contacts/rows", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)})).json();
      if (token !== crmSelToken) return;                           // a newer selection may already be on its way
      crmSelRows = data;
      if (page > 1) { paintCrmContactRows(); return; }             // the chart's avatars are the richest, on page 1
      rtState.avatars = (data.contacts || []).slice(0, 6).map(c => ({id: c.id, name: c.name, status: c.status}));
      (data.contacts || []).forEach(c => rtState.names.set(c.id, c.name));
      paintCrmContactRows();
      if (!rtAnim && rtState.payload) rtPaintChart(rtState.shown || rtCurrent().domain, true);   // the avatars of the selection
    } catch (e) { console.error("Failed to load the selection:", e); }
}
// Names for the dots on screen, so hovering one can say who it is.
async function crmNeedNames(ids) {
  const missing = ids.filter(id => !rtState.names.has(id));
  if (!missing.length) return;
  try {
    const data = await (await fetch("/api/crm/contacts/rows", {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify({ids: missing, limit: 60})})).json();
    (data.contacts || []).forEach(c => rtState.names.set(c.id, c.name));
  } catch (e) { /* the tooltip falls back to the id */ }
}
rtState.needNames = crmNeedNames;
rtState.onChange = crmRetentionChanged;

// ---- the block's controls
function crmToggleRetention() { crmRetentionOpen = !crmRetentionOpen; crmStore("tini-retention-open", crmRetentionOpen ? "1" : "0"); paintCrmContacts(); }
function crmSetDemo(on) { crmContactPage = 1; crmContactDemo = on ? "1" : "0"; crmStore("tini-contacts-demo", crmContactDemo); loadCrmContacts(); }
async function crmCreateDemo() {
  await fetch("/api/crm/contacts/demo", {method: "POST", headers: {"Content-Type": "application/json"}, body: "{}"});
  crmSetDemo(true);
}
async function crmClearDemo() {
  if (!confirm("Xoá toàn bộ contact mẫu và lịch sử gia hạn của chúng? Contact thật không bị ảnh hưởng.")) return;
  await fetch("/api/crm/contacts/demo/clear", {method: "POST", headers: {"Content-Type": "application/json"}, body: "{}"});
  crmCloseDrawer();
  crmSetDemo(false);
}

// ---- table
function crmAgo(days) { return days === 0 ? "Hôm nay" : days === 1 ? "Hôm qua" : `${days} ngày trước`; }

function crmNextHTML(c) {
  if (!c.status) return `<span style="color:var(--ink3)">-</span>`;
  const label = {on_time: "Đúng hạn", due: "Đến hạn", drifting: "Trôi đi"}[c.status];
  const sub = c.status === "on_time" ? `Gia hạn tiếp khoảng ${esc(rtDate(c.next_due).slice(0, 5))}`
    : c.status === "due" ? `Đến hạn từ ${esc(rtDate(c.next_due).slice(0, 5))}` : `Trễ ${c.days_late} ngày so với thường lệ`;
  return `<span class="rt-st ${c.status}"><i></i>${label}</span><br><span class="rt-sub">${sub}</span>`;
}

function crmShownContacts() { return crmSelRows ? crmSelRows.contacts : crmContacts; }

function crmContactRowsHTML() {
  const shown = crmShownContacts();
  if (!shown.length) {
    return `<tr><td colspan="10" class="meta" style="text-align:center;padding:24px">${
      crmContactsLoaded ? (crmContactQuery.trim() ? "Không có contact nào khớp." : "Chưa có contact. Một lead chuyển sang Thành công sẽ tự thành contact.") : "Đang tải..."}</td></tr>`;
  }
  const dash = `<span style="color:var(--ink3)">-</span>`;
  const first = (crmSelRows ? crmSelRows.offset || 0 : crmContactOffset) + 1;
  return shown.map((c, idx) => {
    const url = getLeadPostUrl({post_url: c.post_url, author_profile_url: c.author_profile_url, channel_id: c.channel_id});
    const nameInner = rtAvatar(c.name) + (c.channel_id ? `<span class="${esc(c.channel_id)}">${socialChannelIcon(c.channel_id)}</span>` : "")
      + `<b style="font-size:13.5px;color:var(--ink)">${esc(c.name)}</b>${c.is_demo ? '<span class="rt-demo" title="Dữ liệu mẫu">demo</span>' : ""}`;
    const name = c.source_lead_id && url
      ? `<a href="${esc(url)}" target="_blank" rel="noopener" class="crm-name-cell" onclick="event.stopPropagation()">${nameInner}</a>`
      : `<span class="crm-name-cell">${nameInner}</span>`;
    const phone = c.phone ? `<span style="color:var(--ink);font-weight:600">${icon("phone")} ${esc(c.phone)}</span>` : "";
    const email = c.email && !c.is_demo ? `<span style="color:var(--accent);font-weight:500">${icon("mail")} ${esc(c.email)}</span>` : "";
    const contact = phone || email ? `<div style="display:flex;flex-direction:column;gap:2px">${email}${phone}</div>` : dash;
    const money = c.status ? `<b>${rtMoney(c.lifetime)}</b><br><span class="rt-sub">${c.orders} lần trả</span>` : dash;
    const last = c.status ? `<span class="${c.past_due ? "rt-late" : ""}">${crmAgo(c.since_last)}</span><br><span class="rt-sub">thường mỗi ${Math.round(c.gap)} ngày</span>` : dash;
    const since = c.first_paid ? esc(c.first_paid.slice(0, 7)) : dash;
    return `<tr class="rt-row" onclick="crmOpenDrawer(${c.id})">
      <td style="color:var(--ink3);font-size:12px">${first + idx}</td>
      <td>${name}</td>
      <td style="font-size:12.5px;color:var(--ink2)">${esc(c.company_name) || dash}</td>
      <td style="font-size:12px;color:var(--ink2)">${since}</td>
      <td style="font-size:12.5px">${money}</td>
      <td style="font-size:12.5px">${last}</td>
      <td style="font-size:12.5px">${crmNextHTML(c)}</td>
      <td>${contact}</td>
      <td style="max-width:260px;white-space:normal;font-size:12.5px;color:var(--ink2)">${
        c.source_lead_id ? esc(c.ai_reason || c.content_snippet || "") : (c.is_demo ? dash : '<span style="color:var(--ink3)">Lead gốc đã xoá</span>')}</td>
      <td style="font-size:12px;color:var(--ink2)">${esc(String(c.created_at || "").slice(0, 10))}</td>
    </tr>`;
  }).join("");
}
// Page links: first, last, and the two around the current page; gaps become "...".
function crmPagerHTML(total, page) {
  const pages = Math.max(1, Math.ceil(total / crmPageSize));
  if (pages <= 1) return "";
  const nums = [...new Set([1, pages, page - 1, page, page + 1])].filter(n => n >= 1 && n <= pages).sort((a, b) => a - b);
  const btn = (n, label, on = false, off = false) =>
    `<button type="button" class="crm-page${on ? " on" : ""}" ${off ? "disabled" : `onclick="crmContactGo(${n})"`}>${label}</button>`;
  let links = "", prev = 0;
  for (const n of nums) { if (n - prev > 1) links += `<span class="crm-page-gap">...</span>`; links += btn(n, n, n === page); prev = n; }
  return `<div class="crm-pager" role="navigation" aria-label="Trang">${btn(page - 1, icon("chevron-left"), false, page === 1)}${links}${
    btn(page + 1, icon("chevron-right"), false, page === pages)}</div>`;
}
function crmContactFootHTML() {
  const sel = crmSelRows, total = sel ? sel.total || 0 : crmContactTotal;
  if (!total) return "";
  const offset = sel ? sel.offset || 0 : crmContactOffset, count = crmShownContacts().length;
  const page = Math.floor(offset / crmPageSize) + 1;
  let note = `${(offset + 1).toLocaleString("vi-VN")}-${(offset + count).toLocaleString("vi-VN")} trong ${total.toLocaleString("vi-VN")} contact`;
  if (sel && crmRetention && crmRetention.points.length) {
    const st = rtCurrent().stats;
    note += `, ${st.late.toLocaleString("vi-VN")} đã quá chu kỳ thường lệ`;
  } else if (!sel) note += ", sắp theo tổng chi giảm dần";
  return `<div class="crm-foot"><span class="meta">${note}</span>${crmPagerHTML(total, page)}</div>`;
}
function crmContactGo(page) {
  if (crmSelRows) { const ids = rtSelectionIds(); if (ids) crmLoadSelection(ids, page); }
  else { crmContactPage = page; loadCrmContacts({rowsOnly: true}); }
  const box = document.getElementById("crm-contacts-body")?.closest(".scrolly");
  if (box) box.scrollTop = 0;
}

function crmContactSearch(value) {
  crmContactQuery = value;
  crmContactPage = 1;
  if (rtState.view || rtState.filter) { rtReset(); crmSelRows = null; crmRepaintBlock(); }   // a search replaces the chart selection
  clearTimeout(crmSearchTimer);
  crmSearchTimer = setTimeout(() => loadCrmContacts({rowsOnly: true}), 250);   // rows only; the chart data is not re-sent
}

// ---- the drawer on the right: one contact in full
function crmDrawerLeft() {   // keep clear of the chat dock when it is open
  const dock = document.getElementById("dock");
  return dock && dock.offsetParent !== null ? dock.getBoundingClientRect().width : 0;
}
function crmCloseDrawer() { document.getElementById("rt-drawer")?.remove(); }
async function crmOpenDrawer(id) {
  rtEnsureStyle();
  let data;
  try { data = await (await fetch("/api/crm/contacts/detail?id=" + id)).json(); } catch (e) { return; }
  if (!data || data.error) return;
  crmCloseDrawer();
  const c = data.contact, f = data.figures, pays = data.payments || [];
  const sub = [c.company_name, f ? "từ " + f.first_paid.slice(0, 7) : ""].filter(Boolean).join(" · ");
  const status = f ? `<div class="rt-sec"><span class="rt-st ${f.status}"><i></i>${{on_time: "Đúng hạn", due: "Đến hạn", drifting: "Trôi đi"}[f.status]}</span>
      <div class="rt-sub" style="margin-top:3px">${f.status === "on_time" ? "Gia hạn tiếp khoảng " + rtDate(f.next_due)
        : f.status === "due" ? "Đến hạn từ " + rtDate(f.next_due) : "Trễ " + f.days_late + " ngày so với thường lệ"}</div></div>` : "";
  const products = [...new Set(pays.map(p => p.product).filter(Boolean))];
  const history = f ? `<div class="rt-sec"><b>Lịch sử trả tiền</b>${products.length ? `<div class="rt-sub" style="margin:2px 0 6px">Gói: ${esc(products.join(", "))}</div>` : ""}
      ${pays.slice(0, 8).map(p => `<div class="rt-pay"><span>${esc(rtDate(p.paid_at))}</span><span>${rtMoney(p.amount)}</span></div>`).join("")}
      ${pays.length > 8 ? `<div class="rt-sub">và ${pays.length - 8} lần trả trước đó</div>` : ""}</div>`
    : `<div class="rt-sec rt-sub">Chưa có lịch sử gia hạn.</div>`;
  const drawer = document.createElement("aside");
  drawer.id = "rt-drawer"; drawer.className = "rt-drawer";
  drawer.style.right = crmDrawerLeft() + "px";
  drawer.innerHTML = `<button class="rt-x" type="button" onclick="crmCloseDrawer()" aria-label="Đóng">×</button>
    <div style="display:flex;gap:10px;align-items:center">${rtAvatar(c.name)}<div><h3>${esc(c.name)}${c.is_demo ? '<span class="rt-demo">demo</span>' : ""}</h3>
      <div class="rt-sub">${esc(c.is_demo ? "" : (c.email || ""))}${c.phone ? " · " + esc(c.phone) : ""}</div><div class="rt-sub">${esc(sub)}</div></div></div>
    ${f ? `<div class="rt-k"><div><b>${rtMoney(f.lifetime)}</b><span>Tổng chi</span></div><div><b>${f.orders}</b><span>Lần trả</span></div><div><b>${Math.round(f.gap)}d</b><span>Thường mỗi</span></div></div>` : ""}
    ${status}${history}`;
  document.body.appendChild(drawer);
}
document.addEventListener("keydown", e => {
  if (e.key !== "Escape") return;
  if (document.getElementById("rt-drawer")) crmCloseDrawer();
  else if (rtState.view || rtState.filter) rtClear();
});

// ---- the page
function renderCrmContactsHTML() {
  const t = crmRetention && crmRetention.totals;
  const tile = (value, ico, label) => `
      <div style="background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px 14px">
        <div style="font-size:19px;font-weight:600;color:var(--ink);margin-bottom:6px">${value}</div>
        <div style="font-size:11.5px;color:var(--ink2);display:flex;align-items:center;gap:6px">${icon(ico)} ${label}</div>
      </div>`;
  return `
    <div style="display:grid;grid-template-columns:repeat(auto-fill, minmax(140px, 1fr));gap:16px;margin-bottom:24px">
      ${tile(crmContactTotal, "contact", "Tổng Contact")}${tile(t ? t.contacts : 0, "repeat", "Có lịch sử gia hạn")}${tile(t ? t.past_due : 0, "clock-alert", "Quá hạn")}
    </div>
    ${crmRetention ? renderRetentionHTML(crmRetention, {open: crmRetentionOpen, demo: crmContactDemo === "1"}) : ""}
    <div class="crm-page-head">
      <h2>Contact</h2>
      <p>Lead đã chuyển sang Thành công, giữ liên kết về lead gốc.</p>
    </div>
    <div class="crm-filter-bar">
      <div class="crm-filter-left">
        <div class="crm-search-box">
          <span class="crm-search-icon">${icon("search")}</span>
          <input class="crm-search-input" placeholder="Tìm tên, công ty, SĐT/email..." value="${esc(crmContactQuery)}" onfocus="markEditing()" oninput="crmContactSearch(this.value)">
        </div>
      </div>
    </div>
    <div class="scrolly" style="max-height:65vh">
      <table>
        <thead><tr>
          <th style="width:40px">STT</th><th>Tên</th><th>Công ty</th><th>Since</th><th>Tổng chi</th><th>Lần trả cuối</th><th>Gia hạn</th><th>Liên hệ</th><th>Từ lead</th><th>Ngày tạo</th>
        </tr></thead>
        <tbody id="crm-contacts-body">${crmContactRowsHTML()}</tbody>
      </table>
    </div>
    <div id="crm-contacts-foot">${crmContactFootHTML()}</div>`;
}
