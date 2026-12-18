"""FastAPI service: query endpoint + graph/DAG/ops APIs + static UI. Run: python -m src.api.app"""
import os
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
import time
from fastapi import Request
from pydantic import BaseModel
from .. import telemetry
from ..agents import observability, sre, rca
from ..config import HP, SETTINGS
from ..graph import workflow as W
from ..ingestion import embedder
from ..runtime import get_index
from .. import shared
from ..tools.clinical_tools import phi_redaction_scrubber

UI = Path(__file__).resolve().parent.parent / "ui" / "static"
app = FastAPI(title="Healthcare Graph RAG")
app.mount("/static", StaticFiles(directory=UI), name="static")


class Query(BaseModel):
    query: str
    tenant_id: str | None = None
    no_cache: bool = False  # load-test / debugging: force the cold retrieval path


@app.middleware("http")
async def stamp_arrival(request: Request, call_next):
    request.state.t0 = time.perf_counter()
    return await call_next(request)


@app.on_event("startup")
def warm():
    get_index()
    if os.getenv("PROFILE_SAMPLE"):
        from .. import debug_sampler
        debug_sampler.start()


@app.get("/")
def index():
    return FileResponse(UI / "index.html")


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    return Response(status_code=204)


@app.get("/health")
def health():
    return {"status": "ok", "embedder": embedder.backend(), "cache_backend": W.CACHE.backend, "llm": "azure-openai" if W.get_llm() else "extractive-stub",
            "sre": sre.AGENT.health(), "tenant": SETTINGS.tenant_id, "pid": os.getpid(), "shared_state": "redis" if shared.redis_client() else "process-local"}


@app.post("/query")
def query(q: Query, request: Request):
    if not q.query.strip() or len(q.query) > 2000:
        raise HTTPException(422, "query must be 1-2000 characters")
    wait_ms = (time.perf_counter() - request.state.t0) * 1000
    r = W.ask(q.query, q.tenant_id, queue_wait_ms=wait_ms, no_cache=q.no_cache)
    return {"answer": r["answer"], "blocked": r.get("blocked", False), "block_category": r.get("block_category"),
            "cache_hit": r.get("cache_hit", False), "grounded": r.get("grounded"), "degraded": r.get("degraded", False),
            "seeds": r.get("seeds", []), "max_hops": r.get("max_hops"), "retries": r.get("retries", 0),
            "triples": [{"head": e["head"], "relation": e["relation"], "tail": e["tail"], "weight": e["weight"], "hop": e["hop"]} for e in r.get("triples", [])],
            "token_stats": r.get("token_stats", {}), "timings_ms": r.get("timings", {})}


@app.get("/api/graph")
def graph():
    idx = get_index(); g = idx.graph
    comm = {m: i for i, grp in enumerate(idx.comm_groups) for m in grp}
    nodes = [{"id": n, "name": d["name"], "type": d["type"], "degree": len(g.adj.get(n, [])), "community": comm.get(n, 0),
              "docs": sorted({c.split("#")[0] for c in d["chunks"]})} for n, d in g.nodes.items()]
    edges = [{"source": s, "target": t, "relation": r, "weight": w, "provenance": prov}
             for s, lst in g.adj.items() for r, t, w, prov in lst if not r.startswith("~")]
    return {"nodes": nodes, "edges": edges, "stats": {"chunks": len(idx.chunks), "nodes": len(nodes), "edges": len(edges), "communities": len(idx.comm_groups)}}


@app.get("/api/node")
def node(id: str):
    idx = get_index(); g = idx.graph
    if id not in g.nodes:
        raise HTTPException(404, "unknown node")
    chunks = [{"chunk_id": c, "text": phi_redaction_scrubber.invoke(idx.chunks[c].text)} for c in sorted(g.nodes[id]["chunks"]) if c in idx.chunks]
    return {"id": id, "description": idx.entity_text.get(id), "chunks": chunks}


@app.get("/api/dag")
def dag():
    gr = W.APP.get_graph()
    return {"nodes": list(gr.nodes), "edges": [{"source": e.source, "target": e.target, "conditional": e.conditional} for e in gr.edges]}


@app.get("/api/ops")
def ops():
    observability.flush(); sre.AGENT.sync(force=True)
    rca_md = rca.REPORT.read_text() if rca.REPORT.exists() else None
    traces = telemetry.query("trace", 25)
    return {"kpis": observability.kpis(), "sre": sre.AGENT.health(), "sre_active": list(sre.AGENT.active),
            "sre_events": telemetry.query("sre", 15), "alerts": telemetry.query("alert", 10),
            "hyperparameters": HP.model_dump(), "rca_report": rca_md,
            "traces": [{"ts": t["ts"], "query": t["query"], "total_ms": t["total_ms"], "cache_hit": t["cache_hit"], "blocked": t["blocked"],
                        "grounded": t["grounded"], "reduction_pct": t["token_stats"].get("reduction_pct") if t["token_stats"] else None} for t in reversed(traces)]}


@app.exception_handler(Exception)
def unhandled(_, exc):
    return JSONResponse({"error": "internal error", "type": type(exc).__name__}, status_code=500)


if __name__ == "__main__":
    import uvicorn
    workers = int(os.getenv("WORKERS", "1"))
    if workers > 1 and not shared.redis_client():
        print("WARNING: WORKERS>1 without Redis: cache, telemetry and the SRE agent will be per-process (set REDIS_URL).")
    uvicorn.run("src.api.app:app" if workers > 1 else app, host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "8000")), workers=workers)
