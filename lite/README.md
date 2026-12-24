# CAA Downloader Lite (Open Source)

A lightweight, fast, open-source multi-connection HTTP/HTTPS download manager for **Windows, Linux, and macOS** built with Python & PySide6 — including our **100% open-source Browser Extension & Native Messaging Host**.

- **Version:** `v2.6.1`
- **License:** MIT
- **Platforms:** Windows 10/11, Linux (x64), macOS (Apple Silicon / Intel)
- **Languages:** English, فارسی (RTL), Türkçe, Azərbaycanca
- **Themes:** Frosted Daylight (Windows 11 Mica/Acrylic) & Modern Carbon

---

## Key Features (Lite)
- **Dynamic Multi-Connection HTTP/2 Engine:** Segmented HTTP/HTTPS downloads with automatic Resume, ETag validation, per-host connection limiting, Exponential Backoff + Jitter retry, and Refresh Download Address.
- **Fast Cold Startup:** Lazy imports & instant single-instance handoff for responsive launches.
- **Live Speed Limiter:** Real-time global and per-download bandwidth throttling without restarting downloads.
- **Native OS Integration:** Windows 11 Taskbar progress bar & interactive Toast notifications, plus native tray/autostart/trash support on Linux & macOS.
- **Persistent SQLite WAL Storage:** Thread-safe crash-proof download list and segment recovery with OS-backed secret protection.
- **Open-Source Browser Extension:** Chrome, Edge, Brave, Opera, Vivaldi, and Firefox extension with zero-config Native Messaging auto-launch, batch page link grabbing, `Ctrl` force-capture, and live Popup mini-dashboard.
- **Proxy Support:** System Proxy, Custom HTTP/HTTPS/SOCKS5, Browser Proxy, PAC script (Windows), "no proxy" list, or Direct.
- **Network Recovery:** Waits while the network is gone, renews stuck connections, explains errors in plain words.
- **Handy Tools:** Link picker, search filters (`status:error size:>1gb`), rename / move, undo, connections per download, and a command line (`--add URL --dir FOLDER --silent`).
- **Accessible:** Keyboard and screen reader support, readable colours and a high contrast option.
- **Modern Lightweight UI:** Clean PySide6 interface with Frosted Daylight & Modern Carbon live themes and a live speed sparkline.

---

## Lite vs Full Edition

| Feature | CAA Downloader Lite (Open Source) | CAA Downloader Full |
| :--- | :---: | :---: |
| Multi-Connection HTTP/2 Engine & Resume | ✅ | ✅ |
| Open-Source Browser Extension, Batch Capture & Live Popup | ✅ | ✅ |
| Live Speed Limiter & Proxy (HTTP/SOCKS5) | ✅ | ✅ |
| Windows Taskbar Progress & Interactive Toasts | ✅ | ✅ |
| Cross-Platform (Windows / Linux / macOS) | ✅ | ✅ |
| 4 Languages (EN / FA RTL / TR / AZ) | ✅ | ✅ |
| UI Skins & Color Themes | 2 Themes (Frosted Daylight, Modern Carbon) | **5 Structural Skins × 17 Color Themes (85 combos) + Auto-Theme + 4 Accents** |
| **Snail Mode** (One-Click Bandwidth Throttle) | ❌ | ✅ |
| **+1,200 Online Media Sites** (Quality Picker, Clip Trimming, SponsorBlock, Chapters, Subtitles) | ❌ | ✅ |
| **+200 Image Galleries & Boards** (Original Quality) | ❌ | ✅ |
| **Music Tracks, Albums & Playlists** (MP3 320kbps / M4A + Tags & Cover Art) | ❌ | ✅ |
| Direct Media Integrations & Auto-Muxing | ❌ | ✅ |
| Multiple Named Queues & Night Download Automation | Single `Main Queue` | ✅ |
| Wildcard Batch Links & Per-Category Folders | ❌ | ✅ |
| Auto-Extract Archives (`.zip`, `.7z`, `.rar`, `.tar.*`) & Auto-Verify Checksum (`SHA-256`/`SHA-512`/`CRC32`) | ❌ | ✅ |
| Website File Discovery & Encrypted Site Credentials | ❌ | ✅ |
| Installer Footprint | Ultra-light (~45 MB) | Full-featured (Native Protected) |

> **Download Ready-to-Install Releases (Windows, Linux, macOS):**  
> Visit **[GitHub Releases](https://github.com/CAA-Family/CAA-Downloader/releases)** on the official **[CAA Downloader](https://github.com/CAA-Family/CAA-Downloader)** repository.

---

## Run from Source (Windows / Linux / macOS)

```bash
git clone https://github.com/CAA-Family/CAA-Downloader.git
cd CAA-Downloader/lite
pip install -r requirements.txt
python "CAA Downloader Lite.py"
```

### Build Windows Installer from Source
```bash
pip install pyinstaller
python build/build.py
```

---

## Links & Community
- **Telegram Channel:** [@CAA_Family](https://t.me/CAA_Family)
- **Developer / Support:** [@CAA_Light](https://t.me/CAA_Light)
- **Portfolio:** [moein-light.cv](https://moein-light.cv)
- **All Links:** [tg.moein-light.cv](https://tg.moein-light.cv)
