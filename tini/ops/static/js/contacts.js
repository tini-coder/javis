// tini dashboard — Contact on #crm/contacts: the leads that became customers.
// Same look as the Lead page (tiles, search, table); data from GET /api/crm/contacts.

let crmContacts = [];
let crmContactQuery = "";
let crmContactsLoaded = false;

async function loadCrmContacts() {
  try {
    const res = await fetch("/api/crm/contacts");
    crmContacts = (await res.json()).contacts || [];
    if (D && D.crm_counts) { D.crm_counts.contacts = crmContacts.length; paintCrmCounts(); }
  } catch (e) {
    console.error("Failed to load contacts:", e);
  }
  crmContactsLoaded = true;
  const box = document.getElementById("crm-contacts-container");
  if (box) box.innerHTML = renderCrmContactsHTML();
  refreshIcons();
}

function filteredCrmContacts() {
  const q = crmContactQuery.trim().toLowerCase();
  if (!q) return crmContacts;
  return crmContacts.filter(c => [c.name, c.company_name, c.email, c.phone, c.ai_reason, c.content_snippet]
    .some(v => String(v || "").toLowerCase().includes(q)));
}

function crmContactRowsHTML() {
  const rows = filteredCrmContacts();
  if (!rows.length) {
    return `<tr><td colspan="6" class="meta" style="text-align:center;padding:24px">${
      crmContactsLoaded ? "Chưa có contact. Một lead chuyển sang Thành công sẽ tự thành contact." : "Đang tải..."}</td></tr>`;
  }
  return rows.map((c, idx) => {
    const url = getLeadPostUrl({post_url: c.post_url, author_profile_url: c.author_profile_url, channel_id: c.channel_id});
    const nameInner = `<span class="${esc(c.channel_id || "")}">${c.channel_id ? socialChannelIcon(c.channel_id) : icon("user")}</span>`
      + `<b style="font-size:13.5px;color:var(--ink)">${esc(c.name)}</b>`;
    const name = c.source_lead_id && url
      ? `<a href="${esc(url)}" target="_blank" rel="noopener" class="crm-name-cell">${nameInner}</a>`
      : `<span class="crm-name-cell">${nameInner}</span>`;
    const phone = c.phone ? `<span style="color:var(--ink);font-weight:600">${icon("phone")} ${esc(c.phone)}</span>` : "";
    const email = c.email ? `<span style="color:var(--accent);font-weight:500">${icon("mail")} ${esc(c.email)}</span>` : "";
    const contact = phone || email ? `<div style="display:flex;flex-direction:column;gap:2px">${email}${phone}</div>`
                                   : `<span style="color:var(--ink3)">-</span>`;
    return `<tr>
      <td style="color:var(--ink3);font-size:12px">${idx + 1}</td>
      <td>${name}</td>
      <td style="font-size:12.5px;color:var(--ink2)">${esc(c.company_name) || '<span style="color:var(--ink3)">-</span>'}</td>
      <td>${contact}</td>
      <td style="max-width:320px;white-space:normal;font-size:12.5px;color:var(--ink2)">${
        c.source_lead_id ? esc(c.ai_reason || c.content_snippet || "") : '<span style="color:var(--ink3)">Lead gốc đã xoá</span>'}</td>
      <td style="font-size:12px;color:var(--ink2)">${esc(String(c.created_at || "").slice(0, 10))}</td>
    </tr>`;
  }).join("");
}

function crmContactSearch(value) {
  crmContactQuery = value;
  const body = document.getElementById("crm-contacts-body");   // only the rows, so the input keeps focus
  if (body) body.innerHTML = crmContactRowsHTML();
  refreshIcons();
}

function renderCrmContactsHTML() {
  const n = String(crmContacts.length);
  const withEmail = crmContacts.filter(c => c.email).length;
  const withPhone = crmContacts.filter(c => c.phone).length;
  const tile = (value, ico, label) => `
      <div style="background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:12px 14px">
        <div style="font-size:19px;font-weight:600;color:var(--ink);margin-bottom:6px">${value}</div>
        <div style="font-size:11.5px;color:var(--ink2);display:flex;align-items:center;gap:6px">${icon(ico)} ${label}</div>
      </div>`;
  return `
    <div style="display:grid;grid-template-columns:repeat(auto-fill, minmax(140px, 1fr));gap:16px;margin-bottom:24px">
      ${tile(n, "contact", "Tổng Contact")}${tile(withEmail, "mail", "Có email")}${tile(withPhone, "phone", "Có SĐT")}
    </div>
    <div class="crm-page-head">
      <h2>Contact</h2>
      <p>Lead đã chuyển sang Thành công, giữ liên kết về lead gốc.</p>
    </div>
    <div class="crm-filter-bar">
      <div class="crm-filter-left">
        <div class="crm-search-box">
          <span class="crm-search-icon">${icon("search")}</span>
          <input class="crm-search-input" placeholder="Tìm tên, công ty, SĐT/email..." value="${esc(crmContactQuery)}" oninput="crmContactSearch(this.value)">
        </div>
      </div>
    </div>
    <div class="scrolly" style="max-height:65vh">
      <table>
        <thead><tr>
          <th style="width:40px">STT</th><th>Tên</th><th>Công ty</th><th>Liên hệ</th><th>Từ lead</th><th>Ngày tạo</th>
        </tr></thead>
        <tbody id="crm-contacts-body">${crmContactRowsHTML()}</tbody>
      </table>
    </div>`;
}
