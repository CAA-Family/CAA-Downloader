// CAA Downloader Browser Extension Background Script (Zero-Config Native Messaging + Local RPC Fallback)
const api = globalThis.browser || globalThis.chrome;
const IS_BROWSER_PROMISE_API = Boolean(globalThis.browser && globalThis.browser.runtime);
const NATIVE_HOST = "com.caa.downloader";
// Filled in by build/package_extension.py for the browser stores, whose rules forbid these sites
const STORE_BLOCKED_HOSTS = [];

const DEFAULT_CONFIG = {
  enabled: true,
  port: 16890,
  token: "",
  minSizeMB: 1,
  exceptions: [],
  bypassKey: "Alt",       // held while clicking: the browser downloads
  forceKey: "Control",    // held while clicking: CAA downloads, whatever the filters say
  pausedUntil: 0,         // ms timestamp; -1 = until the user turns it on again
  pausedSites: [],        // hosts where the user switched the extension off
  extensions: [
    "zip", "rar", "7z", "tar", "gz", "xz", "bz2",
    "exe", "msi", "iso", "img", "apk", "dmg", "deb", "rpm", "bin",
    "mp4", "mkv", "avi", "mov", "webm", "flv", "ts",
    "mp3", "m4a", "flac", "wav", "ogg", "opus",
    "pdf", "epub"
  ]
};

// Track Alt-key bypass and Ctrl-key force-intercept timestamps, sniffed media streams per tab,
// and short-window URL deduplication/debounce to prevent duplicate windows on rapid clicks.
let altHeldUntil = 0;
let altCurrentlyDown = false;
let ctrlHeldUntil = 0;
let ctrlCurrentlyDown = false;
const tabStreams = new Map(); // tabId -> Map<url, {url, kind, label}>
const handledDownloadIds = new Set();
const inFlightDispatches = new Map(); // canonUrl -> Promise<result>
const recentDispatches = new Map(); // canonUrl -> timestamp (ms)
const DEDUPE_TTL_MS = 1500;
const MAX_COOKIE_HEADER = 16000;      // longer headers would be cut by the app
const MAX_BATCH_COOKIES = 96 * 1024;  // keeps a 500-link batch below the app's request size limit

