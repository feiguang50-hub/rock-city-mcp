"""One read-only decision from the same paused city. Never order construction here."""

from math import inf

import horizon
import metro
import review
from access import Streets, live_edges
from planning import chunks, street_network, survey, warning_counts


def fire_access(read, roads, point):
    """Inspect one incident. The street graph has no turn restrictions or response times."""
    live, details = street_network(read, roads)
    network = Streets(live_edges(roads, details, include_blocked=True))
    svc = read("services")
    frontage = next((v[3] for v in svc["facilities"] if v[2] == point), None)
    origin = network.attach(point, frontage)
    if not origin:
        return dict(reason="Incident has no street match")
    stations = [v for v in svc["facilities"] if v[1] in ("Fire House", "Fire Station")
                and "Active" in v[4].split(", ")]
    reach = network.distances([origin])
    current = min((reach(network.attach(v[2], v[3])) for v in stations), default=inf)
    open_reach = live.distances([live.attach(point, origin.segment)])
    accessible = min((open_reach(live.attach(v[2], v[3])) for v in stations), default=inf)
    out = dict(active_standard_stations=len(stations), frontage=origin.segment,
               frontage_blocked=origin.segment not in live.ends,
               open_streets_m=round(accessible) if accessible < inf else None,
               if_unblocked_m=round(current) if current < inf else None)
    asset = next((a for a in svc["catalog"] if a[1:3] == ["Fire House", "FireStationAI"] and a[7]), None)
    if current < 1000 or not asset or (current == inf and stations):
        return out
    near = sorted((reach(network.attach(p, k)), k) for k, p in network.midpoints.items())
    ids = [k for d, k in near if d < min(current, 1600) and k in live.ends][:192]
    sites = [v for g in chunks(ids, 48) for v in read("sites", asset[0], *g)["sites"]]
    ranked = sorted((reach(network.attach(v[3], v[2])), v) for v in sites)
    choices = [v for d, v in ranked if d < current and d <= 1000]
    for block, offset, k, p, _ in survey(read, choices[:32], 3):
        out["candidate"] = dict(
            asset=asset[0], name=asset[1], block=block, offset=offset, segment=k, point=p,
            cost_cents=asset[5], if_unblocked_m=round(reach(network.attach(p, k))),
        )
        break
    return out


def traffic_summary(traffic):
    result = {k: traffic[k] for k in ("samples", "mean_flow", "minimum_flow")}
    if traffic["samples"] >= 3:
        result["dense_m"] = traffic["dense_m"]
    return result


