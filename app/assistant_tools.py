"""Higher level tools registered alongside the low level Bridge commands."""

from collections import OrderedDict
from secrets import token_hex
from time import monotonic
from typing import Literal
from pydantic import FiniteFloat
import planning
import horizon
import background
from city import request

Point = tuple[FiniteFloat, FiniteFloat]
Box = tuple[FiniteFloat, FiniteFloat, FiniteFloat, FiniteFloat]
Zone = Literal["residential", "commercial", "industrial", "densehome", "denseshop", "office"]
Line = Literal["road", "avenue", "trees", "oneway", "ramp", "pipe", "power"]


def reader(session):
    if not session:
        raise ValueError("Use city_start session")
    return lambda *a: request(*a, expected=session)


def city_horizon(session: str, target: int, reserve: int = 12, previous: dict | None = None) -> dict:
    """Paused growth scenario. Target residents, reserve 0-40% unused utility capacity. Optional previous baseline from earlier city_horizon. Tracks peak per-capita rate across calls, school seats without reserve. Hold civic and exit blocks via city_zone_plan exclude. Sites and 96m exits are geometric leads only. Verify previews and city_watch traffic."""
    return horizon.plan(reader(session), target, reserve, previous)


def city_health(session: str) -> dict:
    """Compact operational dashboard. Check before and after city_watch. Loads, spare capacity, alerts, workers, traffic and bus failures. Running samples may span frames."""
    return planning.health(background.overview(session), reader(session)("services"))


def city_coverage(
    session: str,
    service: Literal["bus", "primary", "secondary", "park"] = "bus",
    box: Box | None = None,
    radius: int = 250,
    metric: Literal["direct", "street"] = "direct",
    stop: tuple[int, int] | None = None,
) -> dict:
    """Count residential centres within radius metres. Box [minX,minZ,maxX,maxZ] filters homes only. Default direct. Use street while paused to flag detours via shared road nodes. Excludes footpaths, crossing rules and capacity. For a citywide street bus comparison only, pass stop=[line number, 1-based ordinal] to test any-bus and same-line access after removal or nearby moves at radius and a second radius (400 m if radius <400, else 250 m)."""
    if stop is not None and (metric != "street" or service != "bus" or box is not None):
        raise ValueError("Stop review requires citywide bus coverage, metric=street and no box")
    planning.check_box(box)
    if not 10 <= radius <= 2000:
        raise ValueError("Use a 10-2000 m service radius")
    read = reader(session)
    frame = planning.street_frame(read, metric)
    inactive = []
    if service == "bus":
        lines = read("lines")["lines"]
        points = planning.bus_points(lines)
    else:
        name = {"primary": "Elementary School", "secondary": "High School"}.get(service)
        points = []
        for f in read("services")["facilities"]:
            matches = planning.is_park(f[1]) if service == "park" else name in f[1]
            if matches and "Active" in f[4].split(", "):
                points.append(f[2])
            elif matches:
                inactive.append(f[0])
    buildings = read("footprints")["buildings"]
    if metric == "direct":
        return planning.coverage(buildings, points, radius, box)

    import access

    rows = read("roads")["segments"]
    network, details = planning.street_network(read, rows)
    homes = [(b[0], b[2]) for b in buildings if b[6] == "Residential" and planning.inside(b[2], box)]
    if stop is not None:
        result = access.stop_review(read, network, homes, lines, rows, details, stop, radius)
    else:
        result = access.report(network, homes, points, radius)
    planning.verify_frame(read, frame)
    result.update(frame=frame, service=service)
    if inactive:
        result["inactive"] = dict(
            count=len(inactive), building_ids=inactive[:8],
            check="Excluded from coverage. Newly built sites may need simulation time to activate.",
        )
    return result


def city_bus_plan(
    session: str,
    points: list[Point],
    box: Box | None = None,
    radius: int = 250,
    tolerance: int = 160,
    compare_points: list[Point] | None = None,
    metric: Literal["direct", "street"] = "direct",
    destination: Point | None = None,
) -> dict:
    """Snap 3-24 distinct loop points to free curbs. Omit closing point. Optionally compare_points for a second proposal on the same homes and existing stops. Default direct. While paused use street for street reach, potential transfers, stop densities and loop detours. With destination and street, radius limits both walks combined per trip. Net is second minus first. No construction."""
    try:
        return planning.bus_plan(reader(session), points, tolerance, box, radius, compare_points, metric, destination)
    except RuntimeError as exc:
        if "Bus unavailable" not in str(exc):
            raise
        return dict(
            stops=[], reason=str(exc), next="Call city_bus_status. A depot may already be buildable."
        )


