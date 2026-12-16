# CAA Downloader Lite (Open Source)

A lightweight, fast, open-source multi-connection HTTP/HTTPS download manager for Windows built with Python & PySide6 — including our **100% open-source Browser Extension & Native Messaging Host**.

- **Version:** `v2.2.0`
- **License:** MIT
- **Languages:** English, فارسی (RTL), Türkçe, Azərbaycanca
- **Themes:** Frosted Daylight (Windows 11 Mica/Acrylic) & Modern Carbon

---

## Key Features (Lite)
- **Dynamic Multi-Connection Engine:** Segmented HTTP/HTTPS downloads with automatic Resume, ETag validation, and Refresh Download Address.
- **Live Speed Limiter:** Real-time global and per-download bandwidth throttling without restarting downloads.
- **Persistent SQLite WAL Storage:** Crash-safe download list and segment recovery.
- **Open-Source Browser Extension:** Chrome, Edge, Brave, Opera, Vivaldi, and Firefox extension with zero-config Native Messaging auto-launch.
- **Proxy Support:** System Proxy, Custom HTTP/HTTPS/SOCKS5, Browser Proxy, or Direct.
- **Modern Lightweight UI:** Clean PySide6 interface with Frosted Daylight & Modern Carbon live themes and a live speed sparkline.

---

## Lite vs Full Edition

| Feature | CAA Downloader Lite (Open Source) | CAA Downloader Full |
| :--- | :---: | :---: |
| Multi-Connection HTTP/HTTPS Engine & Resume | ✅ | ✅ |
| Open-Source Browser Extension & Auto-Launch Host | ✅ | ✅ |
| Live Speed Limiter & Proxy (HTTP/SOCKS5) | ✅ | ✅ |
| 4 Languages (EN / FA RTL / TR / AZ) | ✅ | ✅ |
| UI Themes | 2 Themes (Frosted Daylight, Modern Carbon) | **10 Themes + Windows Auto-Theme + 4 Accent Colors** |
| **+1,200 Online Media Sites** (Video/Audio Quality & Subtitles) | ❌ | ✅ |
| **Pinterest & +200 Image Galleries** (Original Quality & Boards) | ❌ | ✅ |
| **Spotify Tracks, Albums & Playlists** (MP3 320kbps / M4A + Tags & Cover Art) | ❌ | ✅ |
| Direct Media Integrations & Auto-Muxing | ❌ | ✅ |
| Multiple Named Queues & Night Download Automation | Single `Main Queue` | ✅ |
| Wildcard Batch Links & Per-Category Folders | ❌ | ✅ |
| Archive Extraction with Password List & Checksum Verifier | ❌ | ✅ |
| Website File Discovery & Encrypted Site Credentials | ❌ | ✅ |
| Installer Footprint | Ultra-light (~45 MB) | Full-featured |

> **Download Ready-to-Install Windows Setups (Both Lite & Full):**  
> Visit **[GitHub Releases](https://github.com/CAA-Family/CAA-Downloader/releases)** on the official **[CAA Downloader](https://github.com/CAA-Family/CAA-Downloader)** repository.

---

## Run from Source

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
