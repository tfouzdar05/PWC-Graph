"""Agent 1 - Observability: asynchronous post-execution telemetry node.
Emits structured JSON traces (stage latency, token burn, cache hit ratio) and rolling KPIs.
Detection only: it never takes remedial action."""
import statistics
import time
import queue
import threading
from .. import telemetry
from ..tools.clinical_tools import phi_redaction_scrubber

_q: "queue.Queue" = queue.Queue()
_last_tick = 0.0
TICK_MIN_INTERVAL_S = 0.25  # SRE health check is periodic, not per-request (keeps it O(1) per request under load)
BATCH = 500


def _worker():
    """Single background writer: drains the queue in batches (one file write + one Redis round-trip per batch) so telemetry
    keeps up - and the SRE sees fresh data - even when the process is CPU-saturated."""
    global _last_tick
    while True:
        batch = [_q.get()]
        while len(batch) < BATCH:
            try:
                batch.append(_q.get_nowait())
            except queue.Empty:
                break
        try:
            telemetry.write_many("trace", [(ts, t) for ts, t in batch])
            now = time.monotonic()
            if now - _last_tick >= TICK_MIN_INTERVAL_S:
                _last_tick = now
                from . import sre
                sre.AGENT.tick()
        except Exception:
            pass  # observability must never take the service down
        finally:
            for _ in batch:
                _q.task_done()


threading.Thread(target=_worker, daemon=True, name="observability").start()


def _p95(xs):
    if not xs:
        return None
    xs = sorted(xs)
    return xs[min(len(xs) - 1, int(round(0.95 * (len(xs) - 1))))]


def build_trace(s: dict, cache_hit_ratio: float) -> dict:
    tm = s.get("timings", {})
    ts = s.get("token_stats", {})
    answer = s.get("answer", "")
    n_claims = sum(1 for l in answer.splitlines() if l.strip().startswith("-"))
    n_cited = sum(1 for l in answer.splitlines() if l.strip().startswith("-") and "[Source:" in l)
    return {
        "query": phi_redaction_scrubber.invoke(s["query"]), "tenant": s["tenant_id"],
        "blocked": s.get("blocked", False), "block_category": s.get("block_category"),
        "cache_hit": s.get("cache_hit", False), "grounded": s.get("grounded"),
        "retries": s.get("retries", 0), "max_hops": s.get("max_hops"), "degraded": s.get("degraded", False),
        "stage_ms": tm, "total_ms": round(sum(tm.values()), 2),
        "token_stats": ts, "cache_hit_ratio": round(cache_hit_ratio, 3),
        "citation_coverage": (n_cited / n_claims) if n_claims else None, "llm_used": s.get("llm_used", False),
        "fallback_model": s.get("fallback_model", False),
    }


def submit(state: dict, cache_hit_ratio: float):
    """Fire-and-forget: does not add to request latency."""
    _q.put((time.time(), build_trace(state, cache_hit_ratio)))


def flush():
    _q.join()


def kpis(window=200) -> dict:
    all_tr = telemetry.query("trace", window)
    tr = [t for t in all_tr if not t["blocked"]]
    served = [t for t in tr if not t["degraded"]]
    miss = [t for t in served if not t["cache_hit"]]
    hit = [t for t in served if t["cache_hit"]]
    reds = [t["token_stats"]["reduction_pct"] for t in miss if t["token_stats"]]
    eff = [100.0 if t["cache_hit"] else t["token_stats"].get("reduction_pct", 0) for t in served if t["token_stats"]]
    cov = [t["citation_coverage"] for t in served if t["citation_coverage"] is not None]
    evals = telemetry.query("eval", 1)
    k = {
        "n_requests": len(all_tr),
        "p95_latency_ms": _p95([t["total_ms"] for t in served]),
        "p95_cache_hit_ms": _p95([t["total_ms"] for t in hit]),
        "faithfulness_citation_coverage": round(statistics.mean(cov), 3) if cov else None,
        "grounded_rate": round(statistics.mean(1.0 if t["grounded"] else 0.0 for t in miss), 3) if miss else None,
        "token_reduction_pruning_pct": round(statistics.mean(reds), 1) if reds else None,
        "token_reduction_effective_pct": round(statistics.mean(eff), 1) if eff else None,
        "cache_hit_ratio": round(len(hit) / len(served), 3) if served else None,
        "blocked": sum(t["blocked"] for t in all_tr),
    }
    if evals:
        k.update({kk: evals[-1][kk] for kk in ("context_recall", "multihop_accuracy") if kk in evals[-1]})
    telemetry.write("kpi", k)
    return k
