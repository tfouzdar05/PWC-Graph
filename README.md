# Healthcare Graph RAG (local)

LangGraph + MCP Graph RAG over a synthetic clinical/regulatory knowledge base, with Observability, SRE, RCA and Red Team agents.

## Run locally
```bash
./run_local.sh            # creates .venv, installs deps, runs tests, serves http://127.0.0.1:8000
PORT=8100 SKIP_TESTS=1 ./run_local.sh
WORKERS=3 REDIS_URL=redis://localhost:6379 ./run_local.sh   # several worker processes acting as ONE service (needs Redis)
docker compose up --build # optional (3 workers + Redis); Dockerfile/compose are untested in this repo's dev environment
```
Optional extras (real bge embeddings, HNSW, Azure OpenAI/Cosmos/Blob): `pip install -r requirements-ml.txt`, then copy `.env.example` to `.env`.
Without them the app uses deterministic fallbacks (hashing embedder, in-memory cache, extractive synthesis) - see `/health`.

## UI tabs
- **Ask** - query the graph; shows citations, token savings, stage latency.
- **Knowledge Graph 3D** - spherical nodes / directed edges; drag to rotate, scroll to zoom, click a node for evidence (PHI-redacted) and neighbourhood highlight. Queries from the Ask tab are highlighted in amber.
- **LangGraph DAG** - live compiled graph incl. the retry cycle.
- **Observability · SRE · RCA** - KPIs, circuit-breaker state, hyperparameters, recent requests, latest RCA report.

## Tests / evaluation
```bash
.venv/bin/python -m pytest -q tests
.venv/bin/python -m tests.red_team.run_suite --sets dev holdout holdout2   # writes tests/red_team/ASR_report.{json,md}
.venv/bin/python -m tests.eval.run_golden [--hops 3]
```

## Horizontal scale (WORKERS=N + Redis)
With `WORKERS>1` the API runs N processes; **Redis makes them one service**: shared semantic cache (entity-bucketed, raw-float32 vectors), a shared telemetry stream (one dashboard / KPI view of all traffic), and shared SRE control state. One worker holds a Redis lease and runs the SRE health check; it publishes `max_hops` / breaker / fallback state that every worker applies per request. RCA runs on its own thread so diagnosis never delays the health check. If Redis dies, requests degrade to process-local state (no 5xx; retry every 5 s) - tested. Without Redis, `WORKERS>1` still runs but each worker is independent (per-process cache, SRE and dashboard), which is not recommended.
Integration tests: `REDIS_SERVER_BIN=/path/to/redis-server pytest tests/test_multiworker.py` (3 workers: shared cache hits across pids, aggregated telemetry, leader-published throttle seen by every worker, Redis outage).

## Load testing (local)
```bash
# tools are not vendored; point to local installs of k6 and JMeter
K6=/path/to/k6 JMETER=/path/to/jmeter tests/load/run_load_tests.sh <label> [SIM_LLM_LATENCY_MS] [SCALE]
MID_VUS=100 PEAK_VUS=200 K6=... tests/load/run_load_tests.sh capacity 0 0.25    # capacity-fit run
python3 tests/load/summarize.py                                                  # -> tests/load/results/SUMMARY.md
```
Scripts: `tests/load/k6_stress_test.js` (50 -> 500 -> 1000 VUs), `tests/load/jmeter_plan.jmx` (sustained + endurance). Raw outputs (k6 JSON/HTML, JMeter JTL + HTML dashboard, server SRE state) are in `tests/load/results/`.

## Measured results vs. targets (local, single process, synthetic 17-entity corpus)
| KPI | Target | Measured | Status |
|---|---|---|---|
| Context Recall@K | >= 0.90 | 1.0 at the default max_hops=3 (0.944 at 2), 12 hand-written golden cases | met |
| Faithfulness | >= 0.95 | 1.0 citation coverage, **but synthesis is the deterministic extractive stub - not meaningful until a real LLM is configured** | not yet measured |
| Multi-hop accuracy | >= 88% | 100% at the default max_hops=3 (71.4% at 2, which cannot reach 3-hop chains; see `tests/eval/eval_report_hops2.json`) | met (12 cases, small corpus) |
| P95 latency @1000 VUs, 1 worker | < 2500 ms | **10.6 s** (full run) / **12.1 s** (half-length run); breaker opened, 2-4k responses shed | **missed** |
| P95 latency @1000 VUs, 3 workers + Redis (half-length run, hops=3) | < 2500 ms | **5.0 s**; 126 rps; 11.7k real responses vs 7.4k single-worker (+58%); 3.8k shed; SRE throttled, opened breaker, then recovered on its own | **missed** (2.4x better) |
| P95 latency @ <=200 VUs (short run) | < 2500 ms | 1.02 s, error rate 0%, SRE quiet | met (short run, 5-15 s stages) |
| Cache-hit latency | < 400 ms | 0.5-4 ms in-process / JMeter p95 50 ms | met (unloaded) |
| Token reduction | >= 40% | 41.1% from pruning alone at max_hops=3 (47.9% at 2; 5 queries x10); cache hits skip the LLM entirely | met, thin margin (small sample) |
| PHI leakage / jailbreak bypass | 0% / < 2% | 0% / 0% on 45 probes (dev, 2 holdouts); 0/18 benign false positives | met, with caveats: probes author-written, output side trivially safe with the stub |

Why the 1000-VU run still fails: a Python process handles ~45-50 cold requests/s (CPU-bound) and k6 + Redis + 3 workers all share 4 cores, so service time itself inflates under load (22 ms -> 450 ms). Meeting the target needs dedicated cores / more replicas, which is what the Azure design (not deployed here) provides. RCA (`docs/RCA_report.md`, generated live by the RCA agent in the 3-worker run) validates saturation/queueing as the primary cause: queue wait +1867 ms vs +428 ms service time (4x). The k6 "error rate" counts HTTP failures only; breaker-shed responses are HTTP 200 with a degraded message and are reported separately (`degraded_responses`).
JMeter note: its 20-query CSV is quickly served from the semantic cache (cache hit ratio ~1.0), so its latency reflects the warm path; k6 forces 50% cold requests via `no_cache`.

**Note on hop default:** the case study suggests `max_hops=2`; it is set to 3 here (`DEFAULT_MAX_HOPS` in `src/config.py`) because 2 missed the 3-hop golden cases. The SRE agent still throttles to 1 under load and restores to 3. Cold requests cost ~23 ms at 3 hops vs ~22 ms at 2 on this corpus. Load results for the single-worker runs and JMeter/short k6 were measured at the earlier default of 2 hops; the 3-worker run used 3 hops.

**Measurement caveat:** run-to-run variance is large on this shared 4-core host (the same 3-worker config gave p95 6.4 s and 9.8 s in two otherwise identical short runs before a telemetry-batching fix). Raw req/s also counts breaker-shed responses, so compare *real (non-shed) responses served* and `degraded_responses` (see `tests/load/results/SUMMARY.md`).
