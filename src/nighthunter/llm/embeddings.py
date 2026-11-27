"""Embeddings behind a VectorIndex-friendly interface.

Default: deterministic hash embedder (offline, tests, no downloads).
Optional: local ONNX BGE via fastembed, loaded only when explicitly enabled.
"""

from __future__ import annotations

import hashlib
import math
import re
from collections.abc import Sequence
from typing import Protocol

import numpy as np

DIM = 256
_TOKEN_RE = re.compile(r"[a-z0-9+#.]{2,}")


class Embedder(Protocol):
    name: str
    dim: int

    def embed(self, texts: Sequence[str]) -> np.ndarray: ...


class HashEmbedder:
    """Deterministic bag-of-token-hashes embedder. No model, no network, no state."""

    name = "hash-256"
    dim = DIM

    def _vector(self, text: str) -> np.ndarray:
        vec = np.zeros(DIM, dtype=np.float32)
        tokens = _TOKEN_RE.findall(text.lower())
        for index, token in enumerate(tokens):
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
            value = int.from_bytes(digest, "big")
            slot = value % DIM
            sign = 1.0 if (value >> 8) % 2 == 0 else -1.0
            weight = 1.0 + (index % 3) * 0.1
            vec[slot] += sign * weight
        norm = float(np.linalg.norm(vec))
        if norm > 0:
            vec /= norm
        return vec

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        if not texts:
            return np.zeros((0, DIM), dtype=np.float32)
        return np.vstack([self._vector(t) for t in texts])


class FastEmbedder:  # pragma: no cover - optional dependency, opt-in only
    """Local ONNX embedder. Downloaded during setup/doctor, never in tests."""

    def __init__(self, model_name: str = "BAAI/bge-small-en-v1.5") -> None:
        from fastembed import TextEmbedding

        self._model = TextEmbedding(model_name=model_name)
        self.name = model_name
        self.dim = 384

    def embed(self, texts: Sequence[str]) -> np.ndarray:
        vectors = list(self._model.embed(list(texts)))
        return np.vstack(vectors).astype(np.float32)


def cosine(a: np.ndarray | bytes, b: np.ndarray | bytes) -> float:
    va = np.frombuffer(a, dtype=np.float32) if isinstance(a, bytes) else a
    vb = np.frombuffer(b, dtype=np.float32) if isinstance(b, bytes) else b
    if va.size == 0 or vb.size == 0 or va.size != vb.size:
        return 0.0
    denom = float(np.linalg.norm(va) * np.linalg.norm(vb))
    if denom == 0 or math.isnan(denom):
        return 0.0
    return float(np.dot(va, vb) / denom)


def to_bytes(vector: np.ndarray) -> bytes:
    return np.asarray(vector, dtype=np.float32).tobytes()


def similarity_top_k(query: np.ndarray, matrix: np.ndarray, k: int = 10) -> list[tuple[int, float]]:
    if matrix.size == 0:
        return []
    scores = matrix @ query
    order = np.argsort(-scores)[:k]
    return [(int(i), float(scores[i])) for i in order]


_DEFAULT: Embedder | None = None


def get_embedder(prefer_local_onnx: bool = False) -> Embedder:
    global _DEFAULT
    if _DEFAULT is not None and not prefer_local_onnx:
        return _DEFAULT
    if prefer_local_onnx:
        try:
            return FastEmbedder()
        except Exception:
            pass
    _DEFAULT = HashEmbedder()
    return _DEFAULT
