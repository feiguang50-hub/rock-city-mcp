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
