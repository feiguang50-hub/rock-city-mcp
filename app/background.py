"""Headless client utilities. No UI automation, retries of mutations or background daemon."""

import os, re, time
from pathlib import Path
from city import request
from planning import is_park


def save_as(session, name, timeout=90):
    if not re.fullmatch("[a-z][a-z0-9-]{0,47}", name):
        raise ValueError("Use a new lowercase slug, 1-48 characters")
    path = (
        Path(os.environ["LOCALAPPDATA"])
        / "Colossal Order"
        / "Cities_Skylines"
        / "Saves"
        / (name + ".crp")
    )
    if path.exists():
        raise FileExistsError(path)
    st = request("state", expected=session)
    if not st.get("revision") or not st["paused"] or st["forced"]:
        raise ValueError("Require 4.1+, paused city, no modal")
    end = time.monotonic() + timeout
    try:
        request("save", name, expected=session)
    except TimeoutError:
        pass  # query status only, never re-submit
    while time.monotonic() < end:
        time.sleep(0.5)
        try:
            status = request("savestatus", expected=session)
        except TimeoutError:
            continue
        if status["name"] != name or status["status"] == "failed":
            raise RuntimeError(f"Cannot confirm save {name}: {status}")
        if status["status"] == "written" and not status["busy"] and path.is_file():
            with path.open("rb") as stream:
                head = stream.read(512)
                stream.seek(max(0, path.stat().st_size - 16384))
                tail = stream.read()
            if (
                head.startswith(b"CRAP")
                and name.encode() in head
                and b"population" in tail
                and b"cash" in tail
                and path.stat().st_size == status["bytes"]
                and status["bytes"] > 16384
            ):
                return dict(status, path=str(path), verified_metadata=True)
    raise TimeoutError(f"Check savestatus and {path} before taking further action")


def advance(session, seconds, speed=1):
    if not 0.1 <= seconds <= 60 or speed not in (1, 2, 3):
        raise ValueError("Use 0.1-60 seconds, speed 1-3")
    start = request("state", expected=session)
    if not start.get("revision") or not start["paused"] or start["forced"]:
        raise ValueError("Require 4.1+, paused city, no modal")
    end = time.monotonic() + seconds + 8
    request("run", round(seconds * 1000), speed, expected=session)
    while time.monotonic() < end:
        time.sleep(min(0.5, seconds))
        current = request("state", expected=session)
        if current["paused"] and current["run_status"] != "running":
            time.sleep(0.2)
            after = request("state", expected=session)
            if (
                not after["paused"]
                or after["speed"] != start["speed"]
                or current["frame"] != after["frame"]
            ):
                raise RuntimeError("Pause verification failed")
            return dict(before=start, after=after, frames=after["frame"] - start["frame"])
    request("pause", 1, expected=session)
    raise TimeoutError("Guard did not complete, pause requested. Inspect city_state.")


def watch(
    session,
    seconds=60,
    speed=3,
    goal=0,
    min_flow=85,
    max_load=95,
    reserve_cents=500000,
    milestones=False,
    startup=False,
):
    if (
        (startup and (seconds > 30 or reserve_cents <= 0))
        or not 0.1 <= seconds <= 300
        or speed not in (1, 2, 3)
        or not 0 <= min_flow <= 100
        or not 1 <= max_load <= 100
        or min(goal, reserve_cents) < 0
    ):
        raise ValueError("Invalid watch parameters")
    return request(
        "watch",
        round(seconds * 1000),
        speed,
        goal,
        min_flow,
        max_load,
        reserve_cents,
        int(milestones),
        *(["startup"] if startup else []),
        expected=session,
    )


def zones(session, rows, apply=False):
    if not 1 <= len(rows) <= 16 or len({row[0] for row in rows}) != len(rows):
        raise ValueError("Expected 1-16 distinct blocks")
    return request(
        "zones",
        "apply" if apply else "preview",
        *(",".join(map(str, row)) for row in rows),
        expected=session,
    )


def overview(session):
    try:
        snap = request("summary", expected=session)
    except RuntimeError as exc:
        if str(exc) != "unknown command":
            raise
        return legacy_overview(session)
    st = snap["state"]
    st["elapsed_ms"] = snap["elapsed_ms"]
    st["busiest"] = sorted(snap["traffic"]["segments"], key=lambda r: r[5], reverse=True)[:12]
    st["warnings"] = [b for b in snap["alerts"]["sites_and_alerts"] if b[4:] != ["None", "None"]]
    st["budgets"] = snap["finance"]["budgets"]
    st["lines"] = snap["transit"]["lines"]
    return st


