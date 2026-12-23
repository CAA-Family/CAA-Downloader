const api = globalThis.browser || globalThis.chrome;
const IS_BROWSER_PROMISE_API = Boolean(globalThis.browser && globalThis.browser.runtime);

const DEFAULT_EXTS = [
  "zip", "rar", "7z", "tar", "gz", "xz", "bz2",
  "exe", "msi", "iso", "img", "apk", "dmg", "deb", "rpm", "bin",
  "mp4", "mkv", "avi", "mov", "webm", "flv", "ts",
  "mp3", "m4a", "flac", "wav", "ogg", "opus", "pdf", "epub"
];

const chkEnabled = document.getElementById("chkEnabled");
const inpPort = document.getElementById("inpPort");
const inpToken = document.getElementById("inpToken");
const inpMinSize = document.getElementById("inpMinSize");
const inpExts = document.getElementById("inpExts");
const statusDot = document.getElementById("statusDot");
const statusText = document.getElementById("statusText");
const btnSave = document.getElementById("btnSave");
const manualDetails = document.getElementById("manualRpcDetails");
const liveSpeed = document.getElementById("liveSpeed");
const liveActive = document.getElementById("liveActive");
const taskList = document.getElementById("taskList");

let pollTimer = null;

function storageGet(defaults) {
  return new Promise((resolve) => {
    try {
      if (IS_BROWSER_PROMISE_API) {
        Promise.resolve(api.storage.local.get(defaults)).then((r) => resolve(r || defaults)).catch(() => resolve(defaults));
        return;
      }
      const maybe = api.storage.local.get(defaults, (res) => resolve(res || defaults));
      if (maybe && typeof maybe.then === "function") {
        maybe.then((r) => resolve(r || defaults)).catch(() => resolve(defaults));
      }
    } catch (_e) {
      resolve(defaults);
    }
  });
}

function storageSet(data) {
  return new Promise((resolve) => {
    try {
      if (IS_BROWSER_PROMISE_API) {
        Promise.resolve(api.storage.local.set(data)).then(() => resolve()).catch(() => resolve());
        return;
      }
      const maybe = api.storage.local.set(data, () => resolve());
      if (maybe && typeof maybe.then === "function") {
        maybe.then(() => resolve()).catch(() => resolve());
      }
    } catch (_e) {
      resolve();
    }
  });
}

function sendRuntimeMessage(msg) {
  return new Promise((resolve) => {
    try {
      if (IS_BROWSER_PROMISE_API) {
        Promise.resolve(api.runtime.sendMessage(msg)).then((r) => resolve(r || null)).catch(() => resolve(null));
        return;
      }
      const maybe = api.runtime.sendMessage(msg, (res) => {
        if (api.runtime && api.runtime.lastError) {
          resolve(null);
          return;
        }
        resolve(res || null);
      });
      if (maybe && typeof maybe.then === "function") {
        maybe.then((r) => resolve(r || null)).catch(() => resolve(null));
      }
    } catch (_e) {
      resolve(null);
    }
  });
}

function formatSpeed(bps) {
  const v = Number(bps) || 0;
  if (v <= 0) return "0 B/s";
  const units = ["B/s", "KB/s", "MB/s", "GB/s"];
  let u = 0;
  let val = v;
  while (val >= 1024 && u < units.length - 1) {
    val /= 1024;
    u += 1;
  }
  return `${val.toFixed(u === 0 ? 0 : 1)} ${units[u]}`;
}

function setStatus(kind, msg) {
  statusDot.className = "status-dot " + kind;
  statusText.textContent = msg;
}

