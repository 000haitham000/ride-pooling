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
from models.urgent_fleet_dispatcher import UrgentFleetDispatcher


def check(actual, expected, name):

    assert isclose(
        actual,
        expected,
        rel_tol=1e-3,
        abs_tol=1e-3
    ), f"{name}: expected {expected}, got {actual}"

    print(f"{name}: {actual:.4f} [PASSED]")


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


def test_original_urgent_acceptance():

    print("\n========== ORIGINAL URGENT EXAMPLE ==========")

    network = create_network()

    # ------------------------------------------
    # Fleet state at t = 3
    # ------------------------------------------

    v1 = Vehicle("V1", "A", capacity=4)
    v2 = Vehicle("V2", "E", capacity=4)

    v1.current_time = 3
    v1.current_load = 1

    v2.current_time = 3

    vehicles = [v1, v2]

    # ------------------------------------------
    # R1: already onboard and locked
    # ------------------------------------------

    r1 = Request(
        "R1", "A", "B", 0, network
    )

    r1.assign_to_vehicle("V1")
    r1.lock(0)

    r1_dropoff = Stop(
        "R1", "B", "dropoff", request=r1
    )

    # ------------------------------------------
    # R2: accepted on V1, but not locked
    # ------------------------------------------

    r2 = Request(
        "R2", "C", "D", 1, network
    )

    r2.assign_to_vehicle("V1")
    r2.set_promise(
        arrival_time=11,
        delay_allowance=6
    )

    r2_pickup = Stop(
        "R2", "C", "pickup", request=r2
    )

    r2_dropoff = Stop(
        "R2", "D", "dropoff", request=r2
    )

    v1.tour = [
        r1_dropoff,
        r2_pickup,
        r2_dropoff
    ]

    v1.set_next_stop(
        r1_dropoff,
        arrival_time=4
    )

    requests = {
        "R1": r1,
        "R2": r2
    }

    assert r1.is_locked
    assert not r2.is_locked

    print("Initial state: R1 locked on V1.")
    print("Initial state: R2 unlocked on V1.")

    # ------------------------------------------
    # U: urgent request arrives at t = 3
    # ------------------------------------------

    urgent_request = Request(
        "U",
        "B",
        "A",
        request_time=3,
        network=network,
        request_type="urgent"
    )

    requests["U"] = urgent_request

    dispatcher = UrgentFleetDispatcher(
        network=network,
        mu=0.5,
        omega=0.5,
        delay_allowance=6
    )

    # ------------------------------------------
    # Dispatch U
    # ------------------------------------------

    result = dispatcher.dispatch(
        vehicles=vehicles,
        request=urgent_request,
        requests=requests,
        future_requests=[],
        random_value=0.55
    )

    # ------------------------------------------
    # Verify urgent request acceptance
    # ------------------------------------------

    assert result["accepted"] is True
    assert result["escalated"] is False
    assert result["selected_vehicle"] == "V1"

    check(
        result["arrival_limit"],
        9.0,
        "U arrival limit"
    )

    check(
        result["probability"],
        0.7788,
        "U acceptance probability"
    )

    assert urgent_request.status == "accepted"

    check(
        urgent_request.promised_arrival,
        8.0,
        "U promised arrival"
    )

    check(
        urgent_request.deadline,
        8.0,
        "U deadline"
    )

    print("Test 1 passed: U accepted on V1.")

    # ------------------------------------------
    # Verify R2 relocation
    # ------------------------------------------

    relocation = result["relocation"]

    assert relocation is not None
    assert relocation["success"] is True

    assert r2.assigned_vehicle_id == "V2"

    check(
        relocation["arrival_time"],
        12.0,
        "R2 arrival after relocation"
    )

    assert r2.deadline == 17.0

    print("Test 2 passed: R2 relocated to V2.")

    # ------------------------------------------
    # Verify R1 remains locked on V1
    # ------------------------------------------

    assert r1.is_locked
    assert r1.assigned_vehicle_id == "V1"
    assert r1_dropoff in v1.tour

    print("Test 3 passed: R1 remains locked on V1.")

    # ------------------------------------------
    # Verify U is included in V1 tour
    # ------------------------------------------

    assert any(
        stop.request_id == "U"
        and stop.stop_type == "pickup"
        for stop in v1.tour
    )

    assert any(
        stop.request_id == "U"
        and stop.stop_type == "dropoff"
        for stop in v1.tour
    )

    print("Test 4 passed: U pickup and dropoff added to V1.")

    # ------------------------------------------
    # Final state
    # ------------------------------------------

    print("\nFinal assignments:")
    print("R1:", r1.assigned_vehicle_id)
    print("R2:", r2.assigned_vehicle_id)
    print("U :", urgent_request.assigned_vehicle_id)

    print("\nALL ORIGINAL URGENT ACCEPTANCE TESTS PASSED.")


if __name__ == "__main__":
    test_original_urgent_acceptance()

