# md2farsi — مارک‌داون فارسی به Word استاندارد

`md2farsi` مارک‌داون را به فایل `.docx` فارسیِ درست تبدیل می‌کند: پاراگراف‌ها و جدول‌های راست‌به‌چپ، تیترها و فهرست‌های بومی Word، پاک‌سازی ارقام و نیم‌فاصله، و جاسازی فونت وزیرمتن. حالا هم به صورت **وب ناشناس** و هم به صورت **ابزار محلی/CLI** در دسترس است.

> مقصد اصلی Word دسکتاپ ویندوز است. LibreOffice و Google Docs ممکن است فونت جاسازی‌شده را نادیده بگیرند.

## MVP وب

نسخهٔ وب ناشناس است: بدون ثبت‌نام، بدون دیتابیس و بدون نگهداری فایل. متن در مرورگر خوانده می‌شود، در همان درخواست پیش‌نمایش و تبدیل می‌شود و پوشهٔ موقت در پایان پاک می‌شود.

```powershell
# اجرای محلی سرور وب (پس از نصب extra وب)
.\.venv\Scripts\python.exe -m pip install -e ".[web,dev]"
.\.venv\Scripts\python.exe -m uvicorn md2farsi.web:app --host 127.0.0.1 --port 8000
```

```bash
# اجرای کانتینر
docker build -t md2farsi:2.0.0 .
docker run --rm -p 8000:8000 -e PORT=8000 md2farsi:2.0.0
```

- صفحهٔ اصلی: `/`، سلامت: `/healthz`
- در وب MVP: خروجی فقط `.docx` است؛ PDF ارائه نمی‌شود. آپلود `reference.docx` و تصاویر محلی غیرفعال‌اند؛ تصاویر با هشدار کدمند نادیده گرفته می‌شوند.
- محدودیت حجم بدنه، طول متن، نرخ درخواست و هم‌زمانی تبدیل از متغیرهای محیطی خوانده می‌شوند (`MD2FARSI_MAX_BODY_BYTES`، `MD2FARSI_MAX_CHARS`، `MD2FARSI_RATE_LIMIT_PER_MIN`، `MD2FARSI_MAX_CONCURRENCY`). این محدودیت‌ها در حافظهٔ هر نمونه‌اند و بین replicaها مشترک نیستند.
- رویدادهای قیف فقط گمنام و با نام‌های مجاز ثبت می‌شوند؛ متن سند، نام فایل و نشانی تصویر در لاگ نمی‌رود.
- راهنمای کامل متغیرها، استقرار ارزان روی PaaS، تگ ایمیج و برگشت: [`docs/DEPLOY.md`](docs/DEPLOY.md)

## نصب و استفادهٔ محلی

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -e ".[dev,web]"

# رابط وب محلی (فقط loopback)
.\.venv\Scripts\python.exe -m md2farsi.cli gui

# تبدیل خط فرمان
.\.venv\Scripts\python.exe -m md2farsi.cli convert doc.md -o doc.docx --profile academic --verify
.\.venv\Scripts\python.exe -m md2farsi.cli verify doc.docx
```

فونت‌های همراه در `assets/fonts/` هستند و تبدیل هرگز درخواست شبکه نمی‌زند. برای دریافت صریح فونت‌های وزیرمتن (Regular و Bold) در محیط توسعه:

```powershell
.\.venv\Scripts\python.exe -m md2farsi.cli fonts fetch
```

رابط محلی همان پیش‌نمایش زنده، انتخاب پروفایل (default / academic / report)، تنظیمات استایل، ذخیرهٔ پروفایل کاربر و سند مرجع استایل را دارد که مخصوص دسکتاپ است و در وب MVP پنهان می‌شود.

## قابلیت‌ها

- `w:bidi` در سطح سند و پاراگراف، `w:rtl` و زبان فارسی برای ران‌های فارسی، و بولد/ایتالیک درست فارسی با `w:bCs`/`w:iCs`.
- جدول راست‌به‌چپ با سرصفحهٔ تکرارشو و عرض ستون متناسب؛ فهرست‌ها، نقل‌قول، بلوک کد، پانویس‌ها، صفحهٔ عنوان و فهرست مطالب بومی Word.
- جاسازی واقعی فونت با مبهم‌سازی OOXML؛ فونت هر استایل از پروفایل و رجیستری استایل می‌آید، نه `w:rFonts` مستقیم روی متن.
- پاک‌سازی فارسی: `ي/ك`، ارقام، نیم‌فاصله، گیومه و نقطه‌گذاری بدون دست‌زدن به کد و لینک.
- خروجی معین: برای ورودی یکسان، خروجی بایت‌به‌بایت یکسان است.
- معمارس لایه‌ای: هستهٔ خالص متن (`md_parse → ir → normalize/bidi`)، رندر Word (`builder/`، `stylesheet/`، `package`، `fonts`، `verify`) و لایهٔ کاربرد (`service.py`) با پوسته‌های نازک `cli`، `gui` و `web/`.

## توسعه و کیفیت

```powershell
powershell -ExecutionPolicy Bypass -File tools\check.ps1
.\.venv\Scripts\python.exe -m pytest -q --cov=md2farsi --cov-report=term-missing
```

دروازهٔ کیفیت شامل `ruff`، `mypy` و تست‌های pytest است. تست‌های golden در `tests/test_golden.py` خروجی XML و بستهٔ Word را قفل می‌کنند و فقط با تغییر آگاهانه و ثبت‌شده در `docs/PLAN.md` باید به‌روز شوند. مسیر توسعهٔ عامل‌محور و نقشهٔ فازها در [`AGENTS.md`](AGENTS.md)، [`docs/PLAN.md`](docs/PLAN.md) و [`docs/architecture.md`](docs/architecture.md) است.

ساختار خلاصه:

```text
src/md2farsi/        هسته، رندر Word، لایهٔ کاربرد، cli/gui و web/ (FastAPI)
src/md2farsi/gui_assets/  رابط مشترک محلی و وب
profiles/            default.toml، academic.toml، report.toml
assets/fonts/        فونت‌های همراه وزیرمتن (OFL)
tests/               تست‌های واحد، golden، وب و امنیت
docs/                پلن، معماری و راهنمای استقرار
Dockerfile            ایمیج چندمرحله‌ای غیر root برای PaaS
```

## محدودیت‌ها و نسخه‌ها

- پانویس Markdown به بخش «پی‌نوشت‌ها» در پایان سند تبدیل می‌شود، نه `footnotes.xml`.
- فرمول ریاضی (OMML)، یادداشت کنار صفحه، ردیابی تغییرات و تبدیل معکوس docx→md پشتیبانی نمی‌شوند.
- PDF در وب MVP ارائه نمی‌شود چون به Word ویندوزی نیاز دارد؛ در CLI محلی با `--pdf` و Word نصب‌شده ممکن است.
- حساب کاربری، پرداخت، صف و ذخیرهٔ اسناد در نقشهٔ فازهای بعدی‌اند: [`docs/PLAN.md`](docs/PLAN.md).

نسخهٔ فعلی `2.0.0` است. تاریخچهٔ تغییرات در [`CHANGELOG.md`](CHANGELOG.md) و تگ‌های انتشار در Git (`v1.0.0` تا `v2.0.0`) نگهداری می‌شوند. برگشت کد با `git revert` و برگشت تولید با استقرار ایمیج تگ قبلی انجام می‌شود.
