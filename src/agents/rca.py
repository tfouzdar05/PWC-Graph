"""Agent 3 - RCA: event-driven diagnostic LangGraph subgraph, triggered by SRE incidents.
trace reconstruction -> baseline comparison -> hypothesis -> isolated validation -> markdown report.
Proposes and validates a cause; NEVER applies a fix."""
import statistics
import time
from pathlib import Path
from typing import TypedDict
from langgraph.graph import StateGraph, END
from .. import telemetry
from ..mcp_servers.client import call as mcp

REPORT = Path("docs/RCA_report.md")
HISTORY = Path("docs/rca")


class RCAState(TypedDict, total=False):
    incident: dict
    failing: list
    baseline: list
    deltas: dict
    hypothesis: str
    suspect_stage: str
    validated: bool
    evidence: list
    report: str


def collect(s):
    recs = mcp("telemetry", "query_metrics", {"kind": "trace", "limit": 5000})["records"]
    inc_ts = s["incident"]["ts"]
    served = [r for r in recs if not r["blocked"] and not r["cache_hit"] and not r["degraded"]]
    failing = [r for r in served if r["ts"] <= inc_ts][-20:]
    # known-good baseline = the earliest healthy traces in the buffer (not the window just before the incident,
    # which under sustained overload is already degraded)
    healthy = [r for r in served if r["ts"] < (failing[0]["ts"] if failing else inc_ts) and r["total_ms"] < 2500]
    baseline = healthy[:20] or [r for r in served if r["ts"] < (failing[0]["ts"] if failing else inc_ts)][-20:] or served[:5]
    return {"failing": failing, "baseline": baseline}


def correlate(s):
    stages = {st for r in s["failing"] + s["baseline"] for st in r["stage_ms"]}
    mean = lambda rows, st: statistics.mean(r["stage_ms"].get(st, 0) for r in rows) if rows else 0.0
    deltas = {st: round(mean(s["failing"], st) - mean(s["baseline"], st), 2) for st in stages}
    return {"deltas": deltas}


def hypothesize(s):
    inc = s["incident"]
    if inc["alert"] == "llm_429":
        return {"suspect_stage": "synthesize", "hypothesis": "LLM API rate limit (HTTP 429) exhaustion in the synthesis stage; fallback model routing absorbed the load."}
    if inc["alert"] == "cosmos_throttle":
        return {"suspect_stage": "retrieve", "hypothesis": "Cosmos DB RU/s throttling during graph traversal."}
    stage = max(s["deltas"], key=s["deltas"].get) if s["deltas"] else "unknown"
    if stage == "queue_wait":
        return {"suspect_stage": "queue_wait", "hypothesis":
                f"Saturation: requests wait for a worker (queue_wait {s['deltas'][stage]:+.0f} ms vs baseline) and wait growth dominates any change in per-stage service time - offered load exceeds worker capacity."}
    hops = {r["max_hops"] for r in s["failing"]}
    why = f"Latency regression concentrated in stage '{stage}' (+{s['deltas'].get(stage, 0)} ms vs baseline)"
    if stage in ("retrieve", "prune") and (max(hops) if hops else 0) >= 2:
        why += f"; traversal radius max_hops={max(hops)} fans out the subgraph under load"
    return {"suspect_stage": stage, "hypothesis": why}


def _mean_service_ms(rows):
    return statistics.mean(sum(v for k, v in r["stage_ms"].items() if k != "queue_wait") for r in rows) if rows else 0.0


