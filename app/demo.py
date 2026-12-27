"""Run the no-game tutorial through an actual local MCP stdio connection."""

import asyncio
import tempfile

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from configure import config
from doctor import check_demo


async def main():
    print("Rock City MCP | Can we open a bus line?\nSynthetic city, no game or model required.\n")
    with tempfile.TemporaryDirectory() as profile:
        params = StdioServerParameters(**config("demo"), env={"LOCALAPPDATA": profile})
        async with stdio_client(params) as streams, ClientSession(*streams) as client:
            await client.initialize()
            tools = {tool.name: tool for tool in (await client.list_tools()).tools}
            await check_demo(client, tools, verbose=True)


if __name__ == "__main__":
    asyncio.run(main())
