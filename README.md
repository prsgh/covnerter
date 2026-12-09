# md2farsi — تبدیل مارک‌داون به Word فارسی

ابزاری که یک فایل Markdown را به `.docx` فارسیِ **از نظر ساختار، جهت متن، فونت و استایل درست** تبدیل می‌کند: همهٔ پاراگراف‌ها راست‌به‌چپ، فونت وزیرمتن درون فایل جاسازی‌شده، تیترها و فهرست بومی Word، جدول راست‌به‌چپ و بولت سمت راست.

> مقصد اصلی **Word دسکتاپ ویندوز** است. LibreOffice و Google Docs ممکن است فونت جاسازی‌شده را نادیده بگیرند و نسخهٔ نصب‌شدهٔ فونت را نشان دهند.

## نصب

```bash
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -e .
```

یا بدون فعال‌سازی venv، از لانچر ویندوز استفاده کنید:

```cmd
md2farsi.cmd --version
```

بررسی محیط:

```cmd
md2farsi.cmd fonts fetch
```

فونت‌ها یک‌بار در `assets/fonts/` ذخیره می‌شوند؛ بعد از آن ابزار کامل آفلاین کار می‌کند.

## استفاده

```cmd
md2farsi.cmd convert doc.md -o doc.docx
md2farsi.cmd convert doc.md --profile academic --toc --cover --verify
md2farsi.cmd convert .\docs\*.md --outdir converted --report report.txt
md2farsi.cmd convert doc.md --open --pdf
```

گزینه‌ها:

| گزینه | کار |
| --- | --- |
| `--profile academic` | پروفایل استایل (default / academic / report یا مسیر `.toml`) |
| `--reference-docx my.docx` | استایل سند خودتان؛ ابزار RTL را روی آن تضمین می‌کند |
| `--digits persian\|latn` | ارقام فارسی یا لاتین |
| `--zwnj off\|safe\|full` | سطح افزودن نیم‌فاصله |
| `--no-embed-fonts` | جاسازی نکردن فونت |
| `--cover` / `--toc` | صفحهٔ عنوان و فهرست مطالب بومی Word |
| `--pdf` | ساخت PDF با Word (نیازمند Word نصب‌شده) |
| `--report -` | چاپ گزارش پاک‌سازی و هشدارها |
| `--verify` | اعتبارسنجی ساختاری خروجی |

## رابط وب محلی

```cmd
md2farsi.cmd gui
```

روی `127.0.0.1:8765` (فقط loopback) بالا می‌آید: کشیدن‌و‌رها‌کردن فایل، چسباندن متن، انتخاب پروفایل، پیش‌نمایش زندهٔ RTL و دانلود `.docx` همراه گزارش.

## پروفایل‌ها

```cmd
md2farsi.cmd profiles list
md2farsi.cmd profiles init-profile my.toml
md2farsi.cmd convert doc.md --profile my.toml
```

کلیدهای اصلی پروفایل: `page` (سایز/حاشیه)، `fonts` (فارسی/لاتین/مونو/اندازه/فاصلهٔ خط)، `fonts.styles`، `fonts.embed.enabled`، `paragraph` (تراز، فاصله، تورفتگی خط اول)، `numerals.digits`، `normalize` (نیم‌فاصله/ارقام/گیومه)، `headings.h1..h6`، `cover.enabled`، `toc.enabled`، `table`.

### فونت هر استایل

فونت هر استایل را جدا در `[fonts.styles]` بگذارید. هر کلیدی که نباشد، مقدار `fonts.persian` را می‌گیرد.

```toml
[fonts.styles]
body = "Vazirmatn"    # متن، جدول پیش‌فرض
heading = "Vazirmatn" # همهٔ تیترها
h1 = "Sahel"          # فقط تیتر یک (بر heading اولویت دارد)
quote = "Vazirmatn"
table = "Shabnam"     # متن داخل جدول
caption = "Vazirmatn"
code = "Cascadia Mono"
title = "Vazirmatn"
subtitle = "Vazirmatn"
list = "Vazirmatn"
header = "Vazirmatn"
footer = "Vazirmatn"
```

نقش‌های مجاز: `body`، `title`، `subtitle`، `heading`، `h1`..`h6`، `quote`، `code`، `caption`، `table`، `list`، `header`، `footer`.
نام نادرست در این جدول خطا می‌دهد تا تایپی بی‌صدا نماند.

متن سند دیگر `w:rFonts` مستقیم ندارد؛ فونت فقط از استایل می‌آید. پس اگر در Word فونت `Heading 1` یا `Body Text` را عوض کنید، همهٔ آن متن عوض می‌شود.
فونتِ جاسازی‌شده فقط وقتی در فایل گذاشته می‌شود که سند واقعاً از وزیرمتن استفاده کند.

## چه چیزی درست انجام می‌شود

- **`w:bidi` در سطح سند و پاراگراف**، و `w:bidi` در `sectPr` (صفحهٔ راست‌به‌چپ).
- **ران‌های فارسی**: `w:rtl` + `w:lang w:bidi="fa-IR"` + `w:rFonts w:cs="Vazirmatn"`؛ ران‌های لاتین `w:rtl w:val="0"`.
- **بولد/ایتالیک فارسی** با `w:bCs` / `w:iCs` (دلیل رایج «فونت بولد نمی‌شود» در ابزارهای دیگر).
- **جدول** با `w:bidiVisual`، ردیف سرصفحهٔ تکرارشو، عرض ستون متناسب با محتوا و ترازبندی از ردیف `:`.
- **جاسازی واقعی فونت** با مبهم‌سازی OOXML (`word/fonts/fontN.odttf` + `w:embedRegular` + `w:embedTrueTypeFonts`).
- **پاک‌سازی فارسی**: `ي/ك`، ارقام، نیم‌فاصله، گیومه، نقطه‌گذاری — بدون دست‌زدن به کد، لینک و شمارهٔ نسخه.
- **ترتیب اجباری فرزندان XML** (`pPr`/`rPr`/`tblPr`/`sectPr`) تا سند هیچ‌وقت خراب نشود.
- **خروجی معین**: دو اجرای یکسان بایت‌به‌بایت یکسان است.

