# Root Cause Analysis - latency_p95

- **Generated:** 2026-12-18 09:48:59
- **Trigger:** SRE escalation (latency_p95), severity high
- **Health at escalation:** `{'p95_ms': 2699.47, 'n': 138, 'breaker': 'closed', 'max_hops': 1, 'fallback_model': False, 'errors': {'429': 0, 'cosmos_429': 0}}`
- **SRE actions already tried:** throttle_hops, open_breaker

## Stage latency deltas (failing window vs baseline, ms)

| Stage | Delta |
|---|---|
| queue_wait | +285.58 |
| entity_link | +39.41 |
| retrieve | +15.52 |
| prune | +11.06 |
| finalize | +2.15 |
| cache_lookup | +1.95 |
| sre_gate | -0.00 |
| synthesize | -0.00 |
| guard | -0.00 |
| citation_verify | -0.20 |

## Hypothesis

Latency regression concentrated in stage 'queue_wait' (+285.58 ms vs baseline)

**Validation status:** UNVALIDATED (treat as a guess)

- Suspect stage is external (LLM/Cosmos); isolated local re-run not applicable - hypothesis UNVALIDATED.

## Evidence window

- failing requests: 20, baseline requests: 20

## Suggested remediation (for human review - not applied)

- Collect more evidence; hypothesis insufficient for a concrete fix.