def assess(read, mode, target=0, history=(), observations=None, expected_frame=None):
    if not 0 <= target <= 1000000:
        raise ValueError("Use target 0 for current population or up to 1000000")
    snap = read("summary")
    s = snap["state"]
    if expected_frame is not None and (not s["paused"] or expected_frame != s["frame"]):
        raise ValueError("City changed after watch")
    out = dict(city=review.pulse(read, snap), target=target or s["population"])
    editable = mode in ("play", "focus")

    stopped = expected_frame is not None and s["run_status"] not in ("elapsed", "population")

    def finish(reason, tool=None, **args):
        out["reason"] = reason
        if tool:
            out["inspect"] = dict(tool="city_" + tool, args=dict(session=s["session"], **args))
        if s["paused"] and not s["forced"]:
            end = read("state")
            if not end["paused"] or end["forced"] or end["frame"] != s["frame"]:
                raise ValueError("Pause or frame changed during assessment")
        return out

    if history:
        rows = snap["traffic"]["segments"]
        traffic, _ = review.traffic(rows, {}, [], [*history, review.sample(s, rows)], None)
        out["traffic"] = traffic_summary(traffic)
    if s["forced"]:
        return finish(review.FORCED_PAUSE)
    if not s["paused"]:
        return finish("Pause before planning." if editable else "Planning needs a paused snapshot.")
    warnings = warning_counts(snap["alerts"]["sites_and_alerts"])
    urgent = [k for k in ("Fire", "Flood", "Electricity", "Water", "Sewage", "NoFuel", "FatalProblem") if warnings[k]]
    if urgent:
        out["urgent"] = urgent
        examples = []
        for row in snap["alerts"]["sites_and_alerts"]:
            flags = warning_counts([row])
            issues = [k for k in urgent if flags[k]]
            if issues:
                examples.append(dict(building=row[0], name=row[1], point=row[2], issues=issues))
        examples.sort(key=lambda v: urgent.index(v["issues"][0]))
        out["incidents"] = examples[:4]
        if "Fire" in urgent:
            out["fire_access"] = fire_access(read, snap["traffic"]["segments"], examples[0]["point"])
            candidate = out["fire_access"].get("candidate")
            if (candidate and editable and not stopped and s["delta_cents"] >= 0
                    and s["cash_cents"] >= candidate["cost_cents"] + 500000):
                return finish("Check access to this fire. Street distance to standard stations only. "
                              "A closer site does not guarantee dispatch.", "service_preview",
                              **{k: candidate[k] for k in ("asset", "block", "offset")})
        return finish("Check critical warnings before expanding.", "nearby" if mode != "demo" else None,
                      point=examples[0]["point"], radius=200)
    if stopped:
        return finish(f"Watch stopped on {s['run_status']}. Check the stop condition before another run.")
    if mode != "demo":
        if read("repairs")["items"]:
            return finish("Inspect collapsed structures before planning.", "repairs")
        waste = metro.dispatch(read("waste"), warnings["Garbage"])
        out["waste"] = {key: waste[key] for key in ("landfill_pct", "alerts", "reason")}
        if (warnings["Garbage"] or any(v["emptying"] for v in waste["landfills"])
                or any(v["pct"] >= 98 for v in waste["landfills"])):
            return finish("Check collection and transfers before expanding.", "dispatch")
    if not s["population"]:
        return finish("Check the first road connection, water, power and zoning before projecting growth.")
    if s["cash_cents"] <= 0 or s["delta_cents"] < 0:
        return finish("Review finances before adding upkeep.")
    svc = read("services")
    goal = max(s["population"], target)
    limits = horizon.project(s, svc, goal, 12)["limits"]
    out["needs"] = {k: v["add_capacity"] for k, v in limits.items() if v["add_capacity"]}
    out["seats"] = {k: svc[k] for k in horizon.SCHOOLS}
    if any(k in out["needs"] or not limits[k]["capacity"] for k in horizon.UTILITIES):
        return finish("Check utility capacity and connections. Projection retains a 12% margin.",
                      "horizon" if mode != "demo" else None, target=goal)
    if target and s["population"] >= target:
        return finish("Population goal reached. Verify services and save separately if authorized.")
    school = next((k for k in sorted(horizon.SCHOOLS, key=lambda k: -out["needs"].get(k, 0))
                   if k in out["needs"]), None)
    name = {"primary": "Elementary School", "secondary": "High School"}.get(school)
    plan = review.plan(read, history, observations, snap=snap, svc=svc, school=name)
    traffic, green = plan["traffic"], plan["green"]
    out["traffic"] = traffic_summary(traffic)
    out["trees"] = dict(metres=green["tree_m"], components=green["components"])
    if traffic["mean_flow"] < 85:
        return finish("Review traffic over multiple frames before construction.", "review", detail="plan")
    if school and not plan["schools"]:
        return finish(f"Projected {school} shortage. No suitable surveyed campus found. Reserve space.")
    link = next(iter(green["options"]), None)
    site = next(iter(plan["schools"] or plan["parks"]), None)
    if site and (school or not link or not link["joined_components"]):
        out["proposal"] = site
        if s["cash_cents"] < site["cost_cents"] + 500000:
            return finish("Keep a 500000-cent reserve. Defer the purchase.")
        reason = ("Projected school shortage. Check capacity and access after opening." if school else
                  "Increase estimated street access to parks. Check activation and reach after opening.")
        return finish(reason, "service_preview" if editable else None,
                      **{k: site[k] for k in ("asset", "block", "offset")})
    if link:
        out["proposal"] = link
        if traffic["samples"] < 3:
            return finish("Verify low traffic over a window before changing roads.")
        return finish("Check the tree connection and traffic again after the upgrade.",
                      "road_batch_preview" if editable else None,
                      segments=link["segments"], target=green["target"])
    return finish("No suitable park or tree link found. Check capacity and infill before expanding.",
                  "horizon" if mode != "demo" else None, target=goal)
