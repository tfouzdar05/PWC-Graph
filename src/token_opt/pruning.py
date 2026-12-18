"""Token mechanism 1: subgraph pruning + top-K edge filtering + duplicate-triple removal."""
from collections import defaultdict
import re
from ..ingestion import tokenizer as T, normalizer as N


def edge_id(e: dict) -> str:
    return f"{e['head']}-{e['relation']}->{e['tail']}"


def doc_of(chunk_id: str) -> str:
    return chunk_id.split("#")[0]


def prune(edges: list, top_k: int) -> list:
    """Drop inverse (traversal-only) edges, dedupe (head,rel,tail), keep top_k highest-weight per seed/head."""
    best = {}
    for e in edges:
        if e["relation"].startswith("~"):
            continue
        k = (e["head"], e["relation"], e["tail"])
        if k not in best or e["weight"] > best[k]["weight"]:
            best[k] = e
    by_head = defaultdict(list)
    for e in best.values():
        by_head[e["head"]].append(e)
    out = []
    for lst in by_head.values():
        out += sorted(lst, key=lambda e: (-e["weight"], e["hop"]))[:top_k]
    return sorted(out, key=lambda e: (e["hop"], -e["weight"]))


def render(edges: list, chunks: dict, prov_ids: list) -> str:
    lines = [f"{e['head']} --{e['relation']}--> {e['tail']}  (w={e['weight']:.1f}, prov={','.join(e['provenance'])})" for e in edges]
    ev = [f"[{cid}] {chunks[cid].text}" for cid in dict.fromkeys(prov_ids) if cid in chunks]
    return "TRIPLES:\n" + "\n".join(lines) + "\nEVIDENCE:\n" + "\n".join(ev)


def snippet(chunk, head: str, tail: str) -> str:
    """Evidence trimming: keep only the sentence/table-row that mentions the triple's entities (+ header line)."""
    lines = chunk.text.splitlines()
    hdr, body = lines[0], "\n".join(lines[1:])
    best = ""
    for sent in re.split(r"(?<=[.])\s+|\n", body):
        ents = set(N.find_entities(sent))
        if head in ents and tail in ents:
            return f"{hdr}\n{sent.strip()}"
        if head in ents and not best:
            best = sent.strip()
    return f"{hdr}\n{best}" if best else chunk.text


def evidence(edges: list, chunks: dict) -> list:
    out = []
    for e in edges:
        cid = e["provenance"][0]
        if cid in chunks:
            sn = snippet(chunks[cid], e["head"], e["tail"])
            if sn not in out:
                out.append(sn)
    return out


def measure(raw_edges: list, pruned: list, chunks: dict) -> dict:
    """Exact prompt-token reduction: unpruned context (all edges incl. inverse + all touched chunks)
    vs pruned context (deduped top-K triples + only chunks they cite)."""
    raw_prov = [p for e in raw_edges for p in e["provenance"]]
    base = T.count_tokens(render(raw_edges, chunks, raw_prov))
    lines = [f"{e['head']} --{e['relation']}--> {e['tail']}  (w={e['weight']:.1f}, prov={','.join(e['provenance'])})" for e in pruned]
    opt = T.count_tokens("TRIPLES:\n" + "\n".join(lines) + "\nEVIDENCE:\n" + "\n".join(evidence(pruned, chunks)))
    return {"baseline_tokens": base, "pruned_tokens": opt,
            "reduction_pct": round(100 * (1 - opt / base), 1) if base else 0.0,
            "raw_edges": len(raw_edges), "kept_edges": len(pruned)}
