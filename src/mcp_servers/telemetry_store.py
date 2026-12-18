"""MCP server 3: mcp-telemetry-store (incident & metric querying; used by SRE/RCA agents)."""
from mcp.server.mcpserver import MCPServer
from .. import telemetry

server = MCPServer("mcp-telemetry-store")


@server.tool()
def query_metrics(kind: str = "trace", limit: int = 50) -> dict:
    """Return the most recent telemetry records of a kind (trace, incident, alert...)."""
    return {"records": telemetry.query(kind, limit)}


@server.tool()
def record_incident(summary: str, severity: str = "warning") -> dict:
    """Append an incident record."""
    return telemetry.write("incident", {"summary": summary, "severity": severity})

if __name__ == "__main__":
    server.run()
