"""Per-provider rate-limit tracking with cooldowns and circuit breakers."""

from __future__ import annotations

import time
from dataclasses import dataclass, field


@dataclass
class ProviderState:
    rpm: int = 30
    tpm: int = 100_000
    rpd: int = 10_000
    minute_window: list[float] = field(default_factory=list)
    day_window: list[float] = field(default_factory=list)
    cooldown_until: float = 0.0
    consecutive_failures: int = 0
    open_until: float = 0.0

    def available(self, now: float | None = None) -> bool:
        now = now or time.time()
        if now < self.open_until:
            return False
        return not (now < self.cooldown_until and self.consecutive_failures >= 3)

    def record_call(self, tokens: int = 0, now: float | None = None) -> None:
        now = now or time.time()
        self.minute_window = [t for t in self.minute_window if now - t < 60]
        self.day_window = [t for t in self.day_window if now - t < 86_400]
        self.minute_window.append(now)
        self.day_window.append(now)

    def within_limits(self, now: float | None = None) -> bool:
        now = now or time.time()
        self.minute_window = [t for t in self.minute_window if now - t < 60]
        self.day_window = [t for t in self.day_window if now - t < 86_400]
        return len(self.minute_window) < self.rpm and len(self.day_window) < self.rpd

    def record_failure(self, retry_after: float | None = None, now: float | None = None) -> None:
        now = now or time.time()
        self.consecutive_failures += 1
        backoff = retry_after if retry_after is not None else min(2 ** self.consecutive_failures, 60)
        self.cooldown_until = now + backoff
        if self.consecutive_failures >= 5:
            self.open_until = now + 300  # circuit breaker, 5 minutes

    def record_success(self) -> None:
        self.consecutive_failures = 0
        self.cooldown_until = 0.0


class RateLimiter:
    def __init__(self) -> None:
        self._states: dict[str, ProviderState] = {}

    def state(self, provider: str, limits: dict[str, int] | None = None) -> ProviderState:
        if provider not in self._states:
            limits = limits or {}
            self._states[provider] = ProviderState(
                rpm=int(limits.get("rpm", 30)),
                tpm=int(limits.get("tpm", 100_000)),
                rpd=int(limits.get("rpd", 10_000)),
            )
        return self._states[provider]

    def can_call(self, provider: str, limits: dict[str, int] | None = None) -> bool:
        state = self.state(provider, limits)
        return state.available() and state.within_limits()

    def record(self, provider: str, tokens: int = 0, limits: dict[str, int] | None = None) -> None:
        self.state(provider, limits).record_call(tokens)

    def report_error(self, provider: str, retry_after: float | None = None,
                     limits: dict[str, int] | None = None) -> None:
        self.state(provider, limits).record_failure(retry_after)

    def report_success(self, provider: str, limits: dict[str, int] | None = None) -> None:
        self.state(provider, limits).record_success()

    def snapshot(self) -> dict[str, dict[str, object]]:
        now = time.time()
        return {
            name: {
                "rpm": s.rpm,
                "rpd": s.rpd,
                "minute_used": len([t for t in s.minute_window if now - t < 60]),
                "day_used": len([t for t in s.day_window if now - t < 86_400]),
                "cooling_down": s.cooldown_until > now,
                "circuit_open": s.open_until > now,
                "failures": s.consecutive_failures,
            }
            for name, s in self._states.items()
        }


LIMITER = RateLimiter()
