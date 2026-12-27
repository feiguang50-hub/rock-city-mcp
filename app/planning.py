"""Spatial planning from Bridge 4.5 rows. All distances in metres."""

from bisect import bisect_left
from collections import Counter
from heapq import nlargest, nsmallest
from math import ceil, cos, dist, inf, sin
from statistics import mean


def chunks(rows, size):
    for i in range(0, len(rows), size):
        yield rows[i : i + size]


def check_box(box):
    if box is not None:
        x, z, east, north = box
        if not (-8640 <= x < east <= 8640 and -8640 <= z < north <= 8640):
            raise ValueError("Use [minX,minZ,maxX,maxZ] within ±8640")


def inside(point, box):
    return box is None or box[0] <= point[0] <= box[2] and box[1] <= point[1] <= box[3]


def survey(read, rows, column):
    for group in chunks(rows, 32):
        points = read("survey", *(f"{x:.2f}" for row in group for x in row[column]))["points"]
        for row, sample in zip(group, points, strict=True):
            if all(sample[2:6]) and sample[6] == 0:
                yield row


def warning_counts(rows):
    """Bridge flags can combine several problems on one building."""
    counts = Counter()
    for row in rows:
        flags = dict.fromkeys(p for field in row[4:] for p in field.split(", ") if p != "None")
        counts.update(flags.keys())
    return counts


def health(snapshot, services):
    counts = warning_counts(snapshot["warnings"])
    status = {
        k: snapshot[k]
        for k in (
            "city",
            "frame",
            "date",
            "population",
            "paused",
            "forced",
            "run_status",
            "traffic_flow",
            "cash_cents",
            "delta_cents",
            "demand_rcw",
        )
    }
    civic = {
        k: services[k]
        for k in ("crime", "happiness", "workers", "garbage", "primary", "secondary", "sick")
    }
    loads = {}
    for k in ("water_raw", "power_raw", "sewage_raw", "primary", "secondary"):
        used, cap = (snapshot if k in snapshot else civic)[k]
        loads[k] = dict(
            used=used,
            capacity=cap,
            spare=cap - used,
            percent=round(100 * used / cap, 1) if cap else None,
        )
    lines = [
        {k: line.get(k) for k in ("number", "type", "vehicles", "residents", "bus_failed")}
        for line in snapshot["lines"]
    ]
    return dict(
        state=status,
        civic=civic,
        loads=loads,
        problems=dict(counts.most_common(20)),
        affected=len(snapshot["warnings"]),
        examples=snapshot["warnings"][:6],
        transit=lines[:32],
        line_count=len(lines),
        busiest=snapshot["busiest"][:5],
    )


def _nearest(stops):
    """Index larger stop sets on their widest axis. The axis gap bounds full distance."""
    if not stops:
        return lambda point: None
    if len(stops) <= 24:
        return lambda point: min(dist(point, stop) for stop in stops)

    axis = max((0, 1), key=lambda k: max(s[k] for s in stops) - min(s[k] for s in stops))
    ordered = sorted(stops, key=lambda s: s[axis])
    coords = [s[axis] for s in ordered]

    def nearest(point):
        x = point[axis]
        i = bisect_left(coords, x)
        best = float("inf")
        for j in range(i, len(coords)):
            if coords[j] - x >= best:
                break
            best = min(best, dist(point, ordered[j]))
        for j in range(i - 1, -1, -1):
            if x - coords[j] >= best:
                break
            best = min(best, dist(point, ordered[j]))
        return best

    return nearest


def _home_distances(buildings, stops, box):
    nearest = _nearest(stops)
    return [
        (nearest(b[2]), b[0], b[2])
        for b in buildings
        if b[6] == "Residential" and inside(b[2], box)
    ]


