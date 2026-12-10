/* Files & secrets — one page, no framework, no build step.
   Served by the plugin itself so it works on any dashboard and can be proven
   with a browser before any host integration exists. */

const API = "/api/plugins/hermes-files";
const $ = (id) => document.getElementById(id);
const el = (tag, props = {}, ...kids) => {
  const node = Object.assign(document.createElement(tag), props);
  for (const kid of kids.flat()) if (kid != null) node.append(kid instanceof Node ? kid : String(kid));
  return node;
};
const toast = (msg) => {
  const t = $("toast"); t.textContent = msg; t.classList.add("show");
  clearTimeout(toast._t); toast._t = setTimeout(() => t.classList.remove("show"), 2200);
};
const fmtSize = (n) => n == null ? "" : n < 1024 ? n + " B" : n < 1048576 ? (n / 1024).toFixed(1) + " KB" : (n / 1048576).toFixed(1) + " MB";
const fmtWhen = (ts) => {
  if (!ts) return "";
  const s = Math.round((Date.now() / 1000) - ts);
  if (s < 60) return "just now";
  if (s < 3600) return Math.round(s / 60) + "m ago";
  if (s < 86400) return Math.round(s / 3600) + "h ago";
  return new Date(ts * 1000).toLocaleDateString();
};

async function api(path, opts = {}) {
  const res = await fetch(API + path, opts);
  const text = await res.text();
  let body = null;
  try { body = text ? JSON.parse(text) : null; } catch { body = { raw: text }; }
  if (!res.ok) {
    const detail = body && body.detail ? body.detail : res.statusText;
    const err = new Error(typeof detail === "string" ? detail : detail.message || "request failed");
    err.status = res.status; err.detail = detail;
    throw err;
  }
  return body;
}

/* ---------- files ---------- */
let here = null;

function crumbs(path) {
  const host = $("crumbs"); host.replaceChildren();
  const root = here && here.root ? here.root : "";
  const rel = here && here.relative && here.relative !== "." ? here.relative : "";
  host.append(el("button", { textContent: "Home", onclick: () => navigate(root) }));
  if (!rel) return;
  let acc = root;
  for (const part of rel.split("/")) {
    acc += "/" + part;
    host.append(el("span", { textContent: "›", style: "color:var(--muted);opacity:.6" }));
    const target = acc;
    host.append(el("button", { textContent: part, onclick: () => navigate(target) }));
  }
}

function deniedBox(message) {
  return el("div", { className: "denied" },
    el("b", { textContent: "Not allowed: " }), message,
    el("div", { className: "hint", style: "margin-top:8px",
      textContent: "The plugin only opens paths inside its configured roots. Ask the machine's owner to add a root rather than editing this page." }));
}

async function navigate(path) {
  const host = $("listHost"); host.replaceChildren();
  try {
    const data = await api(`/list?path=${encodeURIComponent(path)}`);
    here = { root: path.split("/").slice(0, -0).length >= 0 ? path : path, rootOnly: path, relative: data.relative, path: data.path };
    /* the plugin reports the directory itself; we rebuild the root by walking up
       from the first root the list agrees with — simpler: ask /roots once */
    if (!navigate.roots) navigate.roots = (await api("/roots")).roots;
    const root = navigate.roots.find((r) => path === r || path.startsWith(r + "/")) || path;
    here = { root, relative: data.relative, path: data.path };
    crumbs();
    $("up").disabled = data.path === root;
    if (!data.entries.length) {
      host.append(el("div", { className: "empty" },
        el("strong", { textContent: "This folder is empty" }),
        "Upload something, or make a folder."));
      return;
    }
    const table = el("table", {}, el("tbody", {}));
    const tbody = table.firstChild;
    for (const entry of data.entries) {
      const icon = entry.is_dir ? "▸" : "·";
      const row = el("tr", { className: "row" },
        el("td", {}, el("div", { className: "name" },
          el("span", { className: "ico", textContent: icon }),
          el("b", { textContent: entry.name + (entry.is_link ? " ↗" : "") }))),
        el("td", { className: "dim", textContent: entry.is_dir ? "folder" : fmtSize(entry.size) }),
        el("td", { className: "dim", textContent: fmtWhen(entry.mtime) }));
      row.addEventListener("click", () => {
        if (entry.is_dir) return navigate(entry.path);
        preview(entry);
        for (const r of tbody.children) r.style.background = "";
        row.style.background = "color-mix(in srgb, var(--accent) 8%, transparent)";
      });
      tbody.append(row);
    }
    host.append(table);
  } catch (err) {
    host.append(err.status === 403 ? deniedBox(err.message) : el("div", { className: "denied" }, el("b", { textContent: "Could not open this folder: " }), err.message));
  }
}

