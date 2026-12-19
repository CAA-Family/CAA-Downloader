<div align="center">

[English](README.md) · **فارسی** · [Türkçe](README.tr.md) · [Azərbaycan](README.az.md)

# CAA Downloader

**دانلودمنیجر مدرن، سریع و چنداتصالی — در دو نسخهٔ اوپن‌سورس لایت (MIT) و نسخهٔ کامل محافظت‌شده (رایگان).**

[![Platform](https://img.shields.io/badge/Windows-Available%20(v2.3.0)-0D9488?style=for-the-badge)](https://github.com/CAA-Family/CAA-Downloader/releases/tag/v2.3.0)
[![Linux & macOS](https://img.shields.io/badge/Linux%20%26%20macOS-Coming%20Soon-64748B?style=for-the-badge)](https://github.com/CAA-Family/CAA-Downloader/releases)
[![Lite License](https://img.shields.io/badge/Lite%20Edition-Open%20Source%20(MIT)-10B981?style=for-the-badge)](lite/)
[![Full Edition](https://img.shields.io/badge/Full%20Edition-Native%20Protected%20(Free)-6366F1?style=for-the-badge)](https://github.com/CAA-Family/CAA-Downloader/releases/latest)
[![Telegram](https://img.shields.io/badge/Telegram-@CAA__Family-26A5E4?style=for-the-badge&logo=telegram&logoColor=white)](https://t.me/CAA_Family)

[⬇️ دانلود نسخه v2.3.0](https://github.com/CAA-Family/CAA-Downloader/releases/latest) · [📋 تغییرات نسخه](CHANGELOG.md) · [📂 سورس نسخهٔ لایت](lite/) · [📢 کانال تلگرام](https://t.me/CAA_Family) · [👤 ارتباط با توسعه‌دهنده](https://t.me/CAA_Light) · [🌐 کل آدرس‌های ما](https://tg.moein-light.cv)

</div>

---

<div dir="rtl">

## ✨ تازه‌های نسخهٔ `v2.3.0`

- **موتور پوسته (۵ پوستهٔ ساختاری × ۱۷ تم رنگی = ۸۵ ترکیب زنده):** تغییر زندهٔ ساختار رابط کاربری (*CAA Modern*، *Classic Manager*، *Pixel Material*، *Minimal Flow* و *Cyberpunk HUD*) و تم رنگی بدون قطع دانلود فعال — همراه با **حالت حلزونی (Snail Mode)** و پشتیبانی کامل ۴ زبانه (فارسی RTL، انگلیسی، ترکی، آذربایجانی).
- **۶۷٪ ویجت کمتر و استارتاپ بسیار سریع:** بازطراحی با **Lazy Imports** (ایمپورت سرد حدود ۲۲ میلی‌ثانیه) و **Lazy Skin Mounting** (ساخت تنها درخت ویجت پوستهٔ فعال بدون نشت حافظه).
- **حس بومی ویندوز ۱۱:** نوار پیشرفت تجمیعی روی آیکون Taskbar (وضعیت‌های فعال، متوقف و خطا) + اعلانات تعاملی Windows Toast با دکمه‌های **باز کردن فایل** و **نمایش در پوشه**.
- **امنیت و موتور شبکهٔ ارتقایافته:** رمزنگاری اسرار روی دیسک (رمز عبور پروکسی، توکن RPC و کوکی‌های نشست)، جداسازی تردهای SQLite WAL، پشتیبانی **HTTP/2** (`h2`)، محدودکنندهٔ سراسری اتصال به ازای هر دامنه، Retry هوشمند (Exponential Backoff + Jitter + `Retry-After`) و رفع کامل باگ ماندن روی `Queued`.
- **ارتقای پنجرهٔ انتخاب کیفیت و افزونهٔ مرورگر:** برش زمانی ویدیو (Clip Trimming)، پشتیبانی SponsorBlock، انتخاب فرمت `MP4`/`MKV`، چپترها و پیش‌نمایش بندانگشتی (Thumbnail) + **مینی‌داشبورد زنده در Popup افزونه**، دانلود گروهی لینک‌های انتخاب‌شده یا کل صفحه و کلید اجباری `Ctrl` در کنار بایپس `Alt`.
- **تایید خودکار هش و استخراج `.tar.*`:** پشتیبانی `SHA-512` و `CRC32` (در کنار `MD5`/`SHA-1`/`SHA-256`) با تشخیص خودکار از کلیپ‌بورد و هدر `Digest` سرور، و استخراج خودکار `.zip`، `.7z`، `.rar`، `.tar.gz`، `.tgz`، `.tar.xz` و `.tar.bz2` بدون تایم‌اوت ثابت.

---

## 📦 دو نسخه در یک مخزن (اوپن‌سورس و کلوزسورس)

> - **نسخهٔ لایت — CAA Downloader Lite (اوپن‌سورس با مجوز MIT):** کل سورس‌کد در پوشهٔ [`lite/`](lite/) همین مخزن منتشر شده و شامل موتور چنداتصالی HTTP/2، دیتابیس SQLite، نوار پیشرفت Taskbar، ۲ تم مدرن و **افزونهٔ مرورگر ۱۰۰٪ اوپن‌سورس** است.
> - **نسخهٔ کامل — CAA Downloader Full (باینری محافظت‌شده — رایگان):** در صفحهٔ [Releases](https://github.com/CAA-Family/CAA-Downloader/releases) به‌صورت نصاب (`CAA_Downloader_v2.3.0_Windows_Setup.exe`) و نسخهٔ پرتابل (`CAA_Downloader_v2.3.0_Windows_Portable.zip`) عرضه می‌شود (**نسخه‌های بومی لینوکس و مک به‌زودی اضافه می‌شوند**).

| قابلیت | نسخهٔ لایت *(Open Source · MIT)* | نسخهٔ کامل *(محافظت‌شده · رایگان)* |
| :--- | :---: | :---: |
| موتور چنداتصالی HTTP/2، ادامهٔ هوشمند و به‌روزرسانی لینک | ✅ | ✅ |
| افزونهٔ مرورگر اوپن‌سورس، دانلود گروهی صفحه و Popup زنده | ✅ | ✅ |
| محدودکنندهٔ سرعت زنده و پروکسی (`HTTP` / `HTTPS` / `SOCKS5`) | ✅ | ✅ |
| نوار پیشرفت Taskbar و اعلانات تعاملی ویندوز ۱۱ | ✅ | ✅ |
| ۴ زبان (`فارسی RTL`، `English`، `Türkçe`، `Azərbaycan`) | ✅ | ✅ |
| پوسته‌ها و تم‌های رابط کاربری | ۲ تم (*Frosted Daylight*، *Modern Carbon*) | **۵ پوستهٔ ساختاری × ۱۷ تم رنگی (۸۵ ترکیب) + Auto-Theme + ۴ Accent** |
| **حالت حلزونی (Snail Mode)** (کاهش سرعت تک‌کلیک) | ❌ | ✅ |
| **+۱۲۰۰ سایت ویدیو و صوت** (برش ویدیو، SponsorBlock، چپتر، زیرنویس و پیش‌نمایش) | ❌ | ✅ |
| **+۲۰۰ گالری عکس و بورد** (کیفیت اصلی و کاروسل) | ❌ | ✅ |
| **دانلود موسیقی و پلی‌لیست** (`MP3 320kbps` / `M4A` + تگ و کاور) | ❌ | ✅ |
| یکپارچه‌سازی مستقیم رسانه و ادغام خودکار | ❌ | ✅ |
| صف‌های چندگانه، زمان‌بند شبانه (با Catch-up) و خاموشی خودکار | تک‌صف (`Main Queue`) | ✅ |
| دانلود دسته‌ای (`[01..24]`)، ایمپورت `.txt`/`.ef2` و پوشه‌بندی هر دسته | ❌ | ✅ |
| استخراج خودکار آرشیو (`.zip`/`.7z`/`.rar`/`.tar.*`) و تایید خودکار هش | ❌ | ✅ |
| استخراجگر سایت، ورود رمزنگاری‌شده و پنجرهٔ شناور | ❌ | ✅ |

---

## 🚀 راهنمای نصب و اجرا

### ویندوز ۱۰ و ۱۱ (۶۴ بیتی) — آمادهٔ دانلود (`v2.3.0`)
فایل‌ها را از صفحهٔ **[GitHub Releases (`v2.3.0`)](https://github.com/CAA-Family/CAA-Downloader/releases/tag/v2.3.0)** دریافت کنید:
- **نصاب ویندوز (پیشنهادی):** `CAA_Downloader_v2.3.0_Windows_Setup.exe` (`89.9 MB`) — نصب بدون نیاز به دسترسی ادمین (Per-User) یا سراسری، با ۴ زبان و اتصال خودکار به مرورگرها.
- **نسخهٔ پرتابل (بدون نصب):** `CAA_Downloader_v2.3.0_Windows_Portable.zip` (`117.1 MB`) — استخراج و اجرا (`portable.flag` تنظیمات را در پوشهٔ `./data` نگه می‌دارد).
- **افزونهٔ مرورگر:** `CAA_Browser_Extension_v2.3.0.zip` — قابل نصب در Chrome، Edge، Brave، Opera، Vivaldi و Firefox؛ سپس در **تنظیمات ← پروکسی و شبکه** گزینهٔ اتصال خودکار مرورگر را فعال کنید.
- **بررسی اصالت فایل (`SHA256SUMS.txt`):**
  ```powershell
  Get-FileHash .\CAA_Downloader_v2.3.0_Windows_Setup.exe -Algorithm SHA256
  ```

### لینوکس (`x64`) و مک (`Apple Silicon`) — *به‌زودی (Coming Soon)*
- بسته‌های بومی محافظت‌شدهٔ لینوکس (`.tar.gz`) و مک (`.dmg`) آماده شده‌اند و به‌زودی به همین ریلیز `v2.3.0` اضافه می‌شوند.
- تا آن زمان می‌توانید نسخهٔ اوپن‌سورس **لایت (`lite/`)** را مستقیم از سورس روی ویندوز، لینوکس و مک اجرا کنید:

```bash
git clone https://github.com/CAA-Family/CAA-Downloader.git
cd CAA-Downloader/lite
pip install -r requirements.txt
python "CAA Downloader Lite.py"
```

---

## 🔗 ارتباط با ما و آدرس‌های رسمی

| عنوان | آدرس |
|---|---|
| 📢 **کانال اصلی تلگرام** | [@CAA_Family](https://t.me/CAA_Family) |
| 👤 **ارتباط با توسعه‌دهنده و پشتیبانی** | [@CAA_Light](https://t.me/CAA_Light) |
| 💼 **رزومه و نمونه‌کارها** | [moein-light.cv](https://moein-light.cv) |
| 🌐 **کل آدرس‌ها و لینک‌های ما** | [tg.moein-light.cv](https://tg.moein-light.cv) |

</div>

---

<div align="center">
<sub>لطفاً قوانین هر وب‌سایت را رعایت کنید و تنها محتوایی را دانلود نمایید که مالک آن هستید یا مجوز دسترسی به آن را دارید.</sub>
</div>
