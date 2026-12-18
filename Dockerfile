# syntax=docker/dockerfile:1

# مرحلهٔ ساخت: نصب بسته و وابستگی‌ها در یک prefix جدا
FROM python:3.12-slim AS builder

ENV PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /build
COPY pyproject.toml README.md ./
COPY src ./src
RUN python -m pip install --prefix=/install ".[web]"

# مرحلهٔ اجرا: سبک، بدون ابزار ساخت، با کاربر غیر root
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    MD2FARSI_RESOURCE_ROOT=/app \
    MD2FARSI_DATA_DIR=/data \
    MD2FARSI_RETENTION_DAYS=7 \
    PORT=8000

RUN groupadd --system app \
    && useradd --system --gid app --home-dir /app --shell /usr/sbin/nologin app \
    && mkdir -p /data && chown app:app /data

WORKDIR /app
COPY --from=builder /install /usr/local

# منابع فقط‌خواندنی: پروفایل‌های همراه و فونت وزیرمتن
COPY profiles /app/profiles
COPY assets /app/assets

USER app
EXPOSE 8000
STOPSIGNAL SIGTERM

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
    CMD ["python", "-c", "import os, urllib.request; port=os.environ.get('PORT', '8000'); urllib.request.urlopen(f'http://127.0.0.1:{port}/healthz', timeout=2).read()"]

CMD ["sh", "-c", "exec uvicorn md2farsi.web:app --host 0.0.0.0 --port ${PORT:-8000}"]
