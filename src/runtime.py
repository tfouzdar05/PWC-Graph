"""Process-wide singletons: hybrid index, semantic cache."""
from .ingestion import pipeline

_idx = None


def get_index():
    global _idx
    if _idx is None:
        g, idx, chunks, triples = pipeline.build(persist=False)
        _idx = idx
    return _idx


def reset():
    global _idx
    _idx = None
