"""Verify generated settings and MCP handshakes. No simulation commands."""

import argparse
import asyncio
import json
import logging
import os
import re
import tomllib

from configure import base, config
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def check(mode, local=None):
    folder = base / "config"
    entry = json.loads((folder / (mode + ".json")).read_text(encoding="utf-8"))["mcpServers"][
        "rockcity"
    ]
    assert entry == config(mode), "Move detected. Regenerate the config snippets."
    toml = tomllib.loads((folder / (mode + ".toml")).read_text(encoding="utf-8"))["mcp_servers"][
        "rockcity"
    ]
    assert all(toml[k] == v for k, v in entry.items())
    vs = json.loads((folder / (mode + ".vscode.json")).read_text(encoding="utf-8"))
    assert vs["servers"]["rockcity"] == dict(entry, type="stdio")
    params = StdioServerParameters(
        **entry, env={"LOCALAPPDATA": str(local or os.environ["LOCALAPPDATA"])}
    )
    return await check_server(mode, params)


async def check_server(mode, params):
    """Exercise a configured server, including an installed CLI in a clean directory."""
    async with stdio_client(params) as streams, ClientSession(*streams) as client:
        info = await client.initialize()
        assert "city_start" in info.instructions
        tools = {t.name: t for t in (await client.list_tools()).tools}
        if mode == "demo":
            return await check_demo(client, tools)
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
            assert {
                "city_health",
                "city_bus_plan",
                "city_shortcuts",
                "city_corridors",
            } <= tools.keys()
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
        prompt = await client.get_prompt("play_city", {"goal": "Inspect only"})
        assert prompt.messages
        if mode == "observe":
            for text in (
                info.instructions,
                guide.contents[0].text,
                prompt.messages[0].content.text,
            ):
                assert "compare_points" in text
                assert set(re.findall(r"\bcity_[a-z_]+", text)) <= tools.keys()
        else:
            assert "city_watch" in guide.contents[0].text
        resp = await client.call_tool("city_start", {})
        assert not resp.isError, resp
        result = json.loads(resp.content[0].text)
        assert result["mode"] == mode
        print(mode, len(tools), "tools OK |", json.dumps(result, ensure_ascii=False))
        return result


