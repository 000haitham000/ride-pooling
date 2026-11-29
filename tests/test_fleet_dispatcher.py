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


def get_option(result, vehicle_id):

    return next(
        option
        for option in result["options"]
        if option["vehicle"].vehicle_id == vehicle_id
    )


def test_fleet_dispatcher():

    network = create_network()

    # Initial fleet
    v1 = Vehicle("V1", "A", capacity=4)
    v2 = Vehicle("V2", "E", capacity=4)

    vehicles = [v1, v2]

    dispatcher = FleetDispatcher(
        network=network,
        mu=0.5,
        omega=0.5,
        delay_allowance=6
    )

    requests = {}

    # ==========================================
    # STEP 1: R1 arrives at t = 0
    # ==========================================

    print("\n========== STEP 1: R1 ==========")

    r1 = Request(
        "R1",
        "A",
        "B",
        request_time=0,
        network=network
    )

    requests["R1"] = r1

    future_requests = create_future_requests(
        network,
        request_time=2
    )

    result1 = dispatcher.dispatch(
        vehicles=vehicles,
        request=r1,
        requests=requests,
        future_requests=future_requests,
        random_value=0.42
    )

    option_v1 = get_option(result1, "V1")
    option_v2 = get_option(result1, "V2")

    check(
        option_v1["insertion"]["arrival_time"],
        4.0,
        "R1 V1 arrival"
    )

    check(
        option_v1["probability"],
        1.0,
        "R1 V1 P"
    )

    check(
        option_v1["potential"],
        0.6428,
        "R1 V1 PT"
    )

    check(
        option_v1["score"],
        0.8214,
        "R1 V1 Score"
    )

    check(
        option_v2["insertion"]["arrival_time"],
        15.0,
        "R1 V2 arrival"
    )

    check(
        option_v2["probability"],
        0.2528,
        "R1 V2 P"
    )

    check(
        option_v2["potential"],
        0.5683,
        "R1 V2 PT"
    )

    check(
        option_v2["score"],
        0.4106,
        "R1 V2 Score"
    )

    assert result1["selected_vehicle"] == "V1"
    assert result1["accepted"] is True
    assert r1.status == "accepted"

    print("\nR1 selected V1 and was accepted.")

    # ==========================================
    # Prepare fleet state at t = 1
    # ==========================================

    # R1 pickup has occurred.
    # V1 is traveling toward its fixed dropoff at B.

    r1_dropoff = Stop(
        "R1",
        "B",
        "dropoff"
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

    # ==========================================
    # STEP 2: R2 arrives at t = 1
    # ==========================================

    print("\n========== STEP 2: R2 ==========")

    r2 = Request(
        "R2",
        "C",
        "D",
        request_time=1,
        network=network
    )

    requests["R2"] = r2

    future_requests = create_future_requests(
        network,
        request_time=3
    )

    v2_original_tour = v2.tour.copy()

    result2 = dispatcher.dispatch(
        vehicles=vehicles,
        request=r2,
        requests=requests,
        future_requests=future_requests,
        random_value=0.30
    )

    option_v1 = get_option(result2, "V1")
    option_v2 = get_option(result2, "V2")

    check(
        option_v1["insertion"]["arrival_time"],
        11.0,
        "R2 V1 arrival"
    )

    check(
        option_v1["insertion"]["relative_detour"],
        1.5,
        "R2 V1 RD"
    )

    check(
        option_v1["probability"],
        0.4724,
        "R2 V1 P"
    )

    check(
        option_v1["potential"],
        0.6428,
        "R2 V1 PT"
    )

    check(
        option_v1["score"],
        0.5576,
        "R2 V1 Score"
    )

    check(
        option_v2["insertion"]["arrival_time"],
        10.0,
        "R2 V2 arrival"
    )

    check(
        option_v2["insertion"]["relative_detour"],
        1.25,
        "R2 V2 RD"
    )

    check(
        option_v2["probability"],
        0.5353,
        "R2 V2 P"
    )

    check(
        option_v2["potential"],
        0.5454277649,
        "R2 V2 PT"
    )

    check(
        option_v2["score"],
        0.5403445967,
        "R2 V2 Score"
    )

    assert result2["selected_vehicle"] == "V1"
    assert result2["accepted"] is True
    assert r2.status == "accepted"

    # The unselected vehicle must remain unchanged.
    assert v2.tour == v2_original_tour

    print("\nR2 selected V1 and was accepted.")
    print("V2 tour remained unchanged.")

    print("\n================================")
    print("ALL FLEET DISPATCHER TESTS PASSED")
    print("================================")


if __name__ == "__main__":
    test_fleet_dispatcher()