const MEDIA_URL_RE = /\.(m3u8|mpd|mp4|webm|m4v)(\?|#|$)/i;
const MEDIA_MIME_RE = /(application\/vnd\.apple\.mpegurl|application\/x-mpegurl|application\/dash\+xml|^video\/)/i;

// ==================== Cross-Browser Storage / API Wrappers ====================
function storageGet(area, keys) {
  return new Promise((resolve) => {
    try {
      if (!area || typeof area.get !== "function") {
        resolve({});
        return;
      }
      if (IS_BROWSER_PROMISE_API) {
        Promise.resolve(area.get(keys)).then((r) => resolve(r || {})).catch(() => resolve({}));
        return;
      }
      const maybe = area.get(keys, (res) => {
        if (api.runtime && api.runtime.lastError) {
          resolve({});
          return;
        }
        resolve(res || {});
      });
      if (maybe && typeof maybe.then === "function") {
        maybe.then((r) => resolve(r || {})).catch(() => resolve({}));
      }
    } catch (_e) {
      resolve({});
    }
  });
}

function storageSet(area, obj) {
  return new Promise((resolve) => {
    try {
      if (!area || typeof area.set !== "function") {
        resolve();
        return;
      }
      if (IS_BROWSER_PROMISE_API) {
        Promise.resolve(area.set(obj)).then(() => resolve()).catch(() => resolve());
        return;
      }
      const maybe = area.set(obj, () => resolve());
      if (maybe && typeof maybe.then === "function") {
        maybe.then(() => resolve()).catch(() => resolve());
      }
    } catch (_e) {
      resolve();
    }
  });
}

function downloadsCall(method, arg) {
  return new Promise((resolve) => {
    try {
      if (!api.downloads || typeof api.downloads[method] !== "function") {
        resolve(false);
        return;
      }
      if (IS_BROWSER_PROMISE_API) {
        Promise.resolve(api.downloads[method](arg)).then(() => resolve(true)).catch(() => resolve(false));
        return;
      }
      const maybe = api.downloads[method](arg, () => {
        if (api.runtime && api.runtime.lastError) {
          resolve(false);
          return;
        }
        resolve(true);
      });
      if (maybe && typeof maybe.then === "function") {
        maybe.then(() => resolve(true)).catch(() => resolve(false));
      }
    } catch (_e) {
      resolve(false);
    }
  });
}

async function getConfig() {
  const res = await storageGet(api.storage && api.storage.local, DEFAULT_CONFIG);
  return Object.assign({}, DEFAULT_CONFIG, res || {});
}

function persistAltState() {
  if (api.storage && api.storage.session) {
    storageSet(api.storage.session, {
      caa_alt_down: altCurrentlyDown,
      caa_alt_until: altHeldUntil,
      caa_ctrl_down: ctrlCurrentlyDown,
      caa_ctrl_until: ctrlHeldUntil
    });
  }
}

async function hydrateAltState() {
  if (api.storage && api.storage.session) {
    const s = await storageGet(api.storage.session, {
      caa_alt_down: false,
      caa_alt_until: 0,
      caa_ctrl_down: false,
      caa_ctrl_until: 0
    });
    if (Number(s.caa_alt_until || 0) > altHeldUntil) {
      altHeldUntil = Number(s.caa_alt_until || 0);
    }
    if (s.caa_alt_down && Date.now() < altHeldUntil) {
      altCurrentlyDown = true;
    }
    if (Number(s.caa_ctrl_until || 0) > ctrlHeldUntil) {
      ctrlHeldUntil = Number(s.caa_ctrl_until || 0);
    }
    if (s.caa_ctrl_down && Date.now() < ctrlHeldUntil) {
      ctrlCurrentlyDown = true;
    }
  }
}

function isAltBypassActive() {
  return altCurrentlyDown || Date.now() < altHeldUntil;
}

function isCtrlForceActive() {
  return ctrlCurrentlyDown || Date.now() < ctrlHeldUntil;
}

function canonicalizeUrl(rawUrl) {
  const s = String(rawUrl || "").trim();
  if (!s) return "";
  if (isCustomAppProtocol(s)) return s;
  try {
    const u = new URL(s);
    u.hash = "";
    return u.toString();
  } catch (_e) {
    return s.split("#")[0];
  }
}

function pruneRecentDispatches(now) {
  if (recentDispatches.size > 64) {
    for (const [k, ts] of recentDispatches.entries()) {
      if (now - ts > DEDUPE_TTL_MS * 2) recentDispatches.delete(k);
    }
  }
  if (handledDownloadIds.size > 200) {
    handledDownloadIds.clear();
  }
}

function getFileExtension(url, filename) {
  const candidates = [filename || "", (url || "").split("?")[0].split("#")[0]];
  for (const c of candidates) {
    const base = c.split("/").pop().split("\\").pop();
    const dot = base.lastIndexOf(".");
    if (dot > 0 && dot < base.length - 1) {
      return base.slice(dot + 1).toLowerCase();
    }
  }
  return "";
}

function isUrlExcluded(url, exceptions) {
  if (!url || !Array.isArray(exceptions) || exceptions.length === 0) return false;
  let host = "";
  try {
    host = new URL(url).hostname.toLowerCase();
  } catch (_e) {
    return false;
  }
  if (!host) return false;
  for (const raw of exceptions) {
    let pat = String(raw || "").trim().toLowerCase();
    if (!pat) continue;
    pat = pat.replace(/^https?:\/\//, "").split("/")[0].replace(/^\*\./, "").replace(/^\./, "");
    if (!pat) continue;
    if (host === pat || host.endsWith("." + pat)) return true;
  }
  return false;
}

// "Pause for one hour / until I turn it on" and "off on this site" from the popup
function isInterceptionPaused(cfg, pageUrl, now = Date.now()) {
  const until = Number(cfg.pausedUntil || 0);
  return until === -1 || until > now || isUrlExcluded(pageUrl, cfg.pausedSites);
}


function getCookies(filter) {
  return new Promise((resolve) => {
    try {
      if (!api.cookies || typeof api.cookies.getAll !== "function") {
        resolve([]);
        return;
      }
      if (IS_BROWSER_PROMISE_API) {
        Promise.resolve(api.cookies.getAll(filter)).then((r) => resolve(r || [])).catch(() => resolve([]));
        return;
      }
      const maybe = api.cookies.getAll(filter, (res) => {
        if (api.runtime && api.runtime.lastError) {
          resolve([]);
          return;
        }
        resolve(res || []);
      });
      if (maybe && typeof maybe.then === "function") {
        maybe.then((r) => resolve(r || [])).catch(() => resolve([]));
      }
    } catch (_e) {
      resolve([]);
    }
  });
}

async function getCookieHeader(url) {
  const list = await getCookies({ url });
  return Array.isArray(list) ? list.map((c) => `${c.name}=${c.value}`).join("; ") : "";
}


// ==================== Zero-Config Native Messaging Bridge ====================
function sendNative(msg) {
  return new Promise((resolve) => {
    if (!api.runtime || typeof api.runtime.sendNativeMessage !== "function") {
      resolve(null);
      return;
    }
    try {
      if (IS_BROWSER_PROMISE_API) {
        Promise.resolve(api.runtime.sendNativeMessage(NATIVE_HOST, msg))
          .then((r) => resolve(r || null))
          .catch(() => resolve(null));
        return;
      }
      const maybePromise = api.runtime.sendNativeMessage(NATIVE_HOST, msg, (resp) => {
        if (api.runtime.lastError) {
          resolve(null);
          return;
        }
        resolve(resp || null);
      });
      if (maybePromise && typeof maybePromise.then === "function") {
        maybePromise.then((r) => resolve(r || null)).catch(() => resolve(null));
      }
    } catch (_e) {
      resolve(null);
    }
  });
}

function extensionVersion() {
  try {
    return String(api.runtime.getManifest().version || "");
  } catch (_e) {
    return "";
  }
}

async function pingCAA(cfg) {
  // 1) Try Zero-Config Native Messaging Host first
  const extVersion = extensionVersion();
  const nativeResp = await sendNative({ action: "ping", ext_version: extVersion });
  if (nativeResp && nativeResp.ok) {
    if (Array.isArray(nativeResp.exceptions)) {
      storageSet(api.storage && api.storage.local, { exceptions: nativeResp.exceptions });
    }
    if (nativeResp.reachable === false) {
      return {
        reachable: false,
        auth: false,
        mode: "native",
        appRunning: false,
        autoLaunch: false,
        version: nativeResp.version || "",
        exceptions: Array.isArray(nativeResp.exceptions) ? nativeResp.exceptions : (cfg.exceptions || [])
      };
    }
    return {
      reachable: true,
      auth: nativeResp.auth !== false,
      mode: "native",
      appRunning: Boolean(nativeResp.app_running),
      autoLaunch: Boolean(nativeResp.auto_launch),
      version: nativeResp.version || "",
      exceptions: Array.isArray(nativeResp.exceptions) ? nativeResp.exceptions : (cfg.exceptions || [])
    };
  }

  // 2) Graceful fallback to direct HTTP loopback RPC (when Native Host isn't registered)
  const port = Number(cfg.port) || 16890;
  const headers = {};
  if (cfg.token) headers["X-CAA-Token"] = cfg.token;
  if (extVersion) headers["X-CAA-Client"] = `ext/${extVersion}`;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 1500);
  try {
    const resp = await fetch(`http://127.0.0.1:${port}/api/ping`, {
      method: "GET",
      headers,
      signal: controller.signal
    });
    clearTimeout(timer);
    if (!resp.ok) return { reachable: false, auth: false, mode: "rpc" };
    const data = await resp.json();
    const res = {
      reachable: Boolean(data && data.ok),
      auth: Boolean(data && data.auth),
      mode: "rpc",
      appRunning: Boolean(data && data.ok),
      version: data.version || ""
    };
    if (res.reachable && res.auth && cfg.token) {
      // Best-effort sync of Exception List via /api/config
      try {
        const cr = await fetch(`http://127.0.0.1:${port}/api/config`, { method: "GET", headers });
        if (cr.ok) {
          const cd = await cr.json();
          if (cd && Array.isArray(cd.exceptions)) {
            storageSet(api.storage && api.storage.local, { exceptions: cd.exceptions });
            res.exceptions = cd.exceptions;
          }
        }
      } catch (_e2) {}
    }
    return res;
  } catch (_e) {
    clearTimeout(timer);
    return { reachable: false, auth: false, mode: "rpc" };
  }
}

async function _dispatchToCAA({ url, filename = "", referer = "", silent = false }) {
  const cfg = await getConfig();
  const cookies = url.startsWith("http") ? await getCookieHeader(url) : "";
  const payload = {
    url,
    filename: filename || "",
    referer: referer || "",
    cookies,
    user_agent: navigator.userAgent || "",
    silent: Boolean(silent)
  };

  // 1) Prefer Zero-Config Native Messaging Host (auto-launches CAA Downloader if closed!)
  const nativeResp = await sendNative(Object.assign({ action: "download" }, payload));
  if (nativeResp && nativeResp.ok) {
    return { ok: true, mode: "native" };
  }

  // 2) Fallback to manual Local RPC
  if (!cfg.token) return { ok: false, error: "CAA Downloader is not connected" };
  const port = Number(cfg.port) || 16890;
  try {
    const resp = await fetch(`http://127.0.0.1:${port}/api/download`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CAA-Token": cfg.token
      },
      body: JSON.stringify(payload)
    });
    if (!resp.ok) return { ok: false, status: resp.status };
    const data = await resp.json();
    return { ok: Boolean(data && data.ok), mode: "rpc" };
  } catch (e) {
    return { ok: false, error: String(e) };
  }
}

