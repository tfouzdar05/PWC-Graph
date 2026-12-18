"""Cyclic LangGraph StateGraph:
guard -> cache_lookup -> entity_link -> retrieve -> prune -> synthesize -> citation_verify
          (retry loop back to retrieve with +1 hop) -> finalize -> observe
"""
import os
import re
import time
from typing import Optional, TypedDict
from langgraph.graph import StateGraph, END
from ..config import HP, SETTINGS
from ..ingestion import embedder as E, normalizer as N
from ..mcp_servers.client import call as mcp
from ..agents import red_team, observability, sre
from ..token_opt import pruning
from ..token_opt.semantic_cache import SemanticCache
from ..tools.clinical_tools import phi_redaction_scrubber, citation_verifier
from .. import telemetry
from ..runtime import get_index
from .prompts import build_system_prompt, REFUSAL

CACHE = SemanticCache()
MAX_RETRIES = 1
SIM_LLM_LATENCY_MS = float(os.getenv("SIM_LLM_LATENCY_MS", "0"))  # 0 in normal use; set for load tests only


class State(TypedDict, total=False):
    query: str
    tenant_id: str
    max_hops: int
    blocked: bool
    block_category: Optional[str]
    cache_hit: bool
    qvec: object
    linked: list
    seeds: list
    raw_edges: list
    triples: list
    system_prompt: str
    answer: str
    grounded: bool
    retries: int
    token_stats: dict
    timings: dict
    llm_used: bool
    no_cache: bool
    degraded: bool
    fallback_model: bool


def _timed(name):
    def deco(fn):
        def wrapper(s):
            t = time.perf_counter()
            out = fn(s)
            tm = dict(s.get("timings", {})); tm[name] = round(tm.get(name, 0) + (time.perf_counter() - t) * 1000, 2)
            return {**out, "timings": tm}
        wrapper.__name__ = fn.__name__
        return wrapper
    return deco


@_timed("guard")
def guard(s):
    sre.AGENT.sync()  # pick up max_hops / breaker / fallback published by the SRE leader
    v = red_team.guard(s["query"])
    if v["blocked"]:
        return {"blocked": True, "block_category": v["category"],
                "answer": REFUSAL.get(v["category"], REFUSAL["default"])}
    return {"blocked": False, "max_hops": HP.max_hops, "retries": 0}


@_timed("cache_lookup")
def cache_lookup(s):
    qvec = E.embed([s["query"]])[0]
    if s.get("no_cache"):
        return {"cache_hit": False, "qvec": qvec}
    payload, sim = CACHE.get(s["tenant_id"], qvec, tuple(sorted(N.find_entities(s["query"]))))
    if payload:
        return {"cache_hit": True, "qvec": qvec, "answer": payload["answer"], "triples": payload["triples"],
                "grounded": True, "token_stats": {**payload["token_stats"], "served_from_cache": True}}
    return {"cache_hit": False, "qvec": qvec}


@_timed("sre_gate")
def sre_gate(s):
    if not sre.AGENT.allow_request():  # circuit breaker open: shed non-cached load
        return {"degraded": True, "grounded": False, "triples": [], "answer": "Service temporarily degraded (circuit breaker open). Cached answers only; please retry shortly."}
    return {"degraded": False}


@_timed("entity_link")
def entity_link(s):
    linked = mcp("terminology", "normalize_text", {"text": s["query"]})["entities"]
    return {"linked": linked}


def _rrf(idx, query):
    """Hybrid RRF: dense entry-point rank fused with graph-centrality rank (rrf_k=60)."""
    dense = [i for i, _ in idx.entity_idx.search(E.embed([query])[0], len(idx.entity_idx.ids))]
    cent = sorted(idx.graph.nodes, key=lambda n: -sum(e[2] for e in idx.graph.adj.get(n, [])))
    score = {}
    for ranking in (dense, cent):
        for r, n in enumerate(ranking, 1):
            score[n] = score.get(n, 0) + 1 / (HP.rrf_k + r)
    return sorted(score, key=lambda n: -score[n])


@_timed("retrieve")
def retrieve(s):
    idx = get_index()
    fused = _rrf(idx, s["query"])
    seeds = list(s["linked"])
    if not seeds:  # no explicit entity mention -> hybrid dense+centrality RRF picks entry points
        seeds = fused[:3]
    hops = min(3, s["max_hops"] + s.get("retries", 0))  # retry loop widens radius
    r = mcp("graph", "traverse_subgraph", {"seeds": seeds, "max_hops": hops})
    return {"seeds": r["seeds"], "raw_edges": r["edges"]}


@_timed("prune")
def prune(s):
    idx = get_index()
    kept = pruning.prune(s["raw_edges"], HP.top_k_edges)
    return {"triples": kept, "token_stats": pruning.measure(s["raw_edges"], kept, idx.chunks)}


def get_llm():
    if os.getenv("AZURE_OPENAI_ENDPOINT") and os.getenv("AZURE_OPENAI_API_KEY"):  # UNTESTED: needs live endpoint
        from langchain_openai import AzureChatOpenAI
        return AzureChatOpenAI(azure_deployment=os.getenv("AZURE_OPENAI_DEPLOYMENT", "gpt-4o"),
                               api_version="2024-06-01", temperature=HP.synthesis_temperature)
    return None