def city_site_plan(session: str, asset: int, point: Point, radius: int = 300) -> dict:
    """Rank roadside civic lots near a point, sampling up to 96 centres for ownership, water, sewage, power and pollution. Use an unlocked city_services asset. Confirm by city_service_preview."""
    return planning.sites(reader(session), asset, point, radius)


def city_zone_plan(
    session: str, box: Box, zone: Zone = "residential", cells: int = 96, exclude: list[int] | None = None
) -> dict:
    """Select up to 16 serviced blocks by centre within [minX,minZ,maxX,maxZ]. Skip reserved block IDs via exclude. Samples nearest 128. Whole masks may extend beyond box. Pass items to city_zone_batch."""
    return planning.plots(reader(session), box, zone, cells, exclude)


def city_chain_plan(
    session: str, points: list[Point], kind: Line = "road", inspect: bool = False
) -> dict:
    """Convert 2-17 vertices to preview items. Or set inspect=true while paused to trace existing straight legs of this kind, including splits, by shared node IDs. Physical continuity only."""
    read = reader(session)
    items = planning.chain(points, kind)
    if inspect:
        return planning.inspect_chain(read, items)
    return dict(frame=read("state")["frame"], items=items)


def city_corridors(session: str, box: Box | None = None, threshold: int = 70) -> dict:
    """Group the 128 densest qualifying roads by shared nodes in optional [minX,minZ,maxX,maxZ]. Density is not delay. basic lists two-lane streets to inspect, not automatic upgrades."""
    return planning.corridors(reader(session), box, threshold)


def city_shortcuts(session: str, center: Point, radius: int = 400, waste: bool = False) -> dict:
    """Paused. Check up to 80 nearby nodes for street links saving >=95m. Inspect blocked straight links and possible tree-lined bends between dead ends. Set waste=true to estimate changes in street distance to waste facilities. Approximate footprints and crossings. Check utilities, grade and ownership before quoting one proposal."""
    return planning.shortcuts(reader(session), center, radius, waste)


def city_bus_status(
    session: str, point: Point | None = None, radius: int | None = None, line: int | list[int] | None = None,
    destination: Point | None = None,
) -> dict:
    """Check unlock, depot lots near point and dispatch. Or pass one line number (detail) or a list of up to 12 (table) while paused to check passenger averages, routing flags, walk between stops and unique homes at 250/400 m. With a single line and destination, radius limits both walks combined (default 250 m, depot search 500 m)."""
    if radius is None:
        radius = 250 if destination is not None else 500
    if destination is not None and (line is None or isinstance(line, list)):
        raise ValueError("Use one bus line number for a destination")
    read = reader(session)
    if line is not None:
        import access

        if point is not None:
            raise ValueError("Use line or a depot search point separately")
        frame = planning.street_frame(read, "street")
        buses = [v for v in read("lines")["lines"] if v["type"] == "Bus"]
        homes = [b[2] for b in read("footprints")["buildings"] if b[6] == "Residential"]
        network, _ = planning.street_network(read, read("roads")["segments"])
        planning.verify_frame(read, frame)
        return access.line_review(network, buses, line, homes, frame, destination, radius)
    svc = read("services")
    if "bus_unlocked" not in svc:
        raise ValueError("Use Bridge 4.5 to identify depots")
    catalog = [
        dict(asset=i, name=n, price_cents=cost, unlocked=u, width=w, depth=h)
        for i, n, ai, w, h, cost, _, u in svc["catalog"]
        if ai == "DepotAI"
    ]
    ids = set(svc["bus_depots"])
    depots = [
        dict(id=i, name=n, point=p, active="Active" in flags.split(", "), flags=flags)
        for i, n, p, _, flags, *_ in svc["facilities"]
        if i in ids
    ]
    buses = [l for l in read("lines")["lines"] if l["type"] == "Bus"]
    ready = any(d["active"] for d in depots)
    out = dict(
        lines_unlocked=svc["bus_unlocked"],
        depot_buildable=any(a["unlocked"] for a in catalog),
        assets=catalog,
        depots=depots,
        active_depot=ready,
        lines=len(buses),
        vehicles=sum(l["vehicles"] for l in buses),
        failed=sum(l["bus_failed"] for l in buses),
    )
    asset = min((a for a in catalog if a["unlocked"]), key=lambda a: a["price_cents"], default=None)
    if ready:
        out["next"] = "Check city_bus_plan and city_lines. Active depots do not guarantee dispatch."
    elif depots:
        out["next"] = "Check road, power, water, budget and advance briefly to activate."
    elif not asset:
        out["next"] = "No unlocked supported roadside bus depot found."
    elif point is None:
        out["next"] = "Supply point to search. Prefer a connected service street away from homes."
    else:
        out["sites"] = planning.sites(read, asset["asset"], point, radius)
        out["next"] = (
            "Compare candidate sites. Deployment needs an edit mode and an operating depot."
        )
    if not out["lines_unlocked"]:
        out["next"] = "Bus lines are locked. Wait for the milestone and recheck before spending."
    return out


