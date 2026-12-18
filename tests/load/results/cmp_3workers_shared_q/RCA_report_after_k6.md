# Root Cause Analysis - latency_p95

- **Generated:** 2026-12-18 11:31:12
- **Trigger:** SRE escalation (latency_p95), severity high
- **Health at escalation:** `{'p95_ms': 3046.16, 'n': 265, 'breaker': 'closed', 'max_hops': 1, 'fallback_model': False, 'errors': {'429': 0, 'cosmos_429': 0}}`
- **SRE actions already tried:** throttle_hops, open_breaker

## Stage latency deltas (failing window vs baseline, ms)

| Stage | Delta |
|---|---|
| queue_wait | +1891.95 |
| retrieve | +254.90 |
| entity_link | +161.32 |
| prune | +46.25 |
| guard | +23.10 |
| cache_lookup | +16.56 |
| citation_verify | +12.06 |
| sre_gate | +6.88 |
| finalize | +3.03 |
| synthesize | +0.01 |

## Hypothesis

Saturation: requests wait for a worker (queue_wait +1892 ms vs baseline) and wait growth dominates any change in per-stage service time - offered load exceeds worker capacity.

**Validation status:** VALIDATED

- Mean service time (all stages except queue_wait): baseline 16.2 ms -> failing 540.3 ms (+524.1 ms).
- Mean queue_wait: baseline 1.2 ms -> failing 1893.1 ms (+1891.9 ms).
- Wait growth (+1892 ms) is 4x the service-time growth (+524 ms): queueing is the primary cause; any service-time rise may reflect CPU contention (e.g. load generator on the same host).

## Evidence window

- failing requests: 20, baseline requests: 20

## Suggested remediation (for human review - not applied)

- Add serving capacity: more worker processes/replicas (needs shared state: Redis cache + shared telemetry; the SRE agent is per-process today).
- Keep the circuit breaker; shed or queue-bound non-cached traffic earlier (admission control) instead of letting latency grow unbounded.
- Raise the semantic-cache hit rate so fewer requests pay the cold multi-hop path.
