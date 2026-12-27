"""Offline checks: no game writes, no calls to live IPC."""

import asyncio, json, os, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
import background, city, server


class ClientTests(unittest.TestCase):
    def test_edit(self):
        with patch.object(server, "request") as req:
            req.return_value = {"from": "Basic Road", "to": "Small 4 Lane Road"}
            server.city_road_preview("sid", 71, 140)
            req.assert_called_with("roadpreview", 71, 140, expected="sid")
            server.city_road_apply("sid", "a" * 32, 71, "upgrade", 0)
            req.assert_called_with("roadapply", "a" * 32, 71, 0, "upgrade", expected="sid")
            self.assertRaises(ValueError, server.city_road_apply, "sid", "a" * 32, 71, "remove", -1)
            req.return_value = {"from": "Harbor Road", "to": None}
            self.assertRaises(ValueError, server.city_road_preview, "sid", 71, "remove")

    def test_waste(self):
        with patch.object(server, "request") as req:
            server.city_emptying("sid", 13, 240, False)
            req.assert_called_once_with("emptying", 13, 240, 0, expected="sid")
        with patch.object(city, "session", return_value="sid"):
            self.assertRaises(ValueError, city.request, "emptying", 13, 240, 1)

    def test_shore(self):
        with patch.object(background, "request") as req:
            self.assertRaises(ValueError, background.shore_preview, "sid", 1, float("nan"), 0)
            background.shore_preview("sid", 1, 10, -20)
            req.assert_called_once_with("buildpreview", "shore,1,10.00,-20.00,0", expected="sid")

    def test_connect(self):
        with patch.object(background, "request") as req:
            site = dict(id=13, node=4, segments=0, pipe_xz=[0, 0])
            req.side_effect = [
                dict(sites=[site]),
                dict(links=[[1, "Water Pipe", 7, 9, [45, 0], [500, 0]]]),
                dict(items=[dict(first=4, last=7)]),
            ]
            self.assertEqual(background.connect_preview("sid", 13)["target_node"], 7)
            req.side_effect = [dict(sites=[dict(site, segments=1)])]
            self.assertRaises(ValueError, background.connect_preview, "sid", 13)

    def test_watch(self):
        with patch.object(background, "request") as req:
            server.city_watch("sid", 5, 3, 21000)
            req.assert_called_once_with("watch", 5000, 3, 21000, 85, 95, 500000, 0, expected="sid")
            self.assertRaises(ValueError, background.watch, "sid", 301)
            self.assertRaises(ValueError, background.watch, "sid", 1, 4)
            self.assertRaises(ValueError, background.watch, "sid", min_flow=-1)

    def test_startup(self):
        with patch.object(background, "request") as req:
            server.city_watch("sid", seconds=8, startup=True)
            req.assert_called_once_with(
                "watch", 8000, 3, 0, 85, 95, 500000, 0, "startup", expected="sid"
            )
            self.assertRaises(ValueError, server.city_watch, "sid", startup=True)
            self.assertRaises(
                ValueError, server.city_watch, "sid", seconds=10, startup=True, reserve_cents=0
            )
            self.assertRaises(ValueError, server.city_watch, "sid", wait=True)
        with patch.object(background, "watch", return_value=dict(paused=False)), patch.object(
            server, "request", return_value=dict(paused=True, run_status="elapsed")
        ), patch.object(server.assistants, "city_health", return_value={}), patch.object(
            server.time, "sleep"
        ):
            self.assertTrue(server.city_watch("sid", seconds=1, wait=True)["stop_verified"])

    def test_intersections(self):
        def line(p, q, kind="road"):
            return server.BuildItem(start=p, end=q, kind=kind)

        main = line((0, 0), (100, 0))
        with patch.object(server, "request", return_value={}) as req:
            for other in (
                line((100, 0), (0, 0)),
                line((50, -80), (50, 80)),
                line((40, 0), (40, 100)),
                line((50, 12), (160, 12)),
            ):
                self.assertRaises(ValueError, server.city_build_preview, "sid", [main, other])
            req.assert_not_called()
            server.city_build_preview(
                "sid", [main, line((100, 0), (100, 100)), line((20, 30), (20, -30), "pipe")]
            )
            req.assert_called_once()

    def test_batch(self):
        with patch.object(background, "request") as req:
            row = server.ZoneItem(block=1, build=42, mask="0001", zone="office")
            server.city_zone_batch("sid", [row], True)
            req.assert_called_once_with("zones", "apply", "1,42,0001,office", expected="sid")
            self.assertRaises(ValueError, server.city_zone_batch, "sid", [row, row])

    def test_plan(self):
        with patch.object(
            background, "overview", return_value=dict(frame=1, lines=[], busiest=[])
        ), patch.object(background, "request") as req:
            req.side_effect = [
                dict(blocks=[[1, 2, [0, 0], 42, "000102030405"], [2, 3, [10, 10], 43, "000102030405"]]),
                dict(facilities=[], catalog=[[29, "Regular Park", "ParkAI", 0, 0, 0, 0, True]]),
                dict(sites=[]),
                dict(
                    points=[
                        [[0, 0], 1, True, True, True, True, 1],
                        [[10, 10], 1, True, True, True, True, 0],
                    ]
                ),
                dict(candidates=[]),
            ]
            plan = background.district("sid", 0, 0)
            self.assertEqual([r["block"] for r in plan["items"]], [2])
            self.assertEqual(plan["cells"], 6)
            self.assertEqual(req.call_args_list[2].args[:2], ("sites", 29))

    def test_curves(self):
        p = server.BuildItem(kind="trees", start=(0, 0), end=(80, 80), control=(0, 80))
        self.assertEqual(p.encode(), "trees,0.00,0.00,80.00,80.00,0.00,80.00")
        self.assertRaises(
            ValueError, server.BuildItem(kind="pipe", start=(0, 0), end=(1, 1), control=(0, 1)).encode
        )

    def test_read_commands_cannot_be_used_to_write(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(city, "ROOT", Path(folder)):
            (city.ROOT / "session").write_text("actual")
            for cmd, args in [
                ("tiles", (1, 100)),
                ("budgets", ("water", 100, 100, 110, 110)),
                ("run", (200, 1)),
                ("save", ("abc",)),
                ("busapply", ("abcd",)),
            ]:
                self.assertRaises(ValueError, city.request, cmd, *args)
                self.assertRaises(RuntimeError, city.request, cmd, *args, expected="wrong")
            self.assertRaises(ValueError, city.request, "lines|save")
            self.assertEqual(list(city.ROOT.glob("*.req")), [])

    def test_save(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(
            os.environ, LOCALAPPDATA=folder
        ), patch.object(background.time, "sleep"):
            f = Path(folder) / "Colossal Order/Cities_Skylines/Saves/city-1.crp"
            f.parent.mkdir(parents=True)
            calls = []

            def ipc(cmd, *args, **kw):
                self.assertEqual(kw["expected"], "sid")
                calls.append(cmd)
                if cmd == "state":
                    return dict(paused=True, forced=False, revision=1)
                if cmd == "save":
                    f.write_bytes(b"CRAP\x0d\x00\x06city-1" + b"0" * 20000 + b"population cash")
                    raise TimeoutError()
                return dict(name="city-1", status="written", bytes=f.stat().st_size, busy=False)

            with patch.object(background, "request", ipc):
                for bad in ("../abc", "x.crp", "a|b", "A", "a" * 49):
                    self.assertRaises(ValueError, background.save_as, "sid", bad)
                self.assertTrue(background.save_as("sid", "city-1")["verified_metadata"])
                self.assertRaises(FileExistsError, background.save_as, "sid", "city-1")
                self.assertEqual(calls, ["state", "save", "savestatus"])

    def test_guard(self):
        before = dict(frame=10, paused=True, forced=False, speed=1, revision=1)
        after = dict(before, frame=30, run_status="water")
        with patch.object(
            background, "request", side_effect=[before, {}, after, after]
        ) as ipc, patch.object(background.time, "sleep"):
            self.assertEqual(background.advance("sid", 1, 3)["frames"], 20)
            self.assertEqual(ipc.call_args_list[1].args, ("run", 1000, 3))
            self.assertRaises(ValueError, background.advance, "sid", 70)

    def test_bus(self):
        with patch.object(server, "request", return_value={}) as req:
            stops = [server.BusStop(segment=i, curb=(80 * i, 25)) for i in (1, 2, 3)]
            server.city_bus_preview("sid", stops)
            req.assert_called_once_with(
                "buspreview",
                "e57925",
                "1,80.00,25.00",
                "2,160.00,25.00",
                "3,240.00,25.00",
                expected="sid",
            )

    def test_handshake(self):
        async def check():
            params = StdioServerParameters(
                command=sys.executable, args=[str(Path(__file__).with_name("server.py")), "--play"]
            )
            async with stdio_client(params) as streams, ClientSession(*streams) as client:
                await client.initialize()
                tools = {t.name for t in (await client.list_tools()).tools}
                self.assertTrue(
                    {
                        "city_save_as",
                        "city_bus_stops",
                        "city_budget_set",
                        "city_guarded_run",
                        "city_tile_buy",
                        "city_build_apply",
                        "city_shore",
                        "city_waste",
                        "city_emptying",
                        "city_shore_preview",
                        "city_connect_preview",
                        "city_shore_scan",
                    }
                    <= tools
                )
                print("MCP tools:", len(tools))

        asyncio.run(check())


if __name__ == "__main__":
    unittest.main(verbosity=2)
