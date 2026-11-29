import os
import sys
from math import isclose

PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))
)

if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from models.network import Network
from models.request import Request
from models.vehicle import Vehicle
from models.stop import Stop
from models.potential import Potential
from models.precomputation import Precomputation


def check(actual, expected, name):

    assert isclose(
        actual,
        expected,
        rel_tol=1e-3,
        abs_tol=1e-3
    ), f"{name}: expected {expected}, got {actual}"

    print(f"{name}: {actual:.4f} [PASSED]")


def test_precomputation():

    locations = ["A", "B", "C", "D", "E"]

    roads = [
        ("A", "B", 4),
        ("B", "C", 3),
        ("C", "D", 4),
        ("D", "E", 3),
        ("A", "C", 6),
        ("C", "E", 5)
    ]

    network = Network(locations, roads)

    # Create fleet state at t = 1

    v1 = Vehicle(
        "V1",
        "A",
        capacity=4,
        current_time=1,
        current_load=1
    )

    v2 = Vehicle(
        "V2",
        "E",
        capacity=4,
        current_time=1,
        current_load=0
    )

    r1_dropoff = Stop(
        "R1",
        "B",
        "dropoff"
    )

    v1.tour = [r1_dropoff]

    v1.set_next_stop(
        r1_dropoff,
        arrival_time=4
    )

    vehicles = [v1, v2]

    # Future requests at t = 3

    future_requests = [
        Request("F1", "D", "E", 3, network),
        Request("F2", "E", "C", 3, network),
        Request("F3", "A", "C", 3, network),
        Request("F4", "B", "D", 3, network)
    ]

    # Original Potential
    original_potential = Potential(
        network,
        mu=0.5
    )

    # Precomputation
    precomputation = Precomputation(
        network,
        mu=0.5
    )

    print("\n========== PRECOMPUTATION TEST ==========")

    # Test 1: Exclude V1
    original_v1 = original_potential.calculate(
        vehicles,
        excluded_vehicle_id="V1",
        future_requests=future_requests
    )

    cached_v1 = precomputation.calculate(
        vehicles,
        excluded_vehicle_id="V1",
        future_requests=future_requests
    )

    check(
        original_v1["potential"],
        0.6428,
        "Original PT excluding V1"
    )

    check(
        cached_v1["potential"],
        original_v1["potential"],
        "Precomputed PT excluding V1"
    )

    # Test 2: Exclude V2
    original_v2 = original_potential.calculate(
        vehicles,
        excluded_vehicle_id="V2",
        future_requests=future_requests
    )

    cached_v2 = precomputation.calculate(
        vehicles,
        excluded_vehicle_id="V2",
        future_requests=future_requests
    )

    check(
        original_v2["potential"],
        0.5454277649,
        "Original PT excluding V2"
    )

    check(
        cached_v2["potential"],
        original_v2["potential"],
        "Precomputed PT excluding V2"
    )

    # Test 3: Cache reuse
    assert precomputation.cache_misses == 1
    assert precomputation.cache_hits == 1

    print("Cache reuse test passed.")

    # Test 4: Cache invalidation after vehicle state changes

    v2.current_time = 2

    precomputation.calculate(
        vehicles,
        excluded_vehicle_id="V1",
        future_requests=future_requests
    )

    assert precomputation.cache_misses == 2

    print("Cache invalidation test passed.")

    print("\n========================================")
    print("ALL PRECOMPUTATION TESTS PASSED")
    print("========================================")


if __name__ == "__main__":
    test_precomputation()
