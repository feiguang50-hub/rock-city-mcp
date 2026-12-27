"""Deterministic planner tests without the game."""

import unittest
import review
import server
from unittest.mock import patch


class Review(unittest.TestCase):
    def setUp(self):
        self.rows = [[i, i, i + 1, [80 * i, 0], [80 * i + 80, 0], 95, 80] for i in range(1, 4)]
        self.info = {i: [i, review.BASIC, "Created"] for i in range(1, 4)}

    def history(self, *levels):
        return [
            review.sample(dict(frame=j, traffic_flow=83 + j), [r[:5] + [v, 80] for r in self.rows])
            for j, v in enumerate(levels)
        ]

    def stats(self, h, stops=()):
        return review.traffic(self.rows, self.info, stops, h, 42)[0]

    def test_repeat_frame(self):
        self.assertFalse(self.stats(self.history(100) * 5)["upgrades"])

    def test_report_does_not_rerun(self):
        done = dict(paused=True, run_status="elapsed")
        with patch.object(server.background, "watch", return_value=done) as watch, patch.object(
            server.review, "pulse", side_effect=RuntimeError("report failed")
        ):
            self.assertRaises(ValueError, server.city_watch, "sid", seconds=5, report="plan")
            watch.assert_not_called()
            result = server.city_watch("sid", seconds=5, wait=True, report="pulse")
            self.assertTrue(result["stop_verified"])
            self.assertEqual(result["report_error"], "report failed")
            watch.assert_called_once()

    def test_persistent(self):
        self.assertFalse(self.stats(self.history(30, 20, 100))["dense_m"])
        r = self.stats(self.history(60, 90, 90))
        self.assertEqual(
            (r["mean_flow"], r["dense_m"], r["upgrades"][0]["segments"]), (84, 240, [1, 2, 3])
        )

    def test_two_busy_segments_are_not_always_a_junction(self):
        self.assertFalse(self.stats(self.history(90, 90, 90))["junctions"])
        self.rows.append([4, 2, 9, [160, 0], [160, 80], 10, 80])
        self.info[4] = [4, review.TREES, "Created"]
        h = self.history(90, 90, 90)
        for _, _, data in h:
            data[next(k for k in data if k[0] == 4)] = 10
        stats = self.stats(h, [[85, 0]])
        self.assertEqual(stats["junctions"], [dict(point=[160, 0], legs=2, total_legs=3)])
        self.assertEqual(stats["busiest_excluded"][0]["segment"], 1)

    def test_protected(self):
        h = self.history(100, 100, 90)
        self.assertFalse(self.stats(h, [[200, 5]])["upgrades"])
        self.info[2][2] = "Created, StopLeft"
        self.assertTrue(self.stats(h)["busiest_excluded"][0]["stop_flag"])
        self.info[2][2] = "Created, Untouchable"
        self.assertFalse(self.stats(h)["upgrades"])

    def test_recycled_id(self):
        h = self.history(90, 90, 90)
        self.rows[1][1] = 99
        self.assertEqual(self.stats(h)["dense_segments"], 2)

    def test_branch(self):
        self.rows.append([4, 2, 5, [160, 0], [160, 80], 99, 80])
        self.assertEqual(sorted(map(len, review.groups(self.rows, 0.72))), [1, 3])

    def test_park(self):
        def read(cmd, *args):
            if cmd == "sites":
                return dict(
                    sites=[[1, 0, 1, [175, 0], 0], [2, 0, 1, [200, 0], 0], [3, 0, 1, [213, 0], 0]]
                )
            return dict(points=[[[175, 0], 0, 1, 1, 1, 0, 0], [[200, 0], 0, 1, 1, 1, 1, 0]])

        homes = [[120, 0], [180, 0]]
        options = review.park_plan(
            read,
            dict(catalog=[[50, "Regular Park", "ParkAI", 9, 8, 500, 10, True]]),
            self.rows,
            [],
            homes,
            {1: 0, 2: 0, 3: 0},
        )
        self.assertEqual([(o["block"], o["extra_homes"]) for o in options], [(2, 2)])

    def test_tree_links(self):
        self.info[1][1] = review.TREES
        out = review.landscape(
            self.rows, self.info, [], {1: 0, 2: 0, 3: 0}, [[200, 0]], [("School", [230, 10])], 56
        )
        self.assertEqual(out["tree_m"], 80)
        self.assertEqual(out["options"][0]["links"], 1)
        self.assertEqual(out["options"][0]["homes_near"], 1)


if __name__ == "__main__":
    unittest.main()
