# Root Cause Analysis - latency_p95

- **Generated:** 2026-12-18 11:33:07
- **Trigger:** SRE escalation (latency_p95), severity high
- **Health at escalation:** `{'p95_ms': 2611.6, 'n': 244, 'breaker': 'closed', 'max_hops': 1, 'fallback_model': False, 'errors': {'429': 0, 'cosmos_429': 0}}`
- **SRE actions already tried:** throttle_hops, open_breaker

## Stage latency deltas (failing window vs baseline, ms)

| Stage | Delta |
|---|---|
| queue_wait | +1866.72 |
| entity_link | +189.42 |
| retrieve | +179.16 |
| prune | +33.15 |
| citation_verify | +6.98 |
| cache_lookup | +5.80 |
| guard | +5.34 |
| finalize | +4.35 |
| sre_gate | +4.11 |
| synthesize | +0.03 |

## Hypothesis

Saturation: requests wait for a worker (queue_wait +1867 ms vs baseline) and wait growth dominates any change in per-stage service time - offered load exceeds worker capacity.

**Validation status:** VALIDATED

- Mean service time (all stages except queue_wait): baseline 22.4 ms -> failing 450.7 ms (+428.4 ms).
- Mean queue_wait: baseline 1.3 ms -> failing 1868.0 ms (+1866.7 ms).
- Wait growth (+1867 ms) is 4x the service-time growth (+428 ms): queueing is the primary cause; any service-time rise may reflect CPU contention (e.g. load generator on the same host).

## Evidence window

- failing requests: 20, baseline requests: 20

## Suggested remediation (for human review - not applied)

- Add serving capacity: more worker processes/replicas (needs shared state: Redis cache + shared telemetry; the SRE agent is per-process today).
- Keep the circuit breaker; shed or queue-bound non-cached traffic earlier (admission control) instead of letting latency grow unbounded.
- Raise the semantic-cache hit rate so fewer requests pay the cold multi-hop path.
