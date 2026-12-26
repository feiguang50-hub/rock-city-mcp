"""Offline planner invariants and upgrade interruption tests."""

import unittest
from unittest.mock import patch
from math import pi
import planning as p
from assistant_tools import RoadBatches


class Plans(unittest.TestCase):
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
