// Dashboard authentication and role editor.
let AUTH = null;
async function authState(){
  const r = await fetch("/api/auth");
  AUTH = await r.json();
  const screen = document.getElementById("auth-screen");
  updateUserAccount();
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
function updateUserAccount(){
  const account = document.getElementById("user-account");
  if (!account) return;
  const user = AUTH && AUTH.user;
  account.style.display = user ? "block" : "none";
  if (!user) return;
  const initial = (user.username || "?").trim().charAt(0).toUpperCase();
  document.getElementById("user-avatar").textContent = initial;
  document.getElementById("user-name").textContent = user.username;
  document.getElementById("user-role").textContent = user.role;
  document.getElementById("menu-user-name").textContent = user.username;
  document.getElementById("menu-user-role").textContent = user.role;
  const rolesLink = document.querySelector('nav a[data-v="roles"]');
  if (rolesLink) rolesLink.style.display = user.permissions.includes("admin.roles") ? "flex" : "none";
  const usersLink = document.querySelector('nav a[data-v="users"]');
  if (usersLink) usersLink.style.display = user.permissions.includes("admin.roles") ? "flex" : "none";
}
function toggleUserMenu(event){
  event.stopPropagation();
  const menu = document.getElementById("user-menu");
  const button = document.getElementById("user-account-button");
  const open = menu.hidden;
  menu.hidden = !open;
  button.setAttribute("aria-expanded", String(open));
}
function closeUserMenu(){
  const menu = document.getElementById("user-menu");
  const button = document.getElementById("user-account-button");
  if (!menu || menu.hidden) return;
  menu.hidden = true;
  button.setAttribute("aria-expanded", "false");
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
async function signOut(){
  closeUserMenu();
  await fetch("/api/auth", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({action:"logout"})});
  location.reload();
}

VIEWS.roles = function(){
  if (!AUTH || !AUTH.user || !AUTH.user.permissions.includes("admin.roles"))
    return '<div class="card empty">You do not have permission to manage roles.</div>';
  return `<div class="card"><h2>Role permissions</h2><div class="meta">Choose what each job title can see and do. Changes apply to new turns.</div>
    <div id="role-list">Loading roles...</div></div>`;
};
VIEWS.users = function(){
  if (!AUTH || !AUTH.user || !AUTH.user.permissions.includes("admin.roles"))
    return '<div class="card empty">You do not have permission to manage users.</div>';
  return `<h2>User management</h2><div class="card"><div id="user-list">Loading users...</div><div id="user-modal-root"></div>
    <form onsubmit="createUser(event)" style="margin-top:14px"><h3>Create user</h3><label class="fld">Username<input id="new-user" required></label>
    <label class="fld">Temporary password<input id="new-pass" type="password" minlength="12" required></label>
    <label class="fld">Role<select id="new-role"></select></label><button class="save">Create user</button></form></div>`;
};
async function loadRoles(){
  if (activeView !== "roles") return;
  const box = document.getElementById("role-list"); if (!box) return;
  const [data, groupsData] = await Promise.all([
    (await fetch("/api/roles")).json(),
    (await fetch("/api/knowledge/groups")).json()
  ]);
  const groups = groupsData.groups || [];
  box.innerHTML = (data.roles || []).map(role => `<fieldset style="margin:14px 0;padding:12px"><legend>${esc(role.name)}</legend>
    <label class="fld">Description<input id="role-desc-${role.id}" value="${esc(role.description||"")}"></label>
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:6px">${Object.entries(data.permissions||{}).map(([key,label]) =>
      `<label><input type="checkbox" data-role="${role.id}" data-perm="${key}" ${(role.permissions||"").split(",").includes(key)?"checked":""}> ${esc(label)}</label>`).join("")}</div>
    <div class="role-group-permissions"><b>Knowledge groups</b><div class="meta">Choose which groups this role may view.</div>
      <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:6px;margin-top:6px">${groups.map(group =>
        `<label><input type="checkbox" data-role="${role.id}" data-group="${esc(group.id)}" ${(role.group_ids||[]).includes(group.id)?"checked":""}> ${esc(group.name)}</label>`).join("") || `<span class="meta">No groups created.</span>`}</div>
    </div>
    <button class="save" onclick="saveRole(${role.id},'${esc(role.name)}')">Save role</button></fieldset>`).join("");
  box.dataset.loaded = "1";
}
async function loadUsers(){
  if (activeView !== "users") return;
  const list = document.getElementById("user-list"); if (!list) return;
  const users = await (await fetch("/api/users")).json();
  list.innerHTML = (users.users || []).map(u => `<button class="user-row" type="button" onclick="openUserModal(${u.id})">
    <span>${esc(u.username)}</span><span class="meta">${esc(u.role)} · ${u.active ? "active" : "disabled"}</span></button>`).join("") || "No users";
  document.getElementById("new-role").innerHTML = (users.roles || []).map(r => `<option value="${r.id}">${esc(r.name)}</option>`).join("");
  window.USER_DATA = users;
  list.dataset.loaded = "1";
}
async function saveRole(id, name){
  const permissions = [...document.querySelectorAll(`input[data-role="${id}"]:checked`)].map(x=>x.dataset.perm);
  const group_ids = [...document.querySelectorAll(`input[data-role="${id}"][data-group]:checked`)].map(x=>x.dataset.group);
  const description = document.getElementById(`role-desc-${id}`).value;
  const r = await (await fetch("/api/roles", {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify({id,name,description,permissions,group_ids})})).json();
  if (r.error) alert(r.error); else loadRoles();
}
async function createUser(event){
  event.preventDefault();
  const r = await (await fetch("/api/users", {method:"POST", headers:{"Content-Type":"application/json"},
    body:JSON.stringify({username:document.getElementById("new-user").value,
      password:document.getElementById("new-pass").value, role_id:Number(document.getElementById("new-role").value)})})).json();
  if (r.error) alert(r.error); else { document.getElementById("new-pass").value = ""; loadUsers(); }
}
function openUserModal(id){
  const user = (window.USER_DATA.users || []).find(u => u.id === id);
  if (!user) return;
  const roles = window.USER_DATA.roles || [];
  const root = document.getElementById("user-modal-root");
  root.innerHTML = `<div class="usermodal-back" onclick="closeUserModal()"><section class="usermodal" role="dialog" aria-modal="true" aria-labelledby="user-modal-title" onclick="event.stopPropagation()">
    <header class="usermodal-head"><div><h3 id="user-modal-title">User details</h3><div class="meta">${esc(user.username)}</div></div>
      <button type="button" class="connmodal-close" onclick="closeUserModal()" aria-label="Close">Close</button></header>
    <dl class="user-details"><dt>Username</dt><dd>${esc(user.username)}</dd><dt>Status</dt><dd>${user.active ? "Active" : "Disabled"}</dd></dl>
    <label class="fld">Role<select id="user-role-${user.id}">${roles.map(r => `<option value="${r.id}" ${r.name === user.role ? "selected" : ""}>${esc(r.name)}</option>`).join("")}</select></label>
    <footer class="usermodal-actions"><button class="save" type="button" onclick="updateUserRole(${user.id})">Save role</button><button class="danger" type="button" onclick="deleteUser(${user.id})">Disable user</button><span class="meta" id="user-modal-msg"></span></footer>
  </section></div>`;
}
function closeUserModal(){
  const root = document.getElementById("user-modal-root");
  if (root) root.innerHTML = "";
}
async function updateUserRole(userId){
  const roleId = Number(document.getElementById(`user-role-${userId}`).value);
  const message = document.getElementById("user-modal-msg");
  const r = await (await fetch("/api/users", {method:"POST", headers:{"Content-Type":"application/json"},
    body:JSON.stringify({action:"update_role", user_id:userId, role_id:roleId})})).json();
  if (r.error) message.textContent = r.error;
  else { closeUserModal(); loadUsers(); }
}
async function deleteUser(userId){
  if (!confirm("Disable this user? They will no longer be able to sign in.")) return;
  const message = document.getElementById("user-modal-msg");
  const r = await (await fetch("/api/users", {method:"POST", headers:{"Content-Type":"application/json"},
    body:JSON.stringify({action:"delete_user", user_id:userId})})).json();
  if (r.error) message.textContent = r.error;
  else { closeUserModal(); loadUsers(); }
}
document.addEventListener("click", closeUserMenu);
document.addEventListener("keydown", event => { if (event.key === "Escape") closeUserMenu(); });
