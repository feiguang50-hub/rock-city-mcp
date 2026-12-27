"""Estimate access along street centrelines. No game pathfinding or mutation."""

from collections import defaultdict
from dataclasses import dataclass
from heapq import heappop, heappush, nlargest
from math import dist, floor, inf


@dataclass(frozen=True)
class Link:
    segment: int
    offset: float
    lateral: float


class Streets:
    """Connect only shared node IDs. A crossing in the drawing is not a junction."""

    def __init__(self, edges):
        self.ends = {}
        self.midpoints = {}
        self.adjacent = defaultdict(list)
        self.grid = defaultdict(list)
        for segment, start, end, path in edges:
            length = 0.0
            for a, b in zip(path, path[1:]):
                size = dist(a, b)
                if size == 0:
                    continue
                piece = (segment, a, b, length, size)
                x, z = self.cell(a)
                u, v = self.cell(b)
                for i in range(min(x, u), max(x, u) + 1):
                    for j in range(min(z, v), max(z, v) + 1):
                        self.grid[i, j].append(piece)
                length += size
            if length > 0:
                self.ends[segment] = start, end, length
                remaining = length / 2
                for a, b in zip(path, path[1:]):
                    size = dist(a, b)
                    if size and remaining <= size:
                        self.midpoints[segment] = [
                            round(x + (y - x) * remaining / size, 1) for x, y in zip(a, b)
                        ]
                        break
                    remaining -= size
                self.adjacent[start].append((end, length, segment))
                self.adjacent[end].append((start, length, segment))

    @staticmethod
    def cell(p):
        return floor(p[0] / 64), floor(p[1] / 64)

    def attach(self, p, segment=None):
        x, z = self.cell(p)
        best = None
        for i in range(x - 1, x + 2):
            for j in range(z - 1, z + 2):
                for key, a, b, offset, size in self.grid.get((i, j), ()):
                    if segment is not None and key != segment:
                        continue
                    dx, dz = b[0] - a[0], b[1] - a[1]
                    t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dz) / (size * size)
                    t = min(1, max(0, t))
                    gap = dist(p, (a[0] + t * dx, a[1] + t * dz))
                    rank = (gap, key, offset + t * size)
                    if gap <= 64 and (best is None or rank < best):
                        best = rank
        return None if best is None else Link(best[1], best[2], best[0])

    def distances(self, destinations, limit=inf, visited_edges=None):
        """Compute one multi-source distance field, including trips on the same edge."""
        at_node = {}
        same = defaultdict(list)
        queue = []

        def offer(node, d):
            if d <= limit and d < at_node.get(node, inf):
                at_node[node] = d
                heappush(queue, (d, node))

        for target in destinations:
            if target is None:
                continue
            same[target.segment].append(target)
            if visited_edges is not None:
                visited_edges.add(target.segment)
            a, b, length = self.ends[target.segment]
            offer(a, target.offset + target.lateral)
            offer(b, length - target.offset + target.lateral)
        while queue:
            current, node = heappop(queue)
            if current > at_node[node]:
                continue
            for other, length, segment in self.adjacent[node]:
                if visited_edges is not None:
                    visited_edges.add(segment)
                offer(other, current + length)

        def estimate(home):
            if home is None:
                return inf
            a, b, length = self.ends[home.segment]
            best = min(
                at_node.get(a, inf) + home.offset, at_node.get(b, inf) + length - home.offset
            )
            for target in same.get(home.segment, ()):
                best = min(best, abs(home.offset - target.offset) + target.lateral)
            total = home.lateral + best
            return total if total <= limit else inf

        return estimate


def live_edges(rows, details):
    from atlas import path

    for row in rows:
        info = details.get(row[0])
        if not info or any(word in info[1].lower() for word in ("highway", "motorway", "ramp")):
            continue
        if set(info[2].split(", ")) & {"Collapsed", "Blocked", "Flooded"}:
            continue
        yield row[0], row[1], row[2], path({"details": details}, row)


def report(network, homes, destinations, radius):
    from planning import _nearest

    direct = _nearest(destinations)
    targets = [network.attach(point) for point in destinations]
    estimate = network.distances(targets)
    covered = straight = unattached = no_path = 0
    gaps = []
    outside = {}
    for building, point in homes:
        nearby = direct(point)
        link = network.attach(point)
        metres = estimate(link)
        if link is None:
            unattached += 1
        elif metres == inf:
            no_path += 1
        else:
            covered += metres <= radius
        if link is not None and metres > radius:
            outside[building] = link
        if nearby is not None and nearby <= radius:
            straight += 1
            if radius < metres < inf:
                gaps.append((metres - nearby, building, point, link.segment, nearby, metres))
    return dict(
        metric="street",
        radius=radius,
        homes=len(homes),
        destinations=len(destinations),
        covered=covered,
        percent=round(100 * covered / len(homes), 1) if homes else None,
        straight_covered=straight,
        unattached_homes=unattached,
        unattached_destinations=targets.count(None),
        no_path=no_path,
        detours=len(gaps),
        search_streets=search_streets(network, outside, radius),
        examples=[
            dict(building=i, point=p, segment=s, direct_m=round(d, 1), street_m=round(m, 1))
            for _, i, p, s, d, m in nlargest(8, gaps)
        ],
        method="Nearest street within 64 m, bidirectional centrelines plus lateral distances. "
        "Excludes standalone paths and crossing rules. Search streets are optimistic midpoint "
        "estimates for uncovered homes. Check site feasibility separately.",
    )


