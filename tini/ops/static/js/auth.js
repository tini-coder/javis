// Dashboard authentication and role editor.
let AUTH = null;
async function authState(){
  const r = await fetch("/api/auth");
  AUTH = await r.json();
  const screen = document.getElementById("auth-screen");
  if (!AUTH.user){
    screen.style.display = "block";
    document.getElementById("auth-title").textContent = AUTH.setup_required ? "Create administrator" : "Sign in";
    document.getElementById("auth-copy").textContent = AUTH.setup_required
      ? "Create the first dashboard administrator. Use a long unique password."
      : "Sign in to continue.";
    document.getElementById("auth-submit").textContent = AUTH.setup_required ? "Create account" : "Sign in";
  } else screen.style.display = "none";
  return AUTH;
}
async function submitAuth(event){
  event.preventDefault();
  const action = AUTH && AUTH.setup_required ? "setup" : "login";
  const body = {action, username: document.getElementById("auth-user").value,
    password: document.getElementById("auth-pass").value};
  const r = await (await fetch("/api/auth", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)})).json();
  if (r.error){ document.getElementById("auth-error").textContent = r.error; return; }
  document.getElementById("auth-pass").value = "";
  await authState();
  if (AUTH.user) refresh();
}
async function signOut(){ await fetch("/api/auth", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({action:"logout"})}); location.reload(); }

VIEWS.roles = function(){
  if (!AUTH || !AUTH.user || !AUTH.user.permissions.includes("admin.roles"))
    return '<div class="card empty">You do not have permission to manage roles.</div>';
  return `<div class="card"><h2>Role permissions</h2><div class="meta">Choose what each job title can see and do. Changes apply to new turns.</div>
    <div id="role-list">Loading roles...</div><h2>Users</h2><div id="user-list">Loading users...</div>
    <form onsubmit="createUser(event)" style="margin-top:14px"><label class="fld">Username<input id="new-user" required></label>
    <label class="fld">Temporary password<input id="new-pass" type="password" minlength="12" required></label>
    <label class="fld">Role<select id="new-role"></select></label><button class="save">Create user</button></form></div>`;
};
async function loadRoles(){
  if (activeView !== "roles") return;
  const box = document.getElementById("role-list"); if (!box) return;
  const data = await (await fetch("/api/roles")).json();
  const users = await (await fetch("/api/users")).json();
  box.innerHTML = (data.roles || []).map(role => `<fieldset style="margin:14px 0;padding:12px"><legend>${esc(role.name)}</legend>
    <label class="fld">Description<input id="role-desc-${role.id}" value="${esc(role.description||"")}"></label>
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:6px">${Object.entries(data.permissions||{}).map(([key,label]) =>
      `<label><input type="checkbox" data-role="${role.id}" data-perm="${key}" ${(role.permissions||"").split(",").includes(key)?"checked":""}> ${esc(label)}</label>`).join("")}</div>
    <button class="save" onclick="saveRole(${role.id},'${esc(role.name)}')">Save role</button></fieldset>`).join("");
  document.getElementById("user-list").innerHTML = (users.users || []).map(u => `<div class="meta">${esc(u.username)} · ${esc(u.role)}</div>`).join("") || "No users";
  document.getElementById("new-role").innerHTML = (users.roles || []).map(r => `<option value="${r.id}">${esc(r.name)}</option>`).join("");
}
async function saveRole(id, name){
  const permissions = [...document.querySelectorAll(`input[data-role="${id}"]:checked`)].map(x=>x.dataset.perm);
  const description = document.getElementById(`role-desc-${id}`).value;
  const r = await (await fetch("/api/roles", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({id,name,description,permissions})})).json();
  if (r.error) alert(r.error); else loadRoles();
}
async function createUser(event){
  event.preventDefault();
  const r = await (await fetch("/api/users", {method:"POST", headers:{"Content-Type":"application/json"},
    body:JSON.stringify({username:document.getElementById("new-user").value,
      password:document.getElementById("new-pass").value, role_id:Number(document.getElementById("new-role").value)})})).json();
  if (r.error) alert(r.error); else { document.getElementById("new-pass").value = ""; loadRoles(); }
}
