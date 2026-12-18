from __future__ import annotations

from pathlib import Path

import md2farsi.theme as theme

ROOT = Path(__file__).resolve().parent.parent


def test_resource_root_env_wins(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("MD2FARSI_RESOURCE_ROOT", str(tmp_path))
    monkeypatch.setattr(theme, "FROZEN", True)
    assert theme._resource_root() == tmp_path.resolve()


def test_resource_root_ignores_blank_env(monkeypatch, tmp_path: Path):
    monkeypatch.setenv("MD2FARSI_RESOURCE_ROOT", "   ")
    monkeypatch.setattr(theme, "FROZEN", False)
    monkeypatch.chdir(tmp_path)
    repo = theme.PACKAGE_ROOT.parent.parent
    assert (repo / "profiles").is_dir()
    assert theme._resource_root() == repo


def test_resource_root_falls_back_to_cwd_when_repo_missing(monkeypatch, tmp_path: Path):
    monkeypatch.delenv("MD2FARSI_RESOURCE_ROOT", raising=False)
    monkeypatch.setattr(theme, "FROZEN", False)
    monkeypatch.setattr(theme, "PACKAGE_ROOT", tmp_path / "missing" / "src" / "md2farsi")
    work = tmp_path / "work"
    (work / "profiles").mkdir(parents=True)
    monkeypatch.chdir(work)
    assert theme._resource_root() == work


def test_dockerfile_contract():
    dockerfile = (ROOT / "Dockerfile").read_text(encoding="utf-8")
    assert "FROM python:3.12-slim AS builder" in dockerfile
    assert "FROM python:3.12-slim AS runtime" in dockerfile
    assert "RUN python -m pip install --prefix=/install \".[web]\"" in dockerfile
    assert "COPY --from=builder /install /usr/local" in dockerfile
    assert "USER app" in dockerfile
    assert "groupadd --system app" in dockerfile
    assert "MD2FARSI_RESOURCE_ROOT=/app" in dockerfile
    assert "PORT=8000" in dockerfile
    assert "HEALTHCHECK" in dockerfile
    assert "/healthz" in dockerfile
    assert "COPY profiles /app/profiles" in dockerfile
    assert "COPY assets /app/assets" in dockerfile
    assert "uvicorn md2farsi.web:app --host 0.0.0.0 --port ${PORT:-8000}" in dockerfile
    # پس از USER app دیگر نباید دستور اجرا با root بیاید
    after_user = dockerfile.split("USER app", 1)[1]
    assert "USER root" not in after_user


def test_dockerignore_excludes_local_artifacts_and_secrets():
    ignore = (ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines()
    for pattern in (".git", ".venv", ".env", ".env.*", "tests", "docs", "out", "dist", "build", "**/__pycache__"):
        assert pattern in ignore
    assert "src" not in ignore
    assert "profiles" not in ignore
    assert "assets" not in ignore


def test_deploy_guide_covers_env_health_rollback():
    guide = (ROOT / "docs" / "DEPLOY.md").read_text(encoding="utf-8")
    for token in (
        "MD2FARSI_RESOURCE_ROOT",
        "MD2FARSI_MAX_BODY_BYTES",
        "MD2FARSI_MAX_CHARS",
        "MD2FARSI_RATE_LIMIT_PER_MIN",
        "MD2FARSI_MAX_CONCURRENCY",
        "PORT",
        "/healthz",
        "docker build -t md2farsi:2.1.0 .",
        "MD2FARSI_RETENTION_DAYS",
        "MD2FARSI_ADMIN_TOKEN",
        "git revert",
        "PAAS.md",
    ):
        assert token in guide


def test_lab_and_paas_deploy_files_exist():
    assert (ROOT / "docker-compose.yml").is_file()
    assert (ROOT / "deploy" / "lab" / "docker-compose.lab.yml").is_file()
    assert (ROOT / "deploy" / "lab" / "Caddyfile.snippet").is_file()
    assert (ROOT / "blog" / "index.html").is_file()
    paas = (ROOT / "docs" / "PAAS.md").read_text(encoding="utf-8")
    for token in ("/healthz", "PORT", "/blog/", "192.168.56.11"):
        assert token in paas
    snippet = (ROOT / "deploy" / "lab" / "Caddyfile.snippet").read_text(encoding="utf-8")
    assert "md.lab.internal" in snippet
    assert "/blog" in snippet


def test_package_data_includes_gui_assets():
    import tomllib

    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert pyproject["tool"]["setuptools"]["package-data"]["md2farsi"] == ["gui_assets/*"]
