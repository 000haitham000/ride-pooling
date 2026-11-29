import os
import sys

PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))
)

if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from models.network import Network
from models.request import Request
from models.vehicle import Vehicle
from models.stop import Stop
from models.fleet_dispatcher import FleetDispatcher


def create_network():

    locations = ["A", "B", "C", "D", "E"]

    roads = [
        ("A", "B", 4),
        ("B", "C", 3),
        ("C", "D", 4),
        ("D", "E", 3),
        ("A", "C", 6),
        ("C", "E", 5)
    ]

    return Network(locations, roads)


def create_future_requests(network, request_time):

    return [
        Request("F1", "D", "E", request_time, network),
        Request("F2", "E", "C", request_time, network),
        Request("F3", "A", "C", request_time, network),
        Request("F4", "B", "D", request_time, network)
    ]


def run_scenario(omega, algorithm_name):

    print(f"\n========== {algorithm_name} ==========")

    network = create_network()

    v1 = Vehicle("V1", "A", capacity=4)
    v2 = Vehicle("V2", "E", capacity=4)

    vehicles = [v1, v2]

    dispatcher = FleetDispatcher(
        network=network,
        mu=0.5,
        omega=omega,
        delay_allowance=6
    )

    requests = {}

    # STEP 1: R1
    r1 = Request(
        "R1", "A", "B", 0, network
    )

    requests["R1"] = r1

    result1 = dispatcher.dispatch(
        vehicles=vehicles,
        request=r1,
        requests=requests,
        future_requests=create_future_requests(network, 2),
        random_value=0.42
    )

    selected_r1 = result1["selected_vehicle"]

    # Prepare fleet state at t = 1
    r1_dropoff = Stop("R1", "B", "dropoff")

    v1.current_location = "A"
    v1.current_time = 1
    v1.current_load = 1

    v1.tour = [r1_dropoff]

    v1.set_next_stop(
        r1_dropoff,
        arrival_time=4
    )

    v2.current_time = 1

    # STEP 2: R2
    r2 = Request(
        "R2", "C", "D", 1, network
    )

    requests["R2"] = r2

    result2 = dispatcher.dispatch(
        vehicles=vehicles,
        request=r2,
        requests=requests,
        future_requests=create_future_requests(network, 3),
        random_value=0.30
    )

    selected_r2 = result2["selected_vehicle"]

    print(f"R1 selected vehicle: {selected_r1}")
    print(f"R1 accepted: {result1['accepted']}")

    print(f"R2 selected vehicle: {selected_r2}")
    print(f"R2 accepted: {result2['accepted']}")

    return {
        "algorithm": algorithm_name,
        "R1_vehicle": selected_r1,
        "R1_accepted": result1["accepted"],
        "R2_vehicle": selected_r2,
        "R2_accepted": result2["accepted"],
        "R2_V1_P": next(
            option["probability"]
            for option in result2["options"]
            if option["vehicle"].vehicle_id == "V1"
        ),
        "R2_V2_P": next(
            option["probability"]
            for option in result2["options"]
            if option["vehicle"].vehicle_id == "V2"
        ),
        "R2_V1_Score": next(
            option["score"]
            for option in result2["options"]
            if option["vehicle"].vehicle_id == "V1"
        ),
        "R2_V2_Score": next(
            option["score"]
            for option in result2["options"]
            if option["vehicle"].vehicle_id == "V2"
        )
    }


def test_baseline_comparison():

    # B0: Greedy
    greedy = run_scenario(
        omega=0,
        algorithm_name="B0 - Greedy Insertion"
    )

    # B1: Potential-aware
    potential_aware = run_scenario(
        omega=0.5,
        algorithm_name="B1 - Potential-aware"
    )

    # Check R1 decisions
    assert greedy["R1_vehicle"] == "V1"
    assert potential_aware["R1_vehicle"] == "V1"

    # Check R2 decisions
    assert greedy["R2_vehicle"] == "V2"
    assert potential_aware["R2_vehicle"] == "V1"

    # Both algorithms accept both requests
    assert greedy["R1_accepted"] is True
    assert greedy["R2_accepted"] is True

    assert potential_aware["R1_accepted"] is True
    assert potential_aware["R2_accepted"] is True

    # P must be identical in both algorithms
    assert abs(
        greedy["R2_V1_P"] - potential_aware["R2_V1_P"]
    ) < 1e-6

    assert abs(
        greedy["R2_V2_P"] - potential_aware["R2_V2_P"]
    ) < 1e-6

    # Display comparison
    print("\n========== BASELINE COMPARISON ==========")

    print(
        f"{'Metric':<20}"
        f"{'B0 Greedy':<18}"
        f"{'B1 Potential-aware':<20}"
    )

    print("-" * 58)

    print(
        f"{'R1 Vehicle':<20}"
        f"{greedy['R1_vehicle']:<18}"
        f"{potential_aware['R1_vehicle']:<20}"
    )

    print(
        f"{'R2 Vehicle':<20}"
        f"{greedy['R2_vehicle']:<18}"
        f"{potential_aware['R2_vehicle']:<20}"
    )

    print(
        f"{'R2 V1 Score':<20}"
        f"{greedy['R2_V1_Score']:<18.4f}"
        f"{potential_aware['R2_V1_Score']:<20.4f}"
    )

    print(
        f"{'R2 V2 Score':<20}"
        f"{greedy['R2_V2_Score']:<18.4f}"
        f"{potential_aware['R2_V2_Score']:<20.4f}"
    )

    print("\nComparison test passed.")
    print("The Potential component changed the R2 vehicle selection.")


if __name__ == "__main__":
    test_baseline_comparison()
