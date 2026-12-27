"""In-process decision summaries. No durable state, construction or ticket creation."""

from collections import Counter, defaultdict
from math import ceil, dist, floor
from statistics import mean
from planning import is_park, bus_points, chunks, survey, warning_counts
from access import Streets, live_edges

TREES = "Basic Road Decoration Trees"
FOUR = "Small 4 Lane Road"
BASIC = "Basic Road"
BAD = {
    "Untouchable",
    "Original",
    "Collapsed",
    "CustomName",
    "Flooded",
    "Blocked",
    "StopLeft",
    "StopRight",
    "StopAll",
}


def midpoint(row):
    return tuple((a + b) / 2 for a, b in zip(row[3], row[4]))


def point_gap(p, a, b):
    dx, dz = b[0] - a[0], b[1] - a[1]
    t = max(0, min(1, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dz) / max(1, dx * dx + dz * dz)))
    return dist(p, (a[0] + t * dx, a[1] + t * dz))


def sample(state, rows):
    # Include node IDs and geometry so a recycled segment ID cannot inherit a history.
    return (
        state["frame"],
        state["traffic_flow"],
        {(i, u, v, tuple(p), tuple(q)): d for i, u, v, p, q, d, _ in rows},
    )


def groups(edges, straight):
    by_node = defaultdict(list)
    for r in edges:
        for n in r[1:3]:
            by_node[n].append(r)
    remaining = {r[0]: r for r in edges}
    while remaining:
        seed = remaining.pop(next(iter(remaining)))
        chain = [seed]
        for side in (1, 2):
            current = seed
            node = current[side]
            while len(chain) < 16:
                a, b = (current[3], current[4]) if current[2] == node else (current[4], current[3])
                choices = []
                for r in by_node[node]:
                    if r[0] not in remaining:
                        continue
                    c = r[4] if r[1] == node else r[3]
                    cosine = sum((y - x) * (z - y) for x, y, z in zip(a, b, c)) / max(
                        1, dist(a, b) * dist(b, c)
                    )
                    if cosine >= straight:
                        choices.append((cosine, r[0]))
                if not choices:
                    break
                current = remaining.pop(max(choices)[1])
                node = current[2] if current[1] == node else current[1]
                chain.insert(0 if side == 1 else len(chain), current)
        yield chain


def supports_motion(state):
    return (state.get("version"), state.get("revision")) == (4, 7)


def collect(snap, history, observations):
    """Keep road identity with each vehicle sample, including reused segment IDs."""
    frame = snap["state"]["frame"]
    rows = snap["traffic"]["segments"]
    record = sample(snap["state"], rows)
    history.append(record)
    if "motion" in snap:
        counts = snap["motion"]
        index = {r[0]: r[1:] for r in counts["rows"]}
        observations[frame] = (
            counts["observed"], counts["unmatched"],
            {key: index.get(key[0], (0, 0, 0, 0, 0)) for key in record[2]},
        )


def motion_stats(rows, details, lines, observations, watched):
    """A repeated cluster of stationary vehicles suggests a queue, not its cause."""
    totals = sum(n for n, _, _ in observations.values())
    unmatched = sum(missing for _, missing, _ in observations.values())
    stop_points = [
        (line["number"], j, point)
        for line in lines if line["type"] == "Bus"
        for j, point in enumerate(line["stops"], 1)
    ]
    ranked = []
    for row in rows:
        i, u, v, p, q = row[:5]
        key = i, u, v, tuple(p), tuple(q)
        data = [frame.get(key) for _, _, frame in observations.values()]
        if None in data:
            continue
        # Only count a cluster if at least three non-bus vehicles are still.
        clusters = sum(still >= 3 for _, still, _, _, _ in data)
        if not clusters and i not in watched:
            continue
        entry = dict(
            segment=i,
            peak_still=max(still for _, still, _, _, _ in data),
            peak_blocked=max(blocked for _, _, blocked, _, _ in data),
            cluster_frames=clusters,
            bus_frames=sum(buses > 0 for _, _, _, buses, _ in data),
            dwell_frames=sum(dwell > 0 for _, _, _, _, dwell in data),
            both_frames=sum(still >= 3 and dwell > 0 for _, still, _, _, dwell in data),
        )
        info = details.get(i)
        if info and {"StopLeft", "StopRight", "StopAll"} & set(info[2].split(", ")):
            matches = [[n, j] for n, j, xy in stop_points if dist(xy, info[5]) <= 20]
            if matches:
                entry["nearby_line_stop"] = matches[:4]
        ranked.append(entry)

    ranked.sort(key=lambda r: (-r["cluster_frames"], -r["peak_still"], r["segment"]))
    top = [r for r in ranked if r["segment"] not in watched][:3]
    return dict(
        samples=len(observations), vehicle_samples=totals, unmatched=unmatched,
        segments=[r for r in ranked if r["segment"] in watched] + top,
        method="Cluster = 3+ nearly stationary non-buses. Dwell = stopped line bus near a stop. "
        "Both counts overlap in sampled frames only. Nearby stops are [line number, stop ordinal].",
    )


