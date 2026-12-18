"""Collect k6 / JMeter / server-side results into tests/load/results/SUMMARY.md.
Usage: python3 tests/load/summarize.py"""
import csv
import json
import statistics
from pathlib import Path

R = Path(__file__).parent / "results"


def k6(label):
    f = R / label / "k6_summary.json"
    if not f.exists():
        return None
    m = json.load(f.open())["metrics"]
    v = lambda k, s: m.get(k, {}).get("values", {}).get(s)
    q = "http_req_duration{endpoint:query}"
    th = {f"{k} {t}": ("PASS" if r["ok"] else "FAIL") for k, x in m.items() for t, r in (x.get("thresholds") or {}).items()}
    return {"reqs": v("http_reqs", "count"), "rps": v("http_reqs", "rate"), "p50": v(q, "med"), "p95": v(q, "p(95)"), "p99": v(q, "p(99)"), "max": v(q, "max"),
            "err": v("http_req_failed", "rate"), "checks": v("checks", "rate"), "cache": v("cache_hit_rate", "rate"), "degraded": v("degraded_responses", "count") or 0,
            "thresholds": th}


def jmeter(label):
    f = R / label / "jmeter.jtl"
    if not f.exists():
        return None
    rows = list(csv.DictReader(f.open()))
    out = {}
    for lab in sorted({r["label"] for r in rows}):
        rs = [r for r in rows if r["label"] == lab]
        el = sorted(int(r["elapsed"]) for r in rs)
        span = (max(int(r["timeStamp"]) + int(r["elapsed"]) for r in rs) - min(int(r["timeStamp"]) for r in rs)) / 1000
        out[lab] = {"n": len(rs), "rps": len(rs) / span if span else 0, "p50": statistics.median(el), "p95": el[int(.95 * (len(el) - 1))], "max": el[-1],
                    "err_pct": 100 * sum(r["success"] != "true" for r in rs) / len(rs)}
    return out


def ops(label, tag):
    f = R / label / f"ops_after_{tag}.json"
    return json.load(f.open()) if f.exists() else None


def main():
    L = ["# Load test summary (local, single uvicorn worker, k6/JMeter on the same 4-core host)", ""]
    for label in sorted(p.name for p in R.iterdir() if p.is_dir()):
        cfg = (R / label / "config.txt")
        L += [f"## {label}", ""] + ([f"_config: {cfg.read_text().strip()}_", ""] if cfg.exists() else [])
        k = k6(label)
        if k:
            L += ["**k6**", "", f"- requests {k['reqs']:.0f} ({k['rps']:.0f} rps), error rate {100 * (k['err'] or 0):.2f}%, checks {100 * (k['checks'] or 0):.1f}%",
                  f"- latency (client-observed) p50 {k['p50']:.0f} ms, **p95 {k['p95']:.0f} ms**, p99 {k['p99']:.0f} ms, max {k['max']:.0f} ms",
                  f"- real (non-shed) responses served: {k['reqs'] - k['degraded']:.0f}",
                  f"- cache-hit share of responses {100 * (k['cache'] or 0):.1f}%, degraded (breaker-shed) responses {k['degraded']:.0f}",
                  "- thresholds: " + "; ".join(f"{a}: {b}" for a, b in k["thresholds"].items()), ""]
            o = ops(label, "k6")
            if o:
                L += [f"- SRE after run: breaker `{o['sre']['breaker']}`, max_hops `{o['sre']['max_hops']}`, active alerts {o['sre_active']}",
                      "- SRE events: " + "; ".join(f"{e['event']}:{e.get('action', e.get('alert', ''))}" for e in o["sre_events"]), ""]
        j = jmeter(label)
        if j:
            L += ["**JMeter**", "", "| Thread group | samples | rps | p50 ms | p95 ms | max ms | error % |", "|---|---|---|---|---|---|---|"]
            L += [f"| {a} | {b['n']} | {b['rps']:.0f} | {b['p50']:.0f} | {b['p95']:.0f} | {b['max']:.0f} | {b['err_pct']:.2f} |" for a, b in j.items()]
            o = ops(label, "jmeter")
            if o:
                kp = o["kpis"]
                L += ["", f"- server KPIs after run: cache hit ratio {kp['cache_hit_ratio']}, token reduction (effective) {kp['token_reduction_effective_pct']}%, breaker `{o['sre']['breaker']}`"]
            L.append("")
    (R / "SUMMARY.md").write_text("\n".join(L))
    print("\n".join(L))


main()
