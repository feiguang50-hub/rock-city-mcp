"""Check two real MCP stdio processes. No simulation commands."""

import logging
import asyncio, json, os, sys, tomllib
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from configure import base, config


async def check(mode, local=None):
    folder = base / "config"
    entry = json.loads((folder / (mode + ".json")).read_text(encoding="utf-8"))["mcpServers"]["rockcity"]
    assert entry == config(mode), "Move detected. Run setup.cmd again."
    toml = tomllib.loads((folder / (mode + ".toml")).read_text(encoding="utf-8"))["mcp_servers"][
        "rockcity"
    ]
    assert all(toml[k] == v for k, v in entry.items())
    vs = json.loads((folder / (mode + ".vscode.json")).read_text(encoding="utf-8"))
    assert vs["servers"]["rockcity"] == dict(entry, type="stdio")
    params = StdioServerParameters(
        **entry, env={"LOCALAPPDATA": str(local or os.environ["LOCALAPPDATA"])}
    )
    async with stdio_client(params) as streams, ClientSession(*streams) as client:
        info = await client.initialize()
        assert "city_start" in info.instructions
        tools = {t.name: t for t in (await client.list_tools()).tools}
        assert len(tools) == {"observe": 37, "play": 63, "focus": 22}[mode]
        size = len(
            json.dumps(
                [t.model_dump(mode="json", exclude_none=True) for t in tools.values()],
                separators=(",", ":"),
                ensure_ascii=False,
            ).encode()
        )
        print(mode, "tool definitions UTF8 bytes", size)
        assert {"city_review", "city_horizon"} <= tools.keys()
        for name in ("city_horizon", "city_repairs", "city_expansion", "city_dispatch"):
            assert tools[name].annotations.readOnlyHint
        assert ("city_repair" in tools) == (mode != "observe")
        assert ("city_waste_cycle" in tools) == (mode == "play")
        if mode != "focus":
            assert {"city_health", "city_bus_plan", "city_shortcuts", "city_corridors"} <= tools.keys()
        assert "city_state" in tools and "city_start" in tools
        if mode == "observe":
            assert all(t.annotations.readOnlyHint for t in tools.values())
            assert not {"city_pause", "city_road_preview", "city_road_apply"} & tools.keys()
            logging.getLogger("mcp.client.session").setLevel(logging.ERROR)

            refused = await client.call_tool("city_pause", {"session": "invalid", "paused": True})
            assert refused.isError and "unknown tool" in str(refused.content).lower(), str(
                refused.content
            )
        elif mode == "focus":
            assert {"city_watch", "city_road_batch_apply", "city_service_preview"} <= tools.keys()
            assert not {"city_road_apply", "city_tile_buy", "city_build_preview"} & tools.keys()
        else:
            assert {
                "city_road_batch_apply",
                "city_build_apply",
                "city_road_types",
                "city_road_apply",
                "city_road_preview",
            } <= tools.keys()
        guide = await client.read_resource("rockcity://guide")
        assert "city_watch" in guide.contents[0].text
        assert (await client.get_prompt("play_city", {"goal": "Inspect only"})).messages
        resp = await client.call_tool("city_start", {})
        assert not resp.isError, resp
        result = json.loads(resp.content[0].text)
        assert result["mode"] == mode
        print(mode, len(tools), "tools OK |", json.dumps(result, ensure_ascii=False))
        return result


async def main():
    for mode in ("observe", "play", "focus"):
        await asyncio.wait_for(check(mode), 60)


if __name__ == "__main__":
    asyncio.run(main())
