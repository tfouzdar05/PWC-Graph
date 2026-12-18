"""MCP server 2: mcp-azure-cosmos-graph (subgraph traversal). Local index here; Cosmos Gremlin/Cypher-style
adjacency queries in deployment (same tool contract)."""
from mcp.server.mcpserver import MCPServer
from ..runtime import get_index

server = MCPServer("mcp-azure-cosmos-graph")


@server.tool()
def traverse_subgraph(seeds: list, max_hops: int = 2) -> dict:
    """Return raw edges within max_hops (1-3) of the seed entity IDs."""
    idx = get_index()
    seeds = [s for s in seeds if s in idx.graph.nodes]
    return {"seeds": seeds, "edges": idx.graph.traverse(seeds, max_hops=max(1, min(3, max_hops)), top_k=10**6)}


@server.tool()
def entry_points(query: str, k: int = 5) -> dict:
    """Dense-vector HNSW entry-point lookup over entity embeddings."""
    return {"hits": [{"id": i, "score": s} for i, s in get_index().entry_points(query, k)]}

if __name__ == "__main__":
    server.run()