async function sendToCAA(opts) {
  if (STORE_BLOCKED_HOSTS.length && opts && isUrlExcluded(opts.url, STORE_BLOCKED_HOSTS)) {
    return { ok: false, error: "not_available_in_store_version" };
  }
  const canon = canonicalizeUrl(opts && opts.url);
  const now = Date.now();
  pruneRecentDispatches(now);
  if (canon) {
    if (inFlightDispatches.has(canon)) {
      return await inFlightDispatches.get(canon);
    }
    const prevTs = recentDispatches.get(canon) || 0;
    if (now - prevTs < DEDUPE_TTL_MS) {
      return { ok: true, deduped: true };
    }
  }
  const p = _dispatchToCAA(opts).then((res) => {
    if (canon) {
      inFlightDispatches.delete(canon);
      if (res && res.ok) {
        recentDispatches.set(canon, Date.now());
      }
    }
    return res;
  }).catch((err) => {
    if (canon) inFlightDispatches.delete(canon);
    return { ok: false, error: String(err) };
  });
  if (canon) inFlightDispatches.set(canon, p);
  return await p;
}

function isCustomAppProtocol(url) {
  return !/^https?:\/\//i.test(String(url || "").trim());
}

// Every link gets the cookies of its own URL, never those of the page or of another site.
// Equal headers are stored once in cookieSets; items refer to them by index.
async function attachOwnCookies(items) {
  const headers = await Promise.all(
    items.map((it) => (/^https?:/i.test(it.url || "") ? getCookieHeader(it.url) : ""))
  );
  const cookieSets = [];
  const indexOf = new Map();
  let total = 0;
  const out = items.map((it, i) => {
    const h = headers[i];
    if (!h || h.length > MAX_COOKIE_HEADER) return it;
    if (!indexOf.has(h)) {
      if (total + h.length > MAX_BATCH_COOKIES) return it;
      total += h.length;
      indexOf.set(h, cookieSets.push(h) - 1);
    }
    return Object.assign({}, it, { cookie_set: indexOf.get(h) });
  });
  return { items: out, cookieSets };
}

