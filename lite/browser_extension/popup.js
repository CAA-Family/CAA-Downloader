const api = globalThis.browser || globalThis.chrome;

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

function setStatus(kind, msg) {
  statusDot.className = "status-dot " + kind;
  statusText.textContent = msg;
}

function testConnection() {
  setStatus("", "Checking connection...");
  api.runtime.sendMessage({ type: "CAA_PING" }, (res) => {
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
      setStatus("ok", `Connected · v${res.version || "2.3"}`);
    }
  });
}

api.storage.local.get(
  { enabled: true, port: 16890, token: "", minSizeMB: 1, extensions: DEFAULT_EXTS },
  (cfg) => {
    chkEnabled.checked = Boolean(cfg.enabled);
    inpPort.value = cfg.port || 16890;
    inpToken.value = cfg.token || "";
    inpMinSize.value = cfg.minSizeMB ?? 1;
    inpExts.value = (Array.isArray(cfg.extensions) ? cfg.extensions : DEFAULT_EXTS).join(", ");
    testConnection();
  }
);

btnSave.addEventListener("click", () => {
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
  api.storage.local.set(data, () => testConnection());
});

chkEnabled.addEventListener("change", () => {
  api.storage.local.set({ enabled: chkEnabled.checked });
});
