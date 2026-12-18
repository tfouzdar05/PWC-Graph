#!/usr/bin/env bash
# Local load-test driver. Starts the API (single worker: SRE/telemetry state is per-process), runs k6 and/or JMeter,
# snapshots server-side ops state after each, and writes everything under tests/load/results/<label>/.
# Usage: K6=/path/k6 JMETER=/path/jmeter tests/load/run_load_tests.sh <label> [SIM_LLM_LATENCY_MS] [SCALE]
set -uo pipefail
cd "$(dirname "$0")/../.."
LABEL=${1:-local}; SIM=${2:-0}; SCALE=${3:-1}; PORT=${PORT:-8123}
OUT=tests/load/results/$LABEL; mkdir -p "$OUT"
# Optional horizontal scale: WORKERS=N (needs REDIS_BIN=/path/to/redis-server for shared cache/telemetry/SRE state)
WORKERS=${WORKERS:-1}; RPORT=${RPORT:-6392}; RURL=""
if [ -n "${REDIS_BIN:-}" ]; then "$REDIS_BIN" --port $RPORT --save "" --appendonly no > "$OUT/redis.log" 2>&1 & RED=$!; RURL=redis://127.0.0.1:$RPORT; sleep 0.5; fi
REDIS_URL=${RURL:-redis://127.0.0.1:1} WORKERS=$WORKERS LOCAL_STORE_DIR=.local_load SIM_LLM_LATENCY_MS=$SIM PORT=$PORT .venv/bin/python -m src.api.app > "$OUT/server.log" 2>&1 &
SRV=$!; trap 'kill $SRV ${RED:-} 2>/dev/null' EXIT; echo "workers=$WORKERS redis=${RURL:-none}" > "$OUT/config.txt"
for i in $(seq 1 40); do curl -sf localhost:$PORT/health >/dev/null && break; sleep 0.5; done
snap() { curl -s localhost:$PORT/api/ops > "$OUT/ops_after_$1.json"; curl -s localhost:$PORT/health > "$OUT/health_after_$1.json"; }
if [ -n "${K6:-}" ]; then
  echo "== k6 (SIM_LLM_LATENCY_MS=$SIM SCALE=$SCALE)"; OUT_DIR=$OUT "$K6" run -e BASE_URL=http://127.0.0.1:$PORT -e SCALE=$SCALE -e OUT_DIR=$OUT -e MID_VUS=${MID_VUS:-500} -e PEAK_VUS=${PEAK_VUS:-1000} tests/load/k6_stress_test.js > "$OUT/k6_stdout.txt" 2>&1; echo "k6 exit $?"
  snap k6; cp docs/RCA_report.md "$OUT/RCA_report_after_k6.md" 2>/dev/null || true
fi
if [ -n "${JMETER:-}" ]; then
  echo "== JMeter"; rm -rf "$OUT/jmeter_html" "$OUT/jmeter.jtl"
  "$JMETER" -n -t tests/load/jmeter_plan.jmx -Jhost=127.0.0.1 -Jport=$PORT -Jthreads=${JM_THREADS:-100} -Jramp=${JM_RAMP:-30} -Jduration=${JM_DURATION:-120} \
    -Jendurance_threads=${JM_ETHREADS:-30} -Jendurance_duration=${JM_EDURATION:-180} -l "$OUT/jmeter.jtl" -e -o "$OUT/jmeter_html" > "$OUT/jmeter_stdout.txt" 2>&1; echo "jmeter exit $?"
  snap jmeter
fi
