"""AgentCore entrypoint for the Principal Claims MCP server.

AgentCore container runtimes invoke MCP over HTTP. The local script remains
stdio-friendly for desktop MCP clients.
"""
from scripts.mcp_server import mcp


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
