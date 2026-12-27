"""Screen expansion edges and schedule transfers with native game commands."""

from math import cos, sin, dist
from planning import is_park, bus_points, clear, chunks


def land(read, pts):
    return [
        row
        for group in chunks(pts, 32)
        for row in read("landscape", *(v for p in group for v in p))["points"]
    ]


def expansion(read, compare=True):
    start = read("state")
    if not start["paused"]:
        raise ValueError("Pause before comparing tiles")
    tiles = read("tiles")["tiles"]
    roads = read("roads")["segments"]
    buildings = read("footprints")["buildings"]

    stops = bus_points(read("lines")["lines"])
    parks = [
        row[2]
        for row in read("services")["facilities"]
        if is_park(row[1]) and "Active" in row[4].split(", ")
    ]
    regions = districts(tiles, roads, buildings, stops, parks)
    lots = [(*p, w * 4, h * 4, cos(t), sin(t)) for _, _, p, w, h, t, _ in buildings]
    nodes = {}
    for _, _, _, a, b, d, _ in roads:
        for p in (a, b):
            nodes[tuple(p)] = max(nodes.get(tuple(p), 0), d)
    choices = []
    for tile, _, buy, price, center in tiles:
        if not buy or not compare:
            continue
        pts = [(center[0] + i * 240, center[1] + j * 240) for i in range(-3, 4) for j in range(-3, 4)]
        grid = land(read, pts)
        good = []
        for i, (p, h, depth, _) in enumerate(grid):
            if depth <= 0.2 and all(abs(q[1] - h) <= 24 for q in grid if dist(q[0], p) == 240):
                good.append(p)
        links = []
        for _, owned, _, _, o in tiles:
            if not owned or dist(o, center) != 1920:
                continue
            dx, dz = [round((c - v) / 1920) for c, v in zip(center, o)]
            for (x, z), d in nodes.items():
                gap = 960 - (x - o[0]) * dx - (z - o[1]) * dz
                if not 0 < gap <= 480 or abs((x - o[0]) * dz - (z - o[1]) * dx) > 930 or d >= 70:
                    continue
                end = (x + 96 * dx, z + 96 * dz)
                if any(dist(end, q) < 56 for q in nodes) or not clear((x, z), end, lots):
                    continue
                links.append((gap, d, (x, z), end, (x + dx * (gap + 80), z + dz * (gap + 80))))
        access = []
        for gap, d, a, b, c in sorted(links)[:12]:
            if any(dist(a, v["node"]) < 88 for v in access):
                continue
            profile = land(read, [a, b, c])
            if (
                max(p[2] for p in profile) > 0.2
                or abs(profile[0][1] - profile[1][1]) > 13
                or abs(profile[0][1] - profile[2][1]) > (gap + 80) * 0.13
            ):
                continue
            access.append(dict(node=a, first=b, gate=c, density=d))
            if len(access) == 3:
                break
        choices.append(
            dict(
                tile=tile,
                center=center,
                cost_cents=price,
                gentle_dry_pct=round(100 * len(good) / 49),
                wet_samples=sum(p[2] > 0.2 for p in grid),
                access=access,
                core=min(
                    good, key=lambda p: dist(p, access[0]["gate"] if access else center), default=None
                ),
            )
        )
    end = read("state")
    if not end["paused"] or end["frame"] != start["frame"]:
        raise ValueError("Frame changed")
    return dict(
        regions=regions,
        tiles=sorted(
            choices,
            key=lambda a: (not a["access"], -a["gentle_dry_pct"], -len(a["access"]), a["cost_cents"]),
        ),
        next=(
            "Verify roads, slope and bank. Buy separately. Preview each leg after purchase."
            if compare
            else "Use city_watch report=plan to check sustained density."
        ),
    )


def garbage_sites(alerts):
    # A rebuilt lot or a reused id should not inherit the old warning.
    return {
        (i, name, tuple(point))
        for i, name, point, _, *problems in alerts["sites_and_alerts"]
        if any("Garbage" in p for p in problems)
    }


