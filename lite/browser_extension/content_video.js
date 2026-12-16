// CAA Downloader Content Script:
// 1) Alt-key bypass tracker
// 2) IDM-style <video>-anchored "Download this video" panel (strictly pinned to player frame, hidden when no video or fullscreen)
(() => {
  const MIN_VIDEO_WIDTH = 240;
  const MIN_VIDEO_HEIGHT = 140;
  const PILL_HEIGHT = 30;
  const BOTTOM_CONTROLS_GUARD = 54;

  /**
   * Pure positioning math for the floating video download button.
   * Anchors strictly to the player frame's top-right edge (never bottom-right of viewport).
   * Returns `{ visible: false }` if fullscreen, no valid video rect, or scrolled out of view.
   */
  function computeVideoAnchorPosition(rect, viewport, opts = {}) {
    const isFullscreen = Boolean(opts.isFullscreen);
    const pillHeight = Number(opts.pillHeight || PILL_HEIGHT);
    const margin = Number(opts.margin || 8);
    const vw = Number((viewport && viewport.width) || 0);
    const vh = Number((viewport && viewport.height) || 0);

    if (isFullscreen || !rect || vw <= 0 || vh <= 0) {
      return { visible: false, reason: isFullscreen ? "fullscreen" : "no-video" };
    }
    if (rect.width < MIN_VIDEO_WIDTH || rect.height < MIN_VIDEO_HEIGHT) {
      return { visible: false, reason: "too-small" };
    }

    // Must meaningfully intersect viewport
    const visTop = Math.max(0, rect.top);
    const visBottom = Math.min(vh, rect.bottom);
    const visLeft = Math.max(0, rect.left);
    const visRight = Math.min(vw, rect.right);
    const visHeight = visBottom - visTop;
    const visWidth = visRight - visLeft;

    if (visHeight < 70 || visWidth < 160) {
      return { visible: false, reason: "out-of-viewport" };
    }

    // Horizontal alignment: flush with the player's right edge, clamped safely inside viewport
    const clampedRightEdge = Math.min(vw - margin, Math.max(180 + margin, rect.right));
    const rightPx = Math.max(margin, Math.round(vw - clampedRightEdge));

    // Preferred IDM placement: sitting cleanly right ABOVE the top-right edge of the player frame
    if (rect.top >= pillHeight + 6) {
      return {
        visible: true,
        top: Math.round(rect.top - pillHeight - 2),
        right: rightPx,
        placement: "above"
      };
    }

    // Secondary placement (player top edge is near/above top of viewport):
    // pin neatly to the upper-right visible edge while staying well clear of bottom controls
    const topPx = Math.max(6, Math.round(visTop + 6));
    if (topPx + pillHeight > visBottom - BOTTOM_CONTROLS_GUARD) {
      return { visible: false, reason: "controls-guard" };
    }
    return {
      visible: true,
      top: topPx,
      right: rightPx,
      placement: "top-inside"
    };
  }

  // Export pure helpers when loaded under Node.js automated tests
  if (typeof module !== "undefined" && module.exports) {
    module.exports = {
      MIN_VIDEO_WIDTH,
      MIN_VIDEO_HEIGHT,
      PILL_HEIGHT,
      computeVideoAnchorPosition
    };
  }

  if (typeof window === "undefined" || typeof document === "undefined") return;
  const api = globalThis.browser || globalThis.chrome;
  if (!api || !api.runtime) return;

  // ==================== 1) Alt-Key Bypass Tracking ====================
  function notifyAlt(down, clickBypass = false) {
    try {
      api.runtime.sendMessage({ type: "CAA_ALT_STATE", down: Boolean(down), clickBypass: Boolean(clickBypass) });
    } catch (_e) {}
  }

  window.addEventListener("keydown", (e) => {
    if (e.key === "Alt") notifyAlt(true);
  }, true);
  window.addEventListener("keyup", (e) => {
    if (e.key === "Alt") notifyAlt(false);
  }, true);
  window.addEventListener("blur", () => notifyAlt(false), true);
  window.addEventListener("mousedown", (e) => {
    if (e.altKey) notifyAlt(true, true);
  }, true);
  window.addEventListener("click", (e) => {
    if (e.altKey) notifyAlt(true, true);
  }, true);

  // ==================== 2) IDM-Style Anchored Video Panel ====================
  const MEDIA_PAGE_HOSTS = /(^|\.)(youtube\.com|youtu\.be|vimeo\.com|dailymotion\.com|twitch\.tv|aparat\.com|soundcloud\.com|tiktok\.com|instagram\.com)$/i;
  const PLAYER_CONTAINER_SELECTOR = [
    "#movie_player",
    ".html5-video-player",
    ".video-js",
    ".plyr",
    ".jwplayer",
    ".dplayer",
    ".artplayer-app",
    ".shaka-video-container",
    "[data-testid='videoPlayer']"
  ].join(", ");

  let detectedStreams = [];
  let dismissed = false;
  let hostEl = null;
  let panelOpen = false;
  let lastRenderKey = "";
  let observedEl = null;
  let rafPending = false;
  const boundVideos = new WeakSet();

  function isFullscreenActive() {
    return Boolean(
      document.fullscreenElement ||
      document.webkitFullscreenElement ||
      document.mozFullScreenElement
    );
  }

  function isMediaWatchPage() {
    const h = (window.location.hostname || "").toLowerCase();
    if (!MEDIA_PAGE_HOSTS.test(h)) return false;
    if (h.includes("youtube.com")) {
      return window.location.pathname.startsWith("/watch") || window.location.pathname.startsWith("/shorts/");
    }
    return true;
  }

  function isElementVisible(el) {
    if (!el || !el.isConnected) return false;
    try {
      const cs = window.getComputedStyle(el);
      if (!cs || cs.display === "none" || cs.visibility === "hidden" || parseFloat(cs.opacity) === 0) {
        return false;
      }
    } catch (_e) {}
    return true;
  }

  function collectAllVideos(root = document, out = []) {
    try {
      root.querySelectorAll("video").forEach((v) => out.push(v));
      // Also check open shadow roots on common custom player elements
      root.querySelectorAll("*").forEach((el) => {
        if (el.shadowRoot) {
          el.shadowRoot.querySelectorAll("video").forEach((v) => out.push(v));
        }
      });
    } catch (_e) {}
    return out;
  }

  function findPrimaryVideoElement() {
    const videos = collectAllVideos();
    let best = null;
    let bestScore = 0;
    const vw = window.innerWidth || document.documentElement.clientWidth || 0;
    const vh = window.innerHeight || document.documentElement.clientHeight || 0;

    for (const v of videos) {
      if (!boundVideos.has(v)) {
        boundVideos.add(v);
        v.addEventListener("play", scheduleSync, { passive: true });
        v.addEventListener("loadedmetadata", scheduleSync, { passive: true });
        v.addEventListener("resize", scheduleSync, { passive: true });
      }
      if (!isElementVisible(v)) continue;
      const r = v.getBoundingClientRect();
      if (r.width < MIN_VIDEO_WIDTH || r.height < MIN_VIDEO_HEIGHT) continue;
      if (r.bottom <= 24 || r.top >= vh - 24 || r.right <= 24 || r.left >= vw - 24) continue;
      const playingBonus = (!v.paused && !v.ended && v.readyState >= 2) ? 250000 : 0;
      const score = r.width * r.height + playingBonus;
      if (score > bestScore) {
        bestScore = score;
        best = v;
      }
    }
    return best;
  }

  function resolvePlayerAnchorElement(videoEl) {
    if (!videoEl) return null;
    const vRect = videoEl.getBoundingClientRect();
    try {
      const container = videoEl.closest(PLAYER_CONTAINER_SELECTOR);
      if (container && isElementVisible(container)) {
        const cRect = container.getBoundingClientRect();
        if (
          cRect.width >= MIN_VIDEO_WIDTH &&
          cRect.height >= MIN_VIDEO_HEIGHT &&
          cRect.width <= vRect.width * 1.45 &&
          cRect.height <= vRect.height * 1.45
        ) {
          return container;
        }
      }
    } catch (_e) {}
    return videoEl;
  }

  function collectDomVideos() {
    const found = [];
    document.querySelectorAll("video, video source").forEach((el) => {
      const src = el.currentSrc || el.src || el.getAttribute("src") || "";
      if (src && /^https?:\/\//i.test(src)) {
        const ext = (src.split("?")[0].split(".").pop() || "VIDEO").toUpperCase().slice(0, 6);
        found.push({ url: src, kind: ext, label: `${ext} · ${(document.title || "Video").slice(0, 36)}` });
      }
    });
    return found;
  }

  function mergedStreams() {
    const byUrl = new Map();
    if (isMediaWatchPage()) {
      const pageUrl = window.location.href;
      byUrl.set(pageUrl, {
        url: pageUrl,
        kind: "MEDIA",
        directPage: true,
        label: `Quality Picker · ${(document.title || "Video").slice(0, 42)}`
      });
    }
    for (const s of [...detectedStreams, ...collectDomVideos()]) {
      if (s && s.url && !byUrl.has(s.url)) byUrl.set(s.url, s);
    }
    return Array.from(byUrl.values());
  }

  function dispatchStream(s) {
    api.runtime.sendMessage({
      type: "CAA_SEND_DOWNLOAD",
      url: s.url,
      filename: s.directPage ? "" : (document.title ? `${document.title.slice(0, 80)}.mp4` : ""),
      referer: window.location.href
    });
  }

  function hideHost() {
    if (hostEl) {
      hostEl.style.display = "none";
    }
  }

  const resizeObserver = typeof ResizeObserver !== "undefined"
    ? new ResizeObserver(() => scheduleSync())
    : null;

  function watchAnchorTarget(el) {
    if (!resizeObserver || observedEl === el) return;
    if (observedEl) {
      try { resizeObserver.unobserve(observedEl); } catch (_e) {}
    }
    observedEl = el;
    if (el) {
      try { resizeObserver.observe(el); } catch (_e) {}
    }
  }

  function ensureHostRendered(streams) {
    if (!hostEl) {
      hostEl = document.createElement("div");
      hostEl.id = "caa-video-grabber-host";
      hostEl.style.cssText =
        "position:fixed;z-index:2147483646;pointer-events:auto;" +
        "font-family:Segoe UI,system-ui,-apple-system,sans-serif;display:none;";
      document.documentElement.appendChild(hostEl);
    }

    const renderKey = `${panelOpen ? 1 : 0}|${streams.map((s) => `${s.url}:${s.label}`).join("|")}`;
    if (renderKey === lastRenderKey && hostEl.shadowRoot) return;
    lastRenderKey = renderKey;

    const labelText = streams.length === 1
      ? "Download this video"
      : `Download this video (${streams.length})`;

    const shadow = hostEl.shadowRoot || hostEl.attachShadow({ mode: "open" });
    shadow.innerHTML = `
      <style>
        .wrap { display:flex; flex-direction:column; align-items:flex-end; gap:5px; }
        .pill {
          display:inline-flex; align-items:center; gap:7px; height:${PILL_HEIGHT}px; box-sizing:border-box;
          background:rgba(15,23,42,0.90); color:#F8FAFC;
          border:1px solid rgba(16,185,129,0.68); border-radius:8px;
          padding:0 10px 0 8px; font-size:12px; font-weight:600; line-height:1;
          box-shadow:0 4px 16px rgba(0,0,0,0.34); cursor:pointer; user-select:none;
          backdrop-filter:blur(10px); transition:opacity .15s, border-color .15s, background .15s;
          opacity:0.92; white-space:nowrap;
        }
        .pill:hover { opacity:1; border-color:#10B981; background:rgba(15,23,42,0.97); }
        .badge {
          background:#0D9488; color:#fff; border-radius:4px;
          padding:2px 5px; font-size:10px; font-weight:700; letter-spacing:0.3px;
        }
        .close {
          background:none; border:none; color:#94A3B8; cursor:pointer;
          font-size:14px; line-height:1; padding:0 2px; margin-left:1px;
        }
        .close:hover { color:#fff; }
        .list {
          display:${panelOpen ? "flex" : "none"}; flex-direction:column; gap:4px;
          width:300px; max-height:210px; overflow-y:auto;
          background:rgba(15,23,42,0.97); border:1px solid rgba(255,255,255,0.14);
          border-radius:9px; padding:7px; box-shadow:0 10px 28px rgba(0,0,0,0.48);
        }
        .item {
          text-align:left; background:rgba(255,255,255,0.05); color:#E2E8F0;
          border:1px solid rgba(255,255,255,0.08); border-radius:6px;
          padding:6px 9px; font-size:12px; cursor:pointer;
          overflow:hidden; text-overflow:ellipsis; white-space:nowrap;
        }
        .item:hover { background:rgba(16,185,129,0.22); border-color:rgba(16,185,129,0.55); color:#fff; }
      </style>
      <div class="wrap">
        <div class="pill" id="caa-pill">
          <span class="badge">CAA</span>
          <span>${labelText}</span>
          <button class="close" id="caa-close" title="Dismiss">×</button>
        </div>
        <div class="list" id="caa-list"></div>
      </div>
    `;

    const listEl = shadow.getElementById("caa-list");
    streams.forEach((s) => {
      const btn = document.createElement("button");
      btn.className = "item";
      btn.textContent = s.label || s.url;
      btn.title = s.url;
      btn.addEventListener("click", (e) => {
        e.stopPropagation();
        dispatchStream(s);
        panelOpen = false;
        syncOverlay();
      });
      listEl.appendChild(btn);
    });

    shadow.getElementById("caa-close").addEventListener("click", (e) => {
      e.stopPropagation();
      dismissed = true;
      panelOpen = false;
      hideHost();
    });

    shadow.getElementById("caa-pill").addEventListener("click", (e) => {
      e.stopPropagation();
      if (streams.length === 1) {
        dispatchStream(streams[0]);
      } else {
        panelOpen = !panelOpen;
        syncOverlay();
      }
    });
  }

  function syncOverlay() {
    if (dismissed || isFullscreenActive()) {
      hideHost();
      return;
    }

    const streams = mergedStreams();
    if (streams.length === 0) {
      hideHost();
      return;
    }

    // Strict IDM behavior: MUST have a real visible <video> (>= 240x140) in viewport — NEVER stick to bottom-right!
    const videoEl = findPrimaryVideoElement();
    if (!videoEl) {
      watchAnchorTarget(null);
      hideHost();
      return;
    }

    const anchorEl = resolvePlayerAnchorElement(videoEl);
    watchAnchorTarget(anchorEl);
    const rect = anchorEl.getBoundingClientRect();
    const vw = window.innerWidth || document.documentElement.clientWidth || 0;
    const vh = window.innerHeight || document.documentElement.clientHeight || 0;

    const pos = computeVideoAnchorPosition(rect, { width: vw, height: vh }, {
      isFullscreen: isFullscreenActive(),
      pillHeight: PILL_HEIGHT
    });

    if (!pos.visible) {
      hideHost();
      return;
    }

    ensureHostRendered(streams);
    hostEl.style.top = `${pos.top}px`;
    hostEl.style.right = `${pos.right}px`;
    hostEl.style.bottom = "auto";
    hostEl.style.left = "auto";
    hostEl.style.display = "block";
  }

  function scheduleSync() {
    if (rafPending) return;
    rafPending = true;
    window.requestAnimationFrame(() => {
      rafPending = false;
      syncOverlay();
    });
  }

  api.runtime.onMessage.addListener((msg) => {
    if (msg && msg.type === "CAA_STREAMS_UPDATED" && Array.isArray(msg.streams)) {
      detectedStreams = msg.streams;
      scheduleSync();
    }
  });

  // Live tracking across scroll (capture catches nested scroll containers), resize, fullscreen & DOM mutations
  window.addEventListener("scroll", scheduleSync, { capture: true, passive: true });
  window.addEventListener("resize", scheduleSync, { passive: true });
  document.addEventListener("fullscreenchange", scheduleSync);
  document.addEventListener("webkitfullscreenchange", scheduleSync);

  let mutTimer = null;
  if (typeof MutationObserver !== "undefined" && document.documentElement) {
    const mo = new MutationObserver(() => {
      if (mutTimer) return;
      mutTimer = setTimeout(() => {
        mutTimer = null;
        scheduleSync();
      }, 250);
    });
    mo.observe(document.documentElement, { childList: true, subtree: true });
  }

  // Handle SPA navigation (e.g. YouTube switching between videos without page reload)
  let lastHref = window.location.href;
  setInterval(() => {
    if (window.location.href !== lastHref) {
      lastHref = window.location.href;
      dismissed = false;
      panelOpen = false;
      lastRenderKey = "";
      scheduleSync();
    } else if (!dismissed) {
      syncOverlay();
    }
  }, 1200);

  try {
    api.runtime.sendMessage({ type: "CAA_GET_STREAMS" }, (res) => {
      if (res && Array.isArray(res.streams)) {
        detectedStreams = res.streams;
      }
      scheduleSync();
    });
  } catch (_e) {}

  setTimeout(scheduleSync, 600);
  setTimeout(scheduleSync, 1800);
})();
