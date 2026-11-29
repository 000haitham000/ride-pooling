"""End-to-end repeated timing for the deterministic four-algorithm scenario."""
import argparse
import json
import os
import statistics
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from run_full_scenario import run_algorithm


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeats", type=int, default=100)
    parser.add_argument("--scenario", default=os.path.join(ROOT, "scenarios", "full_scenario.json"))
    args = parser.parse_args()
    if args.repeats < 10:
        raise ValueError("Use at least 10 repeats")
    with open(args.scenario, encoding="utf-8") as stream:
        scenario = json.load(stream)

    b1 = run_algorithm(scenario, "B1 - Potential-aware")
    b2 = run_algorithm(scenario, "B2 - Precomputation")
    for row1, row2 in zip(b1["requests"], b2["requests"]):
        for key in ("selected_vehicle", "accepted", "probability", "potential", "score", "arrival_time"):
            x, y = row1.get(key), row2.get(key)
            if isinstance(x, (int, float)) and isinstance(y, (int, float)):
                assert abs(x - y) < 1e-12, (row1["request"], key, x, y)
            else:
                assert x == y, (row1["request"], key, x, y)

    timings = {"B1 - Potential-aware": [], "B2 - Precomputation": []}
    for _ in range(args.repeats):
        for name in timings:
            start = time.perf_counter()
            run_algorithm(scenario, name)
            timings[name].append(time.perf_counter() - start)

    print("Full-scenario end-to-end benchmark; B1/B2 decisions verified identical")
    for name, values in timings.items():
        print(
            f"{name}: median={statistics.median(values) * 1e3:.4f} ms, "
            f"mean={statistics.mean(values) * 1e3:.4f} ms, "
            f"stdev={statistics.stdev(values) * 1e3:.4f} ms"
        )
    ratio = statistics.median(timings["B1 - Potential-aware"]) / statistics.median(timings["B2 - Precomputation"])
    print(f"Median end-to-end speedup B1/B2: {ratio:.2f}x")


if __name__ == "__main__":
    main()
