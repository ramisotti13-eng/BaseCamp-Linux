// window.bc: the only way the page talks to the core.
//
//   bc.call(cmd, params)   -> Promise of the dispatch reply {ok, ...} / {ok:false, error}; never rejects
//   bc.req(cmd, params)    -> same, rejects with Error(reply.error) when ok is false
//   bc.on(pattern, fn)     -> fn(topic, payload) for every event matching ("displaypad.*", "*"); returns off()
//   bc.image(path, size, animated)   -> Promise of a data URL or null (animated: an animated GIF stays a GIF)
//   bc.pickFile({title, kind}) -> Promise of a path or null
//   bc.openExternal(url)   -> opens http(s) URLs in the system browser
//   bc.win.minimize() / toggleMaximize(filled) / close() / setGeometry(x, y, w, h) / geometry() / move(x, y) / reportMaximized(b)
//
// Transports: pywebview (window.pywebview.api), devserver (HTTP + EventSource), mock (?mock).
// The HTTP transport also serves the phone page (remote.html): a 401 from any /api/ request
// (the phone is not paired, or no longer) fires the window event "bc:unpaired". A closed event
// stream is asked once with HEAD whether that is why; otherwise it connects again, and fires
// "bc:reconnected" when it is back (events may have been missed in between).
// Events arrive as batches, in order: [topic, payload] pairs from the mock, {topic, payload}
// objects from the Python side (devserver SSE, and the "bc:events" DOM event in the window).
//
// A paired phone (the whole interface at /app of the remote server, ui_web/remote_server.py):
// bc.remote is true once remote.whoami answered with rights, bc.rights is "pads" or "menu",
// bc.allowShell the shell box. There pickFile opens the phone's file chooser and uploads the file
// (POST /api/upload, the kind from opts.upload or the file) and answers the path the PC keeps; a
// folder cannot be picked (null). A save dialog (kind "save") becomes a download: the path is a
// slot from POST /api/save, and once a call that names it answers ok the phone fetches the file
// (its one-time link). A refused upload fires "bc:upload-failed" {detail: error}.
// ?mock&phone=pads|menu makes the mock act as such a phone (for looking at the layout).
//
// The PC may change what a phone may do while its page is open (the boxes "whole menu" and "shell
// commands"). The server tells every open stream with the event "phone.rights" {rights,
// allow_shell}; a call the PC refuses as not allowed and a stream that came back ask remote.whoami
// again. bc.rights and bc.allowShell are then new and the window event "bc:rights" {detail:
// {rights, allowShell}} fires, once per change; app.js and the pressing page draw their menus again.

const subs = new Set();

function patternToRe(p) {
  if (p === "*") return /^/;
  const esc = p.replace(/[.+?^${}()|[\]\\]/g, "\\$&").replace(/\*/g, ".*");
  return new RegExp("^" + esc + "$");
}

function emit(batch) {
  if (!Array.isArray(batch)) return;
  for (const ev of batch) {
    let topic, payload;
    if (Array.isArray(ev)) [topic, payload] = ev;
    else if (ev && typeof ev === "object") ({ topic, payload } = ev);
    if (typeof topic !== "string") continue;
    if (topic === "phone.rights" && payload) applyRights(payload.rights, !!payload.allow_shell);
    for (const s of [...subs]) {
      if (s.re.test(topic)) {
        try { s.fn(topic, payload); } catch (e) { console.error("event handler", topic, e); }
      }
    }
  }
}

/** A paired phone's rights changed on the PC: take them, and say so once. */
function applyRights(rights, allowShell) {
  if (!bc.remote || !RIGHTS.includes(rights)) return;
  if (bc.rights === rights && bc.allowShell === allowShell) return;
  bc.rights = rights;
  bc.allowShell = allowShell;
  window.dispatchEvent(new CustomEvent("bc:rights", { detail: { rights, allowShell } }));
}

let rightsAsk = null;
/** Ask the PC what this phone may do now (a missed event, a refused call). */
function askRights() {
  if (!bc.remote || !transport) return Promise.resolve();
  if (!rightsAsk) {
    rightsAsk = Promise.resolve(transport.call("remote.whoami", {}))
      .then((w) => { if (w && w.ok) applyRights(w.rights, !!w.allow_shell); })
      .catch(() => {})
      .finally(() => { rightsAsk = null; });
  }
  return rightsAsk;
}

const fail = (e) => ({ ok: false, error: String((e && e.message) || e) });

// ── transports: each returns {call, image, pickFile, open, win, name} ──────