def district(session, x, z, radius=300, cells=160, zone="densehome"):
    """Propose serviced lots around existing roads. No mutations or simulation controls."""
    from math import dist

    if (
        not 40 <= radius <= 800
        or not 1 <= cells <= 512
        or zone not in ("residential", "densehome", "commercial", "office", "denseshop")
    ):
        raise ValueError("Invalid radius, cell count or zone")

    def read(*args):
        return request(*args, expected=session)

    center = (x, z)
    snap = overview(session)
    blocks = read("blocks")["blocks"]
    services = read("services")
    facilities = services["facilities"]
    park_id = next(
        (a[0] for a in services["catalog"] if a[1] == "Regular Park" and a[2] == "ParkAI" and a[7]), None
    )
    parks = [f[2] for f in facilities if is_park(f[1])]
    stops = [p for line in snap["lines"] for p in line["stops"]]
    busy = {s[0] for s in snap["busiest"] if s[5] >= 80}

    def nearest(p, pts):
        return min((dist(p, q) for q in pts), default=9999)

    def score(v):
        p = v[2]
        return (
            dist(center, p)
            + 0.25 * min(400, nearest(p, stops))
            + 0.2 * min(300, nearest(p, parks))
            - len(v[4]) * 0.75
        )

    near = sorted(
        (v for v in blocks if dist(center, v[2]) <= radius and len(v[4]) >= 12 and v[1] not in busy),
        key=score,
    )[:64]
    if not near:
        return dict(items=[], cells=0, reason="no suitable blocks")
    roads = list(dict.fromkeys(v[1] for v in near))
    sites = (
        read("sites", park_id, *roads)["sites"]
        if park_id is not None and nearest(center, parks) > 160
        else []
    )
    sites = sorted((s for s in sites if dist(center, s[3]) < radius), key=lambda s: dist(s[3], center))[
        :8
    ]
    points = [v[2] for v in near] + [s[3] for s in sites]
    checks = []
    for j in range(0, len(points), 32):
        checks.extend(read("survey", *[c for p in points[j : j + 32] for c in p])["points"])

    def clean(c):
        return all(c[2:6]) and c[6] == 0

    park = next((s for s, c in zip(sites, checks[len(near) :]) if clean(c)), None)
    reserved = [park[3]] if park else []
    items = []
    count = 0
    for (i, k, p, b, m), c in zip(near, checks):
        if not clean(c) or count + len(m) // 2 > cells or nearest(p, reserved) < 88:
            continue
        items.append(dict(block=i, build=b, mask=m, zone=zone))
        count += len(m) // 2
        if len(items) == 16:
            break
    curbs = []
    if nearest(center, stops) > 160:
        try:
            candidates = read("busstops", *roads)["candidates"]
        except RuntimeError as e:
            if "Bus unavailable" not in str(e):
                raise
            candidates = []
        for row in sorted(candidates, key=lambda row: dist(center, row[1])):
            if dist(center, row[1]) < radius and nearest(row[1], stops + [v[1] for v in curbs]) >= 130:
                curbs.append(row)
            if len(curbs) >= 3:
                break
    return dict(
        frame=snap["frame"],
        items=items,
        cells=count,
        park_asset=park_id,
        park_candidate=park,
        curbs=curbs,
        nearby_facilities=[f[1:3] for f in facilities if dist(center, f[2]) <= radius][:24],
    )


def legacy_overview(session):
    st = request("state", expected=session)
    if not st.get("revision"):
        raise RuntimeError("Reload with Rock City Bridge 4.1")
    roads = request("roads", expected=session)["segments"]
    st["busiest"] = sorted(roads, key=lambda r: r[5], reverse=True)[:12]
    st["warnings"] = [
        b
        for b in request("utilities", expected=session)["sites_and_alerts"]
        if b[4:] != ["None", "None"]
    ]
    for kind in ("budgets", "lines"):
        st[kind] = request(kind, expected=session)[kind]
    return st


def shore_preview(session, asset, x, z):
    if not 0 <= asset < 65536 or not (abs(x) <= 8640 and abs(z) <= 8640):
        raise ValueError("Invalid shoreline asset or position")
    return request("buildpreview", f"shore,{asset},{x:.2f},{z:.2f},0", expected=session)


def connect_preview(session, building, target=0):
    shore = request("shore", expected=session)["sites"]
    site = next((s for s in shore if s["id"] == building), None)
    if not site or not site["node"] or site["segments"]:
        raise ValueError("Need an unconnected shoreline facility with a pipe node")
    x, z = site["pipe_xz"]
    nodes = {}
    for link in request("utilities", expected=session)["links"]:
        if link[1] == "Water Pipe":
            nodes[link[2]] = link[4]
            nodes[link[3]] = link[5]
    choices = sorted(
        ((a - x) ** 2 + (b - z) ** 2, i, a, b)
        for i, (a, b) in nodes.items()
        if (not target or i == target) and 16**2 <= (a - x) ** 2 + (b - z) ** 2 <= 320**2
    )
    errors = []
    for _, i, a, b in choices[:8]:
        try:
            quote = request("buildpreview", f"pipe,{x},{z},{a},{b}", expected=session)
        except RuntimeError as exc:
            if not str(exc).startswith("Item 0:"):
                raise
            errors.append(str(exc))
            continue
        line = quote["items"][0]
        if (line["first"], line["last"]) != (site["node"], i):
            raise RuntimeError("Unexpected snapped endpoints")
        return dict(quote, building=building, target_node=i)
    raise ValueError(f"No reachable pipe junction within 16-320m {errors}")


def shore_scan(session, asset, x, z, dx, dz, count=8):
    """Sample a short bank without applying any quote. Requote the selected seed."""
    if not 1 <= count <= 16 or not 4 <= dx * dx + dz * dz <= 10000:
        raise ValueError("Use 1-16 samples spaced 2-100 m apart")
    candidates = []
    rejected = {}
    for i in range(count):
        a, b = x + i * dx, z + i * dz
        try:
            quote = shore_preview(session, asset, a, b)
        except RuntimeError as exc:
            if not str(exc).startswith("Item 0:"):
                raise
            reason = str(exc)[8:]
            rejected[reason] = rejected.get(reason, 0) + 1
            continue
        p = quote["items"][0]["from"]
        if not any(sum((u - v) ** 2 for u, v in zip(row["xz"], p)) < 4 for row in candidates):
            candidates.append(dict(seed=[a, b], xz=p, cost_cents=quote["total_cents"]))
    if candidates:
        survey = request("survey", *(v for row in candidates for v in row["xz"]), expected=session)
        for row, point in zip(candidates, survey["points"]):
            row["powered_at_center"] = point[5]
    return dict(candidates=candidates, rejected=rejected)
