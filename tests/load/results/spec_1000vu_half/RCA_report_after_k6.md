# Root Cause Analysis - latency_p95

- **Generated:** 2026-12-18 10:24:12
- **Trigger:** SRE escalation (latency_p95), severity high
- **Health at escalation:** `{'p95_ms': 2861.37, 'n': 251, 'breaker': 'closed', 'max_hops': 1, 'fallback_model': False, 'errors': {'429': 0, 'cosmos_429': 0}}`
- **SRE actions already tried:** throttle_hops, open_breaker

## Stage latency deltas (failing window vs baseline, ms)

| Stage | Delta |
|---|---|
| queue_wait | +2380.64 |
| entity_link | +67.00 |
| retrieve | +43.13 |
| prune | +29.56 |
| finalize | +7.73 |
| citation_verify | +1.29 |
| sre_gate | -0.00 |
| synthesize | -0.00 |
| cache_lookup | -0.02 |
| guard | -0.34 |

## Hypothesis

Saturation: requests wait for a worker (queue_wait +2381 ms vs baseline) while per-stage service time is roughly unchanged - offered load exceeds worker capacity.

**Validation status:** VALIDATED

- Mean service time (all stages except queue_wait): baseline 12.7 ms -> failing 161.1 ms (+148.4 ms).
- Mean queue_wait: baseline 1.1 ms -> failing 2381.8 ms (+2380.6 ms).
- Wait growth dominates service-time growth: the system is queueing, not running slower per request.

## Evidence window

- failing requests: 20, baseline requests: 20

## Suggested remediation (for human review - not applied)

- Add serving capacity: more worker processes/replicas (needs shared state: Redis cache + shared telemetry; the SRE agent is per-process today).
- Keep the circuit breaker; shed or queue-bound non-cached traffic earlier (admission control) instead of letting latency grow unbounded.
- Raise the semantic-cache hit rate so fewer requests pay the cold multi-hop path.