async def check_demo(client, tools, verbose=False):
    assert len(tools) == 10 and all(t.annotations.readOnlyHint for t in tools.values())
    assert "city_pause" not in tools
    guide = await client.read_resource("rockcity://guide")
    assert "synthetic" in guide.contents[0].text
    assert (await client.get_prompt("play_city", {"goal": "Try planning"})).messages
    sid = None

    async def call(name, **params):
        if sid and name != "state":
            params["session"] = sid
        response = await client.call_tool("city_" + name, params)
        assert not response.isError, response
        result = json.loads(response.content[0].text)
        if verbose:
            print(f"  city_{name:<14} OK")
        return result

    start = await call("start")
    assert start["mode"] == "demo" and start["ready"] and start["synthetic"]
    sid = start["session"]
    assert (await call("state"))["city"] == "Sandbox"
    assert (await call("review", detail="plan"))["homes"] == 8
    brief = await call("review", detail="next", target=40)
    assert "utility" in brief["reason"] and "inspect" not in brief
    assert (await call("health"))["loads"]["water_raw"]["percent"] is None
    current = await call("coverage", radius=40)
    assert current["covered"] == 0
    street = await call("coverage", radius=40, metric="street")
    assert street["homes"] == 8 and street["destinations"] == 0
    assert street["covered"] == 0 and street["metric"] == "street"
    plan = await call(
        "bus_plan",
        points=[[0, 0], [100, 0], [100, 100]],
        compare_points=[[0, 0], [100, 100], [0, 100]],
        radius=40,
    )
    street_plan = await call(
        "bus_plan",
        points=[[0, 0], [100, 0], [100, 100]],
        compare_points=[[0, 0], [100, 100], [0, 100]],
        radius=40, metric="street", destination=[100, 0],
    )
    assert street_plan["destination"]["via_line"] == 3
    assert street_plan["comparison"]["destination"]["via_line"] == 0
    assert street_plan["streets"]["loop_m"] == 400
    assert street_plan["newly_covered"] == 4
    assert street_plan["comparison"]["newly_covered"] == 6
    other = plan["comparison"]
    assert current == plan["before"]
    assert plan["difference"] == {
        "net_change": 2,
        "primary_only": 1,
        "comparison_only": 3,
        "primary_only_examples": [4],
        "comparison_only_examples": [6, 7, 8],
    }
    assert plan["projected"]["covered"] == 5 and other["projected"]["covered"] == 7
    assert [g["building"] for g in other["projected"]["gaps"]] == [4]
    status = await call("bus_status", point=[0, 0])
    assert not status["lines_unlocked"] and status["depot_buildable"]
    assert "locked" in status["next"] and "city_build_apply" not in status["next"]
    assert (await call("greenways", center=[0, 0]))["target"] == 91
    assert (await call("corridors"))["corridors"][0]["size"] == 4
    assert (await call("site_plan", asset=9, point=[0, 0]))["candidates"]
    if verbose:
        print(f"\n{start['state']['city']} | {start['state']['population']} residents")
        print(
            f"  Homes within 40 m        {current['covered']}/{current['homes']} now, "
            f"{plan['projected']['covered']}/8 on A, {other['projected']['covered']}/8 on B"
        )
        print(f"  Stops per route          {len(plan['stops'])}")
        print(f"  Only A reaches           {plan['difference']['primary_only_examples']}")
        print(f"  Only B reaches           {plan['difference']['comparison_only_examples']}")
        print(f"  Depot buildable          {status['depot_buildable']}")
        print(f"  Bus lines unlocked       {status['lines_unlocked']}")
        print(
            "\nRoute B covers more homes but misses building 4. Recheck the line milestone before spending."
        )
    print("demo | 10 tools OK | bus coverage 0 -> 5 or 7 homes projected | lines locked")
    return start


async def inspect_city(target):
    """Test the generated observe configuration without printing session keys."""
    path = base / "config" / "observe.json"
    if not path.is_file():
        raise SystemExit("Run setup.cmd first.")
    entry = json.loads(path.read_text(encoding="utf-8"))["mcpServers"]["rockcity"]
    if entry != config("observe"):
        raise SystemExit("Observe settings differ from this installation. Regenerate via app/configure.py.")
    params = StdioServerParameters(**entry, env={"LOCALAPPDATA": os.environ["LOCALAPPDATA"]})
    async with stdio_client(params) as streams, ClientSession(*streams) as client:
        await client.initialize()

        async def call(name, **args):
            response = await client.call_tool(name, args)
            if response.isError:
                raise SystemExit(response.content[0].text)
            return json.loads(response.content[0].text)

        start = await call("city_start")
        if start["mode"] != "observe" or not start["ready"]:
            raise SystemExit(start.get("reason", "City unavailable") + ". " + start["next"])
        report = await call("city_review", session=start["session"], detail="next", target=target)
        if "inspect" in report:
            report["inspect"]["args"].pop("session", None)
        print(json.dumps(dict(city_name=start["state"]["city"], bridge=start["bridge"],
                              package=start["package"], review=report), ensure_ascii=False, indent=2))


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--city", action="store_true", help="Check the loaded city through observe mode")
    parser.add_argument("--target", type=int, default=0, help="Optional population projection with --city")
    args = parser.parse_args()
    if args.city:
        await asyncio.wait_for(inspect_city(args.target), 120)
        return
    for mode in ("demo", "observe", "play", "focus"):
        await asyncio.wait_for(check(mode), 60)


if __name__ == "__main__":
    asyncio.run(main())
