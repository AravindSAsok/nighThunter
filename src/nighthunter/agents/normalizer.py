"""Normalizer and Deduper: unified schema, canonical fields, dedupe, repost detection."""

from __future__ import annotations

from typing import Any

from ..core.types import RawJob
from ..pipeline.dedupe import dedupe_jobs
from ..pipeline.normalize import normalize_job
from .base import BaseAgent

RAW_FIELDS = set(RawJob.__dataclass_fields__.keys())


def coerce_raw(payload: dict[str, Any]) -> RawJob:
    data = {k: v for k, v in payload.items() if k in RAW_FIELDS}
    data["extra"] = payload.get("extra") or {}
    return RawJob(**data)


class NormalizerAgent(BaseAgent):
    name = "normalizer"
    description = "Normalises every raw job and dedupes across sources with provenance."

    async def execute(self, state: dict[str, Any]) -> dict[str, Any]:
        raw_payloads = list(state.get("raw_jobs") or [])
        first_party = list(state.get("first_party_jobs") or [])
        normalized = [normalize_job(coerce_raw(item))
                      for item in [*raw_payloads, *first_party]]
        deduped = dedupe_jobs(normalized)
        merged = sum(1 for job in deduped if int(job.get("report_count") or 1) > 1)
        for job in deduped:
            job["is_repost"] = int(job.get("report_count") or 1) > 2
        self.ctx.emit(self.name, "reasoning",
                      f"{len(normalized)} normalized -> {len(deduped)} unique "
                      f"({merged} duplicates merged)")
        return {"jobs": deduped, "dedupe": {"before": len(normalized), "after": len(deduped),
                                            "merged": merged}}