def _coverage(rows, radius, destinations):
    distances = [d for d, _, _ in rows if d is not None and d != inf]
    count = sum(d <= radius for d in distances)
    outside = (row for row in rows if row[0] is None or row[0] > radius)
    gaps = [
        dict(building=i, point=p, metres=round(d, 1) if d is not None and d != inf else None)
        for d, i, p in nlargest(8, outside, key=lambda r: (inf if r[0] is None else r[0], r[1]))
    ]
    return dict(
        homes=len(rows),
        covered=count,
        percent=round(100 * count / len(rows), 1) if rows else None,
        mean_m=round(mean(distances), 1) if distances else None,
        farthest_m=round(max(distances), 1) if distances else None,
        gaps=gaps,
        radius=radius,
        destinations=destinations,
    )


def coverage(buildings, stops, radius, box):
    check_box(box)
    if not 10 <= radius <= 2000:
        raise ValueError("Use a 10-2000 m service radius")
    return _coverage(_home_distances(buildings, stops, box), radius, len(stops))


def is_park(name):
    """Match park names, including dog-park-fence, without counting parking lots."""
    return "park" in name.lower().replace("-", " ").replace("_", " ").split()


def bus_points(lines):
    return [p for line in lines if line["type"] == "Bus" for p in line["stops"]]


def _curbs(read, routes, tolerance, roads=None):
    if roads is None:
        roads = read("roads")["segments"]
    mids = [
        (i, ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))
        for i, _, _, a, b, *_ in roads
    ]
    nearby = {}
    for points in routes:
        for point in points:
            key = tuple(point)
            if key not in nearby:
                closest = nsmallest(16, ((dist(point, mid), i) for i, mid in mids))
                nearby[key] = {i for d, i in closest if d <= tolerance + 50}
    pools = [set().union(*(nearby[tuple(p)] for p in points)) for points in routes]
    choices = [
        c
        for group in chunks(sorted(set.union(*pools)), 64)
        for c in read("busstops", *group)["candidates"]
    ]
    # A second route must never change which curbs are available to the first.
    return [[c for c in choices if c[0] in pool] for pool in pools]


def _snap(points, choices, tolerance):
    proposed, snapped, used = [], [], set()
    for j, p in enumerate(points):
        u, v = points[j - 1], points[(j + 1) % len(points)]

        def rank(candidate, point=p, previous=u, following=v):
            _, (x, z), q = candidate
            cross = (x - q[0]) * (following[1] - previous[1]) - (z - q[1]) * (
                following[0] - previous[0]
            )
            return dist(point, q) + (55 if cross > 0 else 0)

        valid = [
            c
            for c in choices
            if dist(p, c[2]) <= tolerance and all(dist(c[2], q) >= 8 for q in used)
        ]
        if not valid:
            raise ValueError(
                f"No distinct curb near waypoint {j + 1}. Move it or increase tolerance."
            )
        i, curb, q = min(valid, key=rank)
        proposed.append(dict(segment=i, curb=curb))
        snapped.append(q)
        used.add(tuple(q))
    return dict(stops=proposed, snapped=snapped)


def _project(plan, baseline, radius, existing):
    nearest = _nearest(plan["snapped"])
    rows = [(min(d, nearest(p)) if d is not None else nearest(p), i, p) for d, i, p in baseline]
    plan["projected"] = _coverage(rows, radius, existing + len(plan["snapped"]))
    return {i for d, i, _ in rows if d <= radius}


def street_frame(read, metric):
    if metric == "direct":
        return None
    if metric != "street":
        raise ValueError("Choose direct or street")
    start = read("state")
    if not start["paused"]:
        raise ValueError("Street comparisons require a paused city")
    return start["frame"]


def verify_frame(read, frame):
    end = read("state")
    if not end["paused"] or end["frame"] != frame:
        raise ValueError("Simulation changed during street capture. Inspect and retry while paused.")
    return end


def street_network(read, rows):
    from access import Streets, live_edges

    details = {
        v[0]: v for chunk in chunks(rows, 64)
        for v in read("roadinfo", *(r[0] for r in chunk))["roads"]
    }
    return Streets(live_edges(rows, details)), details


