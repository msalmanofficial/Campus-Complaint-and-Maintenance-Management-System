// Shared helpers for all pages (plain JavaScript, no libraries)

async function api(method, url, body) {
  const options = { method, headers: { "Content-Type": "application/json" } };
  if (body) options.body = JSON.stringify(body);
  const res = await fetch(url, options);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw { status: res.status, message: data.error || "Something went wrong." };
  return data;
}

function esc(text) {   // prevents HTML injection from user-entered text
  const d = document.createElement("div");
  d.textContent = text == null ? "" : String(text);
  return d.innerHTML;
}

function showMsg(id, text, type) {
  const el = document.getElementById(id);
  el.textContent = text;
  el.className = "msg " + type;
}

function badge(status) {
  return `<span class="badge ${status.replace(" ", "-")}">${esc(status)}</span>`;
}

async function guard(role) {   // redirect if not logged in or wrong role
  try {
    const me = await api("GET", "/api/me");
    if (me.role !== role) { location.href = "/"; return null; }
    document.getElementById("who").textContent = me.full_name + " (" + me.role + ")";
    return me;
  } catch (e) { location.href = "/"; return null; }
}

async function logout() {
  await api("POST", "/api/logout", {});
  location.href = "/";
}

async function loadCategories(selectId, withAll) {
  const cats = await api("GET", "/api/categories");
  const sel = document.getElementById(selectId);
  sel.innerHTML = (withAll ? '<option value="">All categories</option>' : '<option value="">Choose a category</option>') +
    cats.map(c => `<option value="${c.id}">${esc(c.name)}</option>`).join("");
}

/* ---------------- Login / register page ---------------- */
function initLoginPage() {
  const loginForm = document.getElementById("loginForm");
  const regForm = document.getElementById("regForm");
  const tabLogin = document.getElementById("tabLogin");
  const tabReg = document.getElementById("tabReg");

  function show(which) {
    loginForm.hidden = which !== "login";
    regForm.hidden = which !== "reg";
    tabLogin.classList.toggle("active", which === "login");
    tabReg.classList.toggle("active", which === "reg");
  }
  tabLogin.onclick = () => show("login");
  tabReg.onclick = () => show("reg");

  loginForm.onsubmit = async (e) => {
    e.preventDefault();
    try {
      const r = await api("POST", "/api/login", {
        username: document.getElementById("lUser").value,
        password: document.getElementById("lPass").value });
      location.href = r.role === "admin" ? "/admin.html" : "/student.html";
    } catch (err) { showMsg("authMsg", err.message, "error"); }
  };

  regForm.onsubmit = async (e) => {
    e.preventDefault();
    try {
      const r = await api("POST", "/api/register", {
        full_name: document.getElementById("rName").value,
        username: document.getElementById("rUser").value,
        password: document.getElementById("rPass").value });
      showMsg("authMsg", r.message, "ok");
      regForm.reset();
      show("login");
    } catch (err) { showMsg("authMsg", err.message, "error"); }
  };
}

/* ---------------- Student page ---------------- */
async function initStudentPage() {
  if (!(await guard("student"))) return;
  await loadCategories("category", false);

  document.getElementById("complaintForm").onsubmit = async (e) => {
    e.preventDefault();
    try {
      const r = await api("POST", "/api/complaints", {
        category_id: Number(document.getElementById("category").value) || null,
        title: document.getElementById("title").value,
        location: document.getElementById("location").value,
        description: document.getElementById("description").value });
      showMsg("formMsg", r.message, "ok");
      e.target.reset();
      loadMine();
    } catch (err) { showMsg("formMsg", err.message, "error"); }
  };
  loadMine();
}

async function loadMine() {
  const rows = await api("GET", "/api/complaints");
  const body = document.getElementById("myRows");
  if (!rows.length) { body.innerHTML = '<tr><td colspan="6" class="empty">You have not submitted any complaints yet.</td></tr>'; return; }
  body.innerHTML = rows.map(c => `<tr>
    <td>#${c.id}</td><td>${esc(c.category)}</td>
    <td><strong>${esc(c.title)}</strong><br><span class="hint">${esc(c.location)}</span></td>
    <td>${badge(c.status)}</td><td>${esc(c.remarks) || "-"}</td><td>${esc(c.created_at)}</td></tr>`).join("");
}

/* ---------------- Admin page ---------------- */
async function initAdminPage() {
  if (!(await guard("admin"))) return;
  await loadCategories("fCategory", true);
  document.getElementById("filterBtn").onclick = loadAll;
  document.getElementById("fSearch").onkeydown = (e) => { if (e.key === "Enter") loadAll(); };
  loadSummary();
  loadAll();
}

async function loadSummary() {
  const s = await api("GET", "/api/summary");
  document.getElementById("cards").innerHTML =
    `<div class="card"><div class="n">${s.total}</div><div class="l">Total complaints</div></div>` +
    Object.entries(s.by_status).map(([k, v]) => `<div class="card"><div class="n">${v}</div><div class="l">${esc(k)}</div></div>`).join("");
  const max = Math.max(1, ...s.by_category.map(c => c.count));
  document.getElementById("bars").innerHTML = s.by_category.map(c =>
    `<div class="row"><span>${esc(c.category)}</span><div class="track"><div class="fill" style="width:${c.count / max * 100}%"></div></div><span>${c.count}</span></div>`).join("");
}

async function loadAll() {
  const params = new URLSearchParams({
    q: document.getElementById("fSearch").value,
    status: document.getElementById("fStatus").value,
    category: document.getElementById("fCategory").value });
  const rows = await api("GET", "/api/complaints?" + params);
  const body = document.getElementById("allRows");
  if (!rows.length) { body.innerHTML = '<tr><td colspan="6" class="empty">No complaints match these filters.</td></tr>'; return; }
  body.innerHTML = rows.map(c => `<tr>
    <td>#${c.id}</td>
    <td>${esc(c.student)}<br><span class="hint">${esc(c.created_at)}</span></td>
    <td>${esc(c.category)}</td>
    <td><strong>${esc(c.title)}</strong><br>${esc(c.description)}<br><span class="hint">${esc(c.location)}</span></td>
    <td>${badge(c.status)}</td>
    <td><div class="admin-edit">
      <select id="st${c.id}">${["Pending", "In Progress", "Resolved"].map(s => `<option ${s === c.status ? "selected" : ""}>${s}</option>`).join("")}</select>
      <input id="rm${c.id}" placeholder="Remarks" maxlength="500" value="${esc(c.remarks)}">
      <button class="small" onclick="saveComplaint(${c.id})">Save changes</button></div></td></tr>`).join("");
}

async function saveComplaint(id) {
  try {
    await api("PUT", "/api/complaints/" + id, {
      status: document.getElementById("st" + id).value,
      remarks: document.getElementById("rm" + id).value });
    showMsg("adminMsg", "Complaint #" + id + " updated.", "ok");
    loadSummary(); loadAll();
  } catch (err) { showMsg("adminMsg", err.message, "error"); }
}
