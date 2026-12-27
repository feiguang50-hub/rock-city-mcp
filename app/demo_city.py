"""In-memory, read-only data for the three-stop tutorial and offline tests."""

SID = "e" * 32
corners = [[0, 0], [100, 0], [100, 100], [0, 100]]
points = corners[:3]
alternate = [corners[i] for i in (0, 2, 3)]


class DemoCity:
    def __init__(self):
        centres = [
            [-22, 0], [0, -26], [24, 21], [122, 5],
            [128, 92], [0, 126], [-25, 90], [22, 83],
        ]
        self.homes = [
            [i, "Row House", p, 2, 2, 0, "Residential"] for i, p in enumerate(centres, 1)
        ]
        self.lines = []
        self.cash = 90000
        self.roads = [
            [j + 1, j + 1, (j + 1) % len(corners) + 1, p, q, 80, 100]
            for j, (p, q) in enumerate(zip(corners, corners[1:] + corners[:1]))
        ]

    def reply(self, cmd, *args):
        state = dict(
            version=4,
            revision=6,
            session=SID,
            city="Sandbox",
            frame=42,
            paused=True,
            forced=False,
            date="2025-01-01",
            population=24,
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
            roads = []
            for value in args:
                i = int(value)
                a, b = self.roads[i - 1][3:5]
                direction = [(y - x) / 100 for x, y in zip(a, b)]
                mid = [(x + y) / 2 for x, y in zip(a, b)]
                roads.append([i, "Basic Road", "Created", direction, [-x for x in direction], mid, 80])
            return dict(roads=roads)
        if cmd == "lines":
            return dict(lines=self.lines)
        if cmd == "busstops":
            return dict(candidates=[[i, p, p] for i, p in enumerate(corners, 1) if str(i) in args])
        if cmd == "blocks":
            return dict(blocks=[[8, 1, [0, 0], 7, "0001"]])
        if cmd == "sites":
            return dict(sites=[[8, 1, 1, [0, 0], 0]])
        if cmd == "survey":
            return dict(points=[[[0, 0], 3, True, True, True, True, 0]])
        raise ValueError(f"Unavailable in demo: {cmd}")