def traffic(rows, details, stops, history, target):
    frames = {f: (flow, data) for f, flow, data in history}
    n = len(frames)
    if not n:
        raise ValueError("Need at least one reading")
    degree = Counter(node for row in rows for node in row[1:3])
    node_load = defaultdict(list)
    positions = {}
    hot = {}
    editable = []
    protected = []
    dense_m = 0
    peak = {}
    for r in rows:
        i, u, v, p, q, d, length = r
        key = i, u, v, tuple(p), tuple(q)
        series = [a[key] for _, a in frames.values() if key in a]
        peak[i] = max(series, default=d)
        if len(series) != n or sum(x >= 70 for x in series) * 3 < 2 * n:
            continue
        hot[i] = mean(series)
        dense_m += length
        for node, point in ((u, p), (v, q)):
            positions[node] = point
            node_load[node].append(i)
        if eligible(r, details, stops):
            editable.append(r)
        else:
            protected.append(i)
    nodes = sorted(
        (k for k in node_load if degree[k] >= 3 and len(node_load[k]) >= 2),
        key=lambda k: (len(node_load[k]), sum(hot[i] for i in node_load[k])),
        reverse=True,
    )
    runs = []
    if n >= 3 and target is not None:
        for chain in groups(sorted(editable, key=lambda r: -hot[r[0]]), 0.72):
            if len(chain) < 2:
                continue
            metres = sum(r[6] for r in chain)
            density = sum(r[6] * hot[r[0]] for r in chain) / max(1, metres)
            if density < 70:
                continue
            branches = max(len(node_load[node]) for r in chain for node in r[1:3])
            score = metres * (density - 65) * (1 + 0.15 * max(0, branches - 2))
            runs.append(
                (
                    score,
                    dict(
                        segments=[r[0] for r in chain],
                        metres=round(metres),
                        mean_density=round(density, 1),
                    ),
                )
            )
    flows = [v[0] for v in frames.values()]
    result = dict(
        samples=n,
        frame_span=max(frames) - min(frames),
        mean_flow=round(mean(flows), 1),
        minimum_flow=min(flows),
        dense_m=round(dense_m),
        dense_segments=len(hot),
        excluded=len(protected),
        busiest_excluded=[
            dict(
                segment=i, mean_density=round(hot[i], 1),
                road=details[i][1] if i in details else None,
                stop_flag=bool({"StopLeft", "StopRight", "StopAll"} & set(details[i][2].split(", ")))
                if i in details else None,
            )
            for i in sorted(protected, key=hot.get, reverse=True)[:3]
        ],
        junctions=[
            dict(point=positions[k], legs=len(node_load[k]), total_legs=degree[k])
            for k in nodes[:3]
        ],
        target=target,
        upgrades=[x for _, x in sorted(runs, key=lambda v: -v[0])[:3]],
    )
    if n < 3:
        result["note"] = (
            "Snapshot only. Use city_watch(wait=true,report='plan',seconds=18) to detect persistence."
        )
    return result, peak


def eligible(r, details, stops):
    info = details.get(r[0])
    if not info or info[1] != BASIC or BAD.intersection(info[2].split(", ")):
        return False
    return dist(r[3], r[4]) >= 16 and all(point_gap(p, r[3], r[4]) > 16 for p in stops)


