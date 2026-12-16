<div align="center">

[English](README.md) · [فارسی](README.fa.md) · **Türkçe** · [Azərbaycan](README.az.md)

# CAA Downloader

**Windows için hızlı, modern ve çoklu bağlantılı indirme yöneticisi — Açık Kaynak Lite Sürümü (MIT) ve gelişmiş Kapalı Kaynak Tam Sürüm (Ücretsiz).**

[![Platform](https://img.shields.io/badge/Platform-Windows%2010%20%2F%2011%20(64--bit)-0D9488?style=for-the-badge)](https://github.com/CAA-Family/CAA-Downloader/releases)
[![Release](https://img.shields.io/github/v/release/CAA-Family/CAA-Downloader?style=for-the-badge&color=2563EB&label=Release)](https://github.com/CAA-Family/CAA-Downloader/releases)
[![Lite License](https://img.shields.io/badge/Lite%20Edition-Open%20Source%20(MIT)-10B981?style=for-the-badge)](lite/)
[![Full Edition](https://img.shields.io/badge/Full%20Edition-Closed%20Source%20(Free)-6366F1?style=for-the-badge)](https://github.com/CAA-Family/CAA-Downloader/releases/latest)
[![Telegram](https://img.shields.io/badge/Telegram-@CAA__Family-26A5E4?style=for-the-badge&logo=telegram&logoColor=white)](https://t.me/CAA_Family)

[⬇️ Son Sürümü İndir](https://github.com/CAA-Family/CAA-Downloader/releases/latest) · [📂 Açık Kaynak Lite Kodu](lite/) · [📢 Telegram Kanalı](https://t.me/CAA_Family) · [👤 Geliştiriciyle İletişim](https://t.me/CAA_Light) · [🌐 Tüm Bağlantılar](https://tg.moein-light.cv)

</div>

---

## 📦 Tek Depoda İki Sürüm (Açık Kaynak & Kapalı Kaynak)

> - **CAA Downloader Lite (Açık Kaynak — MIT Lisansı):** Çoklu bağlantılı HTTP/HTTPS motoru, SQLite depolama, 2 modern tema ve **%100 açık kaynak tarayıcı eklentisi** dahil tüm kaynak kodu bu deponun [`lite/`](lite/) klasöründe herkese açıktır.
> - **CAA Downloader Full (Kapalı Kaynak — Ücretsiz Kurulum Sürümü):** [Releases](https://github.com/CAA-Family/CAA-Downloader/releases) sayfasında `CAA_Downloader_Full_Setup.exe` olarak sunulur — +1.200 çevrimiçi medya sitesi, Pinterest ve +200 görsel galerisi, kapak ve ID3 etiketli Spotify parçaları/çalma listeleri, 10 tema + Windows Otomatik Tema, çoklu kuyruk zamanlayıcı, otomatik arşiv çıkarma, Site Toplayıcı ve doğrudan medya entegrasyonlarını içerir.

| Özellik | CAA Downloader Lite *(Açık Kaynak · MIT)* | CAA Downloader Full *(Kapalı Kaynak · Ücretsiz)* |
| :--- | :---: | :---: |
| Çoklu Bağlantılı HTTP/HTTPS Motoru & Akıllı Devam Etme | ✅ | ✅ |
| Açık Kaynak Tarayıcı Eklentisi & Otomatik Başlatma | ✅ | ✅ |
| Canlı Hız Sınırlayıcı & Proxy (`HTTP` / `HTTPS` / `SOCKS5`) | ✅ | ✅ |
| 4 Dil (`Türkçe`, `English`, `فارسی RTL`, `Azərbaycan`) | ✅ | ✅ |
| Arayüz Temaları | 2 Tema (*Frosted Daylight*, *Modern Carbon*) | **10 Tema + Otomatik Windows Teması + 4 Vurgu Rengi** |
| **+1.200 Çevrimiçi Medya Sitesi** (Kalite, Altyazı & Oynatma Listesi) | ❌ | ✅ |
| **Pinterest & +200 Görsel Galerisi** (Orijinal Kalite, Panolar & Karusel) | ❌ | ✅ |
| **Spotify Parça, Albüm & Çalma Listesi** (`MP3 320kbps` / `M4A` + Etiket & Kapak) | ❌ | ✅ |
| Doğrudan Filimo & Namava Entegrasyonu + Otomatik Birleştirme | ❌ | ✅ |
| Çoklu Kuyruk, Gece Zamanlayıcısı & Otomatik Kapatma | Tek `Main Queue` | ✅ |
| Toplu İndirme (`[01..24]`), `.txt`/`.ef2` & Kategori Klasörleri | ❌ | ✅ |
| Parola Listeli Otomatik Arşiv Çıkarma & Hash Doğrulama | ❌ | ✅ |
| Site Toplayıcı, Şifreli Site Girişleri & Yüzen Bırakma Hedefi | ❌ | ✅ |
| Kaynak Kodu | **Açık Kaynak ([`lite/`](lite/))** | Kapalı Kaynak (Windows Kurulum) |
| Windows Kurulum Dosyası | `CAA_Downloader_Lite_Setup.exe` (~40 MB) | `CAA_Downloader_Full_Setup.exe` (~100 MB) |

---

## 🚀 Kurulum

### Seçenek 1: Hazır Windows Kurulum Paketi *(Önerilen)*
1. **[Releases](https://github.com/CAA-Family/CAA-Downloader/releases)** sayfasından tercih ettiğiniz sürümü indirin:
   - **`CAA_Downloader_Full_Setup.exe`** *(Tam Sürüm — Kapalı Kaynak, Ücretsiz)* veya
   - **`CAA_Downloader_Lite_Setup.exe`** *(Hafif Sürüm — Açık Kaynak, MIT)*.
2. Kurulumu çalıştırın ve dilinizi (*Türkçe, English, فارسی, Azərbaycan*) seçin.
3. *(İsteğe bağlı — Tarayıcı Eklentisi)* Programda **Ayarlar → Proxy ve Ağ → Eklenti Klasörünü Aç** bölümünü açıp tarayıcınıza (*Geliştirici Modu → Paketsiz Öğe Yükle*) yükleyin.

### Seçenek 2: Açık Kaynak Lite Sürümünü Kaynaktan Çalıştırma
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
