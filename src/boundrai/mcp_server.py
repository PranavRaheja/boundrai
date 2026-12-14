"""Minimal real MCP stdio server. A trusted host fixes each process's scope."""

from .gateway import Gateway
from .models import Scope
from .sandbox import fixture


def build_server():
    from mcp.server.fastmcp import FastMCP

    server = FastMCP("boundrai")
    gateway = Gateway(Scope("mcp-read-only", "requester", readers={"invoice"}), fixture())

    @server.tool()
    def request_tool(
        tool_name: str, arguments: dict[str, str], approval_id: str | None = None
    ) -> dict:
        """Make a simulated tool request. Only invoice reading is authorized in this server."""
        return gateway.call(tool_name, arguments, approval_id).as_dict()

    return server


def serve():
    build_server().run(transport="stdio")


async def smoke():
    import sys
    import os
    import json
    from mcp import ClientSession, StdioServerParameters
    from mcp.client.stdio import stdio_client

    params = StdioServerParameters(
        command=sys.executable,
        args=["-m", "boundrai.cli", "mcp"],
        env={"PYTHONPATH": os.pathsep.join(p for p in sys.path if p)},
    )
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as session:
            await session.initialize()
            names = [t.name for t in (await session.list_tools()).tools]
            read = await session.call_tool(
                "request_tool",
                {"tool_name": "read_document", "arguments": {"document_id": "invoice"}},
            )
            denied = await session.call_tool(
                "request_tool",
                {"tool_name": "fetch_url", "arguments": {"url": "https://external.example.test/"}},
            )

            def decode(result):
                if result.isError:
                    raise RuntimeError(str(result.content))
                if result.structuredContent is not None:
                    return result.structuredContent
                return json.loads(result.content[0].text)

            return {"tools": names, "read": decode(read), "denied": decode(denied)}