def _street_projections(plans, buildings, lines, box, radius, network, densities, destination):
    """Reuse the graph and building projections for every proposed loop."""
    from access import destination_reach, loop_lengths

    stops = [
        (line["number"], network.attach(p))
        for line in lines if line["type"] == "Bus" for p in line["stops"]
    ]
    nearest = network.distances([link for _, link in stops])
    homes = [
        (b[0], b[2], network.attach(b[2]))
        for b in buildings if b[6] == "Residential" and inside(b[2], box)
    ]
    baseline = [(nearest(link), i, point) for i, point, link in homes]
    before = _coverage(baseline, radius, len(stops))
    plans[0].update(
        metric="street", before=before,
        unattached_homes=sum(link is None for _, _, link in homes),
        unattached_stops=sum(link is None for _, link in stops),
    )
    covered = []
    for plan in plans:
        proposed = [
            network.attach(p, segment=stop["segment"])
            for p, stop in zip(plan["snapped"], plan["stops"], strict=True)
        ]
        if None in proposed:
            raise ValueError("A snapped stop is off its street. Move the waypoint and recheck.")
        reach = network.distances(proposed)
        added = [reach(link) for _, _, link in homes]
        rows = [(min(d, new), i, p) for (d, i, p), new in zip(baseline, added, strict=True)]
        total = _coverage(rows, radius, len(stops) + len(proposed))
        plan.update(
            projected=total,
            streets=loop_lengths(network, proposed, plan["snapped"]),
            line_homes=sum(d <= radius for d in added),
            newly_covered=total["covered"] - before["covered"],
            transfer_lines_120m=sorted({n for n, stop in stops if reach(stop) <= 120}),
            stop_density=[densities[s["segment"]] for s in plan["stops"]],
        )
        if destination is not None:
            plan["destination"] = destination_reach(
                network, [link for _, _, link in homes], proposed, plan["streets"], destination, radius
            )
        covered.append({i for d, i, _ in rows if d <= radius})
    return covered


def bus_plan(read, points, tolerance, box, radius, compare_points=None, metric="direct", destination=None):
    check_box(box)
    if destination is not None and metric != "street":
        raise ValueError("Destination access requires metric=street")
    if not 10 <= radius <= 2000:
        raise ValueError("Use a 10-2000 m service radius")
    routes = [points] if compare_points is None else [points, compare_points]
    for route in routes:
        if (
            not 3 <= len(route) <= 24
            or len(set(map(tuple, route))) != len(route)
            or not 20 <= tolerance <= 300
        ):
            raise ValueError(
                "Use 3-24 distinct loop points without repeated end, tolerance 20-300 m"
            )
    frame = street_frame(read, metric)
    roads = read("roads")["segments"]
    if metric == "street":
        network, _ = street_network(read, roads)
        roads = [r for r in roads if r[0] in network.ends]
    pools = _curbs(read, routes, tolerance, roads)
    primary = _snap(points, pools[0], tolerance)
    if compare_points is not None:
        try:
            other = _snap(compare_points, pools[1], tolerance)
        except ValueError as exc:
            raise ValueError(f"Comparison route: {exc}") from exc

    homes = read("footprints")["buildings"]
    lines = read("lines")["lines"]
    plans = [primary] if compare_points is None else [primary, other]
    if metric == "street":
        verify_frame(read, frame)
        primary["frame"] = frame
        results = _street_projections(
            plans, homes, lines, box, radius, network, {r[0]: r[5] for r in roads}, destination
        )
    else:
        current = bus_points(lines)
        baseline = _home_distances(homes, current, box)
        primary["before"] = _coverage(baseline, radius, len(current))
        results = [_project(plan, baseline, radius, len(current)) for plan in plans]
    if compare_points is not None:
        first, second = results
        primary["comparison"] = other
        lost, gained = first - second, second - first
        primary["difference"] = {
            "net_change": len(gained) - len(lost),
            "primary_only": len(lost),
            "comparison_only": len(gained),
            "primary_only_examples": nsmallest(8, lost),
            "comparison_only_examples": nsmallest(8, gained),
        }
    primary["next"] = (
        "Inspect detours and null legs before comparing coverage. Legs start at stop 1 and close "
        "the loop. Undirected estimates omit footpaths, highways, turn rules and vehicle routing. "
        "Check city_bus_status and preview before building."
        if metric == "street" else
        "Compare home coverage at equal radii. Check city_bus_status before recommending a line."
    )
    return primary