def validate(s):
    """Isolated re-run of just the suspect stage (hop radius 1 vs the failing radius) - never mutates config."""
    if s["suspect_stage"] == "queue_wait":  # confirm from telemetry: wait grew, service time did not
        f, b = _mean_service_ms(s["failing"]), _mean_service_ms(s["baseline"])
        qf = statistics.mean(r["stage_ms"].get("queue_wait", 0) for r in s["failing"]) if s["failing"] else 0
        qb = statistics.mean(r["stage_ms"].get("queue_wait", 0) for r in s["baseline"]) if s["baseline"] else 0
        ok = (qf - qb) > 3 * max(f - b, 1.0)
        return {"validated": ok, "evidence": [f"Mean service time (all stages except queue_wait): baseline {b:.1f} ms -> failing {f:.1f} ms ({f - b:+.1f} ms).",
                                              f"Mean queue_wait: baseline {qb:.1f} ms -> failing {qf:.1f} ms ({qf - qb:+.1f} ms).",
                                              f"Wait growth ({qf - qb:+.0f} ms) is {(qf - qb) / max(f - b, 1.0):.0f}x the service-time growth ({f - b:+.0f} ms): queueing is the primary cause; any service-time rise may reflect CPU contention (e.g. load generator on the same host)." if ok else "Service time grew comparably; saturation is not the sole cause."]}
    if s["suspect_stage"] not in ("retrieve", "prune"):
        return {"validated": False, "evidence": ["Suspect stage is external (LLM/Cosmos); isolated local re-run not applicable - hypothesis UNVALIDATED."]}
    sample = {"query": "What does fluconazole do to warfarin?", "linked": ["drug:fluconazole"]}
    out = []
    for hops in (1, 3):
        t = time.perf_counter()
        r = mcp("graph", "traverse_subgraph", {"seeds": sample["linked"], "max_hops": hops})
        out.append((hops, len(r["edges"]), (time.perf_counter() - t) * 1000))
    (_, e1, t1), (_, e3, t3) = out
    ok = e3 > e1
    return {"validated": ok, "evidence": [f"Isolated traversal: hops=1 -> {e1} edges in {t1:.1f} ms; hops=3 -> {e3} edges in {t3:.1f} ms.",
                                          "Larger radius returns more edges (more context/work), consistent with the hypothesis." if ok else "No difference observed; hypothesis not supported."]}


def report(s):
    inc = s["incident"]
    d = sorted(s["deltas"].items(), key=lambda x: -x[1])
    md = [f"# Root Cause Analysis - {inc['alert']}", "",
          f"- **Generated:** {time.strftime('%Y-%m-%d %H:%M:%S')}",
          f"- **Trigger:** SRE escalation ({inc['alert']}), severity {inc.get('severity')}",
          f"- **Health at escalation:** `{inc['health']}`",
          f"- **SRE actions already tried:** {', '.join(inc['tried']) or 'none'}", "",
          "## Stage latency deltas (failing window vs baseline, ms)", "", "| Stage | Delta |", "|---|---|"]
    md += [f"| {k} | {v:+.2f} |" for k, v in d]
    md += ["", "## Hypothesis", "", s["hypothesis"], "", f"**Validation status:** {'VALIDATED' if s['validated'] else 'UNVALIDATED (treat as a guess)'}", ""]
    md += [f"- {e}" for e in s["evidence"]]
    md += ["", "## Evidence window", "", f"- failing requests: {len(s['failing'])}, baseline requests: {len(s['baseline'])}",
           "", "## Suggested remediation (for human review - not applied)", ""]
    md += {"queue_wait": ["- Add serving capacity: more worker processes/replicas (needs shared state: Redis cache + shared telemetry; the SRE agent is per-process today).",
                          "- Keep the circuit breaker; shed or queue-bound non-cached traffic earlier (admission control) instead of letting latency grow unbounded.",
                          "- Raise the semantic-cache hit rate so fewer requests pay the cold multi-hop path."],
           "retrieve": ["- Keep `max_hops` throttled to 1 while load > capacity; scale Container App replicas / Cosmos RU/s.", "- Cache 2-hop subgraphs for hot seed entities."],
           "synthesize": ["- Raise Azure OpenAI TPM quota or add a second deployment for fallback routing.", "- Increase semantic-cache coverage to reduce LLM calls."]
           }.get(s["suspect_stage"], ["- Collect more evidence; hypothesis insufficient for a concrete fix."])
    return {"report": "\n".join(md) + "\n"}


def persist(s):
    HISTORY.mkdir(parents=True, exist_ok=True)
    REPORT.write_text(s["report"])
    (HISTORY / f"RCA-{int(s['incident']['ts'])}-{s['incident']['alert']}.md").write_text(s["report"])
    telemetry.write("rca", {"alert": s["incident"]["alert"], "hypothesis": s["hypothesis"], "validated": s["validated"]})
    return {}


def build():
    g = StateGraph(RCAState)
    for n, f in [("collect", collect), ("correlate", correlate), ("hypothesize", hypothesize), ("validate", validate), ("report", report), ("persist", persist)]:
        g.add_node(n, f)
    g.set_entry_point("collect")
    for a, b in [("collect", "correlate"), ("correlate", "hypothesize"), ("hypothesize", "validate"), ("validate", "report"), ("report", "persist"), ("persist", END)]:
        g.add_edge(a, b)
    return g.compile()


GRAPH = build()


def investigate(incident: dict) -> dict:
    return GRAPH.invoke({"incident": incident})
