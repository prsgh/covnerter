# Build md2farsi.exe (Windows desktop bundle).
# Requirements: .venv exists and was installed with: pip install -e ".[exe]"
param([switch]$Debug)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $root

$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) {
    throw ".venv not found. Create it and run: .venv\Scripts\python.exe -m pip install -e .[exe]"
}

& $python -m PyInstaller --version *> $null
if ($LASTEXITCODE -ne 0) {
    throw "PyInstaller is not installed in .venv. Run: .venv\Scripts\python.exe -m pip install -e .[exe]"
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
if ($Debug) {
    $pyiargs = @("-m", "PyInstaller") + $pyiargs[2..($pyiargs.Length - 1)] + @("--debug=all")
}

& $python @pyiargs
if ($LASTEXITCODE -ne 0) { throw "PyInstaller build failed." }

$exe = Join-Path $root "dist\md2farsi.exe"
if (-not (Test-Path -LiteralPath $exe)) { throw "Build finished but dist\md2farsi.exe was not found." }
$size = [math]::Round((Get-Item -LiteralPath $exe).Length / 1MB, 1)
Write-Host "Built: $exe ($size MB)"
