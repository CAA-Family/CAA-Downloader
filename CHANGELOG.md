# Changelog

All notable changes to **CAA Downloader** are documented in this file.

## [2.6.2] — 2026-12-24

A fix release for Windows. These things worked from source but not in the installed Full edition, because compiled code
behaves differently.

### Fixed in the Full edition
- **File name:** a name typed in the download window was ignored and the name from the server was used.
- **Audio only:** the MP3, M4A and OPUS buttons in the quality window did nothing.
- **Filimo:** the download did not start after audio tracks and subtitles were chosen.
- **Proxy settings:** the fields for a custom proxy and for a PAC script did not follow the chosen proxy mode while the
  settings were open.
- **Checksum:** the program did not notice that a checksum had been typed by hand.
- A new test looks through the whole source for code that would only fail when compiled.

The Lite edition was not affected; its installer only has the new version number.

## [2.6.1] — 2026-12-24

Fixes for problems found in daily use of 2.6.0 on Windows.

### Fixed in both editions
- **X keeps the program in the system tray.** Only *Exit* (tray icon or menu) ends it. Without a tray, X still exits.
- **Started by hand, the window is shown.** Only `--minimized`, `--tray` and the Windows autostart entry begin in the tray.
- **Links from the browser open only their own small window.** The main window is neither raised nor needed.
- **Crash after an update download:** the program could end by itself when a background thread was deleted too early.
- A second *Check for Updates* did nothing, and closing the window afterwards could fail.

### Fixed in the Full edition
- **YouTube:** unreadable browser cookies no longer stop a download. Chrome and Edge do not let other programs read
  their cookies on Windows; the extension installed from CAA Settings can deliver the YouTube cookies instead.
- **Cancel really ends a download**, including waiting automatic retries, reading of the page and late answers.
- **Error notifications are limited:** one after the last automatic try, at most three per minute.
- The same early thread deletion after extraction, antivirus scan, checksum, conversion and Site Grabber sync.
- A crash when the program ended right after a conversion, extraction or check.

### New in the Full edition
- **Choose audio tracks and subtitles** before downloads from supported streaming sites; the main audio can be left out.

## [2.6.0] — 2026-12-23

Contains everything that was planned for 2.4 and 2.5.

### New in both editions
- **Browser connection check** in Settings: shows which part (host registration, extension, local server) is missing.
- **Connections per download**, changeable while it runs.
- **Rename or move** a download before, during and after the transfer; find a file that was moved by hand.
- **Undo** for removed downloads, drag finished files to other programs, copy links with `Ctrl+Shift+C`.
- **Readable errors** with a suggestion; a web page that arrives instead of a file is reported, not saved as the file.
- **Waits when the network is gone** and continues by itself; stuck connections are renewed.
- **Mark of the Web** on finished files (Windows), optional server date for files.
- **Command line:** `--add`, `--dir`, `--name`, `--connections`, `--queue`, `--paused`, `--silent`, `--start-queue`, `--stop-queue`.
- **Proxy scripts (PAC, Windows)** and a "no proxy" list.
- **Link picker** for links sent from a page, with search and file type.
- **Search filters** such as `status:error site:example.com size:>100mb date:week ext:zip`.
- **Keyboard and screen reader support**, readable colours in every theme and a *High contrast* option.
- **Signed updates (Windows installer):** the program can download and check an update and go back to the previous version. Active only after a signing key has been set.
- **Extension:** choose the keys for "always" and "never", pause capturing, privacy statement and separate store packages.

### New in the Full edition
- **Speed by time of day**, **data limit** per hour, day or month, and local **statistics**.
- **Settings per site** (connections, speed, folder, queue, proxy, user agent).
- **Multi-part archives** (`.part1.rar`, `.7z.001`, `.zip.001`, `.z01`): extracted once, after the last part.
- **Contents of a ZIP file** before downloading it.
- **Convert finished files** (MP4, MKV, MP3, M4A) by hand or automatically; the original stays.
- **Tags**, own categories by site and extension, choice of table columns.
- **Site Grabber projects:** saved settings, address patterns, size limits, saved logins, folders of the site, and periodic sync that only loads new or changed files.
- **Script after a download** (off by default, needs confirmation, can never be set from outside the program), sounds per event, antivirus with own parameters.
- **Your own theme**, with import and export.
- **Weekly backup** of settings and download list.
- **AppImage** for Linux and generated files for winget and Homebrew.

### Fixed
- A file that changed on the server is no longer mixed with the old part; the download starts again.
- `Authorization` and `Cookie` are not sent to other hosts after a redirect, and every link of a batch only gets the cookies of its own site.
- One-time stop schedules run once; downloads keep working after sleep and hibernate; *Refresh Address* no longer stops the queue.
- A file created meanwhile under the same name is not overwritten. *Overwrite* removes the old file only after the last confirmation.
- The name entered by the user is used. HTTP/2 errors continue the same partial file.
- Removing or canceling a running download and resuming quickly afterwards work reliably.
- *Direct* proxy mode, user agent, referer and cookies reach the media engine.
- Subtitles and SponsorBlock chapters are really written into the file; one broken video no longer stops a playlist.
- Order after a download: checksum, antivirus, extraction. An unfinished scan is not reported as clean.
- Extraction does not overwrite existing files. *Resume All* leaves canceled and failed downloads alone.
- Tokens are hidden in logs, archive passwords are stored encrypted, a damaged `config.json` is kept as a copy.

---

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
