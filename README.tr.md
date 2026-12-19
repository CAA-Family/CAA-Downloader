<div align="center">

[English](README.md) · [فارسی](README.fa.md) · **Türkçe** · [Azərbaycan](README.az.md)

# CAA Downloader

**Hızlı, modern ve çoklu bağlantılı indirme yöneticisi — Açık Kaynak Lite Sürümü (MIT) ve gelişmiş Yerel Korumalı Tam Sürüm (Ücretsiz).**

[![Platform](https://img.shields.io/badge/Windows-Available%20(v2.3.0)-0D9488?style=for-the-badge)](https://github.com/CAA-Family/CAA-Downloader/releases/tag/v2.3.0)
[![Linux & macOS](https://img.shields.io/badge/Linux%20%26%20macOS-Coming%20Soon-64748B?style=for-the-badge)](https://github.com/CAA-Family/CAA-Downloader/releases)
[![Lite License](https://img.shields.io/badge/Lite%20Edition-Open%20Source%20(MIT)-10B981?style=for-the-badge)](lite/)
[![Full Edition](https://img.shields.io/badge/Full%20Edition-Native%20Protected%20(Free)-6366F1?style=for-the-badge)](https://github.com/CAA-Family/CAA-Downloader/releases/latest)
[![Telegram](https://img.shields.io/badge/Telegram-@CAA__Family-26A5E4?style=for-the-badge&logo=telegram&logoColor=white)](https://t.me/CAA_Family)

[⬇️ v2.3.0 İndir](https://github.com/CAA-Family/CAA-Downloader/releases/latest) · [📋 Değişiklik Günlüğü](CHANGELOG.md) · [📂 Açık Kaynak Lite Kodu](lite/) · [📢 Telegram Kanalı](https://t.me/CAA_Family) · [👤 Geliştirici](https://t.me/CAA_Light) · [🌐 Tüm Bağlantılar](https://tg.moein-light.cv)

</div>

---

## ✨ `v2.3.0` Yenilikleri

- **Görünüm Motoru (5 Yapısal Görünüm × 17 Renk Teması = 85 Canlı Kombinasyon):** İndirmeleri kesmeden düzeni (*CAA Modern*, *Classic Manager*, *Pixel Material*, *Minimal Flow*, *Cyberpunk HUD*) ve temayı anında değiştirin — tek tıkla **Snail Mode** ve 4 dil (RTL dahil).
- **%67 Daha Az Arayüz Bileşeni & Hızlı Başlatma:** **Lazy Imports** ve **Lazy Skin Mounting** mimarisiyle çok daha düşük RAM kullanımı ve hızlı açılış.
- **Yerel Windows 11 Deneyimi:** Görev çubuğu ilerleme göstergesi (`ITaskbarList3`) ve etkileşimli Windows bildirimleri (**Dosyayı Aç** / **Klasörde Göster**).
- **HTTP/2 Motoru & Güçlendirilmiş Güvenlik:** `HTTP/2` çoklama (`h2`), alan adı başına bağlantı dengeleyici, OS tabanlı şifreli gizli veri kasası ve izole SQLite WAL depolama.
- **Gelişmiş Medya Seçici & Tarayıcı Eklentisi:** Video kırpma, SponsorBlock, `MP4`/`MKV`, bölüm gömme/ayırma, canlı **Popup Kontrol Paneli**, toplu sayfa bağlantısı yakalama ve `Ctrl` zorunlu yakalama.
- **Otomatik Hash Doğrulama & `.tar.*` Çıkarma:** `MD5`/`SHA-1`/`SHA-256`/`SHA-512`/`CRC32` + HTTP `Digest` doğrulaması ve `.zip`, `.7z`, `.rar`, `.tar.gz`, `.tgz`, `.tar.xz`, `.tar.bz2` desteği.

---

## 📦 İki Sürüm — Tek Depo

| Özellik | CAA Downloader Lite *(Açık Kaynak · MIT)* | CAA Downloader Full *(Yerel Korumalı · Ücretsiz)* |
| :--- | :---: | :---: |
| Çoklu Bağlantılı HTTP/2 Motoru & Akıllı Devam Etme | ✅ | ✅ |
| Açık Kaynak Tarayıcı Eklentisi, Toplu Yakalama & Canlı Popup | ✅ | ✅ |
| Canlı Hız Sınırlayıcı & Proxy (`HTTP` / `HTTPS` / `SOCKS5`) | ✅ | ✅ |
| Windows 11 Görev Çubuğu İlerlemesi & Etkileşimli Bildirimler | ✅ | ✅ |
| 4 Dil (`Türkçe`, `English`, `فارسی RTL`, `Azərbaycan`) | ✅ | ✅ |
| Görünümler & Temalar | 2 Tema (*Frosted Daylight*, *Modern Carbon*) | **5 Görünüm × 17 Tema (85 kombinasyon) + Auto-Theme + 4 Vurgu** |
| **Snail Mode** (Tek Tıkla Hız Kısma) | ❌ | ✅ |
| **+1.200 Medya Sitesi** (Kırpma, SponsorBlock, Bölüm, Altyazı, Önizleme) | ❌ | ✅ |
| **+200 Görsel Galerisi & Müzik Çalma Listeleri** | ❌ | ✅ |
| Çoklu Kuyruk, Gece Zamanlayıcısı & Otomatik Güç Eylemleri | Tek `Main Queue` | ✅ |
| Otomatik Arşiv Çıkarma (`.zip`/`.7z`/`.rar`/`.tar.*`) & Otomatik Hash | ❌ | ✅ |
| Kaynak Kodu | **Açık Kaynak ([`lite/`](lite/))** | Yerel Korumalı İkili Dağıtım |

---

## 🚀 Kurulum

### Windows 10 / 11 (64-bit) — Hazır (`v2.3.0`)
**[GitHub Releases (`v2.3.0`)](https://github.com/CAA-Family/CAA-Downloader/releases/tag/v2.3.0)** sayfasından indirin:
- **Kurulum (Önerilen):** `CAA_Downloader_v2.3.0_Windows_Setup.exe` (`89.9 MB`)
- **Taşınabilir (Portable):** `CAA_Downloader_v2.3.0_Windows_Portable.zip` (`117.1 MB`)
- **Tarayıcı Eklentisi:** `CAA_Browser_Extension_v2.3.0.zip` + bütünlük doğrulaması için `SHA256SUMS.txt`

### Linux (x64) & macOS (Apple Silicon) — *Çok Yakında (Coming Soon)*
- Yerel Linux (`.tar.gz`) ve macOS (`.dmg`) paketleri yakında `v2.3.0` sürümüne eklenecektir.
- Açık kaynak **Lite Sürümünü** şimdi kaynaktan çalıştırabilirsiniz:
```bash
git clone https://github.com/CAA-Family/CAA-Downloader.git
cd CAA-Downloader/lite
pip install -r requirements.txt
python "CAA Downloader Lite.py"
```

---

## 🔗 Resmi Bağlantılar ve İletişim

| Bağlantı | Adres |
|---|---|
| 📢 **Ana Telegram Kanalı** | [@CAA_Family](https://t.me/CAA_Family) |
| 👤 **Geliştirici ve Destek** | [@CAA_Light](https://t.me/CAA_Light) |
| 💼 **Portföy ve Özgeçmiş** | [moein-light.cv](https://moein-light.cv) |
| 🌐 **Tüm Resmi Adreslerimiz** | [tg.moein-light.cv](https://tg.moein-light.cv) |

---

<div align="center">
<sub>Lütfen her web sitesinin kullanım koşullarına uyun ve yalnızca erişim hakkınız olan içerikleri indirin.</sub>
</div>
