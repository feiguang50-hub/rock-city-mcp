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

    def test_stationary_cluster_and_dwell_are_distinct(self):
        observations = {}
        history = []
        for frame, still, dwelling in ((1, 0, 1), (2, 3, 0), (3, 4, 1), (3, 4, 1)):
            snap = dict(
                state=dict(frame=frame, traffic_flow=88), traffic=dict(segments=self.rows),
                motion=dict(observed=10, unmatched=2, rows=[[1, 7, still, min(2, still), 1, dwelling]]),
            )
            review.collect(snap, history, observations)
        self.info[1] = [1, review.BASIC, "Created, StopRight", None, None, [120, 0]]
        lines = [dict(type="Bus", number=6, stops=[[120, 4]])]
        report = review.motion_stats(self.rows, self.info, lines, observations, {1, 2})
        self.assertEqual((report["samples"], report["vehicle_samples"], report["unmatched"]), (3, 30, 6))
        first, empty = report["segments"]
        self.assertEqual(first["nearby_line_stop"], [[6, 1]])
        self.assertEqual(first["cluster_frames"], 2)
        self.assertEqual(first["dwell_frames"], 2)
        self.assertEqual(first["both_frames"], 1)
        self.assertEqual(first["peak_blocked"], 2)
        self.assertEqual(empty["peak_still"], 0)
        self.rows[0][1] = 88
        recycled = review.motion_stats(self.rows, self.info, lines, observations, {1})
        self.assertFalse(recycled["segments"])

    def test_motion_compatibility(self):
        self.assertFalse(review.supports_motion(dict(version=4, revision=6)))
        self.assertTrue(review.supports_motion(dict(version=4, revision=7)))
        self.assertFalse(review.supports_motion(dict(version=5, revision=7)))
        self.assertFalse(review.supports_motion({}))

    def test_watch_uses_motion_only_when_available(self):
        for revision, expected in ((6, "summary"), (7, "motion")):
            frame = dict(version=4, revision=revision, frame=5, traffic_flow=91)
            commands = []

            def read(name):
                commands.append(name)
                if name == "state":
                    return frame
                data = dict(state=frame, traffic=dict(segments=self.rows))
                if name == "motion":
                    data.update(motion=dict(observed=0, unmatched=0, rows=[]))
                return data

            with patch.object(server.assistants, "reader", return_value=read), patch.object(
                server.background, "watch", return_value=dict(paused=True, run_status="elapsed")
            ), patch.object(review, "plan", return_value={}) as plan:
                result = server.city_watch("x", seconds=1, wait=True, report="plan")
            self.assertTrue(result["stop_verified"])
            self.assertEqual(commands, ["state", expected])
            self.assertEqual(bool(plan.call_args.args[2]), revision == 7)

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