async function sendBatchToCAA({ items, referer = "" }) {
  if (STORE_BLOCKED_HOSTS.length) {
    items = (items || []).filter((it) => it && !isUrlExcluded(it.url, STORE_BLOCKED_HOSTS));
  }
  if (!Array.isArray(items) || items.length === 0) return { ok: false, error: "No links found" };
  const cfg = await getConfig();
  const own = await attachOwnCookies(items.slice(0, 500));
  const payload = {
    items: own.items,
    cookie_sets: own.cookieSets,
    referer: referer || "",
    cookies: "",
    user_agent: navigator.userAgent || ""
  };

  const nativeResp = await sendNative(Object.assign({ action: "batch_download" }, payload));
  if (nativeResp && nativeResp.ok) {
    return { ok: true, count: nativeResp.count || items.length, mode: "native" };
  }
  if (!cfg.token) return { ok: false, error: "CAA Downloader is not connected" };
  const port = Number(cfg.port) || 16890;
  try {
    const resp = await fetch(`http://127.0.0.1:${port}/api/batch`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CAA-Token": cfg.token },
      body: JSON.stringify(payload)
    });
    if (!resp.ok) return { ok: false, status: resp.status };
    const data = await resp.json();
    return { ok: Boolean(data && data.ok), count: data.count || items.length, mode: "rpc" };
  } catch (e) {
    return { ok: false, error: String(e) };
  }
}