def city_greenways(session: str, center: Point, radius: int = 500) -> dict:
    """Suggest contiguous, lightly trafficked Basic Road runs for tree upgrades near schools and parks. Excludes nearby stops. Review endpoint geometry and preview each proposed batch before use."""
    read = reader(session)
    if not 100 <= radius <= 1500:
        raise ValueError("Use 100-1500m")
    target = next(
        (r[0] for r in read("roadtypes")["types"] if r[1] == "Basic Road Decoration Trees" and r[5]),
        None,
    )
    if target is None:
        return dict(target=None, options=[], next="Tree-lined streets are unavailable or locked.")
    return dict(
        target=target,
        options=planning.greenways(read, center, radius),
        next="Review road geometry and transit access. Only in edit modes, checkpoint then quote one group.",
    )


READS = (
    city_horizon,
    city_greenways,
    city_bus_status,
    city_health,
    city_coverage,
    city_bus_plan,
    city_site_plan,
    city_zone_plan,
    city_chain_plan,
    city_corridors,
    city_shortcuts,
)


def stamp(read):
    s = read("state")
    if not s["paused"] or s["forced"]:
        raise ValueError("Pause and close modals first")
    return s["frame"], s["cash_cents"]


def signature(q):
    return {k: q[k] for k in ("segment", "build", "nodes", "from", "to", "cost_cents", "refund_cents")}


class RoadBatches:
    """Process-local, bounded single-use upgrade quotes. Never accept client-supplied prices as quotes."""

    def __init__(self, preview, apply):
        self.preview = preview
        self.apply = apply
        self.pending = OrderedDict()

    def quote(self, session, segments, target):
        if not 1 <= len(segments) <= 16 or len(set(segments)) != len(segments) or target < 0:
            raise ValueError("Use 1-16 unique streets and one target asset ID")
        read = reader(session)
        start = stamp(read)
        rows = [signature(self.preview(session, i, target)) for i in segments]
        if stamp(read) != start:
            raise ValueError("City changed during preview")
        total = sum(q["cost_cents"] for q in rows)
        ticket = token_hex(16)
        if len(self.pending) >= 16:
            self.pending.popitem(last=False)
        self.pending[ticket] = (session, monotonic() + 120, start, target, rows, total)
        return dict(
            ticket=ticket,
            items=rows,
            total_cents=total,
            expires_seconds=120,
            cash_after_cents=start[1] - total,
        )

    def commit(self, session, ticket, max_cents):
        if ticket not in self.pending:
            raise ValueError("Missing, consumed or expired batch. Inspect city before quoting again.")
        sid, expiry, start, target, rows, total = self.pending.pop(ticket)
        if (
            sid != session
            or monotonic() > expiry
            or not total <= max_cents <= 2147483647
            or start[1] < total
        ):
            raise ValueError("Check session, expiry, budget and funds")
        read = reader(session)
        if stamp(read) != start:
            raise ValueError("City changed. Inspect city before quoting again.")
        completed = []
        spent = 0
        for row in rows:
            i = row["segment"]
            uncertain = False
            try:
                if monotonic() > expiry or stamp(read) != (start[0], start[1] - spent):
                    raise ValueError("City changed or quote expired")
                fresh = self.preview(session, i, target)
                if signature(fresh) != row:
                    raise ValueError("Street identity or price changed")
                uncertain = True
                result = self.apply(session, fresh["ticket"], i, "upgrade", row["cost_cents"])
                if (
                    not result["applied"]
                    or result["cash_change_cents"] != -row["cost_cents"]
                    or not result["result_segment"]
                ):
                    raise ValueError("Unexpected result")
                completed.append(dict(old=i, new=result["result_segment"]))
                spent += row["cost_cents"]
            except Exception as e:
                return dict(
                    completed=completed,
                    confirmed_spent_cents=spent,
                    stop=str(e),
                    segment=i,
                    uncertain=uncertain,
                    next="Reinspect roads and cash. Never replay a failed batch.",
                )
        return dict(completed=completed, confirmed_spent_cents=spent, stop=None, uncertain=False)
