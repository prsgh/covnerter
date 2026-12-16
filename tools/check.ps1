# Single quality gate: lint + type check + tests.
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $root

$python = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path -LiteralPath $python)) {
    throw ".venv not found. Create it and run: .venv\Scripts\python.exe -m pip install -e .[dev]"
}

Write-Host "== ruff =="
& $python -m ruff check src tests tools
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "== mypy =="
& $python -m mypy src
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "== pytest =="
& $python -m pytest -q
exit $LASTEXITCODE
