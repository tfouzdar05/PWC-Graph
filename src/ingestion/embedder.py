"""Step 4: multi-granularity dense embeddings (entity descriptions, community summaries, parent chunks).
Uses BAAI/bge-base-en-v1.5 when available; otherwise a deterministic hashing embedder (offline/dev only)."""
import hashlib
import re
import numpy as np
from ..config import SETTINGS

_model = None
_tried = False


def _load():
    global _model, _tried
    if not _tried:
        _tried = True
        try:
            from sentence_transformers import SentenceTransformer
            _model = SentenceTransformer(SETTINGS.embed_model)
        except Exception:
            _model = None
    return _model


def backend() -> str:
    return "bge" if _load() else "hashing-fallback"


def embed(texts: list) -> np.ndarray:
    m = _load()
    if m:
        return np.asarray(m.encode(texts, normalize_embeddings=True), dtype=np.float32)
    out = np.zeros((len(texts), SETTINGS.embed_dim), dtype=np.float32)
    for i, t in enumerate(texts):
        for w in re.findall(r"[a-z0-9\.]+", t.lower()):
            out[i, int(hashlib.md5(w.encode()).hexdigest(), 16) % SETTINGS.embed_dim] += 1.0
        n = np.linalg.norm(out[i])
        out[i] /= n or 1.0
    return out
