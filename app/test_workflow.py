"""Real MCP client and server against a disposable file peer, optionally replaying local atlas data."""

import asyncio, json, tempfile, sys
from pathlib import Path
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from configure import config

SID = "e" * 32
points = [[0, 0], [100, 0], [100, 100]]


class Fixture:
    def __init__(self):
        self.homes = [[1, "Test", [100, 100], 2, 2, 0, "Residential"]]
        self.lines = []
        self.cash = 90000
        self.edits = []
        self.roads = [
            [j + 1, j + 1, (j + 1) % 3 + 1, p, q, 80, 100]
            for j, (p, q) in enumerate(zip(points, points[1:] + points[:1]))
        ]

    def reply(self, cmd, *args):
        state = dict(
            version=4,
            revision=5,
            session=SID,
            city="Sandbox",
            frame=42,
            paused=True,
            forced=False,
            date="2025-01-01",
            population=3,
            run_status="idle",
            traffic_flow=93,
            cash_cents=self.cash,
            delta_cents=0,
            demand_rcw=[5, 1, 1],
            power_raw=[1, 2],
            water_raw=[0, 0],
            sewage_raw=[1, 3],
        )
        if cmd == "state":
            return state
        if cmd == "summary":
            return dict(
                state=state,
                traffic=dict(segments=self.roads),
                alerts=dict(sites_and_alerts=[]),
                finance=dict(budgets=[]),
                transit=dict(lines=self.lines),
            )
        if cmd == "services":
            return dict(
                bus_unlocked=False,
                bus_depots=[],
                catalog=[
                    [9, "Regular Park", "ParkAI", 4, 4, 500, 21, True],
                    [88, "Bus Depot", "DepotAI", 6, 6, 2000, 10, True],
                ],
                facilities=[],
                crime=0,
                happiness=70,
                workers=[1, 2, 3],
                garbage=[0, 2, 1, 1],
                primary=[1, 4],
                secondary=[2, 5],
                sick=0,
            )
        if cmd == "footprints":
            return dict(buildings=self.homes)
        if cmd == "roads":
            return dict(segments=self.roads)
        if cmd == "roadtypes":
            return dict(types=[[91, "Basic Road Decoration Trees", 16, 1, 1, True]])
        if cmd == "roadinfo":
            return dict(
                roads=[[int(i), "Basic Road", "Created", [1, 0], [-1, 0], [50, 0], 80] for i in args]
            )
        if cmd == "lines":
            return dict(lines=self.lines)
        if cmd == "busstops":
            return dict(candidates=[[i + 1, p, p] for i, p in enumerate(points)])
        if cmd == "blocks":
            return dict(blocks=[[8, 1, [0, 0], 7, "0001"]])
        if cmd == "sites":
            return dict(sites=[[8, 1, 1, [0, 0], 0]])
        if cmd == "survey":
            return dict(points=[[[0, 0], 3, True, True, True, True, 0]])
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
        raise AssertionError(cmd)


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
                status = await call("review", detail="plan")
                assert status["traffic"]["samples"] == 1 and status["homes"] == 1
                assert (await call("health"))["loads"]["water_raw"]["percent"] is None
                assert (await call("coverage"))["covered"] == 0
                plan = await call("bus_plan", points=points, radius=40)
                assert plan["projected"]["covered"] == 1 and len(plan["stops"]) == 3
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
                assert (await call("corridors"))["corridors"][0]["size"] == 3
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
