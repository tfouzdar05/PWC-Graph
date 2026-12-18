"""Shared telemetry sink (JSONL locally; Cosmos/Azure Monitor in production). In-memory view is a bounded
per-kind ring buffer so read cost stays O(window) no matter how long the service runs."""
import json
import threading
import time
from collections import defaultdict, deque
from pathlib import Path
from .config import SETTINGS
from . import shared

MAX_PER_KIND = 5000
_lock = threading.Lock()
_path = Path(SETTINGS.local_dir) / "telemetry.jsonl"
_mem: dict = defaultdict(lambda: deque(maxlen=MAX_PER_KIND))
_fh = None


def write(kind: str, payload: dict, ts: float = None):
    return write_many(kind, [(ts or time.time(), payload)])[0]


def write_many(kind: str, items: list):
    """Batch write [(ts, payload), ...]: one file write and one Redis round-trip for the whole batch."""
    global _fh
    recs = [{"ts": ts, "kind": kind, **payload} for ts, payload in items]
    lines = [json.dumps(rec, default=str) for rec in recs]
    with _lock:
        _mem[kind].extend(recs)
        if _fh is None:
            _path.parent.mkdir(exist_ok=True)
            _fh = _path.open("a", buffering=1)
        _fh.write("\n".join(lines) + "\n")
    r = shared.redis_client()
    if r:
        try:  # shared stream so every worker (and the SRE leader) sees the whole service's traffic
            pipe = r.pipeline(); pipe.lpush(f"telemetry:{kind}", *lines); pipe.ltrim(f"telemetry:{kind}", 0, MAX_PER_KIND - 1); pipe.execute()
        except Exception:
            shared.mark_down()
    return recs


def query(kind=None, limit=100):
    r = shared.redis_client()
    if r and kind:
        try:
            rows = [json.loads(x) for x in r.lrange(f"telemetry:{kind}", 0, limit - 1)]
            return sorted(rows, key=lambda x: x["ts"])
        except Exception:
            shared.mark_down()
    with _lock:
        rows = list(_mem[kind])[-limit:] if kind else sorted((r for d in _mem.values() for r in d), key=lambda r: r["ts"])[-limit:]
    return rows


def clear():
    with _lock:
        _mem.clear()
    r = shared.redis_client()
    if r:
        for k in r.scan_iter("telemetry:*"):
            r.delete(k)
