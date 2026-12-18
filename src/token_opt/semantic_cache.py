"""Token mechanism 2: semantic + subgraph cache. Redis (shared across worker processes) when reachable, in-memory otherwise.
Entries are tenant-scoped AND bucketed by the canonical entity set of the query, so (a) a lookup scans only entries about the
same entities (O(bucket), not O(cache)) and (b) one drug's answer can never be served for another's."""
import hashlib
import json
import uuid
from collections import defaultdict
import numpy as np
from ..config import HP
from .. import shared


def _sig(entities) -> str:
    return hashlib.md5("|".join(entities).encode()).hexdigest()[:12]


class SemanticCache:
    def __init__(self, url=None):
        self.mem = defaultdict(list)  # (tenant, sig) -> [entry]
        self.hits = self.misses = 0

    @property
    def r(self):
        return shared.redis_client()

    @property
    def backend(self):
        return "redis" if self.r else "memory"

    def _lookup(self, tenant, sig, qvec):
        """-> (best_key_or_entry, sim). Redis path stores each vector as raw float32 bytes (no JSON parse of 768 floats on the hot
        path) and fetches the JSON payload only for the winning entry."""
        r = self.r
        if not r:
            best, sim = None, -1.0
            for d in self.mem.get((tenant, sig), []):
                x = float(d["vec"] @ qvec)
                if x > sim:
                    best, sim = d, x
            return best, sim
        idx = f"semcache:idx:{tenant}:{sig}"
        ids = list(r.smembers(idx))
        if not ids:
            return None, -1.0
        raws = r.mget([b"semcache:v:" + i for i in ids])
        best, sim = None, -1.0
        for i, raw in zip(ids, raws):
            if raw is None:
                r.srem(idx, i)  # expired
                continue
            x = float(np.frombuffer(raw, dtype=np.float32) @ qvec)
            if x > sim:
                best, sim = i, x
        return best, sim

    def get(self, tenant, qvec, entities=()):
        try:
            best, sim = self._lookup(tenant, _sig(entities), qvec)
            if best is not None and sim >= HP.cache_threshold:
                payload = best["payload"] if isinstance(best, dict) else (lambda raw: json.loads(raw) if raw else None)(self.r.get(b"semcache:p:" + best))
                if payload is not None:
                    self.hits += 1
                    return payload, sim
        except Exception:  # Redis unavailable -> treat as a miss (never fail the request because of the cache)
            shared.mark_down()
        self.misses += 1
        return None, -1.0

    def put(self, tenant, query, qvec, payload, ttl=3600, entities=()):
        sig, r = _sig(entities), self.r
        if r:
            try:
                eid = uuid.uuid4().hex
                idx = f"semcache:idx:{tenant}:{sig}"
                pipe = r.pipeline()
                pipe.setex(f"semcache:v:{eid}", ttl, np.asarray(qvec, dtype=np.float32).tobytes())
                pipe.setex(f"semcache:p:{eid}", ttl, json.dumps(payload))
                pipe.sadd(idx, eid)
                pipe.expire(idx, ttl)
                pipe.execute()
            except Exception:
                shared.mark_down()
        else:
            self.mem[(tenant, sig)].append({"tenant": tenant, "query": query, "vec": qvec, "payload": payload, "entities": list(entities)})

    def clear(self):
        self.mem.clear(); self.hits = self.misses = 0
        r = self.r
        if r:
            for k in r.scan_iter("semcache:*"):
                r.delete(k)

    def hit_ratio(self):
        n = self.hits + self.misses
        return self.hits / n if n else 0.0
