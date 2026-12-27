"""Population scenarios in native Bridge units. No saved city state."""

from math import ceil, dist, cos, sin
from fractions import Fraction
from datetime import date
from planning import is_park, clear, bus_points, survey
from review import point_gap

UTILITIES = ("power", "water", "sewage")
SCHOOLS = ("primary", "secondary")


def project(state, services, target, reserve, previous=None):
    pop = state["population"]
    if not 0 < pop <= target <= 1000000 or not 0 <= reserve <= 40:
        raise ValueError("Need residents, current population <= target <= 1000000, reserve 0-40%")
    pairs = {k: state[k + "_raw"] for k in UTILITIES}
    pairs.update({k: services[k] for k in SCHOOLS})
    if previous is not None and (
        not isinstance(previous.get("used"), dict)
        or any(type(previous["used"].get(k)) is not int or previous["used"][k] < 0 for k in pairs)
        or type(previous.get("population")) is not int
        or type(previous.get("frame")) is not int
        or previous.get("session") != state["session"]
        or previous["frame"] >= state["frame"]
        or previous["population"] <= 0
    ):
        raise ValueError("Use an earlier baseline from this session")
    baseline = dict(
        session=state["session"],
        frame=state["frame"],
        population=pop,
        used={k: u for k, (u, _) in pairs.items()},
    )
    baseline["peak"] = {}
    limits = {}
    phases = sorted({pop, target, *range((pop // 1000 + 1) * 1000, target, 1000)})
    checkpoints = (
        phases
        if len(phases) <= 5
        else [pop, *[pop + (target - pop) * n // 4 for n in (1, 2, 3)], target]
    )
    for k, (used, cap) in pairs.items():
        rate = Fraction(used, pop)
        if previous:
            rate = max(rate, Fraction(previous["used"][k], previous["population"]))
            if "peak" in previous:
                top, base = previous["peak"][k]
                if type(top) is not int or type(base) is not int or top < 0 or base <= 0:
                    raise ValueError("Invalid peak rate")
                rate = max(rate, Fraction(top, base))
        baseline["peak"][k] = [rate.numerator, rate.denominator]
        pct = 100 - reserve if k in UTILITIES else 100
        limits[k] = dict(
            capacity=cap,
            safe_population=int(cap * pct / (100 * rate)) if rate else None,
            target_need=ceil(target * rate),
            add_capacity=max(0, ceil(target * rate * 100 / pct) - cap),
        )
    return dict(
        baseline=baseline,
        target=target,
        reserve_pct=reserve,
        limits=limits,
        phases=[
            dict(
                population=n,
                over=[
                    k
                    for k, v in limits.items()
                    if v["safe_population"] is not None and n > v["safe_population"]
                ],
            )
            for n in checkpoints
        ],
    )


def exits(read, roads, buildings, blocks, preferred=()):
    # Keep the mouths of future streets open when zoning along the edge.
    nodes = {}
    for _, _, _, a, b, load, _ in roads:
        for p in (a, b):
            nodes[tuple(p)] = max(nodes.get(tuple(p), 0), load)
    lots = [(*p, w * 4, h * 4, cos(t), sin(t)) for _, _, p, w, h, t, _ in buildings]
    leads = []
    for a, density in sorted(nodes.items(), key=lambda item: item[1]):
        if density >= 70 or len(leads) >= 32:
            break
        if max(map(abs, a)) > 8544 or not any(dist(a, r[2]) <= 144 for r in blocks):
            continue
        near = [p for p in nodes if dist(a, p) < 170]
        for x, z in ((96, 0), (-96, 0), (0, 96), (0, -96)):
            b = (a[0] + x, a[1] + z)
            if any(dist(b, p) < 64 for p in near) or not clear(a, b, lots):
                continue
            hold = [r[0] for r in blocks if point_gap(r[2], a, b) <= 48]
            if hold:
                leads.append(dict(start=a, end=b, hold=hold))
                break
    if not leads:
        return []
    points = read("survey", *(v for row in leads for v in row["end"]))["points"]
    chosen = []
    ranked = sorted(
        zip(leads, points, strict=True), key=lambda item: list(item[0]["start"]) not in preferred
    )
    for row, p in ranked:
        if p[2] and all(dist(row["start"], q["start"]) >= 160 for q in chosen):
            chosen.append(row)
            if len(chosen) == 3:
                break
    return chosen


def runway(baseline, previous, day, garbage):
    stored, capacity = garbage[:2]
    baseline.update(day=day, stock=stored, storage_capacity=capacity)
    days = None
    out = dict(stored=stored, capacity=capacity, piles=garbage[2])
    if capacity and stored >= capacity:
        days = 0
    elif previous and previous.get("storage_capacity") == capacity and capacity > 0:
        interval = (date.fromisoformat(day) - date.fromisoformat(previous["day"])).days
        delta = stored - previous["stock"]
        if interval >= 7 and delta > 0:
            days = (capacity - stored) * interval // delta
    out["estimated_days_left"] = days
    return out


def plan(read, target, reserve, previous):
    snap = read("summary")
    s = snap["state"]
    if not s["paused"] or s["forced"]:
        raise ValueError("Pause normally before long-range planning")
    svc = read("services")
    result = project(s, svc, target, reserve, previous)
    stops = bus_points(snap["transit"]["lines"])
    parks = [a[2] for a in svc["facilities"] if is_park(a[1]) and "Active" in a[4].split(", ")]
    density = {a[0]: a[5] for a in snap["traffic"]["segments"]}
    free = [a for a in read("blocks")["blocks"] if a[4]]
    buildings = read("footprints")["buildings"]
    industry = [
        a[2]
        for a in buildings
        if a[6] == "Industrial"
        or a[1]
        in ("Coal Power Plant", "Oil Power Plant", "Landfill Site", "Combustion Plant", "Water Outlet")
    ]
    leads = exits(read, snap["traffic"]["segments"], buildings, free, (previous or {}).get("starts", []))
    result["baseline"]["starts"] = [list(row["start"]) for row in leads]
    held = {i for lead in leads for i in lead["hold"]}
    blocks = [
        a
        for a in free
        if a[0] not in held
        and len(a[4]) >= 16
        and density.get(a[1], 100) < 70
        and all(dist(a[2], q) >= 110 for q in industry)
    ]

    def gap(p, points):
        return min((dist(p, q) for q in points), default=100000)

    blocks.sort(key=lambda a: (gap(a[2], stops) > 250, -len(a[4]), density[a[1]], a[0]))
    sites = []
    for block, road, p, _, mask in survey(read, blocks[:128], 2):
        sites.append(
            dict(
                block=block,
                segment=road,
                point=p,
                cells=len(mask) // 2,
                bus=gap(p, stops) <= 250,
                park=gap(p, parks) <= 250,
                density=density[road],
            )
        )
    keep = []
    preferred = (previous or {}).get("civic", [])
    for row in sorted(sites, key=lambda a: (a["point"] not in preferred, -a["cells"])):
        if not row["park"] and gap(row["point"], [v["point"] for v in keep]) > 350:
            keep.append(row)
            if len(keep) == 3:
                break
    result["baseline"]["civic"] = [row["point"] for row in keep]
    result.update(
        exits=leads,
        exclude=sorted(held | {row["block"] for row in keep}),
        hold_for_civic=keep,
        infill=sorted(
            [a for a in sites if a not in keep],
            key=lambda a: (not a["bus"], not a["park"], a["density"], -a["cells"]),
        )[:4],
        demand_rcw=s["demand_rcw"],
        workers=svc["workers"],
        landfill=runway(result["baseline"], previous, s["date"], svc["garbage"]),
        flow=s["traffic_flow"],
    )
    end = read("state")
    if not end["paused"] or end["frame"] != s["frame"]:
        raise ValueError("Frame changed during planning")
    return result
