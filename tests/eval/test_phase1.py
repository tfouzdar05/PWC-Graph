from src.ingestion import pipeline, chunker, normalizer as N, tokenizer as T
from src.ingestion.extract import load_document
from pathlib import Path

G, IDX, CHUNKS, TRIPLES = pipeline.build(persist=False)


def test_canonical_resolution():
    assert N.resolve("Xarelto") == N.resolve("rivaroxaban") == "drug:rivaroxaban"
    assert N.resolve("Coumadin") == "drug:warfarin"
    assert "cond:ckd4" in N.find_entities("diagnosis N18.4")


def test_chunk_budget_and_pointers():
    for c in CHUNKS:
        assert c.n_tokens <= 500 + 60  # body<=500 plus header prefix
    # bi-directional: every triple's provenance chunk lists both endpoint entities
    by_id = {c.chunk_id: c for c in CHUNKS}
    assert all(t.head in by_id[t.provenance].entity_ids and t.tail in by_id[t.provenance].entity_ids for t in TRIPLES)
    assert all(cid in by_id for n in G.nodes.values() for cid in n['chunks'])


def test_dosage_table_not_split_from_warning():
    doc = load_document(Path("data/corpus/01_anticoag_interactions.md"))
    cs = [c for c in chunker.chunk_document(doc) if "Dosage Table" in c.section]
    assert len(cs) == 1 and "| Rivaroxaban" in cs[0].text and "Warning:" in cs[0].text


def test_multihop_prior_auth():
    # Rivaroxaban -> CKD4 -> PA-114 (2 hops via condition) ; and direct REQUIRES_POLICY
    edges = G.traverse(["drug:rivaroxaban"], max_hops=2)
    assert any(e["tail"] == "policy:pa-114" for e in edges)
    assert any(e["relation"] == "CONTRAINDICATED_WITH" and e["tail"] == "drug:ketoconazole" for e in edges)
    assert max(e["hop"] for e in edges) <= 2


def test_interaction_chain_3hop():
    edges = G.traverse(["drug:fluconazole"], max_hops=3)
    tails = {e["tail"] for e in edges}
    assert "drug:warfarin" in tails and "enzyme:cyp2c9" in tails


def test_entry_point_lookup():
    ids = [i for i, _ in IDX.entry_points("rivaroxaban prior authorization kidney", k=5)]
    assert "drug:rivaroxaban" in ids
