"""Sync helper: LangGraph nodes call MCP servers via a long-lived in-process MCP Client (swap the transport for
stdio/streamable-HTTP in deployment). One background event loop + one open session per server avoids paying
loop/session setup on every call (this was ~35% of cold-request CPU in profiling)."""
import asyncio
import json
import threading
from mcp import Client
from . import clinical_terminology, azure_cosmos_graph, telemetry_store

SERVERS = {"terminology": clinical_terminology.server, "graph": azure_cosmos_graph.server,
           "telemetry": telemetry_store.server}

_loop = asyncio.new_event_loop()
threading.Thread(target=_loop.run_forever, daemon=True, name="mcp-loop").start()
_clients: dict = {}
_lock = None


async def _client(server):
    global _lock
    _lock = _lock or asyncio.Lock()
    async with _lock:
        if server not in _clients:
            c = Client(SERVERS[server])
            await c.__aenter__()
            _clients[server] = c
        return _clients[server]


async def _call(server, tool, args):
    c = await _client(server)
    try:
        r = await c.call_tool(tool, args)
    except Exception:
        _clients.pop(server, None)  # drop a possibly broken session; next call reconnects
        raise
    if r.is_error:
        raise RuntimeError(f"MCP {server}.{tool} failed: {r.content}")
    sc = r.structured_content
    if sc is None:  # untyped dict returns arrive as JSON text
        return json.loads(r.content[0].text)
    return sc["result"] if list(sc) == ["result"] else sc


def call(server: str, tool: str, args: dict):
    return asyncio.run_coroutine_threadsafe(_call(server, tool, args), _loop).result(timeout=30)
