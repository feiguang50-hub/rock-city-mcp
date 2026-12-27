"""Real MCP client and server against a disposable file peer, optionally replaying local atlas data."""

import asyncio, json, tempfile, sys
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from configure import config

from demo_city import DemoCity, SID, points


class Fixture(DemoCity):
    def __init__(self):
        super().__init__()
        self.edits = []

    def reply(self, cmd, *args):
        if cmd == "repairs":
            return {"items": []}
        if cmd == "waste":
            return {"sites": [], "generation": 0}
        if cmd == "utilities":
            return {"links": []}
        if cmd == "roadpreview":
            i = int(args[0])
            self.last = i
            return dict(
                segment=i,
                build=7,
                nodes=[i, i + 1],
                ticket="b" * 32,
                to="Basic Road Decoration Trees",
                cost_cents=200,
                refund_cents=0,
                **{"from": "Basic Road"}
            )
        if cmd == "roadapply":
            assert args == ("b" * 32, str(self.last), "200", "upgrade")
            self.edits.append(self.last)
            self.cash -= 200
            return dict(applied=True, cash_change_cents=-200, result_segment=self.last + 10)
        return super().reply(cmd, *args)


async def peer(root, fixture):
    while True:
        for f in root.glob("*.req"):
            sid, _, cmd, *args = f.read_text(encoding="ascii").split("|")
            assert sid == SID
            reply = fixture.reply(cmd, *args)
            temp = f.with_suffix(".tmp")
            temp.write_text(json.dumps(reply), encoding="utf8")
            f.unlink()
            temp.rename(f.with_suffix(".json"))
        await asyncio.sleep(0.01)


async def test(paths):
    with tempfile.TemporaryDirectory() as local:
        root = Path(local) / "RockCityBridge"
        root.mkdir()
        (root / "session").write_text(SID)
        fixture = Fixture()
        task = asyncio.create_task(peer(root, fixture))
        try:
            params = StdioServerParameters(**config("play"), env={"LOCALAPPDATA": local})
            async with stdio_client(params) as streams, ClientSession(*streams) as c:
                await c.initialize()

                async def call(name, **data):
                    response = await c.call_tool("city_" + name, dict(session=SID, **data))
                    assert not response.isError, response
                    return json.loads(response.content[0].text)

                assert (await call("review"))["flow"] == 93
                brief = await call("review", detail="next", target=40)
                assert brief["inspect"] == dict(tool="city_horizon", args=dict(session=SID, target=40))
                assert not fixture.edits
                status = await call("review", detail="plan")
                assert status["traffic"]["samples"] == 1 and status["homes"] == 8
                assert (await call("health"))["loads"]["water_raw"]["percent"] is None
                assert (await call("coverage"))["covered"] == 0
                plan = await call("bus_plan", points=points, radius=40)
                assert plan["projected"]["covered"] == 5 and len(plan["stops"]) == 3
                paired = await call(
                    "bus_plan", points=points, compare_points=[[0,0],[100,100],[0,100]], radius=40
                )
                assert paired["projected"] == plan["projected"]
                assert paired["difference"]["primary_only_examples"] == [4]
                status = await call("bus_status", point=[0, 0])
                assert (
                    not status["lines_unlocked"]
                    and status["depot_buildable"]
                    and status["sites"]["candidates"][0]["asset"] == 88
                )
                assert (await call("greenways", center=[0, 0]))["target"] == 91
                assert (await call("site_plan", asset=9, point=[0, 0]))["candidates"][0]["block"] == 8
                assert (await call("zone_plan", box=[-1, -1, 1, 1]))["cells"] == 2
                assert len((await call("chain_plan", points=points))["items"]) == 2
                trace = await call("chain_plan", points=points, inspect=True)
                assert trace["connected"] and trace["segments"] == [1, 2]
                assert (await call("corridors"))["corridors"][0]["size"] == 4
                assert not (await call("shortcuts", center=[0, 0]))["suggestions"]
                batch = await call("road_batch_preview", segments=[1, 2], target=99)
                result = await call(
                    "road_batch_apply", ticket=batch["ticket"], max_cents=batch["total_cents"]
                )
                assert fixture.edits == [1, 2] and result["confirmed_spent_cents"] == 400
                print("PASS | 12 planning and construction tools via MCP and disposable IPC")
                if paths:
                    before, after = [json.loads(Path(p).read_text(encoding="utf8")) for p in paths[:2]]
                    fixture.homes = before["buildings"]
                    for snap in (before, after):
                        fixture.lines = [dict(type="Bus", stops=[p for _, _, p in snap["stops"]])]
                        result = await call(
                            "coverage", box=list(map(float, paths[2:])) if paths[2:] else None
                        )
                        print(
                            "Atlas replay",
                            snap["frame"],
                            {k: v for k, v in result.items() if k != "gaps"},
                        )
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)


if __name__ == "__main__":
    asyncio.run(test(sys.argv[1:]))
