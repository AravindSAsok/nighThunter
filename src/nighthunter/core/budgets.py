"""Per-hunt budget enforcement with graceful degradation signals."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class Budget:
    llm_calls: int = 120
    http_requests: int = 400
    tokens: int = 300_000
    used_llm_calls: int = 0
    used_http_requests: int = 0
    used_tokens: int = 0
    degraded: bool = False
    notes: list[str] = field(default_factory=list)

    # ---------------------------------------------------------------- checks
    @property
    def llm_remaining(self) -> int:
        return max(0, self.llm_calls - self.used_llm_calls)

    @property
    def http_remaining(self) -> int:
        return max(0, self.http_requests - self.used_http_requests)

    @property
    def llm_exhausted(self) -> bool:
        return self.used_llm_calls >= self.llm_calls or self.used_tokens >= self.tokens

    def allow_llm(self) -> bool:
        if self.llm_exhausted:
            self.degrade("LLM budget exhausted - heuristic ranking only")
            return False
        return True

    def allow_http(self) -> bool:
        if self.http_remaining <= 0:
            self.degrade("HTTP request budget exhausted")
            return False
        return True

    # ----------------------------------------------------------------- spend
    def spend_llm(self, tokens: int = 0) -> None:
        self.used_llm_calls += 1
        self.used_tokens += max(0, tokens)

    def spend_http(self, count: int = 1) -> None:
        self.used_http_requests += count

    def degrade(self, note: str) -> None:
        self.degraded = True
        if note not in self.notes:
            self.notes.append(note)

    # -------------------------------------------------------------- snapshot
    def snapshot(self) -> dict[str, object]:
        return {
            "llm_calls": self.llm_calls,
            "llm_used": self.used_llm_calls,
            "http_requests": self.http_requests,
            "http_used": self.used_http_requests,
            "tokens": self.tokens,
            "tokens_used": self.used_tokens,
            "degraded": self.degraded,
            "notes": list(self.notes),
        }
