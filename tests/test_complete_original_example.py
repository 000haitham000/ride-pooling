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
from models.fleet_dispatcher import FleetDispatcher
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


def create_future_requests(network, request_time):

    return [
        Request("F1", "D", "E", request_time, network),
        Request("F2", "E", "C", request_time, network),
        Request("F3", "A", "C", request_time, network),
        Request("F4", "B", "D", request_time, network)
    ]


def test_complete_original_example():

    print("\n========== COMPLETE ORIGINAL EXAMPLE ==========")

    network = create_network()

    v1 = Vehicle("V1", "A", capacity=4)
    v2 = Vehicle("V2", "E", capacity=4)

    vehicles = [v1, v2]

    requests = {}

    normal_dispatcher = FleetDispatcher(
        network,
        mu=0.5,
        omega=0.5,
        delay_allowance=6
    )

    urgent_dispatcher = UrgentFleetDispatcher(
        network,
        mu=0.5,
        omega=0.5,
        delay_allowance=6
    )

    # ==========================================
    # EVENT 1: R1 arrives at t = 0
    # ==========================================

    print("\n---------- EVENT 1: R1 at t=0 ----------")

    r1 = Request(
        "R1", "A", "B", 0, network
    )

    future_requests = create_future_requests(
        network, 2
    )

    result_r1 = normal_dispatcher.dispatch(
        vehicles=vehicles,
        request=r1,
        requests=requests,
        future_requests=future_requests,
        random_value=0.42
    )

    assert result_r1["accepted"] is True
    assert r1.assigned_vehicle_id == "V1"

    requests["R1"] = r1

    check(
        result_r1["probability"],
        1.0,
        "R1 acceptance probability"
    )

    print("R1 accepted on V1.")

    # R1 starts movement and becomes locked.
    r1.lock(0)

    assert r1.is_locked

    print("R1 locked on V1.")

    # ==========================================
    # Reproduce V1 state at t = 1
    # ==========================================

    r1_dropoff = Stop(
        "R1",
        "B",
        "dropoff",
        request=r1
    )

    v1.current_location = "A"
    v1.current_time = 1
    v1.current_load = 1

    v1.tour = [r1_dropoff]

    v1.set_next_stop(
        r1_dropoff,
        arrival_time=4
    )

    v2.current_time = 1

    print("\nV1 state at t=1:")
    print("Location:", v1.current_location)
    print("Time:", v1.current_time)
    print("Load:", v1.current_load)
    print("Next stop:", v1.next_stop.location)

    # ==========================================
    # EVENT 2: R2 arrives at t = 1
    # ==========================================

    print("\n---------- EVENT 2: R2 at t=1 ----------")

    r2 = Request(
        "R2", "C", "D", 1, network
    )

    future_requests = create_future_requests(
        network, 3
    )

    result_r2 = normal_dispatcher.dispatch(
        vehicles=vehicles,
        request=r2,
        requests=requests,
        future_requests=future_requests,
        random_value=0.30
    )

    assert result_r2["accepted"] is True
    assert r2.assigned_vehicle_id == "V1"

    requests["R2"] = r2

    check(
        result_r2["probability"],
        0.4724,
        "R2 selected probability"
    )

    check(
        result_r2["score"],
        0.5576,
        "R2 selected score"
    )

    assert r1.is_locked
    assert not r2.is_locked

    print("R2 accepted on V1.")
    print("R1 remains locked.")
    print("R2 is not locked yet.")

    # ==========================================
    # Advance simulation clock to t = 3
    # ==========================================

    v1.current_time = 3
    v2.current_time = 3

    assert r1.is_locked
    assert not r2.is_locked

    assert v1.next_stop is r1_dropoff

    # ==========================================
    # EVENT 3: U arrives at t = 3
    # ==========================================

    print("\n---------- EVENT 3: U at t=3 ----------")

    urgent_request = Request(
        "U",
        "B",
        "A",
        3,
        network,
        request_type="urgent"
    )

    requests["U"] = urgent_request

    result_u = urgent_dispatcher.dispatch(
        vehicles=vehicles,
        request=urgent_request,
        requests=requests,
        future_requests=[],
        random_value=0.55
    )

    assert result_u["accepted"] is True
    assert result_u["escalated"] is False

    assert urgent_request.assigned_vehicle_id == "V1"

    check(
        result_u["arrival_limit"],
        9.0,
        "U arrival limit"
    )

    check(
        result_u["probability"],
        0.7788,
        "U acceptance probability"
    )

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

    # ==========================================
    # Verify R2 relocation
    # ==========================================

    relocation = result_u["relocation"]

    assert relocation is not None
    assert relocation["success"] is True

    assert r2.assigned_vehicle_id == "V2"

    check(
        relocation["arrival_time"],
        12.0,
        "R2 arrival after relocation"
    )

    # ==========================================
    # Verify R1 remains locked on V1
    # ==========================================

    assert r1.is_locked
    assert r1.assigned_vehicle_id == "V1"
    assert r1_dropoff in v1.tour

    # ==========================================
    # Verify U stops on V1
    # ==========================================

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

    # ==========================================
    # Verify R2 stops on V2
    # ==========================================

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

    print("U accepted on V1.")
    print("R2 relocated from V1 to V2.")
    print("R1 remained locked on V1.")

    # ==========================================
    # FINAL STATE
    # ==========================================

    print("\n========== FINAL STATE ==========")

    print("R1 assignment:", r1.assigned_vehicle_id)
    print("R2 assignment:", r2.assigned_vehicle_id)
    print("U assignment :", urgent_request.assigned_vehicle_id)

    print("\nV1 tour:")

    for stop in v1.tour:
        print(
            stop.request_id,
            stop.stop_type,
            stop.location
        )

    print("\nV2 tour:")

    for stop in v2.tour:
        print(
            stop.request_id,
            stop.stop_type,
            stop.location
        )

    print("\nALL COMPLETE ORIGINAL EXAMPLE TESTS PASSED.")


if __name__ == "__main__":
    test_complete_original_example()