function renderDashboard(snap) {
  if (!liveSpeed || !taskList) return;
  if (!snap || !snap.app_running) {
    liveSpeed.textContent = "0 B/s";
    liveActive.textContent = "Standby";
    taskList.innerHTML = '<div class="task-empty">App not running (auto-launches on download)</div>';
    return;
  }
  liveSpeed.textContent = formatSpeed(snap.total_speed);
  const activeCount = Number(snap.active_count || 0);
  liveActive.textContent = `${activeCount} active`;

  const tasks = Array.isArray(snap.tasks) ? snap.tasks : [];
  taskList.innerHTML = "";
  if (tasks.length === 0) {
    taskList.innerHTML = '<div class="task-empty">No active downloads</div>';
    return;
  }
  for (const t of tasks.slice(0, 6)) {
    const item = document.createElement("div");
    item.className = "task-item";

    const row = document.createElement("div");
    row.className = "task-row";
    const nm = document.createElement("div");
    nm.className = "task-name";
    nm.textContent = t.title || t.id;
    nm.title = t.title || "";
    row.appendChild(nm);

    const st = String(t.status || "").toLowerCase();
    if (st === "downloading" || st === "queued" || st === "paused" || st === "error") {
      const btn = document.createElement("button");
      const isPause = st === "downloading" || st === "queued";
      btn.className = "task-btn" + (isPause ? " pause" : "");
      btn.textContent = isPause ? "Pause" : "Resume";
      btn.addEventListener("click", async () => {
        btn.disabled = true;
        await sendRuntimeMessage({ type: "CAA_TASK_ACTION", taskId: t.id, action: isPause ? "pause" : "resume" });
        refreshDashboard();
      });
      row.appendChild(btn);
    }

    const bar = document.createElement("div");
    bar.className = "task-bar";
    const fill = document.createElement("div");
    fill.className = "task-bar-fill" + (st === "paused" ? " paused" : st === "error" ? " error" : "");
    const pct = Math.max(0, Math.min(100, Number(t.progress_percent || 0)));
    fill.style.width = `${pct.toFixed(1)}%`;
    bar.appendChild(fill);

    const meta = document.createElement("div");
    meta.className = "task-meta";
    const left = document.createElement("span");
    left.textContent = `${pct.toFixed(0)}% · ${st}`;
    const right = document.createElement("span");
    right.textContent = st === "downloading" ? formatSpeed(t.speed) : "";
    meta.appendChild(left);
    meta.appendChild(right);

    item.appendChild(row);
    item.appendChild(bar);
    item.appendChild(meta);
    taskList.appendChild(item);
  }
}

async function refreshDashboard() {
  const snap = await sendRuntimeMessage({ type: "CAA_GET_TASKS" });
  renderDashboard(snap);
}

async function testConnection() {
  setStatus("", "Checking connection...");
  const res = await sendRuntimeMessage({ type: "CAA_PING" });
  if (res && res.mode === "native" && res.reachable) {
    if (manualDetails) manualDetails.open = false;
    const state = res.appRunning ? "Connected" : "Ready (Auto-Launch)";
    setStatus("ok", `${state} · Automatic`);
  } else if (!res || !res.reachable) {
    setStatus("err", "Start CAA Downloader or enable Browser Integration in Settings");
  } else if (!res.auth) {
    if (manualDetails) manualDetails.open = true;
    setStatus("warn", "Connected — enter Access Key or enable Automatic connection");
  } else {
    setStatus("ok", `Connected · v${res.version || "2.6"}`);
  }
  await refreshDashboard();
}

// ---------- Pausing the interception and choosing the keys ----------
const btnPauseHour = document.getElementById("btnPauseHour");
const btnPauseManual = document.getElementById("btnPauseManual");
const btnPauseSite = document.getElementById("btnPauseSite");
const pauseState = document.getElementById("pauseState");
const selBypass = document.getElementById("selBypass");
const selForce = document.getElementById("selForce");
let pauseCfg = { pausedUntil: 0, pausedSites: [], bypassKey: "Alt", forceKey: "Control" };
let currentHost = "";

function renderPause() {
  const until = Number(pauseCfg.pausedUntil || 0);
  const paused = until === -1 || until > Date.now();
  const siteOff = currentHost && pauseCfg.pausedSites.includes(currentHost);
  btnPauseHour.textContent = paused ? "Turn on again" : "Pause for 1 hour";
  btnPauseManual.hidden = paused;
  btnPauseSite.disabled = !currentHost;
  btnPauseSite.textContent = siteOff ? "On again on this site" : "Off on this site";
  const parts = [];
  if (until === -1) parts.push("Paused until you turn it on.");
  else if (paused) parts.push(`Paused until ${new Date(until).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}.`);
  if (siteOff) parts.push(`Off on ${currentHost}.`);
  pauseState.textContent = parts.join(" ");
  selBypass.value = pauseCfg.bypassKey;
  selForce.value = pauseCfg.forceKey;
  const label = (k) => ({ Control: "Ctrl", "": "no key" }[k] || k);
  document.getElementById("hintBypass").textContent = label(pauseCfg.bypassKey);
  document.getElementById("hintForce").textContent = label(pauseCfg.forceKey);
}

