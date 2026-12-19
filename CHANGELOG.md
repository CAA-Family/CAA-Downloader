# Changelog

All notable changes to **CAA Downloader** are documented in this file.

## [2.3.0] — 2026-12-19

### Performance & Architecture
- **Lazy Imports & Fast Single-Instance Handoff:** Converted entry launcher and `app.py` bootstrap so `--version`, `--native-host`, `--setup-*`, and second-instance IPC forwarding run before importing `PySide6` (cold module import dropped from ~910 ms to ~22 ms).
- **Lazy Skin Mounting:** Only the active skin's widget tree is constructed and updated on startup and task updates, cutting 50-task widget count by ~67% (506 → 166 widgets) with zero widget leaks across 40+ live skin switches.
- **Render Loop Optimization:** Cached QSS strings across task views to avoid repetitive Qt repolishes, added 180 ms search debounce, unified mini-segment animation clocks, and bounded icon caches with LRU eviction.
- **Native Binary Protection:** Full Edition release builds compile core and UI modules into stripped native `.pyd` / `.so` binaries with automated `PYZ` anti-extraction verification.
- **Cross-Platform Packaging:** Added native release pipelines for Windows (x64 Setup & Portable ZIP), Linux (x64 `.tar.gz` + `.desktop`), and macOS (Apple Silicon `.app` / `.dmg`) with OS-aware Qt slimming preserving 100% of `Qt6Svg` rendering.

### Security & Reliability
- **OS-Backed Secret Vault:** Encrypted `proxy_pass`, `rpc_token`, and sensitive session headers (`Cookie`, auth tokens) on disk using Windows DPAPI with automatic migration from legacy plaintext and clean cross-platform fallback.
- **Thread-Isolated SQLite WAL:** Eliminated `RLock` contention between GUI and worker threads and added `PRAGMA wal_checkpoint(TRUNCATE)` on clean shutdown.
- **HTTP/2 & Per-Host Connection Limiter:** Enabled `HTTP/2` multiplexing (`h2`) with automatic HTTP/1.1 fallback, upgraded `per_host_limit` to a global per-domain `Semaphore` (`HostConnectionLimiter`) with zero-starvation bootstrap protection, added Exponential Backoff + Jitter retries with HTTP-Date `Retry-After` parsing, and added localized error handling for unsupported `ftp://` links.
- **Critical `Queued` Deadlock Fix:** Resolved an issue where browser-intercepted downloads could stall on `Queued` when `Main Queue` had been stopped; added immediate start for explicit user-started downloads, atomic `.part` file reservation (`O_CREAT | O_EXCL`), and a hard anti-silent-deadlock guard surfacing worker startup errors directly in task status & logs.
- **Audit Fixes:** Implemented Missed Schedule Catch-up for queued schedules missed while the system was asleep/off, aligned `retry_limit` (`0..99`) between model and database, and removed duplicate theme refresh hooks in Scheduler.

### New Features
- **Windows 11 Native Shell Integration:** Aggregate Taskbar progress bar (`ITaskbarList3` — active, paused, error states) and interactive Windows Toast notifications with **Open File** and **Show in Folder** actions (with tray notification fallback on Linux/macOS).
- **Automatic Post-Download Checksum Verification:** Added `SHA-512` and `CRC32` alongside `MD5`/`SHA-1`/`SHA-256`, optional Expected Hash field in Pre-Download & Add URL dialogs, clipboard and HTTP `Digest`/`Repr-Digest` auto-detection, and automatic pass/mismatch verification badges.
- **Extended Archive Extraction:** Added `.tar.gz`, `.tgz`, `.tar.xz`, and `.tar.bz2` support with Zip-Slip path traversal protection and live progress monitoring without a hard 300-second timeout.
- **Upgraded Media Picker:** Added Clip Trimming (`--download-sections`), SponsorBlock (`remove` / `mark`), container selector (`MP4` / `MKV`), Embed/Split Chapters, and async Thumbnail previews matching all 5 skins.
- **Upgraded Browser Extension:** Added right-click **Download Selected Links** and **Download All Page Links** (forwarding tab cookies and `Referer`), `Ctrl` force-capture key alongside `Alt` bypass, and a **live Popup Mini-Dashboard** powered by authenticated localhost RPC endpoints (`/api/tasks`, `/api/tasks/<id>/pause|resume`, `/api/snail`, `/api/batch`).
- **Optional GitHub Release Update Checker:** Non-blocking update notifications with manual **Check for Updates** button in Settings.
- **Cross-Platform System Helpers:** Native Messaging manifest registration, login autostart (`.desktop` / `LaunchAgent`), and Trash integration for Linux and macOS, plus cross-platform UI font stacks and POSIX single-instance locking.

---

## [2.2.0] — Previous Release
- Introduced the **Skin Engine** (5 structural skins × 17 color themes = 85 combinations) with Live Hot-Switch, **Snail Mode**, responsive layout down to `760 × 480`, and 4-language RTL UI (`en`, `fa`, `tr`, `az`).
- Added Windows multi-language Inno Setup installer, zero-config Native Messaging Host, and zero-leak `CAA Downloader Lite` open-source edition.