def collection_report(samples):
    """One entry per distinct simulation frame in observation order."""
    frames = list(samples.values())
    first, last = frames[0], frames[-1]
    seen = set().union(*frames)
    rows = []
    for site in seen:
        hits = sum(site in frame for frame in frames)
        streak = 0
        for frame in reversed(frames):
            if site not in frame:
                break
            streak += 1
        rows.append((streak, hits, site))
    rows.sort(reverse=True)
    return dict(
        samples=len(frames), start=len(first), peak=max(map(len, frames)), end=len(last),
        appeared=len(seen - first), no_longer_seen=len(seen - last),
        all_samples=len(set.intersection(*frames)) if len(frames) >= 2 else None,
        examples=[
            dict(building=i, point=list(point), hits=hits, consecutive_at_end=streak)
            for streak, hits, (i, _, point) in rows[:6]
        ],
        method="Distinct sampled frames. A disappearing warning does not verify pickup.",
    )


RESTORE_AT = 4


def dispatch(waste, alerts):
    sites = [v for v in waste["sites"] if v["active"]]
    plants = [v for v in sites if v["processing"]]
    fills = [v for v in sites if not v["processing"] and v["capacity"] > 0]
    storage = sum(v["capacity"] for v in fills)
    used = sum(v["stored"] for v in fills)
    ratio = lambda v: v["stored"] / v["capacity"]
    free = sum(max(0, v["capacity"] - v["stored"]) for v in plants)
    draining = [v for v in fills if v["emptying"]]
    action = None
    reason = "collect"
    if draining:
        site = min(draining, key=ratio)
        if (
            len(draining) > 1
            or len(fills) < 2
            or alerts >= RESTORE_AT
            or free < 60000
            or ratio(site) <= 0.70
            or any(ratio(v) >= 0.98 for v in fills if not v["emptying"])
        ):
            action = (site, False)
            reason = "restore collection"
        else:
            reason = "monitor transfer"
    elif alerts:
        reason = "check collection warnings before starting a transfer"
    elif len(fills) > 1 and free >= 180000:
        site = max(fills, key=ratio)
        if ratio(site) >= 0.85 and all(ratio(v) < 0.98 for v in fills if v != site):
            reason = "rotate fullest landfill"
            action = (site, True)
    edit = (
        None
        if not action
        else dict(building=action[0]["id"], build=action[0]["build"], enabled=action[1])
    )
    return dict(
        landfill_pct=round(100 * used / storage, 1) if storage else None,
        landfills=[
            dict(building=v["id"], stored=v["stored"], pct=round(100 * ratio(v), 1),
                 trucks=v["vehicles"], emptying=v["emptying"])
            for v in sorted(fills, key=ratio, reverse=True)
        ],
        stored=used,
        plant_free=free,
        alerts=alerts,
        vehicles=sum(v["vehicles"] for v in sites),
        generation=waste["generation"],
        reason=reason,
        action=edit,
    )


def districts(tiles, roads, buildings, stops, parks):
    def index(p):
        return next(
            (
                i
                for i, owner, _, _, c in tiles
                if owner and all(-960 <= a - b < 960 for a, b in zip(p, c))
            ),
            None,
        )

    regions = []
    for tile, owner, _, _, center in tiles:
        if not owner:
            continue
        homes = [b[2] for b in buildings if b[6] == "Residential" and index(b[2]) == tile]
        jobs = sum(
            b[6] in ("Commercial", "Industrial", "Office") and index(b[2]) == tile for b in buildings
        )

        def near(points):
            return sum(any(dist(p, q) <= 250 for q in points) for p in homes)

        gates = []
        for seg, _, _, a, b, d, _ in roads:
            u, v = index(a), index(b)
            if None not in (u, v) and u != v and tile in (u, v):
                gates.append(dict(segment=seg, other=v if tile == u else u, density=d))
        regions.append(
            dict(
                tile=tile,
                homes=len(homes),
                work_buildings=jobs,
                bus_250m=near(stops),
                park_250m=near(parks),
                crossings=len(gates),
                busiest=sorted(gates, key=lambda a: -a["density"])[:3],
            )
        )
    return regions