def civic_roads(rows, peak, points, network):
    """Rank streets near potential beneficiaries. Include the edge of each catchment."""
    bins = Counter((round(x / 100), round(z / 100)) for x, z in points)
    ranked = []
    for r in rows:
        if peak[r[0]] >= 70 or (network and r[0] not in network.ends):
            continue
        # Half a bin diagonal plus the maximum lateral offset of a site.
        p = midpoint(r)
        radius = 400 + 71 + 64 + r[6] / 2
        score = sum(
            bins[x, z]
            for x in range(ceil((p[0] - radius) / 100), floor((p[0] + radius) / 100) + 1)
            for z in range(ceil((p[1] - radius) / 100), floor((p[1] + radius) / 100) + 1)
            if dist(p, (100 * x, 100 * z)) <= radius
        )
        if score:
            ranked.append((-score, r[0]))
    return [k for _, k in sorted(ranked)[:480]]


def park_plan(read, svc, rows, parks, unserved, peak, *, network=None, homes=(), details=None, schools=(), industry=()):
    assets = [
        r for r in svc["catalog"]
        if r[1] in ("Regular Park", "dog-park-fence") and r[2] == "ParkAI" and r[7]
    ]
    if not assets:
        return []
    street_homes = {}
    school_links = []
    if network:
        current = network.distances([network.attach(p) for p in parks], limit=400)
        for i, p in enumerate(homes):
            link = network.attach(p)
            if link is not None and current(link) > 400:
                street_homes[i] = link
        school_links = [network.attach(p) for p in schools]
    demand_points = [homes[i] for i in street_homes] if network else unserved
    if not demand_points:
        return []
    ids = civic_roads(rows, peak, demand_points, network)
    candidates = []
    for asset in assets:
        sites = [v for g in chunks(ids, 48) for v in read("sites", asset[0], *g)["sites"]]
        sites = residential_sites(sites, industry)
        candidates.extend(park_sites(
            read, sites, asset, parks, unserved, demand_points, network, street_homes,
            school_links, details,
        ))
    return choose_parks(candidates)


def park_sites(read, sites, asset, parks, unserved, demand_points, network, street_homes, school_links, details):
    ranked = []
    for row in sites:
        p = row[3]
        if any(dist(p, q) < 180 for q in parks):
            continue
        gain = sum(dist(p, q) <= (400 if network else 250) for q in demand_points)
        if gain:
            ranked.append((gain, row))
    # Give different neighbourhoods a chance before surveying adjacent sites.
    unique = []
    ranked.sort(key=lambda pair: -pair[0])
    for separation in (150, 24):
        for _, row in ranked:
            if len(unique) >= 64:
                break
            if all(dist(row[3], v[3]) >= separation for v in unique):
                unique.append(row)
    candidates = []
    for b, o, k, p, _ in survey(read, unique, 3):
        site = dict(
            asset=asset[0], name=asset[1], block=b, offset=o, segment=k, point=p, cost_cents=asset[5],
            extra_homes=sum(dist(p, q) <= 250 for q in unserved),
        )
        if network:
            link = network.attach(p, segment=k)
            if link is None:
                continue
            reach = network.distances([link], limit=400)
            served = {i for i, home in street_homes.items() if reach(home) <= 400}
            site.update(
                street_gain_400m=len(served),
                tree_frontage=(details or {}).get(k, [None, None])[1] == TREES,
                school_within_200m=any(reach(s) <= 200 for s in school_links),
            )
        else:
            served = {i for i, q in enumerate(unserved) if dist(p, q) <= 250}
        if served:
            candidates.append((site, served))
    return candidates


