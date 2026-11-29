import argparse
import json
import statistics
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from run_full_scenario import run_algorithm


def main():
    parser = argparse.ArgumentParser(
        description="Repeated deterministic benchmark for B3 proactive urgent reserve."
    )
    parser.add_argument(
        "--scenario",
        default="scenarios/full_scenario.json",
        help="Scenario JSON path relative to the project root.",
    )
    parser.add_argument("--repeats", type=int, default=30)
    parser.add_argument(
        "--output",
        default="results/b3_reserve_benchmark.json",
        help="Output JSON path relative to the project root.",
    )
    args = parser.parse_args()

    if args.repeats < 2:
        raise ValueError("Use at least two repeats to report timing variability.")

    root = Path(__file__).resolve().parents[1]
    scenario_path = root / args.scenario
    output_path = root / args.output
    data = json.loads(scenario_path.read_text(encoding="utf-8"))

    results = [run_algorithm(data, "B3 - Urgent Extension") for _ in range(args.repeats)]
    runtimes = [result["summary"]["runtime_seconds"] for result in results]
    summaries = [result["summary"] for result in results]
    decisions = [
        tuple((row["request"], row["accepted"], row["selected_vehicle"]) for row in result["requests"])
        for result in results
    ]

    if any(decision != decisions[0] for decision in decisions[1:]):
        raise RuntimeError("B3 decisions changed across identical deterministic repeats.")

    report = {
        "algorithm": "B3 - Urgent Extension",
        "scenario": str(args.scenario),
        "repeats": args.repeats,
        "deterministic_decisions": True,
        "normal_accepted": summaries[0]["normal_accepted"],
        "urgent_accepted": summaries[0]["urgent_accepted"],
        "urgent_escalated": summaries[0]["urgent_escalated"],
        "runtime_seconds": {
            "mean": statistics.mean(runtimes),
            "median": statistics.median(runtimes),
            "stdev": statistics.stdev(runtimes),
            "min": min(runtimes),
            "max": max(runtimes),
        },
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    print(f"Saved benchmark: {output_path}")


if __name__ == "__main__":
    main()
