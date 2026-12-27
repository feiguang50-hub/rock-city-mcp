"""Measure two route proposals against one deterministic, synthetic town. No game or SDK."""

import argparse
import json
import sys
from collections import Counter
from inspect import signature
from pathlib import Path
from random import Random
from statistics import median
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import planning


def run(repeat):
    rng = Random(140)
    corners = [[(i % 64) * 80, (i // 64) * 80] for i in range(4096)]
    roads = [[i, i, i + 1, [x - 35, z], [x + 35, z], 30, 70] for i, (x, z) in enumerate(corners, 1)]
    buildings = [
        [i, "Home", [rng.randrange(5050), rng.randrange(5050)], 2, 2, 0, "Residential"]
        for i in range(1, 6001)
    ]
    existing = rng.sample(corners, 240)
    primary = rng.sample(corners, 8)
    other = primary[:4] + rng.sample(corners, 4)
    calls = Counter()

    def read(command, *args):
        calls[command] += 1
        if command == "roads":
            return dict(segments=roads)
        if command == "footprints":
            return dict(buildings=buildings)
        if command == "lines":
            return dict(lines=[dict(type="Bus", stops=existing)])
        if command == "busstops":
            assert 0 < len(args) <= 64
            return dict(candidates=[[i, corners[i - 1], corners[i - 1]] for i in args])
        raise AssertionError(command)

    paired = "compare_points" in signature(planning.bus_plan).parameters
    timings = []
    for _ in range(repeat):
        calls.clear()
        start = perf_counter()
        if paired:
            first = planning.bus_plan(read, primary, 120, None, 150, compare_points=other)
            second = first["comparison"]
        else:
            first, second = [
                planning.bus_plan(read, route, 120, None, 150) for route in (primary, other)
            ]
        timings.append((perf_counter() - start) * 1000)
    metrics = {
        "baseline": first["before"],
        "routes": [
            {k: plan[k] for k in ("stops", "snapped", "projected")} for plan in (first, second)
        ],
    }
    print(
        f"{repeat} trials | median {median(timings):.1f} ms | bridge reads {sum(calls.values())} {dict(calls)}"
    )
    print(
        "Residential buildings in reach",
        *(x["covered"] for x in (first["before"], first["projected"], second["projected"])),
    )
    return metrics


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repeat", type=int, default=5)
    parser.add_argument("--json", action="store_true", help="Print complete comparable results")
    args = parser.parse_args()
    if not 1 <= args.repeat <= 100:
        parser.error("Choose 1 to 100 trials")
    metrics = run(args.repeat)
    if args.json:
        print(json.dumps(metrics, sort_keys=True))
