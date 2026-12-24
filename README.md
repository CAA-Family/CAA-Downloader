<div align="center">

**English** · [فارسی](README.fa.md) · [Türkçe](README.tr.md) · [Azərbaycan](README.az.md)

# CAA Downloader

**A fast, modern multi-connection download manager — available as an Open-Source Lite Edition (MIT) and a feature-packed Native-Protected Full Edition (Free).**

[![Platform](https://img.shields.io/badge/Windows-Available%20(v2.6.2)-0D9488?style=for-the-badge)](https://github.com/CAA-Family/CAA-Downloader/releases/tag/v2.6.2)
[![Linux & macOS](https://img.shields.io/badge/Linux%20%26%20macOS-Available%20(v2.6.0)-0D9488?style=for-the-badge)](https://github.com/CAA-Family/CAA-Downloader/releases/tag/v2.6.0)
[![Lite License](https://img.shields.io/badge/Lite%20Edition-Open%20Source%20(MIT)-10B981?style=for-the-badge)](lite/)
[![Full Edition](https://img.shields.io/badge/Full%20Edition-Native%20Protected%20(Free)-6366F1?style=for-the-badge)](https://github.com/CAA-Family/CAA-Downloader/releases/latest)
[![Telegram](https://img.shields.io/badge/Telegram-@CAA__Family-26A5E4?style=for-the-badge&logo=telegram&logoColor=white)](https://t.me/CAA_Family)

[⬇️ Download v2.6.2](https://github.com/CAA-Family/CAA-Downloader/releases/latest) · [📋 Changelog](CHANGELOG.md) · [📂 Open-Source Lite Code](lite/) · [📢 Telegram Channel](https://t.me/CAA_Family) · [👤 Contact Developer](https://t.me/CAA_Light) · [🌐 All Links](https://tg.moein-light.cv)

</div>

---

## ✨ What's New in `v2.6.2`

A fix release for the Full edition on Windows:

- **A file name you type is kept** instead of the name from the server.
- **The audio-only buttons work** (MP3, M4A, OPUS).
- **Filimo downloads start** after you choose audio tracks and subtitles.
- **The proxy fields follow the chosen mode** in the settings, and a checksum typed by hand is noticed.

### From `v2.6.1`

- **YouTube works without readable browser cookies;** the browser extension can deliver them.
- **Cancel really ends a download,** and error notifications are limited.
- **X keeps the program in the system tray,** and browser links open only their own small window.
- **Choose audio tracks and subtitles** before downloads from supported streaming sites.
- **Fixed crashes** after updates, extraction, conversion and checks.

### From `v2.6`

- **Speed and data under control:** speed by time of day, data limits per hour, day or month, settings per site and local statistics.
- **Downloads that take care of themselves:** waiting for the network, renewing stuck connections, readable errors, and no mixing of old and new versions of a file.
- **Choose before you download:** link picker for pages, contents of ZIP files, and search filters such as `status:error size:>1gb`.
- **Site Grabber projects:** patterns, size limits, saved logins and periodic sync of new or changed files.
- **After the download:** multi-part archives, conversion to MP4 / MKV / MP3 / M4A, tags, renaming and moving, undo.
- **For everybody:** keyboard and screen reader support, readable colours, a high contrast option, your own theme and a command line.
- **Many fixes,** including cookies and passwords that are no longer sent to other hosts after a redirect. See the [changelog](CHANGELOG.md); not every feature is in Lite.

---

## 📦 Two Editions — One Repository

> - **CAA Downloader Lite (Open Source — MIT License):** Full source code is published openly in [`lite/`](lite/), including the multi-connection HTTP/2 engine, SQLite WAL storage, Windows 11 Taskbar/Toast shell, 2 modern themes, and the **100% open-source Browser Extension & Native Messaging Host**.
> - **CAA Downloader Full (Native-Protected Closed Source — Free Binary Release):** Distributed on [Releases](https://github.com/CAA-Family/CAA-Downloader/releases) as `CAA_Downloader_v2.6.2_Windows_Setup.exe` and `CAA_Downloader_v2.6.2_Windows_Portable.zip` for Windows; the Linux and macOS packages are in [`v2.6.0`](https://github.com/CAA-Family/CAA-Downloader/releases/tag/v2.6.0).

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

### Windows 10 / 11 (64-bit) — Available Now (`v2.6.2`)
Download from **[GitHub Releases (`v2.6.2`)](https://github.com/CAA-Family/CAA-Downloader/releases/tag/v2.6.2)**:
- **Installer (Recommended):** `CAA_Downloader_v2.6.2_Windows_Setup.exe` (`93.0 MB`) — Per-User (no admin required) or All-Users install, 4 installer languages, optional auto-browser connection.
- **Portable:** `CAA_Downloader_v2.6.2_Windows_Portable.zip` (`122.7 MB`) — extract anywhere and run `CAA Downloader.exe` (`portable.flag` keeps config inside `./data`).
- **Lite installer:** `CAA_Downloader_Lite_Setup.exe` (`30.7 MB`) — the open-source edition.
- **Browser Extension:** `CAA_Browser_Extension_v2.6.2_manual.zip` (Firefox: `CAA_Browser_Extension_v2.6.2_firefox.zip`) — load unpacked in Chrome, Edge, Brave, Opera, Vivaldi, or temporary/signed add-on in Firefox, then enable 1-click **Automatic browser connection** in Settings.
- **Verify SHA-256:** Compare against `SHA256SUMS.txt`:
  ```powershell
  Get-FileHash .\CAA_Downloader_v2.6.2_Windows_Setup.exe -Algorithm SHA256
  ```

### Linux (x64) & macOS (Apple Silicon) — Available Now (`v2.6.0`)
- **Linux, one file:** `CAA_Downloader_v2.6.0_Linux_x64.AppImage` (`95.4 MB`) — `chmod +x` it and run it.
- **Linux, archive:** `CAA_Downloader_v2.6.0_Linux_x64.tar.gz` (`102.5 MB`) — extract, run `./"CAA Downloader"`; `./install-desktop.sh` adds a menu entry. Built on a current Ubuntu; old distributions may not run it.
- **macOS 12+ (Apple Silicon):** `CAA_Downloader_v2.6.0_macOS_arm64.dmg` (`66.0 MB`) — drag the app into **Applications**. It is not notarized by Apple, so run this once before the first start:
```bash
xattr -cr "/Applications/CAA Downloader.app"
```
- For media merging install FFmpeg (`sudo apt install ffmpeg` or `brew install ffmpeg`).
- The open-source **Lite Edition** runs from source on **Windows, Linux, or macOS**:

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
