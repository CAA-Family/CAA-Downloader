<div align="center">

**English** · [فارسی](README.fa.md) · [Türkçe](README.tr.md) · [Azərbaycan](README.az.md)

# CAA Downloader

**A fast, modern multi-connection download manager for Windows — available as an Open-Source Lite Edition (MIT) and a feature-packed Closed-Source Full Edition.**

[![Platform](https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011%20(64--bit)-0D9488?style=for-the-badge)](https://github.com/CAA-Family/CAA-Downloader/releases)
[![Release](https://img.shields.io/github/v/release/CAA-Family/CAA-Downloader?style=for-the-badge&color=2563EB&label=Release)](https://github.com/CAA-Family/CAA-Downloader/releases)
[![Lite License](https://img.shields.io/badge/Lite%20Edition-Open%20Source%20(MIT)-10B981?style=for-the-badge)](lite/)
[![Full Edition](https://img.shields.io/badge/Full%20Edition-Closed%20Source%20(Free)-6366F1?style=for-the-badge)](https://github.com/CAA-Family/CAA-Downloader/releases/latest)
[![Telegram](https://img.shields.io/badge/Telegram-@CAA__Family-26A5E4?style=for-the-badge&logo=telegram&logoColor=white)](https://t.me/CAA_Family)

[⬇️ Download Latest Release](https://github.com/CAA-Family/CAA-Downloader/releases/latest) · [📂 Open-Source Lite Code](lite/) · [📢 Telegram Channel](https://t.me/CAA_Family) · [👤 Contact Developer](https://t.me/CAA_Light) · [🌐 All Links](https://tg.moein-light.cv)

</div>

---

## 📦 Two Editions — One Repository

> - **CAA Downloader Lite (Open Source — MIT License):** Full source code is published openly in the [`lite/`](lite/) folder of this repository, including the multi-connection HTTP/HTTPS engine, SQLite storage, 2 modern themes, and the **100% open-source Browser Extension & Native Messaging Host**.
> - **CAA Downloader Full (Closed Source — Free Binary Release):** Distributed as a ready-to-install Windows setup (`CAA_Downloader_Full_Setup.exe`) on [Releases](https://github.com/CAA-Family/CAA-Downloader/releases) — adding +1,200 online media sites, Pinterest & +200 image galleries, Spotify tracks/albums/playlists with cover art & tags, 10 themes + Windows Auto-Theme, multi-queue night scheduler, auto-extract, site grabber, and direct media integrations.

| Feature | CAA Downloader Lite *(Open Source · MIT)* | CAA Downloader Full *(Closed Source · Free)* |
| :--- | :---: | :---: |
| Multi-Connection HTTP/HTTPS Engine & Smart Resume | ✅ | ✅ |
| Open-Source Browser Extension & Auto-Launch Host | ✅ | ✅ |
| Live Speed Limiter & Proxy (`HTTP` / `HTTPS` / `SOCKS5`) | ✅ | ✅ |
| 4 Languages (`English`, `فارسی RTL`, `Türkçe`, `Azərbaycan`) | ✅ | ✅ |
| UI Themes | 2 Themes (*Frosted Daylight*, *Modern Carbon*) | **10 Themes + Windows Auto-Theme + 4 Accents** |
| **+1,200 Online Media Sites** (Video/Audio Quality, Subtitles & Playlists) | ❌ | ✅ |
| **Pinterest & +200 Image Galleries** (Original Quality, Boards & Carousels) | ❌ | ✅ |
| **Spotify Tracks, Albums & Playlists** (`MP3 320kbps` / `M4A` + ID3 Tags & Cover Art) | ❌ | ✅ |
| Filimo & Namava Direct Integration + Auto-Muxing & Extractor | ❌ | ✅ |
| Multiple Named Queues, Night Scheduler & Post-Queue Power Actions | Single `Main Queue` | ✅ |
| Batch Download (`[01..24]`), `.txt`/`.ef2` Import & Per-Category Folders | ❌ | ✅ |
| Auto-Extract Archives (`.zip`/`.7z`/`.rar` + Passwords) & Checksum Verifier | ❌ | ✅ |
| Site Grabber, Encrypted Site Logins & Floating Drop Target | ❌ | ✅ |
| Source Availability | **Open Source ([`lite/`](lite/))** | Closed Source (Binary Installer) |
| Windows Installer | `CAA_Downloader_Lite_Setup.exe` (~40 MB) | `CAA_Downloader_Full_Setup.exe` (~100 MB) |

---

## ✨ Key Features

### ⚡ High-Speed Multi-Connection Engine *(Lite & Full)*
- **Dynamic Segmentation:** Splits direct downloads into up to **32 parallel connections** for maximum bandwidth utilization.
- **Smart Resume & Expired Link Refresh:** Pause and resume seamlessly across restarts, or use **Refresh Download Address** to replace an expired link without losing progress.
- **Live Speed Limiter & Sparkline:** Toggle global or per-download speed caps in one click, with real-time segment progress cards and a live speed graph.

### 🌐 Zero-Config Browser Integration *(Lite & Full — 100% Open Source)*
- **Automatic Connection & Auto-Launch:** Connects directly to **Microsoft Edge, Google Chrome, Brave, Opera, Vivaldi, and Mozilla Firefox** — automatically launching CAA Downloader whenever needed.
- **Smart Video Grabber Panel:** Displays a clean download button anchored right on web video players.
- **Download Interception & Control:** Intercepts downloads by file type and minimum size, with `Alt`-key bypass and a per-domain exclusion list.

### 🎬 +1,200 Online Media, Image Galleries & Music Platforms *(Full)*
- **+1,000 Online Video & Audio Sites:** Automatic detection with interactive quality, FPS, codec, subtitle, and playlist range selection across YouTube, Instagram, TikTok, X/Twitter, Reddit, Twitch, Aparat, SoundCloud, Facebook, Vimeo, Bilibili, Kick, and hundreds more.
- **Pinterest & +200 Image Galleries:** Original full-resolution Pinterest pins & boards, Instagram photo carousels, X/Twitter photos, Reddit galleries, ArtStation, DeviantArt, Pixiv, Imgur, and more — automatically organized into clean subfolders.
- **Spotify Music Tracks, Albums & Playlists:** Converts to **MP3 (320kbps)** or **M4A** with automatic artist/album ID3 tags, high-resolution Cover Art, and interactive track selection.
- **Filimo & Namava Direct Integration:** Fast multi-connection downloads with automatic merging of video, extra audio tracks, subtitles (Persian set as default), and cover art into a single `.mkv` or `.mp4` file — plus a built-in **Filimo Extractor**.

### 🎨 Modern Multi-Theme Interface & Automation *(Full)*
- **10 Built-in Themes × 4 Accent Colors + Follow Windows Theme (Auto):** Instant zero-restart switching between *Frosted Daylight*, *Warm Paper*, *macOS Graphite Light*, *Modern Carbon*, *Nordic Frost*, *Soft Slate*, *Catppuccin Mocha*, *Emerald Forest*, *Midnight Ocean*, and *Obsidian OLED*.
- **Multi-Queue Night Scheduler & Power Tools:** Named queues, scheduled start/stop, 60-second cancelable post-queue shutdown/sleep, wildcard Batch Download (`[01..24]`), Site Grabber, Auto-Extract with password list, Antivirus scan, encrypted Site Logins, and async `MD5` / `SHA-1` / `SHA-256` verification.

---

## 🚀 Installation

### Option 1: Ready-to-Install Windows Setup *(Recommended)*
1. Go to the **[Releases](https://github.com/CAA-Family/CAA-Downloader/releases)** page and download:
   - **`CAA_Downloader_Full_Setup.exe`** for the complete edition *(Closed Source, Free)*, **or**
   - **`CAA_Downloader_Lite_Setup.exe`** for the ultra-light edition *(Open Source, MIT)*.
2. Run the installer, choose your language (*English, فارسی, Türkçe, Azərbaycan*), and select optional integrations.
3. *(Optional — Browser Extension)* Open **Settings → Proxy & Network → Open Extension Folder**, then load it in your browser's Extensions page (*Developer Mode → Load Unpacked*).

### Option 2: Run Open-Source Lite Edition from Source
```bash
git clone https://github.com/CAA-Family/CAA-Downloader.git
cd CAA-Downloader/lite
pip install -r requirements.txt
python "CAA Downloader Lite.py"
```

### System Requirements
- **OS:** Windows 10 or Windows 11 (64-bit)
- **Installer Dependencies:** None — everything required is included inside the installer.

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