## اعتبارسنجی

سه لایه:

```cmd
.venv\Scripts\python.exe -m pytest
md2farsi.cmd verify doc.docx
md2farsi.cmd verify doc.docx --word
```

لایهٔ سوم خروجی را در Word باز می‌کند، `LanguageID` هر پاراگراف فارسی را می‌خواند (۱۰۶۵ = فارسی) و با `-Pdf` فایل PDF را برای بازرسی چشمی می‌سازد. جهت پاراگراف‌ها (`w:bidi`) در `verify.py` و `w:rtl` ران‌ها در همان لایهٔ ساختاری سنجیده می‌شود، چون `Range.ReadingOrder` در همهٔ نسخه‌های Word موجود نیست.

```cmd
powershell -NoProfile -ExecutionPolicy Bypass -File tools\verify_word.ps1 -Docx doc.docx -Pdf doc.pdf
```

خروجی JSON شامل تعداد پاراگراف‌ها، پاراگراف‌های فارسی با زبان اشتباه، ترازبندی‌ها و مسیر PDF است.

## عیب‌یابی

| نشانه | علت و راه‌حل |
| --- | --- |
| متن چپ‌چین دیده می‌شود | سند در LibreOffice باز شده؛ مقصد Word دسکتاپ است. |
| فونت جای دیگری عوض شده | فونت نصب نیست ولی جاسازی شده؛ در Word گزینهٔ Embed fonts فعال است. |
| «فایل در Word باز است» | فایل خروجی را ببندید یا نام دیگری با `-o` بدهید. |
| فونت دانلود نشد | شبکه قطع است؛ تبدیل ادامه می‌یابد و هشدار می‌دهد. `md2farsi fonts fetch` را بعداً اجرا کنید. |
| تصویر گمشده | مسیر تصویر نسبت به فایل `.md` حل می‌شود؛ در گزارش هشدار می‌آید. |
| فهرست خالی است | در Word روی فهرست کلیک کنید و `F9` بزنید (به‌روزرسانی فیلد). |

## محدودیت‌های v1

- پانویس Markdown به بخش «پی‌نوشت‌ها» در پایان سند تبدیل می‌شود، نه `footnotes.xml`.
- فرمول ریاضی (OMML)، یادداشت کنار صفحه، ردیابی تغییرات و تبدیل معکوس docx→md پشتیبانی نمی‌شوند.
- نصب فونت در ویندوز (`md2farsi fonts install` راهنما می‌دهد) بخشی از مسیر خودکار نیست؛ برای دیدن سند لازم هم نیست.

## ساختار پروژه

```
src/md2farsi/    cli, gui, ir, md_parse, normalize, bidi, ooxml, theme,
                 stylesheet, builder, fonts, package, verify
profiles/        default.toml, academic.toml, report.toml
tests/           تست‌های bidi، نرمال‌سازی، IR و ساختار
tools/           verify_word.ps1، export_pdf.ps1
assets/fonts/    کش فونت وزیرمتن (OFL)
```

## بدون خط فرمان: `md2farsi.exe`

یک خروجی اجرایی تک‌فایل بسازید تا دیگر لازم نباشد ترمینال باز کنید:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File tools/build-exe.ps1
# خروجی: dist\md2farsi.exe  (~13 MB)
```

| کاری که می‌کنید | نتیجه |
| --- | --- |
| دوبار کلیک روی `md2farsi.exe` | رابط وب روی `127.0.0.1:8765` باز می‌شود؛ بستن پنجره = پایان |
| کشیدن فایل `.md` روی `md2farsi.exe` | فایل `.docx` کنار همان فایل ساخته و در Word باز می‌شود |
| کشیدن چند فایل با هم | همه یکی‌یکی تبدیل می‌شوند |
| `md2farsi.exe convert …` | همان دستورهای خط فرمان v1 |

فونت وزیرمتن، پروفایل‌ها و رابط وب داخل exe بسته‌بندی می‌شوند، پس اینترنت لازم نیست. مسیرهای نوشتنی در `%LOCALAPPDATA%\md2farsi` ساخته می‌شوند (کش فونت و پرونده‌های موقت).

## نسخه‌بندی

از ۱٫۰٫۰ به بعد هر تغییر یک commit و یک tag گیت دارد، تا همیشه بتوان به نسخهٔ پایه برگشت:

| نسخه | توضیح |
| --- | --- |
| `v1.0.0` | نسخهٔ پایه: خط لولهٔ کامل تبدیل، CLI، رابط وب، تست‌ها |
| `v1.0.1` | اصلاح چینش تیترها و جهت جدول‌ها در Word |
| `v1.1.0` | خروجی اجرایی `md2farsi.exe`: دوبار کلیک = رابط وب، رها کردن فایل = تبدیل |
| `v1.2.0` | فونت جدا برای هر استایل (`[fonts.styles]`)؛ فونت فقط از استایل می‌آید |

```bash
git tag                  # فهرست نسخه‌ها
git log --oneline        # تاریخچهٔ تغییرات
git checkout v1.0.0      # برگشت به نسخهٔ پایه
git checkout master      # بازگشت به آخرین وضعیت
```