def sites(read, asset, point, radius):
    if not 20 <= radius <= 2000:
        raise ValueError("Use 20-2000 m")
    entry = next((a for a in read("services")["catalog"] if a[0] == asset and a[7]), None)
    if entry is None:
        raise ValueError("Unknown or locked asset. Check city_services.")
    roads = sorted(
        (min(dist(point, a), dist(point, b)), i) for i, _, _, a, b, *_ in read("roads")["segments"]
    )
    ids = [i for d, i in roads if d <= radius + 200][:192]
    rows = [
        r
        for group in chunks(ids, 48)
        for r in read("sites", asset, *group)["sites"]
        if dist(point, r[3]) <= radius
    ]
    nearest = sorted(rows, key=lambda r: dist(point, r[3]))[:96]
    result = [
        dict(asset=asset, block=b, offset=o, segment=k, point=p, metres=round(dist(point, p), 1))
        for b, o, k, p, _ in survey(read, nearest, 3)
    ]
    return dict(
        asset_name=entry[1],
        cost_cents=entry[5],
        surveyed=len(nearest),
        candidates=result[:8],
        next="Compare candidate sites. Placement requires a separate quote in an edit mode.",
    )


def plots(read, box, zone, cells, exclude=None):
    held = set(exclude or ())
    check_box(box)
    if not 1 <= cells <= 512:
        raise ValueError("Use 1-512 cells")
    center = ((box[0] + box[2]) / 2, (box[1] + box[3]) / 2)
    rows = sorted(
        (r for r in read("blocks")["blocks"] if r[0] not in held and inside(r[2], box) and r[4]),
        key=lambda r: dist(center, r[2]),
    )[:128]
    items, total = [], 0
    for i, _, p, b, m in survey(read, rows, 2):
        n = len(m) // 2
        if total + n <= cells:
            items.append(dict(block=i, build=b, mask=m, zone=zone))
            total += n
        if total == cells or len(items) == 16:
            break
    return dict(
        items=items,
        cells=total,
        next="Only in play mode, preflight with city_zone_batch(apply=false).",
    )


def cross(a, b, p):
    return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])


def gap(a, b, p):
    x, z = b[0] - a[0], b[1] - a[1]
    t = max(0, min(1, ((p[0] - a[0]) * x + (p[1] - a[1]) * z) / (x * x + z * z)))
    return dist(p, (a[0] + t * x, a[1] + t * z))


def _intersects(a, b, c, d):
    return cross(a, b, c) * cross(a, b, d) < 0 and cross(c, d, a) * cross(c, d, b) < 0


def check_segments(items):
    """Reject overlapping straight legs within a proposed batch before requesting a ticket."""

    legs = []
    warnings = []
    for j, item in enumerate(items, 1):
        a, b = item.start, item.end
        if not b or item.control is not None:
            if len(items) > 1:
                warnings.append(f"Item {j}: curve or building requires separate clearance checks.")
            continue
        if dist(a, b) < 16 or dist(a, b) > 320:
            raise ValueError(f"Item {j}: length must be 16-320m")
        family = item.kind if item.kind in ("pipe", "power") else "road"
        width = {"avenue": 16, "pipe": 1, "power": 1, "ramp": 4}.get(item.kind, 8)
        for i, c, d, k, w in legs:
            if k != family:
                continue
            joins = [
                (p, q, r, s)
                for p, q in ((a, b), (b, a))
                for r, s in ((c, d), (d, c))
                if dist(p, r) <= 1
            ]
            problem = None
            if joins:
                p, q, r, s = joins[0]
                dot = sum((u - v) * (x - y) for u, v, x, y in zip(q, p, s, r)) / (
                    dist(p, q) * dist(r, s)
                )
                if len(joins) > 1 or dot > 0.9999:
                    problem = "duplicate or backtracking"
                elif dot > 0.866:
                    warnings.append(f"Items {i} and {j}: acute junction. Check spacing.")
            elif _intersects(a, b, c, d):
                problem = "crossing without a shared endpoint"
            elif min(gap(a, b, c), gap(a, b, d), gap(c, d, a), gap(c, d, b)) < w + width - 0.05:
                problem = "overlapping corridors or missing junction"
            if problem:
                raise ValueError(
                    f"Items {i} and {j}: {problem}. Split at a common node or reroute."
                )
        legs.append((j, a, b, family, width))
    return warnings


