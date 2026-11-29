import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from models.network import Network
from models.request import Request
from models.vehicle import Vehicle
from models.stop import Stop
from models.fleet_dispatcher import FleetDispatcher
from models.precomputed_fleet_dispatcher import PrecomputedFleetDispatcher


def create_scenario():

    # Network
    network = Network(
        ["A", "B", "C", "D", "E"],
        roads=[
            ("A", "B", 4),
            ("B", "C", 3),
            ("C", "D", 4),
            ("D", "E", 3),
            ("A", "C", 6),
            ("C", "E", 5)
        ]
    )

    # Vehicles
    v1 = Vehicle("V1", "A", capacity=4)
    v2 = Vehicle("V2", "E", capacity=4)

    # Previously accepted request R1
    r1 = Request(
        "R1", "A", "B",
        request_time=0,
        network=network
    )

    r1.status = "accepted"
    r1.set_promise(4, 6)

    # V1 is committed to dropping off R1 at B at time 4
    r1_dropoff = Stop("R1", "B", "dropoff")

    v1.current_time = 1
    v1.current_load = 1
    v1.set_next_stop(r1_dropoff, arrival_time=4)

    v2.current_time = 1

    # New request R2
    r2 = Request(
        "R2", "C", "D",
        request_time=1,
        network=network
    )

    requests = {
        "R1": r1,
        "R2": r2
    }

    # Future requests arriving at time 3
    future_requests = [
        Request("F1", "D", "E", 3, network),
        Request("F2", "E", "C", 3, network),
        Request("F3", "A", "C", 3, network),
        Request("F4", "B", "D", 3, network)
    ]

    return network, [v1, v2], r2, requests, future_requests


def run_b1():

    network, vehicles, request, requests, future_requests = (
        create_scenario()
    )

    dispatcher = FleetDispatcher(
        network=network,
        mu=0.5,
        omega=0.5,
        delay_allowance=6
    )

    result = dispatcher.dispatch(
        vehicles,
        request,
        requests,
        future_requests,
        random_value=0.30
    )

    return result


def run_b2():

    network, vehicles, request, requests, future_requests = (
        create_scenario()
    )

    dispatcher = PrecomputedFleetDispatcher(
        network=network,
        mu=0.5,
        omega=0.5,
        delay_allowance=6
    )

    result = dispatcher.dispatch(
        vehicles,
        request,
        requests,
        future_requests,
        random_value=0.30
    )

    return result, dispatcher



def test_b1_b2_exact_equivalence():

    b1 = run_b1()
    b2, _ = run_b2()

    assert b1["selected_vehicle"] == b2["selected_vehicle"]
    assert b1["accepted"] == b2["accepted"]

    options_b2 = {
        option["vehicle"].vehicle_id: option
        for option in b2["options"]
    }

    for option_b1 in b1["options"]:
        vehicle_id = option_b1["vehicle"].vehicle_id
        option_b2 = options_b2[vehicle_id]
        for key in ("probability", "potential", "score"):
            assert abs(option_b1[key] - option_b2[key]) < 1e-12


def main():

    print("\n========== B1 VS B2 COMPARISON ==========")

    # Run B1
    b1 = run_b1()

    # Run B2
    b2, dispatcher_b2 = run_b2()

    print("\n---------- B1: Potential-aware ----------")
    print("Selected vehicle:", b1["selected_vehicle"])
    print("Accepted:", b1["accepted"])

    print("\n---------- B2: Proposed Core ----------")
    print("Selected vehicle:", b2["selected_vehicle"])
    print("Accepted:", b2["accepted"])

    # Compare selected vehicle
    assert b1["selected_vehicle"] == b2["selected_vehicle"]
    print("\nSelected vehicle comparison: PASSED")

    # Compare acceptance decision
    assert b1["accepted"] == b2["accepted"]
    print("Acceptance decision comparison: PASSED")

    # Compare all vehicle options
    for option_b1 in b1["options"]:

        vehicle_id = option_b1["vehicle"].vehicle_id

        option_b2 = next(
            option for option in b2["options"]
            if option["vehicle"].vehicle_id == vehicle_id
        )

        assert abs(
            option_b1["probability"] - option_b2["probability"]
        ) < 1e-9

        assert abs(
            option_b1["potential"] - option_b2["potential"]
        ) < 1e-9

        assert abs(
            option_b1["score"] - option_b2["score"]
        ) < 1e-9

        print(
            f"{vehicle_id}: P, PT and Score comparison PASSED"
        )

    # Online dispatch prepares once and deliberately bypasses cache-key
    # construction; the explicit cached API is covered by test_precomputation.
    print("\n---------- Precomputation Build ----------")
    print("Preparation count:", dispatcher_b2.precomputation.preparation_count)
    print("Cache misses:", dispatcher_b2.precomputation.cache_misses)
    print("Cache hits:", dispatcher_b2.precomputation.cache_hits)

    assert dispatcher_b2.precomputation.preparation_count == 1
    assert dispatcher_b2.precomputation.cache_misses == 0
    assert dispatcher_b2.precomputation.cache_hits == 0

    print("Single online precomputation build without cache lookup: PASSED")

    print("\n========================================")
    print("ALL B1 VS B2 COMPARISON TESTS PASSED")
    print("========================================")


if __name__ == "__main__":
    main()