async function fetchTasksFromCAA() {
  const nativeResp = await sendNative({ action: "get_tasks" });
  if (nativeResp && nativeResp.ok) {
    return nativeResp;
  }
  const cfg = await getConfig();
  if (!cfg.token) return { ok: false, app_running: false, tasks: [], total_speed: 0 };
  const port = Number(cfg.port) || 16890;
  try {
    const resp = await fetch(`http://127.0.0.1:${port}/api/tasks`, {
      method: "GET",
      headers: { "X-CAA-Token": cfg.token }
    });
    if (!resp.ok) return { ok: false, app_running: false, tasks: [], total_speed: 0 };
    const data = await resp.json();
    return Object.assign({ app_running: true }, data);
  } catch (_e) {
    return { ok: false, app_running: false, tasks: [], total_speed: 0 };
  }
}

async function sendTaskActionToCAA(taskId, op) {
  const nativeResp = await sendNative({ action: "task_action", task_id: taskId, op });
  if (nativeResp && nativeResp.ok) return nativeResp;
  const cfg = await getConfig();
  if (!cfg.token) return { ok: false };
  const port = Number(cfg.port) || 16890;
  try {
    const resp = await fetch(`http://127.0.0.1:${port}/api/tasks/${encodeURIComponent(taskId)}/${encodeURIComponent(op)}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-CAA-Token": cfg.token },
      body: "{}"
    });
    return resp.ok ? await resp.json() : { ok: false };
  } catch (_e) {
    return { ok: false };
  }
}


function requestTabLinks(tabId, mode) {
  return new Promise((resolve) => {
    if (tabId == null || tabId < 0 || !api.tabs || typeof api.tabs.sendMessage !== "function") {
      resolve([]);
      return;
    }
    try {
      if (IS_BROWSER_PROMISE_API) {
        Promise.resolve(api.tabs.sendMessage(tabId, { type: "CAA_COLLECT_LINKS", mode }))
          .then((r) => resolve((r && Array.isArray(r.items)) ? r.items : []))
          .catch(() => resolve([]));
        return;
      }
      const maybe = api.tabs.sendMessage(tabId, { type: "CAA_COLLECT_LINKS", mode }, (res) => {
        if (api.runtime && api.runtime.lastError) {
          resolve([]);
          return;
        }
        resolve((res && Array.isArray(res.items)) ? res.items : []);
      });
      if (maybe && typeof maybe.then === "function") {
        maybe.then((r) => resolve((r && Array.isArray(r.items)) ? r.items : [])).catch(() => resolve([]));
      }
    } catch (_e) {
      resolve([]);
    }
  });
}

// ==================== Right-Click Context Menus ====================
function setupContextMenus() {
  try {
    const createMenu = () => {
      try {
        api.contextMenus.create({
          id: "caa_download_link",
          title: "Download with CAA Downloader",
          contexts: ["link", "video", "audio", "image"]
        });
        api.contextMenus.create({
          id: "caa_download_selected",
          title: "Download selected links with CAA Downloader",
          contexts: ["selection"]
        });
        api.contextMenus.create({
          id: "caa_download_all",
          title: "Download all links on this page with CAA Downloader",
          contexts: ["page", "link", "selection"]
        });
      } catch (_e2) {}
    };
    if (IS_BROWSER_PROMISE_API) {
      Promise.resolve(api.contextMenus.removeAll()).then(createMenu).catch(createMenu);
    } else {
      api.contextMenus.removeAll(createMenu);
    }
  } catch (_e) {}
}

api.runtime.onInstalled.addListener(setupContextMenus);
if (api.runtime.onStartup) api.runtime.onStartup.addListener(setupContextMenus);

api.contextMenus.onClicked.addListener(async (info, tab) => {
  const ref = info.pageUrl || (tab && tab.url) || "";
  if (info.menuItemId === "caa_download_link") {
    const targetUrl = info.linkUrl || info.srcUrl || "";
    if (!targetUrl || isCustomAppProtocol(targetUrl) || !/^https?:\/\//i.test(targetUrl)) return;
    await sendToCAA({ url: targetUrl, referer: ref });
    return;
  }
  if (info.menuItemId === "caa_download_selected" || info.menuItemId === "caa_download_all") {
    const mode = info.menuItemId === "caa_download_selected" ? "selection" : "all";
    const tabId = tab && typeof tab.id === "number" ? tab.id : -1;
    const items = await requestTabLinks(tabId, mode);
    if (items.length === 1) {
      await sendToCAA({ url: items[0].url, referer: ref });
    } else if (items.length > 1) {
      await sendBatchToCAA({ items, referer: ref });
    }
  }
});

// ==================== Automatic Download Interception ====================
async function interceptDownloadItem(item, explicitFilename = "") {
  if (!item || !item.url || isCustomAppProtocol(item.url) || isCustomAppProtocol(item.finalUrl) || !/^https?:\/\//i.test(item.url)) {
    return false;
  }
  if (handledDownloadIds.has(item.id)) return false;

  await hydrateAltState();
  if (isAltBypassActive()) return false;
  const ctrlForce = isCtrlForceActive();

  const cfg = await getConfig();
  if (!cfg.enabled && !ctrlForce) return false;
  if (!ctrlForce && isInterceptionPaused(cfg, item.referrer || item.url)) return false;

  const targetUrl = item.finalUrl || item.url;
  // Check cached Exception List first (Ctrl force-key overrides extension/size filter & exceptions)
  if (!ctrlForce && (isUrlExcluded(targetUrl, cfg.exceptions) || isUrlExcluded(item.referrer || "", cfg.exceptions))) {
    return false;
  }

  const bestFilename = explicitFilename || item.filename || "";
  const ext = getFileExtension(targetUrl, bestFilename);
  const allowedExts = Array.isArray(cfg.extensions) ? cfg.extensions.map((e) => String(e).toLowerCase()) : [];
  const minBytes = Math.max(0, Number(cfg.minSizeMB || 0)) * 1024 * 1024;
  const totalBytes = Number(item.totalBytes || item.fileSize || 0);

  const extMatch = ext && allowedExts.includes(ext);
  const sizeMatch = totalBytes > 0 && totalBytes >= minBytes;
  if (!ctrlForce && !extMatch && !sizeMatch) return false;

  handledDownloadIds.add(item.id);
  // Pause the browser download immediately so small/fast files don't finish while we check CAA
  const paused = await downloadsCall("pause", item.id);

  // Verify CAA Downloader (or Native Host auto-launch) is ready AND refresh latest exceptions
  const status = await pingCAA(cfg);
  if (!status.reachable || !status.auth) {
    if (paused) await downloadsCall("resume", item.id);
    return false;
  }
  if (!ctrlForce && Array.isArray(status.exceptions)) {
    if (isUrlExcluded(targetUrl, status.exceptions) || isUrlExcluded(item.referrer || "", status.exceptions)) {
      if (paused) await downloadsCall("resume", item.id);
      return false;
    }
  }

  const res = await sendToCAA({
    url: targetUrl,
    filename: bestFilename.split(/[/\\]/).pop() || "",
    referer: item.referrer || ""
  });
  if (res && res.ok) {
    await downloadsCall("cancel", item.id);
    await downloadsCall("erase", { id: item.id });
    return true;
  }
  if (paused) await downloadsCall("resume", item.id);
  return false;
}

api.downloads.onCreated.addListener((item) => {
  interceptDownloadItem(item, item && item.filename ? item.filename : "");
});

if (api.downloads && api.downloads.onDeterminingFilename) {
  api.downloads.onDeterminingFilename.addListener((item) => {
    if (item && !handledDownloadIds.has(item.id) && item.filename) {
      interceptDownloadItem(item, item.filename);
    }
  });
}

// ==================== Video Stream Sniffer (MP4 / HLS / DASH) ====================
function _tabStreamKey(tabId) {
  return `caa_streams_${tabId}`;
}

function saveTabStreamsSession(tabId, list) {
  if (api.storage && api.storage.session) {
    storageSet(api.storage.session, { [_tabStreamKey(tabId)]: list });
  }
}

function clearTabStreamsSession(tabId) {
  if (api.storage && api.storage.session && typeof api.storage.session.remove === "function") {
    try {
      api.storage.session.remove(_tabStreamKey(tabId));
    } catch (_e) {}
  }
}

async function getTabStreams(tabId) {
  if (tabId < 0) return [];
  if (tabStreams.has(tabId)) {
    return Array.from(tabStreams.get(tabId).values());
  }
  if (api.storage && api.storage.session) {
    const key = _tabStreamKey(tabId);
    const data = await storageGet(api.storage.session, { [key]: [] });
    const list = Array.isArray(data[key]) ? data[key] : [];
    if (list.length > 0) {
      const m = new Map();
      for (const s of list) {
        if (s && s.url) m.set(s.url, s);
      }
      tabStreams.set(tabId, m);
      return list;
    }
  }
  return [];
}

function recordStream(tabId, url, kind) {
  if (tabId < 0 || !url || !/^https?:\/\//i.test(url)) return;
  if (STORE_BLOCKED_HOSTS.length && isUrlExcluded(url, STORE_BLOCKED_HOSTS)) return;
  if (!tabStreams.has(tabId)) tabStreams.set(tabId, new Map());
  const map = tabStreams.get(tabId);
  if (map.size >= 25 && !map.has(url)) return;
  const shortName = (url.split("?")[0].split("/").pop() || kind).slice(0, 48);
  const displayKind = (kind === "HLS" || kind === "DASH") ? "Video Stream" : kind;
  map.set(url, { url, kind, label: `${displayKind} · ${shortName}` });
  const list = Array.from(map.values());
  saveTabStreamsSession(tabId, list);
  try {
    const maybe = api.tabs.sendMessage(tabId, {
      type: "CAA_STREAMS_UPDATED",
      streams: list
    });
    if (maybe && typeof maybe.catch === "function") maybe.catch(() => {});
  } catch (_e) {}
}

if (api.webRequest && api.webRequest.onHeadersReceived) {
  api.webRequest.onHeadersReceived.addListener(
    (details) => {
      if (details.tabId < 0) return;
      const url = details.url || "";
      let kind = "";
      const mUrl = url.match(MEDIA_URL_RE);
      if (mUrl) {
        const ext = mUrl[1].toLowerCase();
        kind = ext === "m3u8" ? "HLS" : ext === "mpd" ? "DASH" : ext.toUpperCase();
      } else if (Array.isArray(details.responseHeaders)) {
        const ct = details.responseHeaders.find((h) => h.name && h.name.toLowerCase() === "content-type");
        if (ct && ct.value && MEDIA_MIME_RE.test(ct.value)) {
          if (ct.value.includes("mpegurl")) kind = "HLS";
          else if (ct.value.includes("dash")) kind = "DASH";
          else kind = "VIDEO";
        }
      }
      if (kind) recordStream(details.tabId, url, kind);
    },
    { urls: ["http://*/*", "https://*/*"] },
    ["responseHeaders"]
  );
}

api.tabs.onRemoved.addListener((tabId) => {
  tabStreams.delete(tabId);
  clearTabStreamsSession(tabId);
});
api.tabs.onUpdated.addListener((tabId, changeInfo) => {
  if (changeInfo.status === "loading") {
    tabStreams.delete(tabId);
    clearTabStreamsSession(tabId);
  }
});

// ==================== Messaging (Content Script & Popup) ====================
api.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (!msg || typeof msg !== "object") return;

  if (msg.type === "CAA_ALT_STATE") {
    altCurrentlyDown = Boolean(msg.down);
    if (msg.down || msg.clickBypass) {
      altHeldUntil = Date.now() + 2500;
    } else {
      altHeldUntil = 0;
    }
    persistAltState();
    sendResponse({ ok: true });
    return;
  }

  if (msg.type === "CAA_CTRL_STATE") {
    ctrlCurrentlyDown = Boolean(msg.down);
    if (msg.down || msg.clickForce) {
      ctrlHeldUntil = Date.now() + 2500;
    } else {
      ctrlHeldUntil = 0;
    }
    persistAltState();
    sendResponse({ ok: true });
    return;
  }

  if (msg.type === "CAA_GET_TASKS") {
    fetchTasksFromCAA().then((r) => sendResponse(r));
    return true;
  }

  if (msg.type === "CAA_TASK_ACTION") {
    sendTaskActionToCAA(String(msg.taskId || ""), String(msg.action || "")).then((r) => sendResponse(r));
    return true;
  }


  if (msg.type === "CAA_GET_STREAMS") {
    const tabId = sender && sender.tab ? sender.tab.id : -1;
    getTabStreams(tabId).then((streams) => sendResponse({ streams }));
    return true;
  }

  if (msg.type === "CAA_SEND_DOWNLOAD") {
    const ref = msg.referer || (sender && sender.tab && sender.tab.url) || "";
    sendToCAA({
      url: msg.url,
      filename: msg.filename || "",
      referer: ref
    }).then((r) => sendResponse(r));
    return true;
  }

  if (msg.type === "CAA_PING") {
    getConfig().then((cfg) => pingCAA(cfg)).then((r) => sendResponse(r));
    return true;
  }
});
