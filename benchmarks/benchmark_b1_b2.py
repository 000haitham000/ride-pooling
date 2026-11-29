"""Repeatable micro-benchmark for B1 vs B2 potential computation.

Run from the project root:
    python benchmarks/benchmark_b1_b2.py --repeats 100

B1 performs one Potential.calculate call per excluded vehicle.
B2 prepares all leave-one-out results using the shared top-two envelope.
All comparisons assert numerical equivalence before reporting timings.
"""
import argparse
import statistics
import time
import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from models.network import Network
from models.vehicle import Vehicle
from models.request import Request
from models.potential import Potential
from models.precomputation import Precomputation


def make_case(vehicle_count, future_count):
    network = Network(
        ["A", "B", "C", "D", "E"],
        [("A", "B", 4), ("B", "C", 3), ("C", "D", 4),
         ("D", "E", 3), ("A", "C", 6), ("C", "E", 5)],
    )
    locations = ["A", "B", "C", "D", "E"]
    vehicles = [
        Vehicle(f"V{i}", locations[i % len(locations)], 4,
                current_time=10 + i * 0.1)
        for i in range(vehicle_count)
    ]
    futures = [
        Request(f"F{i}", locations[i % 5], locations[(i + 2) % 5],
                12 + i, network)
        for i in range(future_count)
    ]
    return network, vehicles, futures


def benchmark_case(vehicle_count, future_count, repeats):
    network, vehicles, futures = make_case(vehicle_count, future_count)
    potential = Potential(network)
    precomputation = Precomputation(network)

    # Correctness check first.
    b2 = precomputation.prepare(vehicles, futures)
    for vehicle in vehicles:
        b1 = potential.calculate(vehicles, vehicle.vehicle_id, futures)
        assert abs(b1["potential"] - b2[vehicle.vehicle_id]["potential"]) < 1e-12

    b1_times, b2_times = [], []
    for _ in range(repeats):
        start = time.perf_counter()
        for vehicle in vehicles:
            potential.calculate(vehicles, vehicle.vehicle_id, futures)
        b1_times.append(time.perf_counter() - start)

        precomputation.clear_cache()
        start = time.perf_counter()
        precomputation.prepare(vehicles, futures)
        b2_times.append(time.perf_counter() - start)

    b1_median = statistics.median(b1_times)
    b2_median = statistics.median(b2_times)
    speedup = b1_median / b2_median if b2_median else float("inf")
    print(
        f"Vehicles={vehicle_count:>2}, future_requests={future_count:>2} | "
        f"B1 median={b1_median * 1e3:.4f} ms | "
        f"B2 median={b2_median * 1e3:.4f} ms | "
        f"B1/B2={speedup:.2f}x"
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--repeats", type=int, default=100)
    args = parser.parse_args()
    if args.repeats < 10:
        raise ValueError("Use at least 10 repeats for a useful timing estimate")
    print("B1/B2 exact-potential benchmark (microbenchmark)")
    for vehicle_count in (3, 5, 10, 20, 40):
        benchmark_case(vehicle_count, 10, args.repeats)


if __name__ == "__main__":
    main()