async function preview(entry) {
  const pane = $("preview"); pane.replaceChildren();
  pane.append(el("div", { className: "preview-head" }, el("b", { textContent: entry.name }), el("span", { className: "dim", textContent: fmtSize(entry.size) })));
  const image = /\.(png|jpe?g|gif|webp|svg)$/i.test(entry.name);
  if (image) {
    pane.append(el("img", { className: "preview", src: `${API}/read?path=${encodeURIComponent(entry.path)}&full=true`, alt: entry.name }));
    return;
  }
  try {
    const data = await api(`/read?path=${encodeURIComponent(entry.path)}`);
    pane.append(el("pre", { textContent: data.text }));
    if (data.truncated) pane.append(el("p", { className: "hint", style: "margin-top:10px", textContent: "Preview is truncated. Download the file to read all of it." }));
  } catch (err) {
    pane.append(err.status === 403 ? deniedBox(err.message)
      : el("div", { className: "denied" }, el("b", { textContent: "Could not read this file: " }), err.message));
  }
}

$("up").addEventListener("click", () => {
  if (!here) return;
  const parent = here.path === here.root ? here.root : here.path.replace(/\/[^/]+$/, "");
  navigate(parent);
});

$("newFolder").addEventListener("click", async () => {
  const name = prompt("Folder name");
  if (!name || !here) return;
  try { await api(`/mkdir?path=${encodeURIComponent(here.path + "/" + name)}`, { method: "POST" }); toast("Folder created"); navigate(here.path); }
  catch (err) { toast(err.message); }
});

$("upload").addEventListener("change", async (event) => {
  const file = event.target.files[0]; if (!file || !here) return;
  const form = new FormData(); form.append("file", file);
  try { await api(`/upload?path=${encodeURIComponent(here.path)}`, { method: "POST", body: form }); toast(`Uploaded ${file.name}`); navigate(here.path); }
  catch (err) { toast(err.message); }
  event.target.value = "";
});

/* ---------- secrets ---------- */
async function loadKeys() {
  const host = $("keys"); host.replaceChildren();
  const data = await api("/env");
  $("envPath").textContent = data.path;
  if (!data.keys.length) {
    host.append(el("div", { className: "empty" }, el("strong", { textContent: "No keys yet" }), "Add one below; it stays on this machine."));
    return;
  }
  for (const k of data.keys) {
    const row = el("div", { className: "krow" });
    const secret = el("span", { className: "secret", textContent: k.masked || "(empty)" });
    const value = el("span", { className: "val" }, secret);
    const eye = el("button", { className: "btn", textContent: "Reveal", style: "padding:3px 9px;font-size:12px" });

    /* One handler, one piece of state. The first version assigned a second
       handler with .onclick while the async listener was still in flight, so
       pressing Hide re-revealed the value a moment later. */
    let revealed = false;
    let hideTimer = null;
    const hide = () => {
      revealed = false;
      clearTimeout(hideTimer);
      secret.textContent = k.masked || "(empty)";
      eye.textContent = "Reveal";
    };
    eye.addEventListener("click", async () => {
      if (revealed) return hide();
      try {
        const r = await api(`/env/reveal?key=${encodeURIComponent(k.key)}`, { method: "POST" });
        revealed = true;
        secret.textContent = r.value;
        eye.textContent = "Hide";
        clearTimeout(hideTimer);
        hideTimer = setTimeout(hide, 20000);
      } catch (err) { toast(err.message); }
    });

    const edit = el("button", { className: "btn", textContent: "Edit", style: "padding:3px 9px;font-size:12px" });
    edit.addEventListener("click", () => {
      /* The form belongs to this row, not to the grid: appending it to the
         key list put every editor at the bottom of the screen. */
      const open = row.querySelector(".edit");
      if (open) { open.remove(); return; }
      const holder = el("div", { className: "edit" });
      const input = el("input", { type: "password", placeholder: `new value for ${k.key}`, autocomplete: "new-password" });
      const save = el("button", { className: "btn primary", textContent: "Save" });
      save.addEventListener("click", async () => {
        try {
          await api(`/env?key=${encodeURIComponent(k.key)}`, { method: "PUT", headers: { "content-type": "application/json" }, body: JSON.stringify({ value: input.value }) });
          toast("Saved — Apply to load it");
          holder.remove();
          loadKeys();
        } catch (err) { toast(err.message); }
      });
      input.addEventListener("keydown", (e) => {
        if (e.key === "Enter") { e.preventDefault(); save.click(); }
        if (e.key === "Escape") holder.remove();
      });
      holder.append(input, save);
      row.append(holder);
      input.focus();
    });

    row.append(
      el("div", { className: "key", textContent: k.key }),
      el("div", { style: "display:flex;gap:6px;align-items:center;justify-content:flex-end;min-width:0" }, value, eye, edit));
    host.append(row);
  }
}