def choose_parks(candidates):
    """Pick at most two sites. Use the second site only for additional coverage."""
    served = set()
    selected = []
    for _ in range(2):
        choices = []
        for site, reach in candidates:
            if any(dist(site["point"], s["point"]) < 150 for s in selected):
                continue
            gain = len(reach - served)
            if not gain:
                continue
            # Prefer school and tree frontages when the same number of homes benefit.
            key = (
                gain, site.get("school_within_200m", False),
                site.get("tree_frontage", False), -site.get("cost_cents", 0),
            )
            choices.append((key, site, reach))
        if not choices:
            break
        key, site, reach = max(choices, key=lambda x: x[0])
        chosen = dict(site)
        if "street_gain_400m" in site:
            chosen["additional_after_previous_400m"] = key[0]
        selected.append(chosen)
        served.update(reach)
    return selected


def residential_sites(sites, industry):
    # A planning setback, not a pollution reading.
    return [v for v in sites if all(dist(v[3], p) >= 110 for p in industry)]


def school_sites(read, svc, rows, peak, homes, anchors, stops, details, network, name, industry):
    asset = next((a for a in svc["catalog"] if a[1] == name and a[2] == "SchoolAI" and a[7]), None)
    if not asset:
        return []
    present = network.distances([network.attach(p) for n, p in anchors if n == name], limit=400)
    links = [(p, network.attach(p)) for p in homes]
    missing = [p for p, h in links if h and present(h) > 400]
    ids = civic_roads(rows, peak, missing or homes, network)
    sites = [v for group in chunks(ids, 48) for v in read("sites", asset[0], *group)["sites"]]
    sites = residential_sites(sites, industry)
    # Distinct frontages first. The game still has to accept the quote.
    ranked = sorted(sites, key=lambda v: -sum(dist(v[3], p) <= 400 for p in missing or homes))
    unique = {}
    for v in ranked:
        unique.setdefault(v[2], v)
    bus = network.distances([network.attach(p) for p in stops], limit=250)
    park = network.distances([network.attach(p) for n, p in anchors if is_park(n)], limit=200)
    candidates = []
    for b, o, k, p, _ in survey(read, list(unique.values())[:64], 3):
        link = network.attach(p, segment=k)
        if not link:
            continue
        reach = network.distances([link], limit=400)
        near = [h for _, h in links if reach(h) <= 400]
        if not near:
            continue
        candidates.append(dict(
            asset=asset[0], name=name, block=b, offset=o, point=p, segment=k,
            cost_cents=asset[5], homes_400m=len(near), new_homes_400m=sum(present(h) > 400 for h in near),
            tree_frontage=details[k][1] == TREES, bus_250m=bus(link) <= 250, park_200m=park(link) <= 200,
        ))
    return sorted(candidates, key=lambda v: (
        -v["new_homes_400m"], -v["bus_250m"], -v["park_200m"], -v["tree_frontage"],
        -v["homes_400m"], peak[v["segment"]],
    ))[:2]


def tree_components(existing):
    adjacent = defaultdict(set)
    for _, a, b, *_ in existing:
        adjacent[a].add(b)
        adjacent[b].add(a)
    labels = {}
    for root in adjacent:
        if root in labels:
            continue
        stack = [root]
        while stack:
            node = stack.pop()
            if node not in labels:
                labels[node] = root
                stack.extend(adjacent[node])
    return labels


def landscape(rows, details, stops, peak, homes, anchors, target):
    existing = [r for r in rows if details.get(r[0], [None, None])[1] == TREES]
    labels = tree_components(existing)
    quiet = [r for r in rows if peak[r[0]] < 65 and eligible(r, details, stops)]
    ranked = []
    if target is not None:
        for chain in groups(quiet, 0.9):
            mids = [midpoint(r) for r in chain]
            landmarks = [name for name, p in anchors if any(dist(p, q) <= 145 for q in mids)]
            near = sum(any(dist(p, q) <= 110 for q in mids) for p in homes)
            touched = {n for r in chain for n in r[1:3] if n in labels}
            joins = len(touched)
            merged = max(0, len({labels[n] for n in touched}) - 1)
            if len(chain) < 2 and not merged:
                continue
            length = round(sum(r[6] for r in chain))
            score = near + 20 * min(2, joins) + 14 * len(landmarks) + 40 * merged
            if not score:
                continue
            ranked.append(
                (
                    score,
                    dict(
                        segments=[r[0] for r in chain],
                        metres=length,
                        homes_near=near,
                        links=joins, joined_components=merged,
                        landmarks=landmarks[:4],
                    ),
                )
            )
    return dict(
        tree_m=round(sum(r[6] for r in existing)), components=len(set(labels.values())),
        target=target,
        options=[v for _, v in sorted(ranked, key=lambda x: -x[0])[:2]],
    )


