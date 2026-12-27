"""Offline planner invariants and upgrade interruption tests."""

import unittest
from unittest.mock import patch
from math import pi
import horizon
import metro
import planning as p
from assistant_tools import RoadBatches


class Plans(unittest.TestCase):
    def test_scenarios(self):
        state = dict(
            population=1000,
            frame=10,
            session="s",
            power_raw=[80, 100],
            water_raw=[0, 0],
            sewage_raw=[20, 50],
        )
        svc = dict(primary=[150, 160], secondary=[40, 100])
        first = horizon.project(state, svc, 2000, 20)
        self.assertEqual(first["phases"][-1]["over"], ["power", "primary"])
        self.assertEqual(first["limits"]["power"]["safe_population"], 1000)
        self.assertIsNone(first["limits"]["water"]["safe_population"])
        self.assertEqual(first["limits"]["primary"]["add_capacity"], 140)
        later = dict(state, frame=15, power_raw=[60, 100])
        self.assertEqual(
            horizon.project(later, svc, 2000, 20, first["baseline"])["limits"]["power"]["add_capacity"],
            100,
        )
        second = horizon.project(later, svc, 2000, 20, first["baseline"])
        third = horizon.project(dict(later, frame=20), svc, 2000, 20, second["baseline"])
        self.assertEqual(third["limits"]["power"]["add_capacity"], 100)
        for prev in (first["baseline"], {}, dict(first["baseline"], session="other", frame=1)):
            self.assertRaises(ValueError, horizon.project, state, svc, 2000, 20, prev)
        self.assertRaises(ValueError, horizon.project, state, svc, 990, 20)
        self.assertRaises(ValueError, horizon.project, state, svc, 2000, 41)

    def test_transfer(self):
        def site(i, stored, processing=0, emptying=False):
            return dict(
                id=i,
                build=i + 1,
                active=True,
                processing=processing,
                stored=stored,
                capacity=1000000,
                vehicles=2,
                emptying=emptying,
            )

        w = dict(sites=[site(1, 910000), site(2, 800000), site(3, 400000, 3000)], generation=1)
        self.assertEqual(metro.dispatch(w, 0)["action"], dict(building=1, build=2, enabled=True))
        self.assertIsNone(metro.dispatch(w, 3)["action"])
        w["sites"][0]["emptying"] = True
        self.assertIsNone(metro.dispatch(w, 0)["action"])
        self.assertFalse(metro.dispatch(w, 5)["action"]["enabled"])
        w["sites"][1]["stored"] = 990000
        self.assertFalse(metro.dispatch(w, 0)["action"]["enabled"])
        w["sites"] = w["sites"][1:]
        self.assertIsNone(metro.dispatch(w, 0)["action"])

    def test_boundaries(self):
        tiles = [[12, 1, False, 0, [0, 0]], [17, 2, False, 0, [0, 1920]]]
        roads = [[1, 2, 3, [0, 880], [0, 976], 25, 96], [4, 5, 6, [0, 1400], [0, 1500], 80, 100]]
        homes = [[1, "a", [0, 960], 4, 4, 0, "Residential"]]
        old, new = metro.districts(tiles, roads, homes, [[0, 880]], [])
        self.assertEqual(old["homes"], 0)
        self.assertEqual(new["homes"], 1)
        self.assertEqual(new["crossings"], 1)
        self.assertEqual(new["bus_250m"], 1)
        self.assertEqual(new["park_250m"], 0)
        self.assertEqual(old["busiest"][0]["other"], 17)

    def test_expansion(self):
        state = dict(frame=45, paused=True)

        def read(cmd, *args):
            if cmd == "state":
                return state
            if cmd == "tiles":
                return dict(tiles=[[12, 1, False, 0, [0, 0]], [17, 0, True, 123, [0, 1920]]])
            if cmd == "roads":
                return dict(segments=[[5, 6, 7, [0, 780], [0, 876], 10, 96]])
            if cmd == "landscape":
                self.assertLessEqual(len(args), 64)
                return dict(points=[[[x, z], 110, 0, z < 960] for x, z in zip(args[::2], args[1::2])])
            return {"buildings": [], "facilities": [], "lines": []}

        result = metro.expansion(read)
        self.assertEqual(result["tiles"][0]["gentle_dry_pct"], 100)
        self.assertEqual(result["tiles"][0]["access"][0]["node"], (0, 876))
        self.assertEqual(metro.expansion(read, False)["tiles"], [])
        state["paused"] = False
        self.assertRaises(ValueError, metro.expansion, read)

    def test_storage(self):
        first = {}
        horizon.runway(first, None, "2030-01-01", [60, 100, 1])

        def left(day, amount, capacity=100):
            return horizon.runway({}, first, day, [amount, capacity, 1])["estimated_days_left"]

        self.assertEqual(left("2030-01-11", 80), 10)
        self.assertEqual(left("2030-01-03", 100), 0)
        self.assertIsNone(left("2030-01-03", 80))
        self.assertIsNone(left("2030-01-11", 55))
        self.assertIsNone(left("2030-01-11", 80, 120))

    def test_hold(self):
        def read(cmd, *args):
            if cmd == "blocks":
                return dict(blocks=[[1, 2, [24, 16], 8, "00"], [3, 2, [28, 16], 8, "01"]])
            return dict(
                points=[[[x, z], 0, True, True, True, True, 0] for x, z in zip(args[::2], args[1::2])]
            )

        result = p.plots(read, [0, 0, 100, 100], "office", 12, [1])
        self.assertEqual([a["block"] for a in result["items"]], [3])
        roads = [[2, 4, 5, [-96, 0], [0, 0], 2, 96]]
        exits = horizon.exits(read, roads, [], read("blocks")["blocks"])
        self.assertIn(1, exits[0]["hold"])
        roads[0][5] = 70
        self.assertEqual(horizon.exits(read, roads, [], read("blocks")["blocks"]), [])

    def test_bounds(self):
        homes = [[1, "A", [0, 0], 1, 1, 0, "Residential"], [2, "A", [12, 5], 1, 1, 0, "Residential"]]
        self.assertEqual(p.coverage(homes, [], 10, None)["percent"], 0)
        self.assertIsNone(p.coverage([], [], 10, None)["percent"])
        self.assertEqual(p.coverage(homes, [[10, 0]], 10, [-5, -5, 5, 5])["covered"], 1)
        self.assertRaises(ValueError, p.coverage, homes, [], 250, [1, 2, -1, 0])
        self.assertEqual(p.bus_points([dict(type="Train", stops=[[0, 0]])]), [])

    def test_survey(self):
        calls = []

        def read(cmd, *coords):
            calls.append(len(coords))
            return dict(
                points=[[[x, 0], 2, True, True, True, True, int(float(x) == 2)] for x in coords[::2]]
            )

        self.assertEqual(len(list(p.survey(read, [[[i, 0]] for i in range(35)], 0))), 34)
        self.assertEqual(calls, [64, 6])

    def test_route(self):
        points = [(0, 0), (100, 0), (0, 100)]

        def read(cmd, *args):
            if cmd == "roads":
                return dict(segments=[[i, 1, 2, q, q, 70, 60] for i, q in enumerate(points, 1)])
            if cmd == "busstops":
                return dict(candidates=[[i, q, q] for i, q in enumerate(points, 1)])
            if cmd == "lines":
                return dict(lines=[])
            if cmd == "footprints":
                return dict(buildings=[[3, "Home", points[-1], 1, 1, 0, "Residential"]])
            raise AssertionError(cmd)

        result = p.bus_plan(read, points, 30, None, 50)
        self.assertEqual(result["before"]["percent"], 0)
        self.assertEqual(result["projected"]["percent"], 100)
        self.assertRaises(ValueError, p.bus_plan, read, points + [points[0]], 30, None, 50)
        self.assertRaises(ValueError, p.bus_plan, read, points[:2] + [(700, 700)], 30, None, 50)

    def test_shortcuts(self):
        pts = [[0, 0], [0, 100], [100, 100], [100, 0]]
        roads = [[j, j, j + 1, pts[j], pts[j + 1], 70, 100] for j in range(3)]
        lots = []

        def read(cmd, *a):
            return dict(segments=roads, buildings=lots)

        self.assertEqual(p.shortcuts(read, [0, 0], 200)["suggestions"][0]["saved_m"], 200)
        lots.append([1, "Home", [50, 0], 2, 2, pi / 4, "Residential"])
        self.assertFalse(p.shortcuts(read, [0, 0], 200)["suggestions"])

    def test_chains(self):
        for points in ([], [[0, 0], [10, 0]], [[0, 0], [321, 0]]):
            self.assertRaises(ValueError, p.chain, points, "trees")


