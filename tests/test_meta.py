from __future__ import annotations

import importlib.metadata
import tomllib
from pathlib import Path

import md2farsi

ROOT = Path(__file__).resolve().parent.parent


def test_single_version_source():
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    project = pyproject["project"]
    assert "version" not in project, "نسخه باید فقط در md2farsi.__version__ باشد"
    assert "version" in project["dynamic"]
    assert pyproject["tool"]["setuptools"]["dynamic"]["version"]["attr"] == "md2farsi.__version__"
    assert importlib.metadata.version("md2farsi") == md2farsi.__version__


def test_direct_dependencies_are_declared():
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    deps = " ".join(pyproject["project"]["dependencies"]).lower()
    assert "lxml" in deps
    assert "python-docx" in deps
    assert "markdown-it-py" in deps