function pywebviewTransport() {
  const api = () => window.pywebview.api;
  // The Python side names these; try the likely spellings so a small rename does not break the window.
  const first = (names, ...args) => {
    for (const n of names) if (typeof api()[n] === "function") return api()[n](...args);
    return Promise.resolve(null);
  };
  return {
    name: "pywebview",
    call: (cmd, params) => api().call(cmd, params || {}),
    image: (path, size, animated) => first(["image"], path, size, !!animated),
    pickFile: (opts) => first(["pick_file", "pickFile"], opts || {}),
    open: (url) => first(["open_external", "openExternal"], url),
    win: {
      minimize: () => first(["win_minimize", "minimize"]),
      toggleMaximize: (filled) => first(["win_toggle_maximize", "toggle_maximize", "toggleMaximize"], filled),
      close: () => first(["win_close", "close"]),
      setGeometry: (x, y, w, h) => first(["win_set_geometry"], x, y, w, h),
      geometry: () => first(["win_geometry"]),
      move: (x, y) => first(["win_move"], x, y),
      reportMaximized: (filled) => first(["win_report_maximized"], !!filled),
    },
  };
}

const unpaired = () => window.dispatchEvent(new Event("bc:unpaired"));

function devserverTransport() {
  const api = async (url, opts) => {
    const r = await fetch(url, opts);
    if (r.status === 401) unpaired();
    return r;
  };
  const post = async (url, body) => {
    const r = await api(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    return r.json();
  };
  let es = null, opened = false, probing = false;
  const connect = () => {
    es = new EventSource("/api/events");
    es.onopen = () => {
      if (opened) window.dispatchEvent(new Event("bc:reconnected"));
      opened = true;
    };
    es.onmessage = (m) => { try { emit(JSON.parse(m.data)); } catch (e) { console.error("bad event", e); } };
    // EventSource retries a dropped stream by itself; an answer other than 200 (401, 503) closes it
    // for good. Asked with HEAD /api/call (not /api/events: the devserver would open a stream):
    // 401 means not paired and it stays closed, anything else connects again a little later.
    es.onerror = () => {
      if (es.readyState !== 2 || probing) return;
      probing = true;
      api("/api/call", { method: "HEAD" })
        .then((r) => r.status !== 401, () => true)
        .then((again) => { probing = false; if (again) setTimeout(connect, 3000); });
    };
  };
  connect();
  return {
    name: "devserver",
    call: (cmd, params) => post("/api/call", { cmd, params: params || {} }),
    image: async (path, size, animated) => {
      const r = await api("/api/image?path=" + encodeURIComponent(path) + "&size=" + encodeURIComponent(size || 128) + (animated ? "&animated=1" : ""));
      const j = await r.json();
      return (j && j.url) || null;
    },
    pickFile: async (opts) => {
      if (bc.remote) return phonePick(opts || {}, api);
      const j = await post("/api/pick_file", opts || {}); return (j && (j.path !== undefined ? j.path : j)) || null;
    },
    // A phone opens a link itself, not on the PC.
    open: (url) => (bc.remote ? window.open(url, "_blank", "noopener") : post("/api/open", { url })),
    win: { minimize() {}, toggleMaximize() {}, close() {}, setGeometry() {}, geometry() { return null; }, move() {}, reportMaximized() {} },
  };
}

// ── a phone's files ────────────────────────────────────────────────────────

/** What kind of upload a file is (core/remote/uploads.py), or null. */
export function uploadKind(name, type) {
  const n = String(name || "").toLowerCase();
  const t = String(type || "").toLowerCase();
  if (t === "image/gif" || n.endsWith(".gif")) return "gif";
  if (t.startsWith("image/") || /\.(png|jpe?g|bmp|webp)$/.test(n)) return "image";
  if (n.endsWith(".bcprofile")) return "profile";
  if (n.endsWith(".bcpad")) return "pad";
  if (n.endsWith(".json")) return "json";
  return null;
}

const pendingSaves = new Map();   // slot path -> {url, name}
const uploadFailed = (error) => window.dispatchEvent(new CustomEvent("bc:upload-failed", { detail: String(error || "") }));

/** The phone's file chooser: resolves the chosen File, or null when it was closed without one. */
function chooseFile(accept) {
  return new Promise((resolve) => {
    const input = document.createElement("input");
    input.type = "file";
    if (accept) input.accept = accept;
    input.style.display = "none";
    let done = false;
    const finish = (f) => { if (done) return; done = true; input.remove(); resolve(f || null); };
    input.addEventListener("change", () => finish(input.files && input.files[0]));
    input.addEventListener("cancel", () => finish(null));
    // Browsers without the cancel event: the page gets the focus back when the chooser closes.
    window.addEventListener("focus", () => setTimeout(() => finish(input.files && input.files[0]), 800), { once: true });
    document.body.append(input);
    input.click();
  });
}

async function phonePick(opts, api) {
  const kind = opts.kind || "image";
  if (kind === "folder") return null;
  if (kind === "save") {
    const r = await api("/api/save", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ name: opts.name || "download" }) });
    const j = await r.json();
    if (!j || !j.ok) return null;
    pendingSaves.set(j.path, { url: j.url, name: opts.name || "" });
    return j.path;
  }
  const file = await chooseFile(opts.accept || (kind === "image" ? "image/*" : ""));
  if (!file) return null;
  const upKind = opts.upload || uploadKind(file.name, file.type);
  if (!upKind) { uploadFailed("unsupported"); return null; }
  const r = await api("/api/upload?kind=" + encodeURIComponent(upKind) + "&name=" + encodeURIComponent(file.name || ""),
    { method: "POST", headers: { "Content-Type": "application/octet-stream" }, body: file });
  let j = null;
  try { j = await r.json(); } catch (e) { j = null; }
  if (!j || !j.ok) { uploadFailed((j && (j.code || j.error)) || "HTTP " + r.status); return null; }
  return j.path;
}