function savePause(change) {
  Object.assign(pauseCfg, change);
  renderPause();
  return storageSet(change);
}

btnPauseHour.addEventListener("click", () => {
  const until = Number(pauseCfg.pausedUntil || 0);
  const paused = until === -1 || until > Date.now();
  savePause({ pausedUntil: paused ? 0 : Date.now() + 3600 * 1000 });
});
btnPauseManual.addEventListener("click", () => savePause({ pausedUntil: -1 }));
btnPauseSite.addEventListener("click", () => {
  if (!currentHost) return;
  const sites = pauseCfg.pausedSites.filter((h) => h !== currentHost);
  if (sites.length === pauseCfg.pausedSites.length) sites.push(currentHost);
  savePause({ pausedSites: sites });
});
// One key cannot mean both things: choosing a used key frees it on the other side
selBypass.addEventListener("change", () => {
  const change = { bypassKey: selBypass.value };
  if (selBypass.value && selBypass.value === pauseCfg.forceKey) change.forceKey = "";
  savePause(change);
});
selForce.addEventListener("change", () => {
  const change = { forceKey: selForce.value };
  if (selForce.value && selForce.value === pauseCfg.bypassKey) change.bypassKey = "";
  savePause(change);
});

function findCurrentHost() {
  return new Promise((resolve) => {
    const done = (tabs) => {
      try {
        const u = new URL(tabs[0].url);
        resolve(/^https?:$/.test(u.protocol) ? u.hostname.toLowerCase() : "");
      } catch (_e) {
        resolve("");
      }
    };
    try {
      const query = { active: true, currentWindow: true };
      if (IS_BROWSER_PROMISE_API) Promise.resolve(api.tabs.query(query)).then(done).catch(() => resolve(""));
      else api.tabs.query(query, done);
    } catch (_e) {
      resolve("");
    }
  });
}

Promise.all([storageGet(pauseCfg), findCurrentHost()]).then(([cfg, host]) => {
  pauseCfg = Object.assign({}, pauseCfg, cfg);
  if (!Array.isArray(pauseCfg.pausedSites)) pauseCfg.pausedSites = [];
  currentHost = host;
  renderPause();
});

storageGet({ enabled: true, port: 16890, token: "", minSizeMB: 1, extensions: DEFAULT_EXTS }).then((cfg) => {
  chkEnabled.checked = Boolean(cfg.enabled);
  inpPort.value = cfg.port || 16890;
  inpToken.value = cfg.token || "";
  inpMinSize.value = cfg.minSizeMB ?? 1;
  inpExts.value = (Array.isArray(cfg.extensions) ? cfg.extensions : DEFAULT_EXTS).join(", ");
  testConnection();
  pollTimer = setInterval(refreshDashboard, 1200);
});

window.addEventListener("unload", () => {
  if (pollTimer) clearInterval(pollTimer);
});


btnSave.addEventListener("click", async () => {
  const exts = inpExts.value
    .split(/[\s,;]+/)
    .map((s) => s.replace(/^\./, "").trim().toLowerCase())
    .filter(Boolean);
  const data = {
    enabled: chkEnabled.checked,
    port: Math.max(1024, Math.min(65535, Number(inpPort.value) || 16890)),
    token: inpToken.value.trim(),
    minSizeMB: Math.max(0, Number(inpMinSize.value) || 0),
    extensions: exts.length ? exts : DEFAULT_EXTS
  };
  await storageSet(data);
  testConnection();
});

chkEnabled.addEventListener("change", () => {
  storageSet({ enabled: chkEnabled.checked });
});