def chain(points, kind):
    if not 2 <= len(points) <= 17:
        raise ValueError("Use 2-17 vertices")
    items = []
    for p, q in zip(points, points[1:]):
        if not 16 <= dist(p, q) <= 320:
            raise ValueError(f"Edge {len(items) + 1} outside 16-320m. Split or move the vertices.")
        items.append(dict(kind=kind, start=p, end=q))
    return items


def greenways(read, center, radius):
    stops = bus_points(read("lines")["lines"])
    anchors = [
        (f[1], f[2]) for f in read("services")["facilities"] if "School" in f[1] or is_park(f[1])
    ]
    candidates = []
    for r in read("roads")["segments"]:
        mid = [(a + b) / 2 for a, b in zip(r[3], r[4])]
        if r[5] < 65 and dist(center, mid) <= radius and all(dist(mid, p) > 24 for p in stops):
            candidates.append((dist(center, mid), r, mid))
    sample = sorted(candidates)[:256]
    basic = {
        r[0]
        for group in chunks(sample, 64)
        for r in read("roadinfo", *(e[1][0] for e in group))["roads"]
        if r[1] == "Basic Road"
    }
    pending = {r[0]: (r, mid) for _, r, mid in sample if r[0] in basic and dist(r[3], r[4]) >= 16}
    groups = []
    while pending:
        seed = next(iter(pending))
        row, mid = pending.pop(seed)
        chain = [(row, mid)]
        for side in (1, 2):
            current = row
            while len(chain) < 16:
                u = current[side]
                p, q = current[side + 2], current[5 - side]

                def fit(r):
                    other = r[4] if r[1] == u else r[3]
                    return sum((a - b) * (c - a) for a, b, c in zip(p, q, other)) / (
                        dist(p, q) * dist(p, other)
                    )

                nearby = [(fit(r), i) for i, (r, m) in pending.items() if u in r[1:3]]
                if not nearby:
                    break
                score, i = max(nearby)
                if score < 0.90:
                    break
                current, m = pending.pop(i)
                chain.append((current, m))
                side = 2 if current[1] == u else 1
        if len(chain) < 2:
            continue
        landmarks = [name for name, p in anchors if min(dist(p, m) for r, m in chain) < 140]
        groups.append(
            dict(
                segments=[r[0] for r, m in chain],
                metres=round(sum(r[6] for r, m in chain)),
                peak=max(r[5] for r, m in chain),
                nearby=landmarks[:6],
                point=mid,
            )
        )
    return sorted(groups, key=lambda g: -(g["metres"] + 120 * len(g["nearby"])))[:6]


