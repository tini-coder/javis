// tini dashboard — Affiliate on #crm/affiliate (SOCIAL section).
// Read-only: numbers are written through the chat agent's `affiliate` tool
// (tini/tools/affiliate.py) so every figure has one entry point. This page only
// shows GET /api/affiliate. Classic <script>, shared scope.

let affData = null;
let affMonth = "";          // "" = all time, else YYYY-MM

async function loadAffiliate(){
  try {
    const r = await fetch("/api/affiliate" + (affMonth ? `?month=${encodeURIComponent(affMonth)}` : ""));
    // A server started before this route existed answers any unknown GET with the HTML shell.
    if (!(r.headers.get("content-type") || "").includes("json"))
      affData = {error: "server chưa có route /api/affiliate. Khởi động lại dashboard (make dashboard) rồi tải lại trang."};
    else affData = await r.json();
  } catch (e) { affData = {error: String(e)}; }
  const box = document.getElementById("affiliate-container");
  if (box) box.innerHTML = renderAffiliateHTML();
}

function affSetMonth(value){ affMonth = value; loadAffiliate(); }

const affNum = n => Number(n || 0).toLocaleString("en-US", {maximumFractionDigits: 2});
const affPct = v => v === null || v === undefined ? "—" : (v * 100).toFixed(1) + "%";
const affMoney = v => v === null || v === undefined ? "—" : affNum(v);

function affTable(head, rows){
  if (!rows.length) return `<div class="empty" style="padding:8px 2px">Chưa có dữ liệu.</div>`;
  return `<div class="scrolly"><table><thead><tr>${head.map(h => `<th>${h}</th>`).join("")}</tr></thead>
    <tbody>${rows.join("")}</tbody></table></div>`;
}

function affStatus(status){
  const cls = status === "joined" ? "pass" : status === "dropped" ? "fail" : "";
  return `<span class="pill ${cls}">${esc(status || "watching")}</span>`;
}

function renderAffiliateHTML(){
  if (!affData) return `<div class="card empty">Đang tải affiliate...</div>`;
  if (affData.error) return `<div class="card empty">Không tải được affiliate: ${esc(affData.error)}</div>`;
  const links = affData.links || [];
  const months = affData.months || [];
  const total = links.reduce((t, l) => ({
    clicks: t.clicks + l.clicks, conv: t.conv + l.conversions, earn: t.earn + l.earnings}), {clicks: 0, conv: 0, earn: 0});
  const epc = total.clicks ? total.earn / total.clicks : null;
  const kpi = (label, value) => `<div class="card aff-kpi"><div class="meta">${label}</div><div class="aff-kpi-v">${value}</div></div>`;

  const monthSel = `<label class="fld" style="margin:0"><select onchange="affSetMonth(this.value)">
    <option value="" ${affMonth ? "" : "selected"}>Tất cả các tháng</option>
    ${months.map(m => `<option value="${esc(m)}" ${m === affMonth ? "selected" : ""}>${esc(m)}</option>`).join("")}</select></label>`;

  const linkRows = links.map(l => `<tr>
    <td><b>${esc(l.program)}</b> ${affStatus(l.status)}</td>
    <td>${l.url ? `<a href="${esc(l.url)}" target="_blank" rel="noopener noreferrer">${esc(l.label)}</a>` : esc(l.label)}</td>
    <td>${esc(l.content_ref || "—")}</td><td>${l.lead_id ? "#" + esc(String(l.lead_id)) : "—"}</td>
    <td>${affNum(l.clicks)}</td><td>${affNum(l.conversions)}</td><td>${affPct(l.cvr)}</td>
    <td>${affMoney(l.epc)}</td><td>${affNum(l.earnings)}</td></tr>`);
  const groupRows = (rows, key) => (rows || []).map(g => `<tr><td><b>${esc(g[key])}</b></td><td>${g.links}</td>
    <td>${affNum(g.clicks)}</td><td>${affNum(g.conversions)}</td><td>${affPct(g.cvr)}</td>
    <td>${affMoney(g.epc)}</td><td>${affNum(g.earnings)}</td></tr>`);
  const groupHead = first => [first, "Link", "Clicks", "Đơn", "CVR", "EPC", "Earnings"];
  const idle = (affData.programs_without_links || []);

  const empty = !links.length && !idle.length
    ? `<div class="card empty">Chưa có link nào. Nhắn cho agent "sync PartnerStack", hoặc "thêm link ..." để bắt đầu.</div>` : "";

  return `<section class="aff">
    <div class="aff-head"><h2 style="margin:0">Affiliate</h2>${monthSel}
      <button class="save ghost" onclick="loadAffiliate()">Làm mới</button></div>
    <div class="meta" style="margin:4px 0 12px">Chỉ xem. Ghi số liệu qua chat: record, link, track, sync.</div>
    ${empty}
    <div class="aff-kpis">
      ${kpi("Earnings", affNum(total.earn))}${kpi("Clicks", affNum(total.clicks))}
      ${kpi("Đơn", affNum(total.conv))}${kpi("EPC", affMoney(epc))}
      ${kpi("Từ lead", `${affNum(affData.from_leads?.earnings)} <span class="meta">(${affData.from_leads?.links || 0} link)</span>`)}
    </div>
    <h3>Từng link</h3>
    <div class="card" style="padding:4px 8px">${affTable(["Chương trình", "Link", "Nội dung", "Lead", "Clicks", "Đơn", "CVR", "EPC", "Earnings"], linkRows)}</div>
    <h3>Theo chương trình</h3>
    <div class="card" style="padding:4px 8px">${affTable(groupHead("Chương trình"), groupRows(affData.by_program, "program"))}</div>
    <h3>Theo nội dung</h3>
    <div class="card" style="padding:4px 8px">${affTable(groupHead("Nội dung"), groupRows(affData.by_content, "content_ref"))}</div>
    ${idle.length ? `<h3>Đã join nhưng chưa có link</h3><div class="card">${idle.map(p => esc(p.slug)).join(", ")}</div>` : ""}
  </section>`;
}