def search_streets(network, outside, radius):
    """Find up to three complementary search areas. No claim a site fits or dispatches."""
    if not outside:
        return []
    # Test street midpoints only where an uncovered building fronts the street.
    # A centreline midpoint is optimistic. Use the actual facility position for quotes.
    segments = sorted({home.segment for home in outside.values()})
    candidates = []
    by_edge = defaultdict(list)
    for building, home in outside.items():
        by_edge[home.segment].append((building, home))
    for segment in segments:
        _, _, length = network.ends[segment]
        centre = Link(segment, length / 2, 0)
        visited = set()
        distance = network.distances([centre], limit=radius, visited_edges=visited)
        reached = {
            building
            for edge in visited
            for building, home in by_edge.get(edge, ())
            if distance(home) <= radius
        }
        if reached:
            example = min(by_edge[segment], key=lambda item: abs(item[1].offset - length / 2))[0]
            candidates.append((segment, example, reached))
    selected, covered = [], set()
    for _ in range(3):
        if not candidates:
            break
        segment, example, reached = max(candidates, key=lambda item: len(item[2] - covered))
        gain = len(reached - covered)
        if not gain:
            break
        selected.append(
            dict(
                segment=segment,
                point=network.midpoints[segment],
                nearby_home=example,
                potential_homes=len(reached),
                additional_after_previous=gain,
            )
        )
        covered |= reached
    return selected


def stop_review(read, network, homes, lines, rows, details, stop, radius):
    """Evaluate one stop at a time. Restrict moves to nearby, aligned curbs."""
    number, ordinal = stop
    buses = [line for line in lines if line["type"] == "Bus"]
    matches = [line for line in buses if line["number"] == number]
    if len(matches) != 1 or not 1 <= ordinal <= len(matches[0]["stops"]):
        raise ValueError("Use one unique bus line number and a 1-based stop ordinal from city_lines")
    line = matches[0]
    point = line["stops"][ordinal - 1]
    origin = network.attach(point)
    if origin is None:
        raise ValueError("The current stop cannot be assigned to a street")
    by_id = {row[0]: row for row in rows}
    street = by_id[origin.segment]
    flags = details[origin.segment][2].split(", ")
    if not {"StopRight", "StopLeft", "StopAll"}.intersection(flags):
        raise ValueError("Nearest road lacks a stop flag. Inspect the stop manually.")

    # Remove just this occurrence. Another line may serve the same location.
    others = [
        network.attach(p)
        for bus in buses for j, p in enumerate(bus["stops"], 1)
        if bus is not line or j != ordinal
    ]
    second = 400 if radius < 400 else 250
    limit = max(radius, second)
    remaining = network.distances(others, limit=limit)
    attached = [(i, network.attach(p)) for i, p in homes]
    exposed = [(i, h, remaining(h)) for i, h in attached if h is not None]

    def reach(link):
        distance = network.distances([link], limit=limit)
        primary, check = set(), set()
        for i, h, alternate in exposed:
            d = distance(h)
            if d <= radius < alternate:
                primary.add(i)
            if d <= second < alternate:
                check.add(i)
        return primary, check

    reliant, second_reliant = reach(origin)
    nearby = []
    for node in street[1:3]:
        for _, _, key in network.adjacent[node]:
            if key == origin.segment or key in nearby:
                continue
            row = by_id[key]
            common = street[3] if street[1] == node else street[4]
            start = street[4] if street[1] == node else street[3]
            end = row[4] if row[1] == node else row[3]
            length = dist(start, common) * dist(common, end)
            dot = sum((b - a) * (c - b) for a, b, c in zip(start, common, end))
            if length and dot >= 0.9 * length:
                nearby.append(key)

    old_mid = details[origin.segment][5]
    alternatives = []
    if nearby:
        for key, curb, snapped in read("busstops", *nearby)["candidates"]:
            mid = details[key][5]
            # Keep the same side even if the next segment was built in reverse.
            if sum((a - b) * (c - d) for a, b, c, d in zip(point, old_mid, curb, mid)) <= 0:
                continue
            if any(dist(p, snapped) < 64 for j, p in enumerate(line["stops"], 1) if j != ordinal):
                continue
            target = network.attach(snapped, segment=key)
            if target is None:
                continue
            served, second_served = reach(target)
            lost, gained = reliant - served, served - reliant
            alternatives.append(dict(
                segment=key, point=snapped, density=by_id[key][5],
                lost=len(lost), gained=len(gained), net=len(gained) - len(lost),
                second_radius=dict(lost=len(second_reliant - second_served),
                                   gained=len(second_served - second_reliant)),
                lost_examples=sorted(lost)[:4], gained_examples=sorted(gained)[:4],
            ))
    alternatives.sort(key=lambda a: (a["lost"], -a["gained"], a["density"], a["segment"]))
    return dict(
        metric="street", radius=radius, line=number, ordinal=ordinal, point=point,
        segment=origin.segment, density=street[5], homes=len(homes),
        unattached_homes=sum(h is None for _, h in attached),
        unattached_other_stops=others.count(None),
        lost_if_removed=len(reliant), lost_examples=sorted(reliant)[:8],
        second_radius=dict(radius=second, lost_if_removed=len(second_reliant)),
        alternatives=alternatives[:4],
        method="Any bus line within radius. Each move replaces only the selected stop. "
        "Adjacent aligned roads and approximate curb side only. Density is a snapshot. "
        "Check direction, routing and passenger demand. No route was changed.",
    )