$("addKey").addEventListener("click", async () => {
  const key = $("newKey").value.trim(); const value = $("newValue").value;
  if (!key) return toast("Key name first");
  try {
    await api(`/env?key=${encodeURIComponent(key)}`, { method: "PUT", headers: { "content-type": "application/json" }, body: JSON.stringify({ value }) });
    $("newKey").value = ""; $("newValue").value = "";
    toast("Saved — Apply to load it"); loadKeys();
  } catch (err) { toast(err.message); }
});

$("apply").addEventListener("click", async () => {
  const btn = $("apply"); btn.disabled = true; btn.textContent = "Restarting…";
  try {
    const r = await api("/env/apply", { method: "POST" });
    toast(r.healthyAfterMs == null ? "Restarted" : `Restarted, answering again in ${(r.healthyAfterMs / 1000).toFixed(1)}s`);
  } catch (err) {
    const log = err.detail && err.detail.log ? err.detail.log.join("\n") : "";
    toast(err.message + (log ? " — see audit" : ""));
  } finally { btn.disabled = false; btn.textContent = "Apply & restart"; }
});

/* ---------- audit ---------- */
async function loadAudit() {
  const tbody = $("auditRows"); tbody.replaceChildren();
  try {
    const data = await api("/audit?limit=50");
    if (!data.entries.length) {
      tbody.append(el("tr", {}, el("td", { className: "empty", textContent: "Nothing recorded yet." })));
      return;
    }
    for (const row of data.entries.slice().reverse()) {
      const what = row.path || row.key || row.to || "";
      tbody.append(el("tr", {},
        el("td", { className: "dim", style: "text-align:left;width:120px", textContent: row.at.replace("T", " ").replace("Z", "") }),
        el("td", {}, el("span", { className: "tag", textContent: row.action })),
        el("td", { style: "font:12.5px ui-monospace,Menlo,monospace;color:var(--muted)", textContent: what }),
        el("td", { className: "dim", textContent: row.bytes != null ? fmtSize(row.bytes) : (row.healthy_ms != null ? row.healthy_ms + "ms" : "") })));
    }
  } catch (err) { tbody.append(el("tr", {}, el("td", { className: "denied", textContent: err.message }))); }
}

/* ---------- tabs ---------- */
const VIEWS = { files: "viewFiles", secrets: "viewSecrets", audit: "viewAudit" };
for (const btn of document.querySelectorAll("nav button")) {
  btn.addEventListener("click", () => {
    for (const b of document.querySelectorAll("nav button")) b.setAttribute("aria-selected", String(b === btn));
    for (const [name, id] of Object.entries(VIEWS)) $(id).classList.toggle("hide", name !== btn.dataset.tab);
    if (btn.dataset.tab === "secrets") loadKeys().catch((e) => toast(e.message));
    if (btn.dataset.tab === "audit") loadAudit().catch((e) => toast(e.message));
  });
}

(async function boot() {
  try {
    const roots = (await api("/roots")).roots;
    $("hostLabel").textContent = roots.length === 1 ? roots[0] : `${roots.length} roots`;
    await navigate(roots[0]);
  } catch (err) {
    $("listHost").append(el("div", { className: "denied" }, el("b", { textContent: "Plugin API unreachable: " }), err.message));
  }
})();
