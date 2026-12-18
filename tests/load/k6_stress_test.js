// k6 staged stress test: 50 -> 500 -> 1000 VUs of concurrent multi-hop Graph RAG queries.
//   (MID_VUS/PEAK_VUS override the 500/1000 targets for capacity-knee runs)
//   k6 run -e BASE_URL=http://127.0.0.1:8000 -e SCALE=1 tests/load/k6_stress_test.js
// SCALE multiplies stage durations (use 0.25 for a quick smoke run).
import http from 'k6/http';
import { check, sleep } from 'k6';
import { Counter, Rate, Trend } from 'k6/metrics';

const BASE = __ENV.BASE_URL || 'http://127.0.0.1:8000';
const S = parseFloat(__ENV.SCALE || '1');
const MID = parseInt(__ENV.MID_VUS || '500'), PEAK = parseInt(__ENV.PEAK_VUS || '1000');
const d = s => `${Math.max(1, Math.round(s * S))}s`;

const SUBJECTS = ['Xarelto', 'Coumadin', 'warfarin', 'apixaban', 'Eliquis', 'fluconazole', 'amiodarone', 'rivaroxaban', 'ketoconazole'];
const ASKS = ['Does %s need prior authorization?', 'What interacts with %s?', 'Which policy applies to %s and which condition does it cover?',
  'What is %s contraindicated with?', 'Which enzyme or drug is linked to %s through a second hop?'];
const cacheHit = new Rate('cache_hit_rate'), degraded = new Counter('degraded_responses'), blocked = new Counter('blocked_responses'),
  ungrounded = new Counter('ungrounded_answers'), queryMs = new Trend('query_ms', true);

export const options = {
  scenarios: {
    ramp: {
      executor: 'ramping-vus', startVUs: 0, gracefulRampDown: '10s',
      stages: [
        { duration: d(20), target: 50 },   // warm-up
        { duration: d(40), target: 50 },
        { duration: d(30), target: MID },
        { duration: d(40), target: MID },
        { duration: d(30), target: PEAK }, // spike
        { duration: d(60), target: PEAK }, // sustained peak
        { duration: d(20), target: 0 },
      ],
    },
  },
  thresholds: {
    'http_req_duration{endpoint:query}': ['p(95)<2500'],
    'http_req_failed': ['rate<0.01'],
    'checks': ['rate>0.99'],
  },
  summaryTrendStats: ['avg', 'min', 'med', 'p(90)', 'p(95)', 'p(99)', 'max'],
};

export default function () {
  // mix of fresh phrasings (cache misses -> full multi-hop retrieval) and repeats (cache hits)
  const cold = Math.random() < 0.5;  // 50% force the cold multi-hop path (no_cache), 50% may hit the semantic cache
  const q = Math.random() < 0.3 ? 'Does Xarelto need prior authorization for CKD stage 4?'
    : ASKS[Math.floor(Math.random() * ASKS.length)].replace('%s', SUBJECTS[Math.floor(Math.random() * SUBJECTS.length)]);
  const res = http.post(`${BASE}/query`, JSON.stringify({ query: q, no_cache: cold }), { headers: { 'Content-Type': 'application/json' }, tags: { endpoint: 'query' } });
  let body = {};
  try { body = res.json(); } catch (e) { /* non-JSON error body */ }
  check(res, {
    'status 200': r => r.status === 200,
    'has answer': () => typeof body.answer === 'string' && body.answer.length > 0,
    'cited or refused': () => body.blocked || body.degraded || !body.grounded || body.answer.includes('[Source:'),
  });
  cacheHit.add(!!body.cache_hit); queryMs.add(res.timings.duration);
  if (body.degraded) degraded.add(1);
  if (body.blocked) blocked.add(1);
  if (body.grounded === false && !body.blocked && !body.degraded) ungrounded.add(1);
  sleep(1 + Math.random() * 2);  // 1-3 s user think time
}

// Capture server-side SRE/observability state after the run (breaker, throttled hops, KPIs).
export function teardown() {
  const ops = http.get(`${BASE}/api/ops`);
  if (ops.status === 200) { console.log('SERVER_OPS ' + JSON.stringify({ sre: ops.json().sre, active: ops.json().sre_active, kpis: ops.json().kpis, events: ops.json().sre_events })); }
}

const esc = s => String(s).replace(/&/g, '&amp;').replace(/</g, '&lt;');
export function handleSummary(data) {
  const m = data.metrics, rows = Object.entries(m).map(([k, v]) => `<tr><td>${esc(k)}</td><td><pre>${esc(JSON.stringify(v.values))}</pre></td></tr>`).join('');
  const th = Object.entries(m).flatMap(([k, v]) => Object.entries(v.thresholds || {}).map(([t, r]) => `<tr><td>${esc(k)}</td><td>${esc(t)}</td><td>${r.ok ? 'PASS' : 'FAIL'}</td></tr>`)).join('');
  const dir = __ENV.OUT_DIR || 'tests/load/results';
  return {
    [`${dir}/k6_summary.json`]: JSON.stringify(data, null, 1),
    [`${dir}/k6_report.html`]: `<!doctype html><meta charset=utf-8><title>k6 report</title><body style="font-family:sans-serif"><h1>k6 stress test</h1><h2>Thresholds</h2><table border=1 cellpadding=4>${th}</table><h2>Metrics</h2><table border=1 cellpadding=4>${rows}</table></body>`,
    stdout: '\n',
  };
}
