<div align="center">

[English](README.md) · **فارسی** · [Türkçe](README.tr.md) · [Azərbaycan](README.az.md)

# CAA Downloader

**دانلودمنیجر مدرن، سریع و چنداتصالی — در دو نسخهٔ اوپن‌سورس لایت (MIT) و نسخهٔ کامل محافظت‌شده (رایگان).**

[![Platform](https://img.shields.io/badge/Windows-Available%20(v2.6.2)-0D9488?style=for-the-badge)](https://github.com/CAA-Family/CAA-Downloader/releases/tag/v2.6.2)
[![Linux & macOS](https://img.shields.io/badge/Linux%20%26%20macOS-Available%20(v2.6.0)-0D9488?style=for-the-badge)](https://github.com/CAA-Family/CAA-Downloader/releases/tag/v2.6.0)
[![Lite License](https://img.shields.io/badge/Lite%20Edition-Open%20Source%20(MIT)-10B981?style=for-the-badge)](lite/)
[![Full Edition](https://img.shields.io/badge/Full%20Edition-Native%20Protected%20(Free)-6366F1?style=for-the-badge)](https://github.com/CAA-Family/CAA-Downloader/releases/latest)
[![Telegram](https://img.shields.io/badge/Telegram-@CAA__Family-26A5E4?style=for-the-badge&logo=telegram&logoColor=white)](https://t.me/CAA_Family)

[⬇️ دانلود نسخه v2.6.2](https://github.com/CAA-Family/CAA-Downloader/releases/latest) · [📋 تغییرات نسخه](CHANGELOG.md) · [📂 سورس نسخهٔ لایت](lite/) · [📢 کانال تلگرام](https://t.me/CAA_Family) · [👤 ارتباط با توسعه‌دهنده](https://t.me/CAA_Light) · [🌐 کل آدرس‌های ما](https://tg.moein-light.cv)

</div>

---

<div dir="rtl">

## ✨ تازه‌های نسخهٔ `v2.6.2`

نسخهٔ اصلاحی برای نسخهٔ کامل ویندوز:

- **نامی که برای فایل تایپ می‌کنید حفظ می‌شود** و نام سرور جای آن را نمی‌گیرد.
- **دکمه‌های فقط‌صدا کار می‌کنند** (MP3، M4A، OPUS).
- **دانلود فیلیمو** بعد از انتخاب صدا و زیرنویس شروع می‌شود.
- **فیلدهای پروکسی** در تنظیمات با حالت انتخاب‌شده هماهنگ می‌شوند و چک‌سام تایپ‌شده در نظر گرفته می‌شود.

### از نسخهٔ `v2.6.1`

- **یوتیوب بدون نیاز به خواندن کوکی مرورگر کار می‌کند؛** در صورت لزوم افزونهٔ مرورگر کوکی را تحویل می‌دهد.
- **لغو دانلود واقعاً آن را متوقف می‌کند** و تعداد اعلان‌های خطا محدود شده است.
- **دکمهٔ ضربدر برنامه را کنار ساعت نگه می‌دارد** و لینک‌های مرورگر فقط پنجرهٔ کوچک خودشان را باز می‌کنند.
- **انتخاب صدا و زیرنویس** پیش از دانلود از سایت‌های پخش پشتیبانی‌شده.
- **رفع کرش‌ها** بعد از به‌روزرسانی، استخراج، تبدیل و بررسی فایل.

### از نسخهٔ `v2.6`

- **کنترل سرعت و حجم:** سرعت بر اساس ساعت روز، سقف حجم ساعتی، روزانه یا ماهانه، تنظیمات جدا برای هر سایت و آمار محلی.
- **دانلودهای پایدارتر:** صبر کردن تا برگشتن شبکه، وصل شدن دوبارهٔ دانلود گیرکرده، خطاهای خوانا و قاطی نشدن نسخهٔ قدیم و جدید فایل.
- **انتخاب قبل از دانلود:** انتخاب لینک‌های صفحه، دیدن محتوای فایل ZIP و جست‌وجو با فیلتر، مثل `status:error size:>1gb`.
- **پروژه‌های Site Grabber:** الگوی آدرس، محدودیت حجم، ورود ذخیره‌شده و همگام‌سازی دوره‌ای فایل‌های تازه یا تغییرکرده.
- **بعد از دانلود:** آرشیو چندبخشی، تبدیل به MP4 / MKV / MP3 / M4A، برچسب، تغییر نام و جابه‌جایی، و بازگرداندن مورد حذف‌شده.
- **برای همه:** کار با کیبورد و صفحه‌خوان، رنگ‌های خواناتر، حالت کنتراست بالا، تم دلخواه و خط فرمان.
- **رفع باگ‌های زیاد،** از جمله اینکه کوکی و رمز بعد از ریدایرکت به هاست دیگر فرستاده نمی‌شود. فهرست کامل در [تغییرات نسخه](CHANGELOG.md) است؛ همهٔ قابلیت‌ها در لایت نیستند.

---

## 📦 دو نسخه در یک مخزن (اوپن‌سورس و کلوزسورس)

> - **نسخهٔ لایت — CAA Downloader Lite (اوپن‌سورس با مجوز MIT):** کل سورس‌کد در پوشهٔ [`lite/`](lite/) همین مخزن منتشر شده و شامل موتور چنداتصالی HTTP/2، دیتابیس SQLite، نوار پیشرفت Taskbar، ۲ تم مدرن و **افزونهٔ مرورگر ۱۰۰٪ اوپن‌سورس** است.
> - **نسخهٔ کامل — CAA Downloader Full (باینری محافظت‌شده — رایگان):** در صفحهٔ [Releases](https://github.com/CAA-Family/CAA-Downloader/releases) به‌صورت نصاب (`CAA_Downloader_v2.6.2_Windows_Setup.exe`) و نسخهٔ پرتابل (`CAA_Downloader_v2.6.2_Windows_Portable.zip`) عرضه می‌شود و بسته‌های لینوکس و مک در نسخهٔ [`v2.6.0`](https://github.com/CAA-Family/CAA-Downloader/releases/tag/v2.6.0) هستند.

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

### ویندوز ۱۰ و ۱۱ (۶۴ بیتی) — آمادهٔ دانلود (`v2.6.2`)
فایل‌ها را از صفحهٔ **[GitHub Releases (`v2.6.2`)](https://github.com/CAA-Family/CAA-Downloader/releases/tag/v2.6.2)** دریافت کنید:
- **نصاب ویندوز (پیشنهادی):** `CAA_Downloader_v2.6.2_Windows_Setup.exe` (`93.0 MB`) — نصب بدون نیاز به دسترسی ادمین (Per-User) یا سراسری، با ۴ زبان و اتصال خودکار به مرورگرها.
- **نسخهٔ پرتابل (بدون نصب):** `CAA_Downloader_v2.6.2_Windows_Portable.zip` (`122.7 MB`) — استخراج و اجرا (`portable.flag` تنظیمات را در پوشهٔ `./data` نگه می‌دارد).
- **نصاب نسخهٔ لایت:** `CAA_Downloader_Lite_Setup.exe` (`30.7 MB`) — نسخهٔ اوپن‌سورس.
- **افزونهٔ مرورگر:** `CAA_Browser_Extension_v2.6.2_manual.zip` (Firefox: `CAA_Browser_Extension_v2.6.2_firefox.zip`) — قابل نصب در Chrome، Edge، Brave، Opera، Vivaldi و Firefox؛ سپس در **تنظیمات ← پروکسی و شبکه** گزینهٔ اتصال خودکار مرورگر را فعال کنید.
- **بررسی اصالت فایل (`SHA256SUMS.txt`):**
  ```powershell
  Get-FileHash .\CAA_Downloader_v2.6.2_Windows_Setup.exe -Algorithm SHA256
  ```

### لینوکس (`x64`) و مک (`Apple Silicon`) — آمادهٔ دانلود (`v2.6.0`)
- **لینوکس، تک‌فایل:** `CAA_Downloader_v2.6.0_Linux_x64.AppImage` (`95.4 MB`) — با `chmod +x` قابل اجرا کنید و اجرا کنید.
- **لینوکس، آرشیو:** `CAA_Downloader_v2.6.0_Linux_x64.tar.gz` (`102.5 MB`) — استخراج و اجرای `./"CAA Downloader"`؛ اسکریپت `./install-desktop.sh` میانبر منو می‌سازد. روی اوبونتوی جدید ساخته شده و ممکن است روی توزیع‌های قدیمی اجرا نشود.
- **مک ۱۲ به بالا (Apple Silicon):** `CAA_Downloader_v2.6.0_macOS_arm64.dmg` (`66.0 MB`) — برنامه را به **Applications** بکشید. برنامه تأیید اپل (notarization) ندارد، پس قبل از اولین اجرا یک بار این دستور را بزنید:
```bash
xattr -cr "/Applications/CAA Downloader.app"
```
- برای ادغام ویدیو و صدا FFmpeg را نصب کنید (`sudo apt install ffmpeg` یا `brew install ffmpeg`).
- نسخهٔ اوپن‌سورس **لایت (`lite/`)** را می‌توانید مستقیم از سورس روی ویندوز، لینوکس و مک اجرا کنید:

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
