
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
from models.urgent_fleet_dispatcher import UrgentFleetDispatcher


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


def test_original_urgent_escalation():

    print("\n========== ORIGINAL EXAMPLE: U* ESCALATION ==========")

    network = create_network()

    # ------------------------------------------
    # Fleet state at t = 5
    # ------------------------------------------

    v1 = Vehicle("V1", "B", capacity=4)
    v2 = Vehicle("V2", "E", capacity=4)

    v1.current_time = 5
    v1.current_load = 0

    v2.current_time = 5

    vehicles = [v1, v2]

    # ------------------------------------------
    # R1: already completed, remains locked
    # ------------------------------------------

    r1 = Request(
        "R1", "A", "B", 0, network
    )

    r1.assign_to_vehicle("V1")
    r1.lock(0)

    # ------------------------------------------
    # R2: V1 has started moving toward C
    # ------------------------------------------

    r2 = Request(
        "R2", "C", "D", 1, network
    )

    r2.assign_to_vehicle("V1")

    r2.set_promise(
        arrival_time=11,
        delay_allowance=6
    )

    r2.lock(4)

    r2_pickup = Stop(
        "R2", "C", "pickup", request=r2
    )

    r2_dropoff = Stop(
        "R2", "D", "dropoff", request=r2
    )

    v1.tour = [
        r2_pickup,
        r2_dropoff
    ]

    v1.set_next_stop(
        r2_pickup,
        arrival_time=7
    )

    requests = {
        "R1": r1,
        "R2": r2
    }

    assert r1.is_locked
    assert r2.is_locked

    print("Initial state: R1 locked.")
    print("Initial state: R2 locked on V1.")
    print("V1 is already moving toward C.")

    # ------------------------------------------
    # U*: urgent request arrives at t = 5
    # ------------------------------------------

    urgent_request = Request(
        "U*",
        "B",
        "A",
        request_time=5,
        network=network,
        request_type="urgent"
    )

    requests["U*"] = urgent_request

    dispatcher = UrgentFleetDispatcher(
        network=network,
        mu=0.5,
        omega=0.5,
        delay_allowance=6
    )

    # ------------------------------------------
    # Dispatch U*
    # ------------------------------------------

    result = dispatcher.dispatch(
        vehicles=vehicles,
        request=urgent_request,
        requests=requests,
        future_requests=[],
        random_value=0.55
    )

    # ------------------------------------------
    # Verify urgent arrival limit
    # ------------------------------------------

    assert result["arrival_limit"] == 11.0

    print(
        f"U* arrival limit: "
        f"{result['arrival_limit']:.4f} [PASSED]"
    )

    # ------------------------------------------
    # Verify escalation
    # ------------------------------------------

    assert result["accepted"] is False
    assert result["escalated"] is True

    print("Test 1 passed: U* was escalated.")

    # ------------------------------------------
    # Verify R2 was not relocated
    # ------------------------------------------

    assert r2.is_locked
    assert r2.assigned_vehicle_id == "V1"

    assert r2_pickup in v1.tour
    assert r2_dropoff in v1.tour

    assert not any(
        stop.request_id == "R2"
        for stop in v2.tour
    )

    print("Test 2 passed: Locked R2 was not relocated.")

    # ------------------------------------------
    # Verify R1 remains locked
    # ------------------------------------------

    assert r1.is_locked
    assert r1.assigned_vehicle_id == "V1"

    print("Test 3 passed: R1 locking was preserved.")

    # ------------------------------------------
    # Verify U* was not assigned
    # ------------------------------------------

    assert urgent_request.status == "escalated"

    assert urgent_request.assigned_vehicle_id is None

    print("Test 4 passed: U* was not assigned to any vehicle.")

    print("\nFinal assignments:")
    print("R1:", r1.assigned_vehicle_id)
    print("R2:", r2.assigned_vehicle_id)
    print("U*:", urgent_request.status)

    print("\nALL U* ESCALATION TESTS PASSED.")


if __name__ == "__main__":
    test_original_urgent_escalation()
