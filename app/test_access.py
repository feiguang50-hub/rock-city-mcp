"""Street access regressions. These tests do not touch the game."""

import unittest
from math import inf
from unittest.mock import patch

import access
import assistant_tools
import review
import planning


class Access(unittest.TestCase):
    def setUp(self):
        # Two parallel streets 50 m apart with the only crossing at their east end.
        self.net = access.Streets(
            [
                (1, 1, 2, [[0, 0], [200, 0]]),
                (2, 2, 3, [[200, 0], [200, 50]]),
                (3, 3, 4, [[200, 50], [0, 50]]),
            ]
        )

    def test_place_counts_entire_street_detours_and_only_buses(self):
        buildings = [[1, "Home", [0, 50], 2, 2, 0, "Residential"]]
        lines = [dict(type="Bus", stops=[[0, 50]]), dict(type="Train", stops=[[0, 0]])]
        reach = access.place(self.net, [0, 0], buildings, lines, 100)["reach"]
        self.assertEqual(reach["Residential"], dict(direct=1, street=0, nearest_street_m=450, no_estimate=0))
        self.assertEqual(reach["Bus"], reach["Residential"])
        self.assertIsNone(reach["Commercial"]["nearest_street_m"])
        self.assertRaises(ValueError, access.place, self.net, [0, 900], buildings, lines, 100)

    def test_destination_counts_both_walks_and_orders_loop(self):
        points = [[0, 0], [200, 0], [0, 50]]
        stops = [self.net.attach(p) for p in points]
        homes = [self.net.attach(p) for p in [[0, -10], [0, -11], [190, 0], [900, 900]]]

        def estimate(links, path):
            streets = access.loop_lengths(self.net, links, path)
            return access.destination_reach(self.net, homes, links, streets, [200, -10], 20)

        trip = estimate(stops, points)
        self.assertEqual(trip["walk_only"], 1)
        self.assertEqual(trip["via_line"], 1)
        self.assertEqual(trip["homes_without_path"], 1)
        self.assertEqual((trip["median_out_m"], trip["median_back_m"]), (200, 700))
        reverse = estimate(stops[::-1], points[::-1])
        self.assertEqual((reverse["median_out_m"], reverse["median_back_m"]), (700, 200))
        stops[2] = None
        self.assertIsNone(estimate(stops, points)["via_line"])
        self.assertRaises(ValueError, planning.bus_plan, None, points, 65, None, 40, destination=[0, 0])

    def test_same_segment_curves_and_lateral_offsets(self):
        graph = access.Streets([(1, 1, 2, [[0, 0], [80, 0], [80, 80]])])
        d = graph.distances([graph.attach((10, -10))])
        self.assertAlmostEqual(d(graph.attach((40, -5))), 45)
        self.assertAlmostEqual(d(graph.attach((90, 60))), 150)
        self.assertIsNone(graph.attach((400, -90)))

    def test_detour_and_no_false_crossing(self):
        result = access.report(self.net, [(8, [0, 0])], [[0, 50]], 100)
        self.assertEqual((result["straight_covered"], result["covered"]), (1, 0))
        self.assertEqual(result["examples"][0]["street_m"], 450)
        crossing = access.Streets(
            [
                (1, 1, 2, [[0, 0], [400, 0]]),
                (2, 3, 4, [[50, -80], [50, 80]]),
            ]
        )
        self.assertEqual(
            crossing.distances([crossing.attach((0, 0))])(crossing.attach((50, 70))), inf
        )

    def test_curb_side_and_shared_stop(self):
        rows = [
            [1, 1, 2, [0, 0], [100, 0], 90, 100],
            [2, 3, 2, [200, 0], [100, 0], 70, 100],
            [3, 2, 4, [100, 0], [100, 100], 5, 100],
        ]
        net = access.Streets((i, a, b, [p, q]) for i, a, b, p, q, *_ in rows)
        info = {1: [1, "", "Created, StopRight", None, None, [50, 0]],
                2: [2, "", "Created", None, None, [150, 0]]}
        lines = [dict(type="Bus", number=8, stops=[[50, 4]])]
        homes = [(1, [40, 0]), (2, [110, 0]), (3, [160, 0])]

        def read(name, *args):
            self.assertEqual((name, args), ("busstops", (2,)))
            return dict(candidates=[[2, [150, -7], [150, -4]], [2, [150, 7], [150, 4]]])

        def check(stop):
            return access.stop_review(read, net, homes, lines, rows, info, stop, 65)

        result = check((8, 1))
        self.assertEqual(result["lost_if_removed"], 2)
        self.assertEqual(result["second_radius"], dict(
            radius=400, lost_if_removed=3, same_line=dict(lost_if_removed=3)
        ))
        self.assertEqual(result["alternatives"][0]["second_radius"], dict(
            lost=0, gained=0, same_line=dict(lost=0, gained=0)
        ))
        self.assertEqual(len(result["alternatives"]), 1)
        candidate = result["alternatives"][0]
        self.assertEqual(candidate["point"], [150, 4])
        self.assertEqual((candidate["lost"], candidate["gained"], candidate["net"]), (1, 1, 0))
        lines.append(dict(type="Bus", number=3, stops=[[50, 4]]))
        shared = check((8, 1))
        self.assertEqual(shared["lost_if_removed"], 0)
        self.assertEqual(shared["same_line"]["lost_if_removed"], 2)
        self.assertEqual(shared["alternatives"][0]["same_line"], dict(lost=1, gained=1))
        self.assertEqual(shared["alternatives"][0]["lost"], 0)
        self.assertEqual(shared["second_radius"]["same_line"]["lost_if_removed"], 3)
        self.assertRaises(ValueError, check, (8, 0))
        lines.append(lines[0])
        self.assertRaises(ValueError, check, (8, 1))

    def test_stop_review_requires_citywide_street_bus(self):
        for kwargs in [{}, dict(metric="street", service="park"),
                       dict(metric="street", box=(0, 0, 1, 1))]:
            self.assertRaises(ValueError, assistant_tools.city_coverage, "s", stop=(1, 1), **kwargs)

    def test_street_comparison_shared_reads_and_transfer(self):
        import json
        from collections import Counter
        from demo_city import DemoCity, alternate, points

        city = DemoCity()
        city.lines = [{"type": "Bus", "number": 7, "stops": [[0, 0]]}]
        city.homes.append([9, "Far home", [800, 800], 2, 2, 0, "Residential"])
        calls = Counter()

        def read(name, *args):
            calls[name] += 1
            return city.reply(name, *map(str, args))

        pair = planning.bus_plan(read, points, 100, None, 40, alternate, metric="street")
        self.assertEqual(calls, dict(state=2, roads=1, roadinfo=1, busstops=1, footprints=1, lines=1))
        self.assertEqual(pair["frame"], 42)
        self.assertEqual(pair["unattached_homes"], 1)
        self.assertIsNone(pair["before"]["gaps"][0]["metres"])
        self.assertEqual(pair["before"]["covered"], 2)
        self.assertEqual(pair["streets"]["leg_m"], [100, 100, 200])
        self.assertEqual(pair["comparison"]["streets"]["loop_m"], 400)
        self.assertEqual(pair["difference"]["net_change"], 2)
        self.assertEqual(pair["newly_covered"], 2)
        self.assertEqual(pair["line_homes"], 4)
        self.assertEqual(pair["transfer_lines_120m"], [7])
        self.assertEqual(pair["stop_density"], [80, 80, 80])
        json.dumps(pair, allow_nan=False)
        for route, result in ((points, pair), (alternate, pair["comparison"])):
            single = planning.bus_plan(read, route, 100, None, 40, metric="street")
            for key in ("stops", "snapped", "projected", "streets", "line_homes", "newly_covered"):
                self.assertEqual(result[key], single[key])

    def test_destination_on_existing_and_proposed_line(self):
        from demo_city import DemoCity, alternate, points

        demo = DemoCity()
        demo.lines = [dict(type="Bus", number=3, stops=points, vehicles=1, residents=5,
                           tourists=0, bus_waiting=0, bus_failed=0)]

        def read(name, *args):
            return demo.reply(name, *map(str, args))

        target = [100, 0]
        with patch.object(assistant_tools, "reader", return_value=read):
            current = assistant_tools.city_bus_status("x", line=3, destination=target, radius=40)
            default = assistant_tools.city_bus_status("x", line=3, destination=target)
            self.assertEqual(default["destination"]["walk_budget_m"], 250)
            self.assertRaises(ValueError, assistant_tools.city_bus_status, "x", line=[3], destination=target)
        demo.lines = []
        plans = planning.bus_plan(read, points, 160, None, 40, alternate, "street", target)
        self.assertEqual(current["destination"], plans["destination"])
        self.assertEqual(plans["destination"]["via_line"], 3)
        self.assertEqual(plans["comparison"]["destination"]["via_line"], 0)

    def test_street_plan_requires_one_frame(self):
        from demo_city import DemoCity, points

        city = DemoCity()
        frames = iter([42, 43])

        def read(name, *args):
            data = city.reply(name, *map(str, args))
            if name == "state":
                data["frame"] = next(frames)
            return data

        with self.assertRaisesRegex(ValueError, "Simulation changed"):
            planning.bus_plan(read, points, 100, None, 40, metric="street")

    def test_loop_closure_detour_and_unconnected_leg(self):
        points = [(0, -4), (200, 25), (0, 54)]
        links = [self.net.attach(p) for p in points]
        result = access.loop_lengths(self.net, links, points)
        self.assertEqual(result["leg_m"], [225, 225, 450])
        self.assertEqual(result["max_walk_m"], 458)
        self.assertEqual(result["detours"], [dict(start=3, end=1, direct_m=58, street_m=450)])
        disconnected = access.Streets([
            (1, 1, 2, [[0, 0], [200, 0]]),
            (2, 3, 4, [[200, 50], [0, 50]]),
        ])
        links = [disconnected.attach(p) for p in points]
        result = access.loop_lengths(disconnected, links, points)
        self.assertEqual(result["leg_m"], [200, None, None])
        self.assertIsNone(result["loop_m"])

    def test_operating_line_unique_reach(self):
        route = dict(number=3, stops=[[0, 0], [100, 0], [200, 50]], vehicles=4,
                     residents=2, tourists=0, bus_waiting=0, bus_failed=0)
        buses = [route, dict(number=1, stops=[[0, 0]])]
        homes = [[0, 0], [0, 50], [700, 900]]
        report = access.line_review(self.net, buses, 3, homes, 40)
        self.assertEqual(report["unattached_homes"], 1)
        self.assertEqual(report["streets"]["max_walk_m"], 250)
        self.assertEqual(report["reach"][0], dict(radius=250, line_homes=2, only_this_line=1))
        self.assertEqual(report["residents"], 2)
        # Line 1 is absent from the request but still competes for homes.
        batch = access.line_review(self.net, buses, [3], homes, 40)
        row = dict(zip(batch["columns"], batch["rows"][0], strict=True))
        self.assertEqual(row["unique_250m"], 1)
        self.assertEqual(row["max_walk_m"], 250)
        for bad in ([], [3, 3], list(range(13))):
            self.assertRaises(ValueError, access.line_review, self.net, buses, bad, homes, 40)
        route["stops"][0] = [800, 900]
        report = access.line_review(self.net, buses, 3, homes, 40)
        self.assertEqual(report["unattached_stops"], 1)
        self.assertIsNone(report["streets"]["max_walk_m"])
        self.assertIsNone(report["streets"]["loop_m"])
        self.assertRaises(ValueError, access.line_review, self.net, buses, 2, homes, 40)

    def test_endpoint_limits(self):
        d = self.net.distances([self.net.attach([0, 0])], limit=100)
        self.assertEqual(d(self.net.attach((100, 0))), 100)
        self.assertEqual(d(self.net.attach((101, 0))), inf)
        self.assertEqual(d(self.net.attach((10, 50))), inf)
        self.assertEqual(d(None), inf)

    def test_complementary_search_streets(self):
        homes = [(1, [0, 0]), (2, [50, 0]), (3, [0, 50]), (4, [200, 25]), (5, [800, 800])]
        result = access.report(self.net, homes, [], 135)
        self.assertEqual(result["unattached_homes"], 1)
        self.assertEqual(result["no_path"], 4)
        self.assertEqual(sum(r["additional_after_previous"] for r in result["search_streets"]), 4)
        self.assertEqual(result["search_streets"][0]["potential_homes"], 3)

    def test_no_highway_shortcut(self):
        rows = [[1, 1, 2, [0, 0], [100, 0], 0, 100]]
        for name, flags in [
            ("Highway", "Created"),
            ("HighwayRamp", "Created"),
            ("Basic Road", "Created, Flooded"),
        ]:
            self.assertEqual(list(access.live_edges(rows, {1: [1, name, flags]})), [])

    def test_street_api_requires_one_paused_frame(self):
        def read(name, *args):
            if name == "state":
                return next(states)
            if name == "roads":
                return dict(segments=[[1, 1, 2, [0, 0], [100, 0], 0, 100]])
            if name == "roadinfo":
                return dict(roads=[[1, "Basic Road", "Created", [1, 0], [-1, 0]]])
            if name == "lines":
                return dict(lines=[dict(type="Bus", stops=[[95, 0]])])
            if name == "footprints":
                return dict(buildings=[[8, "Home", [5, 0], 1, 1, 0, "Residential"]])
            self.fail(name)

        with patch.object(assistant_tools, "reader", return_value=read):

            def check():
                return assistant_tools.city_coverage(
                    "a", box=[0, -1, 20, 1], radius=100, metric="street"
                )

            states = iter([dict(paused=True, frame=8)] * 2)
            self.assertEqual(check()["covered"], 1)
            states = iter([dict(paused=True, frame=f) for f in (8, 9)])
            self.assertRaises(ValueError, check)
            states = iter([dict(paused=False, frame=8)])
            self.assertRaises(ValueError, check)

    def test_site_uses_its_actual_frontage(self):
        # The point is closer to the parallel street, but the site fronts segment 1.
        def read(name, *args):
            if name == "sites":
                return {"sites": [[50, 1, 1, [0, 30], 0]]}
            return {"points": [[[0, 30], 0, True, True, True, True, 0]]}

        homes = [[0, 0], [0, 50]]
        sites = review.park_plan(
            read,
            {"catalog": [[9, "Regular Park", "ParkAI", 4, 4, 500, 20, True]]},
            [[1, 1, 2, [0, 0], [200, 0], 0, 200]],
            [],
            homes,
            {1: 0},
            network=self.net,
            homes=homes,
            details={1: [1, review.TREES]},
            schools=[[25, 0]],
        )
        self.assertEqual(sites[0]["extra_homes"], 2)
        self.assertEqual(sites[0]["street_gain_400m"], 1)
        self.assertTrue(sites[0]["school_within_200m"])
        self.assertTrue(sites[0]["tree_frontage"])

    def test_park_activation_and_parking_lots(self):
        self.assertTrue(planning.is_park("dog-park-fence"))
        self.assertTrue(planning.is_park("Regular Park"))
        self.assertFalse(planning.is_park("Decoration Concrete Parking Lot 01"))
        facilities = [
            [11, "dog-park-fence", [25, 0], 1, "Created, Completed"],
            [12, "Decoration Concrete Parking Lot 01", [50, 0], 1, "Created, Active"],
        ]

        def read(name, *args):
            return {
                "state": dict(paused=True, frame=1),
                "services": dict(facilities=facilities),
                "footprints": dict(buildings=[[8, "Home", [5, 0], 1, 1, 0, "Residential"]]),
                "roads": dict(segments=[[1, 1, 2, [0, 0], [100, 0], 0, 100]]),
                "roadinfo": dict(roads=[[1, "Basic Road", "Created", [1, 0], [-1, 0]]]),
            }[name]

        with patch.object(assistant_tools, "reader", return_value=read):
            before = assistant_tools.city_coverage("a", "park", metric="street")
            self.assertEqual(before["destinations"], 0)
            self.assertEqual(before["inactive"]["building_ids"], [11])
            facilities[0][4] += ", Active"
            after = assistant_tools.city_coverage("a", "park", metric="street")
            self.assertEqual(after["destinations"], 1)
            self.assertEqual(after["covered"], 1)
            self.assertNotIn("inactive", after)

    def test_small_park_fits_when_regular_does_not(self):
        def read(name, *args):
            if name == "sites":
                return {"sites": [[50, 1, 1, [0, 25], 0]] if args[0] == 2 else []}
            return {"points": [[[0, 25], 0, True, True, True, True, 0]]}

        svc = {"catalog": [
            [1, "Regular Park", "ParkAI", 9, 8, 100000, 5000, True],
            [2, "dog-park-fence", "ParkAI", 5, 5, 300000, 25000, True],
        ]}
        roads = [[1, 1, 2, [0, 0], [200, 0], 0, 200]]
        sites = review.park_plan(
            read, svc, roads, [], [[0, 0]], {1: 0}, network=self.net, homes=[[0, 0]]
        )
        self.assertEqual(sites[0]["asset"], 2)
        self.assertEqual(sites[0]["street_gain_400m"], 1)
        svc["catalog"][1][-1] = False
        self.assertEqual(review.park_plan(read, svc, roads, [], [[0, 0]], {1: 0}), [])

    def test_park_sequence_and_frontage(self):
        sites = [
            (dict(point=[0, 0], street_gain_400m=3), {1, 2, 3}),
            (dict(point=[0, 200], street_gain_400m=3, tree_frontage=True), {1, 2, 4}),
            (dict(point=[300, 0], street_gain_400m=2), {5, 6}),
        ]
        first, second = review.choose_parks(sites)
        self.assertEqual(first["point"], [0, 200])
        self.assertEqual(second["point"], [300, 0])
        self.assertEqual(second["additional_after_previous_400m"], 2)


if __name__ == "__main__":
    unittest.main()
