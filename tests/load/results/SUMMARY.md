# Load test summary (local, single uvicorn worker, k6/JMeter on the same 4-core host)

## capacity_200vu_short

**k6**

- requests 2981 (47 rps), error rate 0.00%, checks 100.0%
- latency (client-observed) p50 265 ms, **p95 1019 ms**, p99 1197 ms, max 1381 ms
- real (non-shed) responses served: 2981
- cache-hit share of responses 49.2%, degraded (breaker-shed) responses 0
- thresholds: http_req_duration{endpoint:query} p(95)<2500: PASS; http_req_failed rate<0.01: PASS; checks rate>0.99: PASS

- SRE after run: breaker `closed`, max_hops `2`, active alerts []
- SRE events: 

## cmp_1worker_q

_config: workers=1 redis=none_

**k6**

- requests 5786 (82 rps), error rate 0.36%, checks 99.8%
- latency (client-observed) p50 3993 ms, **p95 10141 ms**, p99 11454 ms, max 11932 ms
- real (non-shed) responses served: 3862
- cache-hit share of responses 49.3%, degraded (breaker-shed) responses 1924
- thresholds: http_req_duration{endpoint:query} p(95)<2500: FAIL; checks rate>0.99: PASS; http_req_failed rate<0.01: PASS

- SRE after run: breaker `half_open`, max_hops `1`, active alerts ['latency_p95']
- SRE events: action:throttle_hops; action:open_breaker; breaker_half_open:

## cmp_3workers_shared_q

_config: workers=3 redis=redis://127.0.0.1:6392_

**k6**

- requests 7718 (121 rps), error rate 0.00%, checks 100.0%
- latency (client-observed) p50 2489 ms, **p95 3774 ms**, p99 4645 ms, max 5322 ms
- real (non-shed) responses served: 5250
- cache-hit share of responses 47.9%, degraded (breaker-shed) responses 2468
- thresholds: http_req_failed rate<0.01: PASS; http_req_duration{endpoint:query} p(95)<2500: FAIL; checks rate>0.99: PASS

- SRE after run: breaker `open`, max_hops `1`, active alerts ['latency_p95']
- SRE events: action:throttle_hops; action:open_breaker

## jmeter_short

**JMeter**

| Thread group | samples | rps | p50 ms | p95 ms | max ms | error % |
|---|---|---|---|---|---|---|
| POST /query (endurance) | 300 | 16 | 8 | 9 | 10 | 0.00 |
| POST /query (sustained) | 2835 | 96 | 19 | 50 | 239 | 0.00 |

- server KPIs after run: cache hit ratio 1.0, token reduction (effective) 100.0%, breaker `closed`

## spec_1000vu

**k6**

- requests 19900 (82 rps), error rate 0.00%, checks 100.0%
- latency (client-observed) p50 2390 ms, **p95 10561 ms**, p99 10809 ms, max 11147 ms
- real (non-shed) responses served: 15283
- cache-hit share of responses 49.2%, degraded (breaker-shed) responses 4617
- thresholds: http_req_failed rate<0.01: PASS; http_req_duration{endpoint:query} p(95)<2500: FAIL; checks rate>0.99: PASS

- SRE after run: breaker `half_open`, max_hops `1`, active alerts ['latency_p95']
- SRE events: action:throttle_hops; action:open_breaker; breaker_half_open:; resolved:latency_p95; action:throttle_hops; action:open_breaker; breaker_half_open:

## spec_1000vu_3workers

_config: workers=3 redis=redis://127.0.0.1:6392_

**k6**

- requests 15452 (126 rps), error rate 0.00%, checks 100.0%
- latency (client-observed) p50 1998 ms, **p95 4978 ms**, p99 5467 ms, max 5969 ms
- real (non-shed) responses served: 11671
- cache-hit share of responses 49.8%, degraded (breaker-shed) responses 3781
- thresholds: http_req_failed rate<0.01: PASS; checks rate>0.99: PASS; http_req_duration{endpoint:query} p(95)<2500: FAIL

- SRE after run: breaker `closed`, max_hops `3`, active alerts []
- SRE events: action:throttle_hops; action:throttle_hops; action:open_breaker; breaker_half_open:; breaker_half_open:; breaker_half_open:; breaker_half_open:; resolved:latency_p95

## spec_1000vu_half

**k6**

- requests 9466 (74 rps), error rate 0.00%, checks 100.0%
- latency (client-observed) p50 2664 ms, **p95 12129 ms**, p99 12505 ms, max 12726 ms
- real (non-shed) responses served: 7372
- cache-hit share of responses 49.1%, degraded (breaker-shed) responses 2094
- thresholds: http_req_duration{endpoint:query} p(95)<2500: FAIL; http_req_failed rate<0.01: PASS; checks rate>0.99: PASS

- SRE after run: breaker `half_open`, max_hops `1`, active alerts ['latency_p95']
- SRE events: action:throttle_hops; action:open_breaker; breaker_half_open:
