"""Integration: several API worker processes + Redis behave as ONE service (shared cache, telemetry, SRE control).
Skipped unless a redis-server binary is available (REDIS_SERVER_BIN or on PATH)."""
import os
import shutil
import socket
import subprocess
import sys
import time
import httpx
import pytest

BIN = os.getenv("REDIS_SERVER_BIN") or shutil.which("redis-server")
pytestmark = pytest.mark.skipif(not BIN, reason="redis-server not available")


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


@pytest.fixture(scope="module")
def service(tmp_path_factory):
    rp, ap = free_port(), free_port()
    redis = subprocess.Popen([BIN, "--port", str(rp), "--save", "", "--appendonly", "no"], stdout=subprocess.DEVNULL)
    env = {**os.environ, "REDIS_URL": f"redis://127.0.0.1:{rp}", "WORKERS": "3", "PORT": str(ap), "LOCAL_STORE_DIR": str(tmp_path_factory.mktemp("store"))}
    app = subprocess.Popen([sys.executable, "-m", "src.api.app"], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    base = f"http://127.0.0.1:{ap}"
    for _ in range(80):
        try:
            if httpx.get(base + "/health", timeout=1).status_code == 200:
                break
        except Exception:
            time.sleep(0.25)
    yield base, f"redis://127.0.0.1:{rp}"
    app.terminate(); redis.terminate(); app.wait(10); redis.wait(10)


def pids(base, n=60):
    seen = set()
    for _ in range(n):  # separate connections so the kernel spreads them across workers
        with httpx.Client() as c:
            seen.add(c.get(base + "/health").json()["pid"])
    return seen


def test_multiple_workers_share_redis(service):
    base, _ = service
    assert len(pids(base)) >= 2
    assert httpx.get(base + "/health").json()["shared_state"] == "redis"


def test_cache_shared_across_workers_and_telemetry_aggregated(service):
    base, _ = service
    q = {"query": "Does Xarelto need prior authorization for CKD stage 4?"}
    assert not httpx.post(base + "/query", json=q).json()["cache_hit"]
    hits = 0
    for _ in range(30):  # fresh connections land on different workers; all should be served from the shared cache
        with httpx.Client() as c:
            hits += c.post(base + "/query", json=q).json()["cache_hit"]
    assert hits == 30
    time.sleep(1.0)
    assert httpx.get(base + "/api/ops").json()["kpis"]["n_requests"] >= 31  # one view of all workers' traffic


def test_sre_state_published_by_leader_is_seen_by_every_worker(service):
    import json
    import redis
    base, url = service
    r = redis.Redis.from_url(url)
    now = time.time()
    for i in range(30):  # inject a sustained latency breach into the shared telemetry stream
        rec = {"ts": now + i * 1e-3, "kind": "trace", "query": "q", "tenant": "t", "blocked": False, "block_category": None, "cache_hit": False, "grounded": True,
               "retries": 0, "max_hops": 3, "degraded": False, "stage_ms": {"queue_wait": 4000, "retrieve": 5}, "total_ms": 4005, "token_stats": {},
               "cache_hit_ratio": 0, "citation_coverage": 1.0, "llm_used": False, "fallback_model": False}
        r.lpush("telemetry:trace", json.dumps(rec))
    httpx.post(base + "/query", json={"query": "What does fluconazole do to warfarin?", "no_cache": True})  # triggers observability -> leader tick
    deadline, seen = time.time() + 8, {}
    while time.time() < deadline:
        for _ in range(40):
            with httpx.Client() as c:
                h = c.get(base + "/health").json()
            seen[h["pid"]] = h["sre"]["max_hops"]
        if len(seen) >= 2 and all(v == 1 for v in seen.values()):
            break
        httpx.post(base + "/query", json={"query": "Which policy governs PHI identifiers?", "no_cache": True})
        time.sleep(0.5)
    assert len(seen) >= 2 and all(v == 1 for v in seen.values()), seen  # throttled everywhere, not just on the leader


def test_requests_survive_redis_outage():
    """Redis dying mid-flight must degrade to process-local state, not fail requests."""
    import redis  # noqa: F401
    from src import shared
    from src.graph import workflow as W
    port = free_port()
    proc = subprocess.Popen([BIN, "--port", str(port), "--save", "", "--appendonly", "no"], stdout=subprocess.DEVNULL)
    os.environ["REDIS_URL"] = f"redis://127.0.0.1:{port}"
    try:
        for _ in range(40):
            shared.reset()
            if shared.redis_client():
                break
            time.sleep(0.1)
        assert shared.redis_client() is not None
        assert W.ask("Which policy governs PHI identifiers?")["grounded"]
        proc.kill(); proc.wait()
        t = time.time()
        for q in ["What does fluconazole do to warfarin?", "What does fluconazole do to warfarin?", "Is Coumadin affected by amiodarone?"]:
            assert W.ask(q)["answer"]  # no exception
        assert time.time() - t < 5, "must not pay a connect timeout on every request"
    finally:
        proc.kill()
        os.environ["REDIS_URL"] = "redis://127.0.0.1:1"; shared.reset()
