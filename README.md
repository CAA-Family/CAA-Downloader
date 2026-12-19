<div align="center">

**English** · [فارسی](README.fa.md) · [Türkçe](README.tr.md) · [Azərbaycan](README.az.md)

# CAA Downloader

**A fast, modern multi-connection download manager — available as an Open-Source Lite Edition (MIT) and a feature-packed Native-Protected Full Edition (Free).**

[![Platform](https://img.shields.io/badge/Windows-Available%20(v2.3.0)-0D9488?style=for-the-badge)](https://github.com/CAA-Family/CAA-Downloader/releases/tag/v2.3.0)
[![Linux & macOS](https://img.shields.io/badge/Linux%20%26%20macOS-Coming%20Soon-64748B?style=for-the-badge)](https://github.com/CAA-Family/CAA-Downloader/releases)
[![Lite License](https://img.shields.io/badge/Lite%20Edition-Open%20Source%20(MIT)-10B981?style=for-the-badge)](lite/)
[![Full Edition](https://img.shields.io/badge/Full%20Edition-Native%20Protected%20(Free)-6366F1?style=for-the-badge)](https://github.com/CAA-Family/CAA-Downloader/releases/latest)
[![Telegram](https://img.shields.io/badge/Telegram-@CAA__Family-26A5E4?style=for-the-badge&logo=telegram&logoColor=white)](https://t.me/CAA_Family)

[⬇️ Download v2.3.0](https://github.com/CAA-Family/CAA-Downloader/releases/latest) · [📋 Changelog](CHANGELOG.md) · [📂 Open-Source Lite Code](lite/) · [📢 Telegram Channel](https://t.me/CAA_Family) · [👤 Contact Developer](https://t.me/CAA_Light) · [🌐 All Links](https://tg.moein-light.cv)

</div>

---

## ✨ What's New in `v2.3.0`

- **Skin Engine (5 Structural Skins × 17 Color Themes = 85 Live Combinations):** Switch full layout architecture (*CAA Modern*, *Classic Manager*, *Pixel Material*, *Minimal Flow*, *Cyberpunk HUD*) and color theme live without interrupting active downloads — plus one-click **Snail Mode** and full 4-language LTR/RTL support.
- **67% Fewer UI Widgets & Instant Startup:** Re-architected with **Lazy Imports** (cold import ~22 ms) and **Lazy Skin Mounting** (mounting only the active skin's widget tree).
- **Native Windows 11 Experience:** Aggregate Taskbar progress bar (`ITaskbarList3` — active / paused / error states) and interactive Windows Toast notifications (**Open File** & **Show in Folder**).
- **Hardened Security & Network Engine:** OS-backed secret encryption (Windows DPAPI), thread-isolated SQLite WAL, **HTTP/2** multiplexing (`h2`), global per-host connection limiting, Exponential Backoff + Jitter retry with HTTP-Date `Retry-After`, and guaranteed non-stalling download dispatch.
- **Upgraded Media Picker & Browser Extension:** Clip Trimming, SponsorBlock (`remove`/`mark`), `MP4`/`MKV` container selector, Embed/Split Chapters, async Thumbnail previews, live **Popup Mini-Dashboard**, batch page link capture, and `Ctrl` force-capture alongside `Alt` bypass.
- **Auto-Verify Checksums & `.tar.*` Extraction:** Automatic post-download verification (`MD5`, `SHA-1`, `SHA-256`, `SHA-512`, `CRC32` + clipboard & HTTP `Digest`/`Repr-Digest`) and timeout-free extraction for `.zip`, `.7z`, `.rar`, `.tar.gz`, `.tgz`, `.tar.xz`, and `.tar.bz2`.

---

## 📦 Two Editions — One Repository

> - **CAA Downloader Lite (Open Source — MIT License):** Full source code is published openly in [`lite/`](lite/), including the multi-connection HTTP/2 engine, SQLite WAL storage, Windows 11 Taskbar/Toast shell, 2 modern themes, and the **100% open-source Browser Extension & Native Messaging Host**.
> - **CAA Downloader Full (Native-Protected Closed Source — Free Binary Release):** Distributed on [Releases](https://github.com/CAA-Family/CAA-Downloader/releases) as `CAA_Downloader_v2.3.0_Windows_Setup.exe` and `CAA_Downloader_v2.3.0_Windows_Portable.zip` (**Linux & macOS native packages coming soon**).

| Feature | CAA Downloader Lite *(Open Source · MIT)* | CAA Downloader Full *(Native Protected · Free)* |
| :--- | :---: | :---: |
| Multi-Connection HTTP/2 Engine, Smart Resume & Refresh URL | ✅ | ✅ |
| Open-Source Browser Extension, Batch Capture & Live Popup | ✅ | ✅ |
| Live Speed Limiter & Proxy (`HTTP` / `HTTPS` / `SOCKS5` / System) | ✅ | ✅ |
| Windows 11 Taskbar Progress & Interactive Toasts | ✅ | ✅ |
| 4 Languages (`English`, `فارسی RTL`, `Türkçe`, `Azərbaycan`) | ✅ | ✅ |
| Skins & Color Themes | 2 Themes (*Frosted Daylight*, *Modern Carbon*) | **5 Structural Skins × 17 Themes (85 combos) + Auto-Theme + 4 Accents** |
| **Snail Mode** (One-Click Bandwidth Throttle) | ❌ | ✅ |
| **+1,200 Online Media Sites** (Clip Trimming, SponsorBlock, Chapters, Subtitles, Thumbnails) | ❌ | ✅ |
| **+200 Image Galleries & Boards** (Original Quality & Carousels) | ❌ | ✅ |
| **Music Tracks, Albums & Playlists** (`MP3 320kbps` / `M4A` + Tags & Cover Art) | ❌ | ✅ |
| Direct Media Integrations & Auto-Muxing | ❌ | ✅ |
| Multiple Named Queues, Night Scheduler (Missed Catch-up) & Power Actions | Single `Main Queue` | ✅ |
| Wildcard Batch (`[01..24]`), `.txt`/`.ef2` Import & Per-Category Folders | ❌ | ✅ |
| Auto-Extract Archives (`.zip`/`.7z`/`.rar`/`.tar.*`) & Auto-Verify Checksums | ❌ | ✅ |
| Website File Discovery, Encrypted Site Logins & Floating Drop Target | ❌ | ✅ |
| Source Availability | **Open Source ([`lite/`](lite/))** | Native Protected Binary Release |

---

## 🚀 Installation

### Windows 10 / 11 (64-bit) — Available Now (`v2.3.0`)
Download from **[GitHub Releases (`v2.3.0`)](https://github.com/CAA-Family/CAA-Downloader/releases/tag/v2.3.0)**:
- **Installer (Recommended):** `CAA_Downloader_v2.3.0_Windows_Setup.exe` (`89.9 MB`) — Per-User (no admin required) or All-Users install, 4 installer languages, optional auto-browser connection.
- **Portable:** `CAA_Downloader_v2.3.0_Windows_Portable.zip` (`117.1 MB`) — extract anywhere and run `CAA Downloader.exe` (`portable.flag` keeps config inside `./data`).
- **Browser Extension:** `CAA_Browser_Extension_v2.3.0.zip` — load unpacked in Chrome, Edge, Brave, Opera, Vivaldi, or temporary/signed add-on in Firefox, then enable 1-click **Automatic browser connection** in Settings.
- **Verify SHA-256:** Compare against `SHA256SUMS.txt`:
  ```powershell
  Get-FileHash .\CAA_Downloader_v2.3.0_Windows_Setup.exe -Algorithm SHA256
  ```

### Linux (x64) & macOS (Apple Silicon) — *Coming Soon*
- Native protected packages (`Linux_x64.tar.gz` and `macOS_arm64.dmg`) are prepared and will be added to the `v2.3.0` release shortly.
- Meanwhile, you can run the open-source **Lite Edition** directly from source on **Windows, Linux, or macOS**:

```bash
git clone https://github.com/CAA-Family/CAA-Downloader.git
cd CAA-Downloader/lite
pip install -r requirements.txt
python "CAA Downloader Lite.py"
```

---

## 🔗 Official Links & Support

| Resource | Link |
|---|---|
| 📢 **Main Telegram Channel** | [@CAA_Family](https://t.me/CAA_Family) |
| 👤 **Developer & Support** | [@CAA_Light](https://t.me/CAA_Light) |
| 💼 **Portfolio & Resume** | [moein-light.cv](https://moein-light.cv) |
| 🌐 **All Official Links** | [tg.moein-light.cv](https://tg.moein-light.cv) |

---

<div align="center">
<sub>Please respect each website's Terms of Service and download only content you own or have permission to access.</sub>
</div>
