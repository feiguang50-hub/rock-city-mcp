"""Deterministic planner tests without the game."""

import unittest
import review
import server
import turn
from demo_city import DemoCity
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

    def test_waste_watch_uses_distinct_frames_and_rechecks_pause(self):
        def summary(frame, sites):
            return dict(state=dict(frame=frame, paused=True), alerts=dict(sites_and_alerts=sites))

        initial = [[1, "A", [2, 8], "Active", "Garbage", "None"],
                   [2, "B", [3, 8], "Active", "None", "Garbage, Crime"]]
        final = [initial[0], [2, "B", [9, 9], "Active", "Garbage", "None"],
                 [3, "Water", [1, 2], "Active", "None", "None"]]
        frames = iter([summary(1, initial), summary(2, final)])
        with patch.object(server.assistants, "reader", return_value=lambda cmd: next(frames)), patch.object(
            server.background, "watch", return_value=dict(paused=True, frame=2, run_status="elapsed")
        ), patch.object(review, "pulse", return_value={}):
            result = server.city_watch("x", seconds=1, wait=True, report="waste")
        collection = result["report"]["collection"]
        self.assertEqual(collection["samples"], 2)
        self.assertEqual(collection["all_samples"], 1)
        self.assertEqual(collection["appeared"], 1)
        self.assertEqual(collection["no_longer_seen"], 1)
        self.assertEqual(collection["examples"][0]["consecutive_at_end"], 2)
        self.assertIsNone(server.metro.collection_report({1: set()})["all_samples"])
        self.assertRaises(ValueError, server.city_watch, "x", report="waste")
        frames = iter([summary(1, []), summary(3, [])])
        with patch.object(server.assistants, "reader", return_value=lambda cmd: next(frames)), patch.object(
            server.background, "watch", return_value=dict(paused=True, frame=2, run_status="elapsed")
        ):
            self.assertFalse(server.city_watch("x", seconds=1, wait=True, report="waste")["stop_verified"])

    def test_waste_watch_pauses_during_transfer(self):
        initial = dict(frame=1, paused=True)
        active = dict(frame=2, paused=False, run_status="running")
        stopped = dict(frame=3, paused=True, run_status="manual")
        warnings = [[i, "Home", [i, 0], "Active", "Garbage", "None"] for i in range(4)]
        frames = iter([
            dict(state=initial, alerts=dict(sites_and_alerts=[])),
            dict(state=active, alerts=dict(sites_and_alerts=warnings)),
            dict(state=stopped, alerts=dict(sites_and_alerts=warnings)),
        ])
        with patch.object(server.assistants, "reader", return_value=lambda cmd: next(frames)), patch.object(
            server.background, "watch", return_value=active
        ), patch.object(server, "city_pause", return_value=stopped) as pause, patch.object(
            server.time, "monotonic", side_effect=[0, 0, 1, 2]
        ), patch.object(server.time, "sleep"), patch.object(review, "pulse", return_value={}):
            result = server.city_watch("x", seconds=25, wait=True, report="waste", garbage_limit=4)
        pause.assert_called_once_with("x", True)
        self.assertTrue(result["stop_verified"])
        self.assertEqual(result["report"]["collection"]["stop_at"], 4)
        self.assertEqual(result["report"]["collection"]["peak"], 4)
        self.assertRaises(ValueError, server.city_watch, "x", wait=True, report="pulse", garbage_limit=4)

    def test_waste_cycle_restores_only_its_transfer_by_default(self):
        edit = dict(building=82, build=17, enabled=True)
        for keep, verified, changed, limit, expected in [
            (False, True, True, 0, 2), (False, False, True, 0, 1),
            (True, True, True, 0, 1), (False, True, False, 0, 1),
            (True, True, True, 4, 2),
        ]:
            decision = [dict(action=edit), dict(action=None)]
            with patch.object(server.assistants, "reader", return_value=lambda cmd: dict(paused=True, forced=False)), patch.object(
                server, "city_dispatch", side_effect=decision
            ), patch.object(server, "city_emptying", return_value=dict(changed=changed)) as apply, patch.object(
                server, "city_watch", return_value=dict(
                    stop_verified=verified, report=dict(forced=False, collection=dict(stop_at=limit))
                )
            ) as watch:
                result = server.city_waste_cycle("x", keep_emptying=keep)
                self.assertEqual(apply.call_count, expected)
                self.assertEqual(watch.call_count, 1)
                self.assertEqual("after" in result, verified)
                if expected == 2:
                    apply.assert_called_with("x", building=82, build=17, enabled=False)

    def test_active_transfer_stops_for_existing_warnings(self):
        off = dict(building=82, build=17, enabled=False)
        before = dict(action=None, landfills=[dict(emptying=True)])
        safety = dict(action=off)
        final = dict(action=None, landfills=[dict(emptying=False)])
        with patch.object(server.assistants, "reader", return_value=lambda cmd: dict(paused=True, forced=False)), patch.object(
            server, "city_dispatch", side_effect=[before, safety, final]
        ), patch.object(server, "city_emptying", return_value=dict(changed=True)) as apply, patch.object(
            server, "city_watch", return_value=dict(stop_verified=True, report=dict(forced=False))
        ) as watch:
            result = server.city_waste_cycle("x", keep_emptying=True)
            self.assertEqual(watch.call_args.kwargs["garbage_limit"], 4)
            self.assertEqual(result["after"], final)
            apply.assert_called_once_with("x", **off)

    def test_abandoned_warning_is_not_a_rebuild_quote(self):
        shop = [17, "Shop", [2, 3], "Completed, Abandoned", "NoCustomers, FatalProblem", "None"]
        rows = [shop, [18, "Shop", [4, 5], "Completed", "NoCustomers", "None"]]

        def read(cmd):
            if cmd == "state":
                return dict(paused=True, forced=False, frame=next(frames))
            return {"repairs": dict(items=[]), "utilities": dict(sites_and_alerts=rows)}[cmd]

        with patch.object(server.assistants, "reader", return_value=read):
            frames = iter([4, 4])
            report = server.city_repairs("x")
            self.assertEqual(report["items"], [])
            self.assertEqual(report["abandoned_alerts"]["count"], 1)
            example = report["abandoned_alerts"]["examples"][0]
            self.assertEqual(example["problems"], ["NoCustomers", "FatalProblem"])
            self.assertNotIn("cost_cents", example)
            frames = iter([4, 5])
            self.assertRaises(ValueError, server.city_repairs, "x")

    def test_forced_pause_preserves_diagnosis_but_withholds_quotes(self):
        rows = [dict(building=1, blocked="", cost_cents=100), dict(building=2, blocked="Fire", cost_cents=-1)]

        def read(cmd):
            if cmd == "state":
                return dict(frame=9, paused=True, forced=next(flags))
            return {"repairs": dict(items=rows), "utilities": dict(sites_and_alerts=[])}[cmd]

        with patch.object(server.assistants, "reader", return_value=read):
            for flags in (iter([True, True]), iter([True, False]), iter([False, True])):
                result = server.city_repairs("x")
                self.assertIn("city_state", result["next"])
                self.assertEqual([v["blocked"] for v in result["items"]], ["Forced pause", "Fire"])
                self.assertEqual(result["items"][0]["cost_cents"], -1)
            flags = iter([False, False])
            normal = server.city_repairs("x")
            self.assertNotIn("next", normal)
            self.assertEqual(normal["items"][0]["cost_cents"], 100)
            flags = iter([True])
            self.assertRaisesRegex(ValueError, "forced", server.city_waste_cycle, "x")

    def test_forced_pause_guidance(self):
        state = dict(version=4, revision=6, session="x", forced=True, paused=True, frame=1, run_status="paused",
                     population=1, traffic_flow=90, cash_cents=100, delta_cents=1, demand_rcw=[1, 2, 3],
                     power_raw=[1, 2], water_raw=[1, 2], sewage_raw=[1, 2])
        with patch.object(server, "request", return_value=state):
            self.assertEqual(server.city_start()["next"], review.FORCED_PAUSE)
        snap = dict(state=state, alerts=dict(sites_and_alerts=[]))
        self.assertEqual(review.pulse(None, snap)["next"], review.FORCED_PAUSE)
        state["forced"] = False
        self.assertNotIn("next", review.pulse(None, snap))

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

    def test_landscape_fills_gap_only_between_distinct_components(self):
        for k in (1, 3):
            self.info[k][1] = review.TREES

        def plan():
            return review.landscape(self.rows, self.info, [], {r[0]: 5 for r in self.rows}, [], [], 56)

        self.assertEqual(plan()["components"], 2)
        self.assertEqual(plan()["options"][0]["segments"], [2])
        self.assertEqual(plan()["options"][0]["joined_components"], 1)
        self.info[2][2] = "Created, Blocked"
        self.assertFalse(plan()["options"])
        self.info[2][2] = "Created"
        self.rows.append([4, 1, 4, [80, 0], [320, 0], 0, 240])
        self.info[4] = [4, review.TREES, "Created"]
        self.assertFalse(plan()["options"])

    def test_civic_screen_preserves_edge_streets_and_excludes_industry(self):
        rows = [[i, i, i+1, [300, 0], [380, 0], 1, 80] for i in range(180)]
        peak = {r[0]: 5 for r in rows}
        peak[5] = 90
        roads = review.civic_roads(rows, peak, [[0, 0]], None)
        self.assertIn(175, roads)
        self.assertNotIn(5, roads)
        sites = [[1, 1, 2, [109, 0]], [2, 1, 2, [111, 0]]]
        self.assertEqual(review.residential_sites(sites, [[0, 0]]), sites[1:])

    def test_fire_does_not_snap_across_a_blockage(self):
        def read(cmd, *args):
            if cmd == "roadinfo":
                return dict(roads=[[i, review.BASIC, "Created, Blocked" if i == 2 else "Created",
                                    [1, 0], [-1, 0]] for i in args])
            self.assertEqual(cmd, "services")
            return dict(facilities=[[7, "Fire House", [120, 0], 1, "Active"]], catalog=[])

        result = turn.fire_access(read, self.rows, [170, 0])
        self.assertEqual(result["frontage"], 2)
        self.assertIsNone(result["open_streets_m"])
        self.assertEqual(result["if_unblocked_m"], 50)
        self.assertTrue(result["frontage_blocked"])

    def test_next_school_projection_and_mode(self):
        city = DemoCity()
        city.cash = 6000000
        for row in city.roads:
            row[5] = 2

        def read(cmd, *args):
            if cmd == "repairs":
                return dict(items=[])
            if cmd == "waste":
                return dict(sites=[], generation=0)
            result = city.reply(cmd, *args)
            if cmd == "summary":
                result["state"].update(water_raw=[1, 3], power_raw=[1, 3])
            if cmd == "services":
                result["secondary"] = [2, 3]
                result["catalog"].append([18, "High School", "SchoolAI", 6, 5, 1000000, 10000, True])
            return result

        for mode in ("focus", "observe"):
            result = turn.assess(read, mode, 40)
            self.assertEqual(result["needs"], {"secondary": 1})
            self.assertEqual(result["proposal"]["name"], "High School")
            self.assertEqual(result["proposal"]["new_homes_400m"], 8)
            self.assertEqual("inspect" in result, mode == "focus")
        self.assertRaises(ValueError, turn.assess, read, "play", 40, expected_frame=43)
        city.cash = 500000
        self.assertNotIn("inspect", turn.assess(read, "play", 40))

    def test_next_watch_respects_custom_guard_and_keeps_history(self):
        city = DemoCity()
        snap = city.reply("summary")
        snap["state"]["run_status"] = "traffic"
        with patch.object(server.assistants, "reader", return_value=lambda cmd: (
            snap if cmd == "summary" else city.reply(cmd)
        )), patch.object(server.background, "watch", return_value=snap["state"]):
            result = server.city_watch("x", seconds=1, wait=True, report="next", min_flow=96)
        self.assertTrue(result["stop_verified"])
        self.assertIn("traffic", result["report"]["reason"])
        self.assertEqual(result["report"]["traffic"]["samples"], 1)
        self.assertNotIn("inspect", result["report"])

    def test_next_stops_on_warning_and_changed_frame(self):
        city = DemoCity()
        snap = city.reply("summary")
        snap["alerts"]["sites_and_alerts"] = [[4, "School", [3, 7], "Active", "NoFuel", "None"]]
        def read(cmd):
            return snap if cmd == "summary" else city.reply(cmd)
        result = turn.assess(read, "focus")
        self.assertEqual(result["inspect"]["tool"], "city_nearby")
        self.assertEqual(result["incidents"][0]["point"], [3, 7])
        snap["state"]["frame"] += 1
        self.assertRaises(ValueError, turn.assess, read, "focus")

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
