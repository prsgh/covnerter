# ساخت md2farsi.exe: دوبار کلیک = رابط وب، کشیدن فایل روی exe = تبدیل و باز کردن در Word
param([switch]$Debug)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $root

$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) {
    throw ".venv پیدا نشد؛ اول .venv بسازید و pip install -e . را اجرا کنید."
}

try {
    & $python -m PyInstaller --version *> $null
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller نصب نیست" }
}
catch {
    Write-Host "نصب PyInstaller…"
    & $python -m pip install --quiet --upgrade pyinstaller
    if ($LASTEXITCODE -ne 0) { throw "نصب PyInstaller ناموفق بود" }
}

$pyiargs = @(
    "-m", "PyInstaller",
    "--noconfirm", "--clean", "--onefile", "--console",
    "--name", "md2farsi",
    "--paths", "src",
    "--add-data", "src/md2farsi/gui_assets;md2farsi/gui_assets",
    "--add-data", "profiles;profiles",
    "--add-data", "assets;assets",
    "--add-data", "tools;tools",
    "tools/launcher.py"
)

& $python @pyiargs
if ($LASTEXITCODE -ne 0) { throw "ساخت exe ناموفق بود" }

$exe = Join-Path $root "dist\md2farsi.exe"
if (-not (Test-Path -LiteralPath $exe)) { throw "فایل exe ساخته نشد" }
$size = [math]::Round((Get-Item -LiteralPath $exe).Length / 1MB, 1)
Write-Host "ساخته شد: $exe ($size MB)"
