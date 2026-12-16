from __future__ import annotations

import pytest

from md2farsi.web.config import WebSettings
from md2farsi.web.events import ALLOWED_EVENTS, parse_event
from md2farsi.web.limits import ConversionGate, SlidingWindowRateLimiter


def test_settings_from_env(monkeypatch):
    monkeypatch.setenv("MD2FARSI_MAX_BODY_BYTES", "50000")
    monkeypatch.setenv("MD2FARSI_MAX_CHARS", "2000")
    monkeypatch.setenv("MD2FARSI_RATE_LIMIT_PER_MIN", "10")
    monkeypatch.setenv("MD2FARSI_MAX_CONCURRENCY", "3")
    settings = WebSettings.from_env()
    assert settings == WebSettings(
        max_body_bytes=50_000,
        max_chars=2_000,
        rate_limit_per_min=10,
        max_concurrency=3,
    )


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("MD2FARSI_MAX_BODY_BYTES", "abc"),
        ("MD2FARSI_MAX_CHARS", "10"),
        ("MD2FARSI_RATE_LIMIT_PER_MIN", "0"),
        ("MD2FARSI_MAX_CONCURRENCY", "-5"),
    ],
)
def test_invalid_env_values_fall_back_to_defaults(monkeypatch, name, value):
    for key in (
        "MD2FARSI_MAX_BODY_BYTES",
        "MD2FARSI_MAX_CHARS",
        "MD2FARSI_RATE_LIMIT_PER_MIN",
        "MD2FARSI_MAX_CONCURRENCY",
    ):
        monkeypatch.delenv(key, raising=False)
    monkeypatch.setenv(name, value)
    assert WebSettings.from_env() == WebSettings()


def test_settings_clamp_upper_bound(monkeypatch):
    monkeypatch.setenv("MD2FARSI_MAX_CONCURRENCY", "999")
    assert WebSettings.from_env().max_concurrency == 32


def test_sliding_window_rate_limiter():
    now = [100.0]
    limiter = SlidingWindowRateLimiter(2, 60.0, clock=lambda: now[0])
    assert limiter.allow("a") == (True, 0)
    assert limiter.allow("a") == (True, 0)
    allowed, retry = limiter.allow("a")
    assert allowed is False
    assert retry >= 1
    # کلید دیگر سهمیهٔ جدا دارد
    assert limiter.allow("b") == (True, 0)
    # پس از پایان پنجره آزاد می‌شود
    now[0] = 161.0
    assert limiter.allow("a") == (True, 0)


def test_rate_limiter_prunes_stale_keys():
    now = [0.0]
    limiter = SlidingWindowRateLimiter(1, 10.0, clock=lambda: now[0])
    for index in range(2100):
        i = index
        assert limiter.allow(f"k{i}")[0] is True
    now[0] = 100.0
    assert limiter.allow("fresh") == (True, 0)
    assert len(limiter._hits) < 2100


def test_conversion_gate_limits_and_releases():
    gate = ConversionGate(1)
    assert gate.try_acquire() is True
    assert gate.try_acquire() is False
    gate.release()
    assert gate.try_acquire() is True
    gate.release()


def test_event_parser_allowlist():
    assert "convert_ok" in ALLOWED_EVENTS
    assert parse_event({"event": "visit"}) == ("visit", None)
    assert parse_event({"event": "feedback_submitted", "detail": "great"}) == (
        "feedback_submitted",
        "great",
    )
    assert parse_event({"event": "visit", "detail": ""}) == ("visit", None)
    assert parse_event({"event": "unknown"}) is None
    assert parse_event({"event": "visit", "detail": "UPPER"}) is None
    assert parse_event({"event": "visit", "detail": "a b"}) is None
    assert parse_event({"event": "visit", "detail": "x" * 33}) is None
    assert parse_event({"event": 123}) is None
