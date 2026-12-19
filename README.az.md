<div align="center">

[English](README.md) · [فارسی](README.fa.md) · [Türkçe](README.tr.md) · **Azərbaycan**

# CAA Downloader

**Sürətli, müasir və çoxbağlantılı yükləmə meneceri — Açıq Mənbəli Lite Versiyası (MIT) və Yerli Qorumalı Full Versiya (Pulsuz).**

[![Platform](https://img.shields.io/badge/Windows-Available%20(v2.3.0)-0D9488?style=for-the-badge)](https://github.com/CAA-Family/CAA-Downloader/releases/tag/v2.3.0)
[![Linux & macOS](https://img.shields.io/badge/Linux%20%26%20macOS-Coming%20Soon-64748B?style=for-the-badge)](https://github.com/CAA-Family/CAA-Downloader/releases)
[![Lite License](https://img.shields.io/badge/Lite%20Edition-Open%20Source%20(MIT)-10B981?style=for-the-badge)](lite/)
[![Full Edition](https://img.shields.io/badge/Full%20Edition-Native%20Protected%20(Free)-6366F1?style=for-the-badge)](https://github.com/CAA-Family/CAA-Downloader/releases/latest)
[![Telegram](https://img.shields.io/badge/Telegram-@CAA__Family-26A5E4?style=for-the-badge&logo=telegram&logoColor=white)](https://t.me/CAA_Family)

[⬇️ v2.3.0 Yüklə](https://github.com/CAA-Family/CAA-Downloader/releases/latest) · [📋 Dəyişikliklər](CHANGELOG.md) · [📂 Açıq Mənbəli Lite Kodu](lite/) · [📢 Telegram Kanalı](https://t.me/CAA_Family) · [👤 Tərtibatçı](https://t.me/CAA_Light) · [🌐 Bütün Keçidlər](https://tg.moein-light.cv)

</div>

---

## ✨ `v2.3.0` Yenilikləri

- **Görünüş Mühərriki (5 Struktur Görünüş × 17 Rəng Teması = 85 Canlı Kombinasiya):** Yükləməni dayandırmadan interfeys strukturunu (*CAA Modern*, *Classic Manager*, *Pixel Material*, *Minimal Flow*, *Cyberpunk HUD*) və temanı canlı dəyişin — üstəlik **Snail Mode** və 4 dil (RTL daxil).
- **67% Daha Az İnterfeys Komponenti & Sürətli Başlatma:** **Lazy Imports** və **Lazy Skin Mounting** ilə daha az yaddaş istifadəsi və ani açılış.
- **Yerli Windows 11 İnteqrasiyası:** Tapşırıq çubuğu irəliləmə zolağı (`ITaskbarList3`) və interaktiv Windows bildirişləri (**Faylı Aç** / **Qovluqda Göstər**).
- **HTTP/2 Mühərriki & Gücləndirilmiş Təhlükəsizlik:** `HTTP/2` (`h2`), domen üzrə bağlantı limiti, OS əsaslı şifrəli gizli saxlama və təcrid olunmuş SQLite WAL.
- **Yenilənmiş Media Seçici & Brauzer Əlavəsi:** Video kəsimi, SponsorBlock, `MP4`/`MKV`, bölmələr, canlı **Popup İdarəetmə Paneli**, səhifə linklərinin toplu yüklənməsi və `Ctrl` məcburi tutma.
- **Avtomatik Hash Yoxlaması & `.tar.*` Çıxarma:** `MD5`/`SHA-1`/`SHA-256`/`SHA-512`/`CRC32` + HTTP `Digest` və `.zip`, `.7z`, `.rar`, `.tar.gz`, `.tgz`, `.tar.xz`, `.tar.bz2` dəstəyi.

---

## 📦 İki Versiya — Bir Depo

| Xüsusiyyət | CAA Downloader Lite *(Açıq Mənbə · MIT)* | CAA Downloader Full *(Yerli Qorumalı · Pulsuz)* |
| :--- | :---: | :---: |
| Çoxbağlantılı HTTP/2 Mühərriki & Ağıllı Davam Etmə | ✅ | ✅ |
| Açıq Mənbəli Brauzer Əlavəsi, Toplu Tutma & Canlı Popup | ✅ | ✅ |
| Canlı Sürət Limiti & Proksi (`HTTP` / `HTTPS` / `SOCKS5`) | ✅ | ✅ |
| Windows 11 Tapşırıq Çubuğu & İnteraktiv Bildirişlər | ✅ | ✅ |
| 4 Dil (`Azərbaycan`, `English`, `فارسی RTL`, `Türkçe`) | ✅ | ✅ |
| Görünüşlər & Temalar | 2 Tema (*Frosted Daylight*, *Modern Carbon*) | **5 Görünüş × 17 Tema (85 kombinasiya) + Auto-Theme + 4 Vurğu** |
| **Snail Mode** (Bir Kliklə Sürət Azaltma) | ❌ | ✅ |
| **+1200 Media Saytı** (Kəsim, SponsorBlock, Bölmə, Altyazı, Önbaxış) | ❌ | ✅ |
| **+200 Şəkil Qalereyası & Musiqi Pleylistləri** | ❌ | ✅ |
| Çoxlu Növbə, Gecə Planlayıcısı & Avtomatik Güc Əməliyyatları | Tək `Main Queue` | ✅ |
| Avtomatik Arxiv Çıxarma (`.zip`/`.7z`/`.rar`/`.tar.*`) & Avtomatik Hash | ❌ | ✅ |
| Mənbə Kodu | **Açıq Mənbə ([`lite/`](lite/))** | Yerli Qorumalı İkili Buraxılış |

---

## 🚀 Quraşdırma

### Windows 10 / 11 (64-bit) — Hazır (`v2.3.0`)
**[GitHub Releases (`v2.3.0`)](https://github.com/CAA-Family/CAA-Downloader/releases/tag/v2.3.0)** səhifəsindən yükləyin:
- **Quraşdırıcı (Tövsiyə olunur):** `CAA_Downloader_v2.3.0_Windows_Setup.exe` (`89.9 MB`)
- **Portativ (Portable):** `CAA_Downloader_v2.3.0_Windows_Portable.zip` (`117.1 MB`)
- **Brauzer Əlavəsi:** `CAA_Browser_Extension_v2.3.0.zip` + bütövlük yoxlaması üçün `SHA256SUMS.txt`

### Linux (x64) & macOS (Apple Silicon) — *Tezliklə (Coming Soon)*
- Yerli Linux (`.tar.gz`) və macOS (`.dmg`) paketləri tezliklə `v2.3.0` buraxılışına əlavə olunacaq.
- Açıq mənbəli **Lite Versiyasını** indi mənbədən işə sala bilərsiniz:
```bash
git clone https://github.com/CAA-Family/CAA-Downloader.git
cd CAA-Downloader/lite
pip install -r requirements.txt
python "CAA Downloader Lite.py"
```

---

## 🔗 Rəsmi Keçidlər və Əlaqə

| Mənbə | Ünvan |
|---|---|
| 📢 **Əsas Telegram Kanalı** | [@CAA_Family](https://t.me/CAA_Family) |
| 👤 **Tərtibatçı və Dəstək** | [@CAA_Light](https://t.me/CAA_Light) |
| 💼 **Portfel və CV** | [moein-light.cv](https://moein-light.cv) |
| 🌐 **Bütün Rəsmi Ünvanlarımız** | [tg.moein-light.cv](https://tg.moein-light.cv) |

---

<div align="center">
<sub>Zəhmət olmasa hər saytın istifadə şərtlərinə hörmət edin və yalnız hüququnuz olan məzmunu yükləyin.</sub>
</div>
