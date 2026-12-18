"""Phase 1 orchestrator: docs -> chunks -> triples -> embeddings/index -> persisted (Steps 1-6)."""
from pathlib import Path
from ..config import SETTINGS
from . import extract, chunker, indexer, embedder, stores


def build(corpus_dir=None, persist=True):
    store = stores.get_store() if persist else None
    chunks, triples = [], []
    for path in sorted(Path(corpus_dir or SETTINGS.corpus_dir).glob("*")):
        doc = extract.load_document(path)
        if store:
            store.put_blob(f"raw/{path.name}", path.read_text())
        cs = chunker.chunk_document(doc)
        chunks += cs
        for c in cs:
            triples += extract.llm_extract(c.text, c.chunk_id)
    graph = indexer.PropertyGraph(); graph.add_triples(triples)
    index = indexer.HybridIndex(graph, chunks)
    if store:
        t = SETTINGS.tenant_id
        for c in chunks:
            store.upsert_item("chunks", {"id": c.chunk_id, "hospital_tenant_id": t, **c.model_dump()})
        for cid, n in graph.nodes.items():
            store.upsert_item("entities", {"id": cid, "hospital_tenant_id": t, "type": n["type"], "name": n["name"],
                                           "chunks": sorted(n["chunks"]),
                                           "edges": [{"rel": r, "dst": d, "w": w, "prov": p} for r, d, w, p in graph.adj[cid]]})
        store.put_blob("snapshots/graph.json", __import__("json").dumps([x.model_dump() for x in triples]))
    return graph, index, chunks, triples


if __name__ == "__main__":
    g, idx, chunks, triples = build()
    print(f"embedder={embedder.backend()} chunks={len(chunks)} triples={len(triples)} "
          f"nodes={len(g.nodes)} communities={len(idx.comm_groups)}")
