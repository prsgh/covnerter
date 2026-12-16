from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import md2farsi
from md2farsi.verify import verify_docx

ROOT = Path(__file__).resolve().parent.parent


def _run_cli(*args: str) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(ROOT / "src") + os.pathsep + env.get("PYTHONPATH", "")
    return subprocess.run(
        [sys.executable, "-m", "md2farsi.cli", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        cwd=ROOT,
        check=False,
    )


def test_cli_version():
    completed = _run_cli("--version")
    assert completed.returncode == 0, completed.stderr
    assert md2farsi.__version__ in completed.stdout


def test_cli_convert_and_verify(tmp_path: Path):
    source = tmp_path / "sample.md"
    source.write_text("# عنوان\n\nمتن آزمایشی 1402.\n", encoding="utf-8")
    target = tmp_path / "sample.docx"

    converted = _run_cli("convert", str(source), "-o", str(target), "--no-embed-fonts")
    assert converted.returncode == 0, converted.stderr
    assert target.is_file()
    assert verify_docx(target).ok

    verified = _run_cli("verify", str(target))
    assert verified.returncode == 0, verified.stdout
    assert "قبول" in verified.stdout


def test_cli_missing_source_fails_cleanly(tmp_path: Path):
    completed = _run_cli("convert", str(tmp_path / "missing.md"))
    assert completed.returncode == 1
    assert "خطا" in completed.stderr