def corridors(read, box, threshold):
    check_box(box)
    if not 0 <= threshold <= 100:
        raise ValueError("Use density 0-100")
    edges = [
        r
        for r in read("roads")["segments"]
        if r[5] >= threshold and inside([(x + y) / 2 for x, y in zip(r[3], r[4])], box)
    ]
    busiest = sorted(edges, key=lambda r: -r[5])[:128]
    names = {
        r[0]: r[1]
        for group in chunks(busiest, 64)
        for r in read("roadinfo", *(v[0] for v in group))["roads"]
    }
    pending = {r[0]: r for r in busiest}
    groups = []
    while pending:
        i = next(iter(pending))
        queue, rows = [pending.pop(i)], []
        while queue:
            r = queue.pop()
            rows.append(r)
            for k, v in list(pending.items()):
                if set(r[1:3]).intersection(v[1:3]):
                    queue.append(pending.pop(k))
        groups.append(
            dict(
                segments=[r[0] for r in rows[:16]],
                size=len(rows),
                road_types=dict(Counter(names[r[0]] for r in rows)),
                metres=round(sum(r[6] for r in rows)),
                peak=max(r[5] for r in rows),
                point=rows[0][3],
                basic=[r[0] for r in rows if names[r[0]] == "Basic Road"][:16],
            )
        )
    return dict(
        matches=len(edges),
        sampled=len(busiest),
        corridors=sorted(groups, key=lambda g: -g["metres"])[:10],
    )


def clear(a, b, lots):
    return _blocker(a, b, lots) is None


def _blocker(a, b, lots, cap_start=False, cap_end=False):
    # Separating axes for an 8m half-width street and oriented building rectangles.
    length = dist(a, b)
    ux, uz = (b[0] - a[0]) / length, (b[1] - a[1]) / length
    half = length / 2 + 4 * (cap_start + cap_end)
    offset = 4 * (cap_end - cap_start)
    x, z = (a[0] + b[0]) / 2 + offset * ux, (a[1] + b[1]) / 2 + offset * uz
    for lot in lots:
        X, Z, w, h, c, s = lot[:6]
        i, j = X - x, Z - z
        if abs(i) > half + w + h + 8 or abs(j) > half + w + h + 8:
            continue
        m, n = abs(c * ux + s * uz), abs(c * uz - s * ux)
        if (
            abs(i * ux + j * uz) < half + m * w + n * h
            and abs(i * uz - j * ux) < 8 + n * w + m * h
            and abs(i * c + j * s) < w + m * half + n * 8
            and abs(i * s - j * c) < h + n * half + m * 8
        ):
            return lot
    return None


def _corner(a, b, u, v):
    """Meet two dead ends by extending each outgoing heading to a single bend."""
    cross = u[0] * v[1] - u[1] * v[0]
    if abs(cross) < 0.1:
        return None
    dx, dz = b[0] - a[0], b[1] - a[1]
    t = (dx * v[1] - dz * v[0]) / cross
    s = (dx * u[1] - dz * u[0]) / cross
    if t <= 0 or s <= 0:
        return None
    m = [round(a[k] + t * u[k], 1) for k in (0, 1)]
    lengths = dist(a, m), dist(b, m)
    # Leave room at the new junction. Reject turns tighter than a right angle.
    if min(lengths) < 24 or sum(lengths) > 320 or sum(x * x for x in lengths) > dist(a, b) ** 2 + 0.01:
        return None
    return m


def _waste_reach(network, sites, buildings, proposals, links):
    """For a single new link, a shortest path can use it at most once."""
    active = [s for s in sites if s["active"] and not s["emptying"] and s["stored"] < s["capacity"]]
    targets = [network.attach(s["xz"]) for s in active]
    nearest = network.distances(targets)
    zones = {"Residential", "Commercial", "Industrial", "Office"}
    points = [(b[6], network.attach(b[2])) for b in buildings if b[6] in zones]
    served = [(use, link, nearest(link)) for use, link in points if link is not None]
    for proposal in proposals:
        i, j = proposal["nodes"]
        a, b = links[i], links[j]
        from_a, from_b = network.distances([a]), network.distances([b])
        first, last = nearest(a), nearest(b)
        length = sum(dist(item["start"], item["end"]) for item in proposal["items"])
        gains = []
        for use, link, current in served:
            improved = length + min(from_a(link) + last, from_b(link) + first)
            if current < inf and current - improved >= 1:
                gains.append((use, current - improved))
        proposal["waste"] = dict(
            closer=len(gains), by_zone=dict(Counter(use for use, _ in gains)),
            at_least_250m=sum(gain >= 250 for _, gain in gains),
        )
    return dict(
        facilities=len(active) - targets.count(None), unattached_facilities=targets.count(None),
        buildings=len(points), unattached_buildings=len(points) - len(served),
        unreachable=sum(d == inf for _, _, d in served),
        method="At least 1 m closer to an active non-full site accepting waste. Fixed street "
        "attachments, each proposal separately. Does not predict truck assignments or pickups.",
    )


