"""Higher level tools registered alongside the low level Bridge commands."""

from collections import OrderedDict
from secrets import token_hex
from time import monotonic
from typing import Literal
from pydantic import FiniteFloat
import planning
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


def city_health(session: str) -> dict:
    """Compact operational dashboard. Check before and after city_watch. Loads, spare capacity, alerts, workers, traffic and bus failures. Running samples may span frames."""
    return planning.health(background.overview(session), reader(session)("services"))


def city_coverage(
    session: str,
    service: Literal["bus", "primary", "secondary", "park"] = "bus",
    box: Box | None = None,
    radius: int = 250,
) -> dict:
    """Residential building centres within radius metres of destinations. Box [minX,minZ,maxX,maxZ] restricts homes only. Straight line, no walking routes or seat check. Schools use vanilla names, parks by name."""
    read = reader(session)
    if service == "bus":
        points = planning.bus_points(read("lines")["lines"])
    else:
        name = {"primary": "Elementary School", "secondary": "High School", "park": "Park"}[service]
        points = [
            f[2] for f in read("services")["facilities"] if name in f[1] and "Active" in f[4].split(", ")
        ]
    return planning.coverage(read("footprints")["buildings"], points, radius, box)


def city_bus_plan(
    session: str, points: list[Point], box: Box | None = None, radius: int = 250, tolerance: int = 160
) -> dict:
    """Snap 3-24 ordered loop waypoints to nearby free curbs. Omit closing point. Compare projected straight-line coverage on the same homes in optional [minX,minZ,maxX,maxZ]. No ticket or construction."""
    return planning.bus_plan(reader(session), points, tolerance, box, radius)


def city_site_plan(session: str, asset: int, point: Point, radius: int = 300) -> dict:
    """Rank roadside civic lots near a point, sampling up to 96 centres for ownership, water, sewage, power and pollution. Use an unlocked city_services asset. Confirm by city_service_preview."""
    return planning.sites(reader(session), asset, point, radius)


def city_zone_plan(session: str, box: Box, zone: Zone = "residential", cells: int = 96) -> dict:
    """Select up to 16 serviced blocks by centre within [minX,minZ,maxX,maxZ]. Samples nearest 128. Whole masks may extend beyond box. Pass items to city_zone_batch."""
    return planning.plots(reader(session), box, zone, cells)


def city_chain_plan(session: str, points: list[Point], kind: Line = "road") -> dict:
    """Convert a polyline of 2-17 vertices to city_build_preview items. No snapping, cost or collision checks until preview."""
    state = reader(session)("state")
    return dict(frame=state["frame"], items=planning.chain(points, kind))


def city_corridors(session: str, box: Box | None = None, threshold: int = 70) -> dict:
    """Group the 128 densest qualifying roads by shared nodes in optional [minX,minZ,maxX,maxZ]. Density is not delay. basic lists two-lane streets to inspect, not automatic upgrades."""
    return planning.corridors(reader(session), box, threshold)


def city_shortcuts(session: str, center: Point, radius: int = 400) -> dict:
    """Find potential street links saving >=95m between existing nodes. Ignores direction, crossings, ownership and grade. Approximate footprint exclusion. Consult map and preview one link at a time."""
    return planning.shortcuts(reader(session), center, radius)


READS = (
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
