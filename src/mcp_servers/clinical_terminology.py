"""MCP server 1: mcp-clinical-terminology (ICD-10 / RxNorm / brand-generic lookup)."""
from mcp.server.mcpserver import MCPServer
from ..ingestion import normalizer as N

server = MCPServer("mcp-clinical-terminology")


@server.tool()
def lookup_code(term: str) -> dict:
    """Resolve a brand/generic name, RxNorm or ICD-10 code to a canonical node."""
    cid = N.resolve(term)
    return {"term": term, "canonical_id": cid, "type": N.entity_type(cid) if cid else None,
            "name": N.entity_name(cid) if cid else None}


@server.tool()
def normalize_text(text: str) -> dict:
    """Find all canonical medical entities mentioned in free text."""
    return {"entities": N.find_entities(text)}

if __name__ == "__main__":
    server.run()
