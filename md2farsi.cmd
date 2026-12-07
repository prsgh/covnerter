@echo off
setlocal
set "ROOT=%~dp0"

if exist "%ROOT%.venv\Scripts\md2farsi.exe" (
    "%ROOT%.venv\Scripts\md2farsi.exe" %*
    exit /b
)

if exist "%ROOT%.venv\Scripts\python.exe" (
    set "PYTHONPATH=%ROOT%src"
    "%ROOT%.venv\Scripts\python.exe" -m md2farsi.cli %*
    exit /b
)

echo محیط مجازی پیدا نشد. ابتدا:
echo     py -3 -m venv .venv
echo     .venv\Scripts\python.exe -m pip install -e .
exit /b 2