class Batch(unittest.TestCase):
    def setUp(self):
        self.state = dict(frame=1, cash_cents=100, paused=True, forced=False)
        self.edits = []
        self.changed = False
        self.timeout = False
        self.b = RoadBatches(self.preview, self.apply)
        p1 = patch("assistant_tools.request", return_value=self.state)
        p1.start()
        self.addCleanup(p1.stop)

    def preview(self, sid, i, target):
        return dict(
            segment=i,
            build=2 if self.changed and i == 2 else 1,
            nodes=[i, i + 1],
            ticket="fresh",
            to="Trees",
            cost_cents=10,
            refund_cents=0,
            **{"from": "Basic Road"}
        )

    def apply(self, sid, ticket, i, action, budget):
        self.assertEqual((ticket, action, budget), ("fresh", "upgrade", 10))
        self.edits.append(i)
        if self.timeout and i == 2:
            raise TimeoutError("Unknown result")
        self.state["cash_cents"] -= 10
        return dict(applied=True, cash_change_cents=-10, result_segment=i + 10)

    def quote(self):
        return self.b.quote("s", [1, 2, 3], 7)["ticket"]

    def test_commit(self):
        result = self.b.commit("s", self.quote(), 30)
        self.assertEqual(result["confirmed_spent_cents"], 30)
        self.assertEqual(self.edits, [1, 2, 3])

    def test_guards(self):
        self.assertRaises(ValueError, self.b.quote, "s", [1, 1], 7)
        self.assertRaises(ValueError, self.b.commit, "s", self.quote(), 29)
        self.assertRaises(ValueError, self.b.commit, "other", self.quote(), 30)
        t = self.quote()
        with patch("assistant_tools.monotonic", return_value=1e15):
            self.assertRaises(ValueError, self.b.commit, "s", t, 30)
        t = self.quote()
        self.state["frame"] += 1
        self.assertRaises(ValueError, self.b.commit, "s", t, 30)
        self.assertFalse(self.edits)

    def test_changed(self):
        t = self.quote()
        self.changed = True
        r = self.b.commit("s", t, 30)
        self.assertEqual((self.edits, r["segment"], r["uncertain"]), ([1], 2, False))

    def test_timeout(self):
        self.timeout = True
        t = self.quote()
        r = self.b.commit("s", t, 30)
        self.assertEqual((self.edits, r["confirmed_spent_cents"], r["uncertain"]), ([1, 2], 10, True))
        self.assertRaises(ValueError, self.b.commit, "s", t, 30)


if __name__ == "__main__":
    unittest.main()