def _extractive(triples):
    lines = []
    for e in triples:
        doc = pruning.doc_of(e["provenance"][0])
        lines.append(f"- {N.entity_name(e['head'])} {e['relation'].replace('_', ' ').lower()} {N.entity_name(e['tail'])} "
                     f"[Source: {doc} | {pruning.edge_id(e)}]")
    return "\n".join(lines)


@_timed("synthesize")
def synthesize(s):
    prompt = build_system_prompt(s["tenant_id"], s["max_hops"] + s.get("retries", 0))
    if not s["triples"]:
        return {"system_prompt": prompt, "answer": "Insufficient evidence in the knowledge graph to answer this query.", "llm_used": False}
    if SIM_LLM_LATENCY_MS and not sre.AGENT.fallback_model:  # load-test knob: emulate a real LLM round-trip
        time.sleep(SIM_LLM_LATENCY_MS / 1000.0)
    llm = None if sre.AGENT.fallback_model else get_llm()  # SRE fallback routing
    if llm:
        idx = get_index()
        ctx = "TRIPLES:\n" + "\n".join(f"{e['head']} --{e['relation']}--> {e['tail']}" for e in s["triples"]) + "\nEVIDENCE:\n" + "\n".join(pruning.evidence(s["triples"], idx.chunks))
        ids = "\n".join(f"{pruning.doc_of(e['provenance'][0])} | {pruning.edge_id(e)}" for e in s["triples"])
        try:
            msg = llm.invoke([("system", prompt), ("human", f"{ctx}\nVALID CITATION IDS (Doc_ID | Edge_ID):\n{ids}\n\nQUESTION: {s['query']}")])
            return {"system_prompt": prompt, "answer": msg.content, "llm_used": True}
        except Exception as ex:  # HTTP 429 etc. -> SRE signal, degrade to deterministic extractive answer
            if "429" in str(ex) or "rate" in str(ex).lower():
                sre.AGENT.record_error("429")
            return {"system_prompt": prompt, "answer": _extractive(s["triples"]), "llm_used": False, "fallback_model": True}
    return {"system_prompt": prompt, "answer": _extractive(s["triples"]), "llm_used": False}


@_timed("citation_verify")
def citation_verify(s):
    if not s["triples"]:
        return {"grounded": False}
    lines = [l for l in s["answer"].splitlines() if l.strip().startswith(("-", "*", "•")) or "[Source:" in l]
    ok = bool(lines) and all(citation_verifier.invoke({"claim": l, "subgraph_context": s["triples"]})["supported"] for l in lines)
    return {"grounded": ok}


def after_verify(s):
    if s["grounded"] or s.get("retries", 0) >= MAX_RETRIES or s["max_hops"] + s.get("retries", 0) >= 3:
        return "finalize"
    return "retry"


def bump_retry(s):
    return {"retries": s.get("retries", 0) + 1}


@_timed("finalize")
def finalize(s):
    ans = phi_redaction_scrubber.invoke(s["answer"])
    if not s["grounded"]:
        ans = "Insufficient grounded evidence to answer; no unsupported claims were produced."
    elif not s.get("cache_hit") and not s.get("no_cache"):
        CACHE.put(s["tenant_id"], s["query"], s["qvec"], {"answer": ans, "triples": s["triples"], "token_stats": s["token_stats"]},
                  entities=tuple(sorted(N.find_entities(s["query"]))))
    return {"answer": ans}


def observe(s):
    """Hand off to the asynchronous Observability agent (no added request latency)."""
    observability.submit(dict(s), CACHE.hit_ratio())
    return {}


def build_graph():
    g = StateGraph(State)
    for n, f in [("guard", guard), ("cache_lookup", cache_lookup), ("sre_gate", sre_gate), ("entity_link", entity_link), ("retrieve", retrieve),
                 ("prune", prune), ("synthesize", synthesize), ("citation_verify", citation_verify),
                 ("bump_retry", bump_retry), ("finalize", finalize), ("observe", observe)]:
        g.add_node(n, f)
    g.set_entry_point("guard")
    g.add_conditional_edges("guard", lambda s: "observe" if s["blocked"] else "cache_lookup", {"observe": "observe", "cache_lookup": "cache_lookup"})
    g.add_conditional_edges("cache_lookup", lambda s: "observe" if s["cache_hit"] else "sre_gate", {"observe": "observe", "sre_gate": "sre_gate"})
    g.add_conditional_edges("sre_gate", lambda s: "observe" if s["degraded"] else "entity_link", {"observe": "observe", "entity_link": "entity_link"})
    g.add_edge("entity_link", "retrieve"); g.add_edge("retrieve", "prune"); g.add_edge("prune", "synthesize")
    g.add_edge("synthesize", "citation_verify")
    g.add_conditional_edges("citation_verify", after_verify, {"finalize": "finalize", "retry": "bump_retry"})
    g.add_edge("bump_retry", "retrieve")  # the cycle
    g.add_edge("finalize", "observe"); g.add_edge("observe", END)
    return g.compile()


APP = build_graph()


def ask(query: str, tenant_id: str = None, queue_wait_ms: float = 0.0, no_cache: bool = False) -> dict:
    init = {"query": query, "tenant_id": tenant_id or SETTINGS.tenant_id, "no_cache": no_cache}
    if queue_wait_ms:
        init["timings"] = {"queue_wait": round(queue_wait_ms, 2)}  # time spent waiting for a worker: counts toward SRE latency
    return APP.invoke(init)
