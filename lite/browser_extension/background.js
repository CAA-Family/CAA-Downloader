// CAA Downloader Browser Extension Background Script (Zero-Config Native Messaging + Local RPC Fallback)
const api = globalThis.browser || globalThis.chrome;
const NATIVE_HOST = "com.caa.downloader";

const DEFAULT_CONFIG = {
  enabled: true,
  port: 16890,
  token: "",
  minSizeMB: 1,
  exceptions: [],
  extensions: [
    "zip", "rar", "7z", "tar", "gz", "xz", "bz2",
    "exe", "msi", "iso", "img", "apk", "dmg", "deb", "rpm", "bin",
    "mp4", "mkv", "avi", "mov", "webm", "flv", "ts",
    "mp3", "m4a", "flac", "wav", "ogg", "opus",
    "pdf", "epub"
  ]
};

// Track Alt-key bypass timestamps (per click / key hold) & sniffed media streams per tab
let altHeldUntil = 0;
let altCurrentlyDown = false;
const tabStreams = new Map(); // tabId -> Map<url, {url, kind, label}>

const MEDIA_URL_RE = /\.(m3u8|mpd|mp4|webm|m4v)(\?|#|$)/i;
const MEDIA_MIME_RE = /(application\/vnd\.apple\.mpegurl|application\/x-mpegurl|application\/dash\+xml|^video\/)/i;

function getConfig() {
  return new Promise((resolve) => {
    api.storage.local.get(DEFAULT_CONFIG, (res) => {
      resolve(Object.assign({}, DEFAULT_CONFIG, res || {}));
    });
  });
}

function isAltBypassActive() {
  return altCurrentlyDown || Date.now() < altHeldUntil;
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

async function getCookieHeader(url) {
  try {
    const list = await api.cookies.getAll({ url });
    if (!Array.isArray(list) || list.length === 0) return "";
    return list.map((c) => `${c.name}=${c.value}`).join("; ");
  } catch (_e) {
    return "";
  }
}

// ==================== Zero-Config Native Messaging Bridge ====================
function sendNative(msg) {
  return new Promise((resolve) => {
    if (!api.runtime || typeof api.runtime.sendNativeMessage !== "function") {
      resolve(null);
      return;
    }
    try {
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

async function pingCAA(cfg) {
  // 1) Try Zero-Config Native Messaging Host first
  const nativeResp = await sendNative({ action: "ping" });
  if (nativeResp && nativeResp.ok) {
    if (Array.isArray(nativeResp.exceptions)) {
      api.storage.local.set({ exceptions: nativeResp.exceptions });
    }
    return {
      reachable: true,
      auth: true,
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
            api.storage.local.set({ exceptions: cd.exceptions });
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

async function sendToCAA({ url, filename = "", referer = "", silent = false }) {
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

function isCustomAppProtocol(url) {
  return !/^https?:\/\//i.test(String(url || "").trim());
}

// ==================== Right-Click Context Menus ====================
function setupContextMenus() {
  try {
    api.contextMenus.removeAll(() => {
      api.contextMenus.create({
        id: "caa_download_link",
        title: "Download with CAA Downloader",
        contexts: ["link", "video", "audio", "image"]
      });
    });
  } catch (_e) {}
}

api.runtime.onInstalled.addListener(setupContextMenus);
if (api.runtime.onStartup) api.runtime.onStartup.addListener(setupContextMenus);

api.contextMenus.onClicked.addListener(async (info, tab) => {
  if (info.menuItemId !== "caa_download_link") return;
  const targetUrl = info.linkUrl || info.srcUrl || "";
  if (!targetUrl || isCustomAppProtocol(targetUrl) || !/^https?:\/\//i.test(targetUrl)) return;
  const ref = info.pageUrl || (tab && tab.url) || "";
  await sendToCAA({ url: targetUrl, referer: ref });
});

// ==================== Automatic Download Interception ====================
api.downloads.onCreated.addListener(async (item) => {
  if (!item || !item.url || isCustomAppProtocol(item.url) || isCustomAppProtocol(item.finalUrl) || !/^https?:\/\//i.test(item.url)) return;
  if (isAltBypassActive()) return;

  const cfg = await getConfig();
  if (!cfg.enabled) return;

  const targetUrl = item.finalUrl || item.url;
  // Check cached Exception List first
  if (isUrlExcluded(targetUrl, cfg.exceptions) || isUrlExcluded(item.referrer || "", cfg.exceptions)) {
    return;
  }

  const ext = getFileExtension(targetUrl, item.filename || "");
  const allowedExts = Array.isArray(cfg.extensions) ? cfg.extensions.map((e) => String(e).toLowerCase()) : [];
  const minBytes = Math.max(0, Number(cfg.minSizeMB || 0)) * 1024 * 1024;
  const totalBytes = Number(item.totalBytes || item.fileSize || 0);

  const extMatch = ext && allowedExts.includes(ext);
  const sizeMatch = totalBytes > 0 && totalBytes >= minBytes;
  if (!extMatch && !sizeMatch) return;

  // Verify CAA Downloader (or Native Host auto-launch) is ready AND refresh latest exceptions
  const status = await pingCAA(cfg);
  if (!status.reachable || !status.auth) return;
  if (Array.isArray(status.exceptions)) {
    if (isUrlExcluded(targetUrl, status.exceptions) || isUrlExcluded(item.referrer || "", status.exceptions)) {
      return;
    }
  }

  const res = await sendToCAA({
    url: targetUrl,
    filename: (item.filename || "").split(/[/\\]/).pop() || "",
    referer: item.referrer || ""
  });
  if (res.ok) {
    try {
      api.downloads.cancel(item.id, () => {
        api.downloads.erase({ id: item.id });
      });
    } catch (_e) {}
  }
});

// ==================== Video Stream Sniffer (MP4 / HLS / DASH) ====================
function recordStream(tabId, url, kind) {
  if (tabId < 0 || !url || !/^https?:\/\//i.test(url)) return;
  if (!tabStreams.has(tabId)) tabStreams.set(tabId, new Map());
  const map = tabStreams.get(tabId);
  if (map.size >= 25 && !map.has(url)) return;
  const shortName = (url.split("?")[0].split("/").pop() || kind).slice(0, 48);
  map.set(url, { url, kind, label: `${kind} · ${shortName}` });
  try {
    api.tabs.sendMessage(tabId, {
      type: "CAA_STREAMS_UPDATED",
      streams: Array.from(map.values())
    });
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

api.tabs.onRemoved.addListener((tabId) => tabStreams.delete(tabId));
api.tabs.onUpdated.addListener((tabId, changeInfo) => {
  if (changeInfo.status === "loading") tabStreams.delete(tabId);
});

// ==================== Messaging (Content Script & Popup) ====================
api.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (!msg || typeof msg !== "object") return;

  if (msg.type === "CAA_ALT_STATE") {
    altCurrentlyDown = Boolean(msg.down);
    if (msg.down || msg.clickBypass) {
      altHeldUntil = Date.now() + 2500;
    }
    sendResponse({ ok: true });
    return;
  }

  if (msg.type === "CAA_GET_STREAMS") {
    const tabId = sender && sender.tab ? sender.tab.id : -1;
    const list = tabId >= 0 && tabStreams.has(tabId) ? Array.from(tabStreams.get(tabId).values()) : [];
    sendResponse({ streams: list });
    return;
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
