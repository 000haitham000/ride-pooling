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
from models.request_relocator import RequestRelocator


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


def test_original_example_relocation():

    print("\n========== ORIGINAL EXAMPLE: R2 RELOCATION ==========")

    network = create_network()

    # --------------------------------------------------
    # STEP 1: Initial fleet
    # --------------------------------------------------

    v1 = Vehicle("V1", "A", capacity=4)
    v2 = Vehicle("V2", "E", capacity=4)

    v1.current_time = 1
    v1.current_load = 1

    v2.current_time = 1

    vehicles = [v1, v2]

    # --------------------------------------------------
    # STEP 2: R1 is already onboard and locked
    # --------------------------------------------------

    r1 = Request(
        "R1", "A", "B", 0, network
    )

    r1.assign_to_vehicle("V1")
    r1.lock(0)

    r1_dropoff = Stop(
        "R1", "B", "dropoff", request=r1
    )

    v1.tour = [r1_dropoff]

    v1.set_next_stop(
        r1_dropoff,
        arrival_time=4
    )

    # --------------------------------------------------
    # STEP 3: R2 was accepted by V1 at t = 1
    # --------------------------------------------------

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

    original_v1_tour = v1.tour.copy()
    original_v2_tour = v2.tour.copy()

    assert r1.is_locked is True
    assert r2.is_locked is False
    assert r2.assigned_vehicle_id == "V1"

    print("Initial state: R1 locked on V1.")
    print("Initial state: R2 assigned to V1 and not locked.")

    # --------------------------------------------------
    # STEP 4: Relocate R2 from V1 to V2 at t = 1
    # --------------------------------------------------

    relocator = RequestRelocator(network)

    result = relocator.relocate(
        request=r2,
        source_vehicle=v1,
        target_vehicle=v2,
        requests={
            "R1": r1,
            "R2": r2
        }
    )

    assert result["success"] is True

    # --------------------------------------------------
    # STEP 5: Verify assignments and tours
    # --------------------------------------------------

    assert r2.assigned_vehicle_id == "V2"
    assert r2.is_locked is False

    assert r1.is_locked is True
    assert r1.assigned_vehicle_id == "V1"

    assert r1_dropoff in v1.tour
    assert r2_pickup not in v1.tour
    assert r2_dropoff not in v1.tour

    assert any(
        stop.request_id == "R2"
        and stop.stop_type == "pickup"
        for stop in v2.tour
    )

    assert any(
        stop.request_id == "R2"
        and stop.stop_type == "dropoff"
        for stop in v2.tour
    )

    print("Test 1 passed: R1 remains locked on V1.")
    print("Test 2 passed: R2 assignment changed to V2.")
    print("Test 3 passed: R2 stops removed from V1.")
    print("Test 4 passed: R2 pickup and dropoff added to V2.")

    # --------------------------------------------------
    # STEP 6: Verify R2 arrival time
    # --------------------------------------------------
    
    check(
    result["arrival_time"],
    10.0,
    "R2 arrival after relocation"
)

    assert result["arrival_time"] <= r2.deadline

    print("Test 5 passed: R2 deadline is respected.")

    # --------------------------------------------------
    # STEP 7: Verify locked R1 stops were preserved
    # --------------------------------------------------

    assert v1.tour[0] is r1_dropoff

    print("Test 6 passed: Original locked stop preserved.")

    print("\nALL R2 RELOCATION TESTS PASSED.")


if __name__ == "__main__":
    test_original_example_relocation()
