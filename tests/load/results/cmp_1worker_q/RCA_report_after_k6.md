# Root Cause Analysis - latency_p95

- **Generated:** 2026-12-18 11:14:38
- **Trigger:** SRE escalation (latency_p95), severity high
- **Health at escalation:** `{'p95_ms': 2735.32, 'n': 266, 'breaker': 'closed', 'max_hops': 1, 'fallback_model': False, 'errors': {'429': 0, 'cosmos_429': 0}}`
- **SRE actions already tried:** throttle_hops, open_breaker

## Stage latency deltas (failing window vs baseline, ms)

| Stage | Delta |
|---|---|
| queue_wait | +2447.30 |
| retrieve | +59.82 |
| entity_link | +49.93 |
| prune | +15.17 |
| citation_verify | +1.54 |
| finalize | +0.76 |
| synthesize | +0.01 |
| sre_gate | +0.00 |
| cache_lookup | -0.15 |
| guard | -0.21 |

## Hypothesis

Saturation: requests wait for a worker (queue_wait +2447 ms vs baseline) and wait growth dominates any change in per-stage service time - offered load exceeds worker capacity.

**Validation status:** VALIDATED

- Mean service time (all stages except queue_wait): baseline 19.8 ms -> failing 146.6 ms (+126.9 ms).
- Mean queue_wait: baseline 2.0 ms -> failing 2449.3 ms (+2447.3 ms).
- Wait growth (+2447 ms) is 19x the service-time growth (+127 ms): queueing is the primary cause; any service-time rise may reflect CPU contention (e.g. load generator on the same host).

## Evidence window

- failing requests: 20, baseline requests: 20

## Suggested remediation (for human review - not applied)

- Add serving capacity: more worker processes/replicas (needs shared state: Redis cache + shared telemetry; the SRE agent is per-process today).
- Keep the circuit breaker; shed or queue-bound non-cached traffic earlier (admission control) instead of letting latency grow unbounded.
- Raise the semantic-cache hit rate so fewer requests pay the cold multi-hop path.
