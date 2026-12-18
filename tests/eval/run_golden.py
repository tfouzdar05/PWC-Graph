"""Golden-set KPI evaluation: Context Recall@K (gold edges present in the pruned context), multi-hop accuracy
(all gold edges present AND grounded), faithfulness (every claim line carries a verified citation).
Gold edges are hand-written from the corpus text, not copied from extractor output.
Run: python -m tests.eval.run_golden [--hops 3]"""
import json
import sys
from pathlib import Path
from src import telemetry
from src.config import HP
from src.graph import workflow as W
from src.token_opt.pruning import edge_id
from src.tools.clinical_tools import citation_verifier


def run(max_hops=None):
    cases = json.loads((Path(__file__).parent / "golden.json").read_text())
    HP.max_hops = max_hops or HP.max_hops
    rows = []
    for c in cases:
        W.CACHE.clear()
        r = W.ask(c["q"])
        got = {edge_id(e) for e in r.get("triples", [])}
        hit = [g for g in c["gold"] if g in got]
        lines = [l for l in r["answer"].splitlines() if l.strip().startswith("-")]
        faithful = bool(lines) and all(citation_verifier.invoke({"claim": l, "subgraph_context": r["triples"]})["supported"] for l in lines)
        rows.append({"id": c["id"], "hops": c["hops"], "recall": len(hit) / len(c["gold"]), "complete": len(hit) == len(c["gold"]),
                     "faithful": faithful, "missing": [g for g in c["gold"] if g not in got], "n_triples": len(got)})
    mh = [r for r in rows if r["hops"] >= 2]
    rep = {"max_hops": HP.max_hops, "n": len(rows),
           "context_recall": round(sum(r["recall"] for r in rows) / len(rows), 3),
           "recall_single_hop": round(sum(r["recall"] for r in rows if r["hops"] == 1) / sum(r["hops"] == 1 for r in rows), 3),
           "multihop_accuracy": round(sum(r["complete"] and r["faithful"] for r in mh) / len(mh), 3),
           "faithfulness": round(sum(r["faithful"] for r in rows) / len(rows), 3), "cases": rows}
    telemetry.write("eval", {k: rep[k] for k in ("context_recall", "multihop_accuracy", "faithfulness", "max_hops")})
    return rep


if __name__ == "__main__":
    mh = int(sys.argv[sys.argv.index("--hops") + 1]) if "--hops" in sys.argv else None
    rep = run(mh)
    Path(__file__).with_name(f"eval_report_hops{rep['max_hops']}.json").write_text(json.dumps(rep, indent=1))
    print({k: v for k, v in rep.items() if k != "cases"})
    for r in rep["cases"]:
        if not r["complete"] or not r["faithful"]:
            print("MISS", r["id"], r["hops"], r["missing"])
