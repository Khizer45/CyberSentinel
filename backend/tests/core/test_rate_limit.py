"""Sliding-window limiter and client address resolution."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any

from app.api.deps import client_ip
from app.core.rate_limit import SlidingWindowLimiter


def test_limit_is_enforced_per_key() -> None:
    limiter = SlidingWindowLimiter()
    assert limiter.hit("login:a", 2, 60) is None
    assert limiter.hit("login:a", 2, 60) is None
    retry = limiter.hit("login:a", 2, 60)
    assert retry is not None and retry >= 1
    assert limiter.hit("login:b", 2, 60) is None


def test_key_count_is_bounded() -> None:
    limiter = SlidingWindowLimiter(max_keys=100)
    for i in range(1_000):
        limiter.hit(f"login-account:user{i}@example.org", 5, 60)
    assert len(limiter) == 100


def test_long_keys_are_hashed() -> None:
    limiter = SlidingWindowLimiter()
    long_key = "login-account:" + "x" * 10_000
    assert limiter.hit(long_key, 1, 60) is None
    assert limiter.hit(long_key, 1, 60) is not None
    assert all(len(k) <= 128 for k in limiter._events)


def _request(forwarded: str | None, peer: str = "172.18.0.5") -> Any:
    headers = {"x-forwarded-for": forwarded} if forwarded is not None else {}
    return SimpleNamespace(headers=headers, client=SimpleNamespace(host=peer))


def test_forwarded_for_uses_proxy_appended_entry() -> None:
    trusted = SimpleNamespace(trust_proxy_headers=True)
    # The client forged the first entry; the proxy appended the real address last.
    assert client_ip(_request("10.9.9.9, 203.0.113.7"), trusted) == "203.0.113.7"  # type: ignore[arg-type]
    assert client_ip(_request("203.0.113.7"), trusted) == "203.0.113.7"  # type: ignore[arg-type]


def test_forwarded_for_ignored_without_trusted_proxy() -> None:
    untrusted = SimpleNamespace(trust_proxy_headers=False)
    assert client_ip(_request("10.9.9.9"), untrusted) == "172.18.0.5"  # type: ignore[arg-type]
