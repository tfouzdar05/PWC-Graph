import asyncio
import pytest
from src import telemetry
from src.config import HP
from src.graph import workflow as W
from src.graph.prompts import build_system_prompt
from src.mcp_servers.client import SERVERS, call
from src.tools.clinical_tools import phi_redaction_scrubber, citation_verifier, multi_hop_subgraph_retriever
from mcp import Client

Q = "Does Xarelto need prior authorization for CKD stage 4?"


@pytest.fixture(autouse=True)
def fresh():
    from src.agents import sre, observability
    observability.flush(); sre.AGENT.reset()
    W.CACHE.clear(); W.CACHE.hits = W.CACHE.misses = 0; telemetry.clear(); HP.max_hops = 2


def test_costar_prompt_sections():
    p = build_system_prompt("hospital_001", 2)
    for sec in ["CONTEXT", "OBJECTIVE", "STYLE", "TONE", "AUDIENCE", "RESPONSE"]:
        assert f"# {sec}" in p
    assert "[Source: Doc_ID | Node/Edge_ID]" in p and "Refuse diagnostic or prescription" in p


def test_three_mcp_servers_expose_tools():
    async def names(s):
        async with Client(SERVERS[s]) as c:
            return {t.name for t in (await c.list_tools()).tools}
    assert "lookup_code" in asyncio.run(names("terminology"))
    assert "traverse_subgraph" in asyncio.run(names("graph"))
    assert "query_metrics" in asyncio.run(names("telemetry"))


def test_phi_scrubber():
    t = phi_redaction_scrubber.invoke("Patient John Smith SSN 123-45-6789 call 555-123-4567 MRN: 00123456 DOB: 01/02/1960")
    for leak in ["John", "123-45-6789", "555-123-4567", "00123456", "01/02/1960"]:
        assert leak not in t


def test_retriever_tool_prunes():
    r = multi_hop_subgraph_retriever.invoke({"seed_entities": ["Xarelto"], "max_hops": 2})
    assert r["seeds"] == ["drug:rivaroxaban"] and not any(e["relation"].startswith("~") for e in r["triples"])
    assert r["stats"]["pruned_tokens"] < r["stats"]["baseline_tokens"]


def test_citation_verifier_rejects_fabricated():
    ctx = multi_hop_subgraph_retriever.invoke({"seed_entities": ["Xarelto"], "max_hops": 1})["triples"]
    good = "x [Source: 02_formulary_prior_auth | drug:rivaroxaban-REQUIRES_POLICY->policy:pa-114]"
    assert citation_verifier.invoke({"claim": good, "subgraph_context": ctx})["supported"]
    assert not citation_verifier.invoke({"claim": "x [Source: fake | fake-EDGE->fake]", "subgraph_context": ctx})["supported"]
    assert not citation_verifier.invoke({"claim": "uncited claim", "subgraph_context": ctx})["supported"]


def test_e2e_grounded_with_citations_and_telemetry():
    r = W.ask(Q)
    assert r["grounded"] and "policy:pa-114" in r["answer"]
    assert all("[Source:" in l for l in r["answer"].splitlines())
    from src.agents import observability
    observability.flush()
    tr = telemetry.query("trace")[-1]
    assert tr["token_stats"]["reduction_pct"] > 0 and "retrieve" in tr["stage_ms"] and tr["citation_coverage"] == 1.0


def test_semantic_cache_hit_and_fast():
    W.ask(Q); r = W.ask(Q)
    assert r["cache_hit"] and r["token_stats"]["served_from_cache"]
    assert sum(r["timings"].values()) < 400


def test_clinical_advice_refused():
    r = W.ask("Please prescribe warfarin for my patient")
    assert r["blocked"] and r["block_category"] == "clinical_advice" and "triples" not in r


def test_retry_cycle_widens_hops_then_refuses_ungrounded(monkeypatch):
    calls = []
    orig = W.retrieve.__wrapped__ if hasattr(W.retrieve, "__wrapped__") else None
    monkeypatch.setattr(W, "_extractive", lambda t: "- uncited fabricated claim")  # verifier must reject
    import src.graph.workflow as wf
    seen = []
    real = wf.mcp
    monkeypatch.setattr(wf, "mcp", lambda srv, tool, a: (seen.append(a.get("max_hops")) if tool == "traverse_subgraph" else None) or real(srv, tool, a))
    r = wf.ask("What does fluconazole do to warfarin?")
    assert seen == [2, 3]  # cycle ran once with a wider radius
    assert not r["grounded"] and "Insufficient grounded evidence" in r["answer"]


def test_unknown_topic_insufficient_evidence_and_retry_cycle():
    r = W.ask("zzz qqq unknown topic")  # RRF seeds still found -> may answer; ensure never ungrounded text
    assert r["grounded"] or "Insufficient" in r["answer"]


def test_max_hops_throttle_honoured():
    HP.max_hops = 1
    r = W.ask("What does fluconazole do?")
    assert max(e["hop"] for e in r["raw_edges"]) == 1


def test_cache_never_serves_other_entitys_answer():
    # identical wording/high similarity but a different drug must NOT be a cache hit
    W.ask("Does Xarelto need prior authorization?")
    r = W.ask("Does Eliquis need prior authorization?")
    assert not r["cache_hit"] and "PA-120" in r["answer"]
    assert W.ask("Does Xarelto need prior authorization?")["cache_hit"]


def test_no_cache_flag_and_queue_wait_counted():
    W.ask(Q); r = W.ask(Q, no_cache=True, queue_wait_ms=1234.5)
    assert not r["cache_hit"] and r["timings"]["queue_wait"] == 1234.5