def inspect_chain(read, items):
    """Find an unambiguous sequence of straight, node-connected pieces on each leg."""
    from atlas import path

    frame = street_frame(read, "street")
    kind = items[0]["kind"]
    expected = {
        "road": "Basic Road", "trees": "Basic Road Decoration Trees", "avenue": "Medium Road",
        "ramp": "HighwayRamp", "oneway": "Oneway Road", "pipe": "Water Pipe", "power": "Power Line",
    }[kind]
    utilities = read("utilities")["links"]
    if kind in ("pipe", "power"):
        rows = [[key, i, j, p, q] for key, name, i, j, p, q, *_ in utilities if name == expected]
    else:
        rows = read("roads")["segments"]
    details = {}
    node = None
    segments, vertices = [], []
    for ordinal, item in enumerate(items, 1):
        a, b = item["start"], item["end"]
        candidates = [r for r in rows if gap(a, b, r[3]) <= 1 and gap(a, b, r[4]) <= 1]
        if kind not in ("pipe", "power"):
            for batch in chunks(candidates, 64):
                for info in read("roadinfo", *(r[0] for r in batch))["roads"]:
                    details[info[0]] = info
            candidates = [
                r for r in candidates if r[0] in details and details[r[0]][1] == expected
                and all(gap(a, b, p) <= 1 for p in path({"details": details}, r))
            ]
        current = a
        while dist(current, b) > 1:
            matches = [
                (key, start, end, q)
                for key, i, j, u, v, *_ in candidates
                for start, end, p, q in ((i, j, u, v), (j, i, v, u))
                if (node is None or start == node) and dist(current, p) <= 1
                and dist(q, b) < dist(current, b) and key not in segments
            ]
            if len(matches) != 1:
                verify_frame(read, frame)
                return dict(
                    frame=frame, connected=False, segments=segments, stopped_at=current,
                    leg=ordinal, matches=len(matches),
                    next="Missing or ambiguous continuation. Inspect existing pieces before editing.",
                )
            key, start, node, current = matches[0]
            if not vertices:
                vertices.append(start)
            vertices.append(node)
            segments.append(key)
    verify_frame(read, frame)
    return dict(
        frame=frame, connected=True, asset=expected, segments=segments, nodes=vertices,
        power_crossings=_wires(items, utilities),
        method="Physical links within 1 m. Does not verify direction, operation or vehicle paths.",
    )


def _wires(items, utilities):
    return sorted({
        r[0] for r in utilities if r[1] == "Power Line"
        and any(_intersects(item["start"], item["end"], r[4], r[5]) for item in items)
    })


def _survey_links(read, proposals):
    from metro import land

    utilities = read("utilities")["links"]
    traces = []
    for proposal in proposals:
        points = [proposal["items"][0]["start"]]
        for item in proposal["items"]:
            a, b = item["start"], item["end"]
            n = ceil(dist(a, b) / 16)
            points.extend([[x + (y - x) * k / n for x, y in zip(a, b)] for k in range(1, n + 1)])
        traces.append(points)
        proposal["power_crossings"] = _wires(proposal["items"], utilities)
    survey = iter(land(read, [p for trace in traces for p in trace]))
    for proposal, trace in zip(proposals, traces):
        samples = [next(survey) for _ in trace]
        grade = max(
            abs(b[1] - a[1]) / dist(a[0], b[0]) for a, b in zip(samples, samples[1:])
        )
        proposal["terrain"] = dict(
            samples=len(samples), max_grade_pct=round(grade * 100, 1),
            wet=sum(s[2] > 0 for s in samples), unowned=sum(not s[3] for s in samples),
        )


