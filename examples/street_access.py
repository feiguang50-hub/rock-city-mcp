"""Replay a local atlas without launching the game or exporting a save."""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from access import Streets, report
from planning import is_park


def analyze(data, radius, legacy):
    if data["frame"] != data["end"] or data.get("paused_capture") is False:
        raise ValueError("Use a paused capture from a single frame.")
    if not 10 <= radius <= 2000:
        raise ValueError("Use a 10-2000 m radius")
    paths = {key: path for key, _, path in data["roads"]}
    notes = []
    if "street_nodes" in data:
        edges = [(i, a, b, paths[i]) for i, a, b in data["street_nodes"]]
    elif legacy:
        edges = [(i, tuple(path[0]), tuple(path[-1]), path) for i, path in paths.items()]
        notes.append(
            "Inferred junctions from identical endpoints. Road classes and flags unavailable."
        )
    else:
        raise ValueError(
            "Missing street nodes. Use --legacy for approximate results from older exports."
        )
    if "bus_stops" in data:
        stops = data["bus_stops"]
    elif legacy:
        stops = [p for _, _, p in data["stops"]]
        notes.append("All transit stops treated as bus stops. Check line types against the save.")
    else:
        raise ValueError("No typed bus stops. Use --legacy only for bus-only cities.")
    if "active_parks" in data:
        parks = data["active_parks"]
    else:
        parks = [b[2] for b in data["buildings"] if b[6] == "Beautification" and is_park(b[1])]
        notes.append("Parks are identified from building names. Operating status is unknown.")
    homes = [(b[0], b[2]) for b in data["buildings"] if b[6] == "Residential"]
    net = Streets(edges)
    return {
        "frame": data["frame"],
        "limits": notes,
        "bus": report(net, homes, stops, radius),
        "park": report(net, homes, parks, radius),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--radius", type=int, default=400)
    parser.add_argument(
        "--legacy", action="store_true", help="Infer junctions and use untyped transit stops"
    )
    args = parser.parse_args()
    result = analyze(
        json.loads(args.snapshot.read_text(encoding="utf-8-sig")), args.radius, args.legacy
    )
    print(json.dumps(result, indent=2, ensure_ascii=False))