/** A call that named a save slot answered ok: fetch the file on the phone. */
function deliverSaves(params, reply) {
  if (!pendingSaves.size || !params || typeof params !== "object") return;
  for (const v of Object.values(params)) {
    const slot = typeof v === "string" && pendingSaves.get(v);
    if (!slot) continue;
    pendingSaves.delete(v);
    if (!reply || !reply.ok) continue;
    const a = document.createElement("a");
    a.href = slot.url;
    if (slot.name) a.download = slot.name;
    a.style.display = "none";
    document.body.append(a);
    a.click();
    a.remove();
  }
}

async function mockTransport() {
  const m = await import("./bridge-mock.js");
  return m.createMock(emit);
}

function waitForPywebview(ms) {
  return new Promise((resolve) => {
    if (window.pywebview && window.pywebview.api) return resolve(true);
    const done = (v) => { window.removeEventListener("pywebviewready", onReady); clearTimeout(timer); resolve(v); };
    const onReady = () => done(true);
    const timer = setTimeout(() => done(false), ms);
    window.addEventListener("pywebviewready", onReady);
  });
}

let transport = null;
const RIGHTS = ["pads", "menu"];
if (typeof window !== "undefined") window.addEventListener("bc:reconnected", () => { askRights(); });
const ready = (async () => {
  const query = new URLSearchParams(location.search);
  if (query.has("mock")) {
    transport = await mockTransport();
    if (RIGHTS.includes(query.get("phone"))) { bc.remote = true; bc.rights = query.get("phone"); }
  }
  else if (await waitForPywebview(window.pywebview ? 3000 : 400)) {
    transport = pywebviewTransport();
    // The window delivers core events as a DOM event; it starts sending them once the page says it is ready.
    window.addEventListener("bc:events", (e) => emit(e.detail));
    try { await window.pywebview.api.ready(); } catch (e) { console.error("bridge ready", e); }
  }
  else {
    transport = devserverTransport();
    // On the remote server whoami says the phone's rights; the development server has no such command.
    try {
      const w = await transport.call("remote.whoami", {});
      if (w && w.ok && RIGHTS.includes(w.rights)) { bc.remote = true; bc.rights = w.rights; bc.allowShell = !!w.allow_shell; }
    } catch (e) { /* not a phone */ }
  }
  return transport.name;
})();

const bc = {
  ready,
  /** A paired phone (see the top of this file), its rights and the shell box. */
  remote: false,
  rights: null,
  allowShell: false,
  get transport() { return transport && transport.name; },
  async call(cmd, params) {
    await ready;
    try {
      const r = await transport.call(cmd, params || {});
      const reply = r && typeof r === "object" ? r : { ok: false, error: "bad reply" };
      deliverSaves(params, reply);
      // Refused as not allowed from a phone: the PC may have changed the rights meanwhile.
      if (bc.remote && reply.ok === false && /^not allowed from a phone/.test(String(reply.error || ""))) askRights();
      return reply;
    } catch (e) { return fail(e); }
  },
  async req(cmd, params) {
    const r = await bc.call(cmd, params);
    if (!r.ok) throw new Error(r.error || "error");
    return r;
  },
  on(pattern, fn) {
    const s = { re: patternToRe(pattern), fn };
    subs.add(s);
    return () => subs.delete(s);
  },
  async image(path, size, animated) {
    if (!path || typeof path !== "string") return null;
    await ready;
    try { return (await transport.image(path, size || 128, !!animated)) || null; } catch (e) { return null; }
  },
  async pickFile(opts) {
    await ready;
    try { return (await transport.pickFile(opts || {})) || null; } catch (e) { return null; }
  },
  async openExternal(url) {
    if (!/^https?:\/\//i.test(url || "")) return;
    await ready;
    try { await transport.open(url); } catch (e) { /* ignore */ }
  },
  win: {
    minimize: () => ready.then(() => transport.win.minimize()),
    toggleMaximize: (filled) => ready.then(() => transport.win.toggleMaximize(filled)),
    close: () => ready.then(() => transport.win.close()),
    setGeometry: (x, y, w, h) => ready.then(() => transport.win.setGeometry(x, y, w, h)),
    geometry: () => ready.then(() => transport.win.geometry()),
    move: (x, y) => ready.then(() => transport.win.move(x, y)),
    reportMaximized: (filled) => ready.then(() => transport.win.reportMaximized(filled)),
  },
  // Called by the Python side (pywebview) with a batch of [topic, payload] pairs.
  _emit: emit,
};

window.bc = bc;
export default bc;