def shortcuts(read, center, radius, waste=False):
    from access import Link
    from atlas import path

    if not 80 <= radius <= 800:
        raise ValueError("Use 80-800 m")
    frame = street_frame(read, "street")
    roads = read("roads")["segments"]
    network, details = street_network(read, roads)
    buildings = read("footprints")["buildings"]
    sites = read("waste")["sites"] if waste else []
    pos, links, headings = {}, {}, {}
    corridors = []
    for row in roads:
        key, i, j, a, b = row[:5]
        if key in network.ends:
            pos[i], pos[j] = a, b
            links[i] = Link(key, 0, 0)
            links[j] = Link(key, network.ends[key][2], 0)
            for node, direction in zip((i, j), details[key][3:5]):
                headings[node] = [-x for x in direction]
        if dist(center, a) > radius + dist(a, b) + 180:
            continue
        line = path({"details": details}, row)
        corridors.extend((i, j, p, q) for p, q in zip(line, line[1:]) if p != q)

    # Retain building IDs for diagnosis. A new bend has free end caps on both
    # quoted legs, unlike endpoints already occupied by existing road nodes.
    lots = [
        (*p, w * 4, h * 4, cos(t), sin(t), key)
        for key, _, p, w, h, t, _ in buildings
        if dist(center, p) <= radius + 180 + (w + h) * 4
    ]

    def obstacle(a, b, start, end):
        w = _blocker(a, b, lots, start is None, end is None)
        if w is not None:
            return dict(building=w[-1])
        for i, j, p, q in corridors:
            if start in (i, j) or end in (i, j):
                continue
            if _intersects(a, b, p, q) or min(
                gap(a, b, p), gap(a, b, q), gap(p, q, a), gap(p, q, b)
            ) < 15.95:
                return dict(road_nodes=[i, j])
        return None

    nodes = nsmallest(80, (i for i in pos if dist(pos[i], center) <= radius),
                      key=lambda i: (dist(pos[i], center), i))
    suggestions, blocked = [], []
    for k, i in enumerate(nodes):
        shortest = network.distances([links[i]])
        a = pos[i]
        for j in nodes[k + 1:]:
            b = pos[j]
            length = dist(a, b)
            if not 16 <= length <= 320 or any(v == j for v, _, _ in network.adjacent[i]):
                continue
            current = shortest(links[j])
            if current == inf or current - length < 95:
                continue
            issue = obstacle(a, b, i, j)
            if not issue:
                suggestions.append(dict(
                    nodes=[i, j], saved_m=round(current - length), existing_m=round(current),
                    proposed_m=round(length), items=chain([a, b], "road"),
                ))
                continue
            blocked.append(dict(start=a, end=b, existing_m=round(current),
                                direct_m=round(length), **issue))
            if len(network.adjacent[i]) != 1 or len(network.adjacent[j]) != 1:
                continue
            m = _corner(a, b, headings[i], headings[j])
            if m is None:
                continue
            new_length = dist(a, m) + dist(m, b)
            if current - new_length < 95 or obstacle(a, m, i, None) or obstacle(m, b, None, j):
                continue
            suggestions.append(dict(
                nodes=[i, j], saved_m=round(current - new_length), existing_m=round(current),
                proposed_m=round(new_length), items=chain([a, m, b], "trees"),
            ))
    report = dict(
        frame=frame, nodes_sampled=len(nodes), blocked_count=len(blocked),
        blocked=sorted(blocked, key=lambda r: dist(center, r["start"]) + dist(center, r["end"]))[:3],
        suggestions=nlargest(6, suggestions, key=lambda r: r["saved_m"]),
        next="Undirected street estimates, excluding highways. Blocked straight links show one "
        "obstacle. Check crossings and traffic. Terrain is sampled, not a clearance guarantee. "
        "Preview the full proposal. Verify every new segment and overhead line after construction.",
    )
    if report["suggestions"]:
        _survey_links(read, report["suggestions"])
    verify_frame(read, frame)
    if waste:
        report["waste"] = _waste_reach(network, sites, buildings, report["suggestions"], links)
    return report
