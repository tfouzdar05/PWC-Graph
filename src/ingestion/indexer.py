"""Step 5: hybrid property graph (Entity -> Typed Edge -> Entity) + HNSW vector index (3 granularities)."""
from collections import defaultdict
import numpy as np
from . import normalizer as N, embedder as E


class VectorIndex:
    def __init__(self, ids, vecs):
        self.ids, self.vecs, self._h = list(ids), vecs, None
        try:
            import hnswlib
            self._h = hnswlib.Index(space="cosine", dim=vecs.shape[1])
            self._h.init_index(max_elements=max(len(ids), 1), ef_construction=200, M=16)
            self._h.add_items(vecs, np.arange(len(ids)))
        except Exception:
            pass  # numpy brute-force fallback

    def search(self, qvec, k=5):
        k = min(k, len(self.ids))
        if self._h:
            labels, d = self._h.knn_query(qvec, k=k)
            return [(self.ids[i], float(1 - x)) for i, x in zip(labels[0], d[0])]
        sims = self.vecs @ qvec
        return [(self.ids[i], float(sims[i])) for i in np.argsort(-sims)[:k]]


class PropertyGraph:
    def __init__(self):
        self.nodes, self.adj = {}, defaultdict(list)  # adj[src] -> [(rel, dst, weight, provenance)]

    def add_triples(self, triples):
        for t in triples:
            for cid in (t.head, t.tail):
                self.nodes.setdefault(cid, {"type": N.entity_type(cid), "name": N.entity_name(cid), "chunks": set()})
                self.nodes[cid]["chunks"].add(t.provenance)
            for edge in ((t.head, t.relation, t.tail), (t.tail, "~" + t.relation, t.head)):  # inverse for traversal
                key = (edge[1], edge[2])
                ex = next((e for e in self.adj[edge[0]] if (e[0], e[1]) == key), None)
                if ex:  # dedup + weight by evidence count
                    self.adj[edge[0]][self.adj[edge[0]].index(ex)] = (ex[0], ex[1], ex[2] + 1.0, ex[3] + [t.provenance])
                else:
                    self.adj[edge[0]].append((edge[1], edge[2], t.weight, [t.provenance]))

    def traverse(self, seeds, max_hops=2, top_k=15):
        """1-3 hop BFS; keep top_k highest-weight edges per node expansion. Returns edge dicts."""
        seen, frontier, out = set(seeds), list(seeds), []
        for hop in range(1, max_hops + 1):
            nxt = []
            for s in frontier:
                for rel, dst, w, prov in sorted(self.adj.get(s, []), key=lambda e: -e[2])[:top_k]:
                    out.append({"head": s, "relation": rel, "tail": dst, "weight": w, "provenance": prov, "hop": hop})
                    if dst not in seen:
                        seen.add(dst); nxt.append(dst)
            frontier = nxt
        return out

    def communities(self):
        """Connected components -> community id per node (hierarchical summaries built on these)."""
        comp, groups = {}, []
        for n in self.nodes:
            if n in comp:
                continue
            stack, members = [n], []
            while stack:
                x = stack.pop()
                if x in comp:
                    continue
                comp[x] = len(groups); members.append(x)
                stack += [e[1] for e in self.adj.get(x, []) if e[1] not in comp]
            groups.append(members)
        return groups


class HybridIndex:
    def __init__(self, graph, chunks):
        self.graph, self.chunks = graph, {c.chunk_id: c for c in chunks}
        ent_ids = list(graph.nodes)
        ent_text = [self._describe(e) for e in ent_ids]
        self.comm_groups = graph.communities()
        comm_ids = [f"community:{i}" for i in range(len(self.comm_groups))]
        comm_text = ["Community: " + "; ".join(N.entity_name(m) for m in g) for g in self.comm_groups]
        self.entity_text = dict(zip(ent_ids, ent_text))
        self.entity_idx = VectorIndex(ent_ids, E.embed(ent_text))
        self.community_idx = VectorIndex(comm_ids, E.embed(comm_text))
        self.chunk_idx = VectorIndex([c.chunk_id for c in chunks], E.embed([c.text for c in chunks]))

    def _describe(self, cid):
        n = self.graph.nodes[cid]
        rels = [f"{r} {N.entity_name(d)}" for r, d, *_ in self.graph.adj.get(cid, []) if not r.startswith("~")]
        return f"{n['type']} {n['name']}: " + ", ".join(rels)

    def entry_points(self, query, k=3):
        return self.entity_idx.search(E.embed([query])[0], k)