FORCED_PAUSE = (
    "The game has forced a pause. Read city_state again. If forced persists, inspect the game "
    "for a prompt. Wait for forced=false before editing or saving. Do not repeat the last action."
)


def pulse(read, snap=None):
    snap = snap or read("summary")
    state = snap["state"]
    loads = {}
    for name in ("power", "water", "sewage"):
        used, capacity = state[name + "_raw"]
        loads[name] = round(100 * used / capacity, 1) if capacity else None
    problems = warning_counts(snap["alerts"]["sites_and_alerts"])
    return dict(
        frame=state["frame"],
        paused=state["paused"],
        forced=state["forced"],
        status=state["run_status"],
        population=state["population"],
        flow=state["traffic_flow"],
        cash_cents=state["cash_cents"],
        weekly_cents=state["delta_cents"],
        demand=state["demand_rcw"],
        load_pct=loads,
        alerts=dict(problems.most_common(8)),
        **({"next": FORCED_PAUSE} if state["forced"] else {}),
    )


def plan(read, history=(), observations=None, *, snap=None, svc=None, school=None):
    snap = snap or read("summary")
    s = snap["state"]
    if not s["paused"]:
        raise ValueError(
            "Pause first for a consistent review, or use city_watch with wait and report=plan"
        )
    observations = {} if observations is None else observations
    if supports_motion(s) and s["frame"] not in observations:
        motion = read("motion")
        if motion["state"]["frame"] != s["frame"] or not motion["state"]["paused"]:
            raise ValueError("Frame changed during motion sample")
        collect(motion, [], observations)
    rows = snap["traffic"]["segments"]
    buildings = read("footprints")["buildings"]
    homes = [r[2] for r in buildings if r[6] == "Residential"]
    industry = [
        r[2] for r in buildings if r[6] == "Industrial" or r[1] in
        ("Coal Power Plant", "Oil Power Plant", "Landfill Site", "Combustion Plant", "Water Outlet")
    ]
    svc = svc or read("services")
    stops = bus_points(snap["transit"]["lines"])
    types = {r[1]: r[0] for r in read("roadtypes")["types"] if r[5] and r[2] == 16}
    details = {
        v[0]: v for group in chunks(rows, 64) for v in read("roadinfo", *(r[0] for r in group))["roads"]
    }
    flow, peak = traffic(rows, details, stops, [*history, sample(s, rows)], types.get(FOUR))
    if observations:
        watched = {v["segment"] for v in flow["busiest_excluded"]}
        flow["motion"] = motion_stats(rows, details, snap["transit"]["lines"], observations, watched)
    anchors = [
        (r[1], r[2])
        for r in svc["facilities"]
        if ("School" in r[1] or is_park(r[1])) and "Active" in r[4].split(", ")
    ]
    parks = [p for name, p in anchors if is_park(name)]
    unserved = [p for p in homes if all(dist(p, q) > 250 for q in parks)]
    trees = landscape(rows, details, stops, peak, homes, anchors, types.get(TREES))
    network = Streets(live_edges(rows, details))
    options = [] if school else park_plan(
        read, svc, rows, parks, unserved, peak,
        network=network, homes=homes, details=details,
        schools=[point for name, point in anchors if "School" in name], industry=industry,
    )
    campuses = school_sites(
        read, svc, rows, peak, homes, anchors, stops, details, network, school, industry
    ) if school else []
    end = read("state")
    if not end["paused"] or end["frame"] != s["frame"] or end["forced"] != s["forced"]:
        raise ValueError("Frame changed, review again")
    return dict(
        city=pulse(read, snap),
        traffic=flow,
        green=trees,
        homes=len(homes),
        bus_250m=sum(any(dist(p, q) <= 250 for q in stops) for p in homes),
        park_250m=len(homes) - len(unserved),
        parks=options, schools=campuses,
    )
