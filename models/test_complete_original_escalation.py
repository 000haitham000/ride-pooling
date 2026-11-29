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


def check(condition, message):

    if not condition:
        raise AssertionError(message)

    print(message + " [PASSED]")


def main():

    print("\n========== ORIGINAL EXAMPLE: U* ESCALATION ==========")

    network = create_network()

    v1 = Vehicle(
        "V1",
        "B",
        capacity=4,
        current_time=5,
        current_load=1
    )

    v2 = Vehicle(
        "V2",
        "E",
        capacity=4,
        current_time=5,
        current_load=0
    )

    vehicles = [v1, v2]

    # -----------------------------------------
    # State inherited from R1 and R2
    # -----------------------------------------

    r1 = Request(
        "R1",
        "A",
        "B",
        0,
        network
    )

    r1.assign_to_vehicle("V1")
    r1.lock(0)

    r2 = Request(
        "R2",
        "C",
        "D",
        1,
        network
    )

    r2.assign_to_vehicle("V1")
    r2.set_promise(11, 6)
    r2.lock(4)

    r2_pickup = Stop(
        "R2",
        "C",
        "pickup",
        request=r2
    )

    r2_dropoff = Stop(
        "R2",
        "D",
        "dropoff",
        request=r2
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

    print("\nInitial state:")
    print("R1 assigned to:", r1.assigned_vehicle_id)
    print("R1 locked:", r1.is_locked)
    print("R2 assigned to:", r2.assigned_vehicle_id)
    print("R2 locked:", r2.is_locked)
    print("V1 current location:", v1.current_location)
    print("V1 next stop:", v1.next_stop.location)
    print("V1 next-stop arrival:", v1.next_stop_arrival_time)

    # -----------------------------------------
    # Event: U* arrives at t=5
    # -----------------------------------------

    urgent_request = Request(
        "U*",
        "B",
        "A",
        5,
        network,
        request_type="urgent"
    )

    requests["U*"] = urgent_request

    dispatcher = UrgentFleetDispatcher(
        network,
        mu=0.5,
        omega=0.5,
        delay_allowance=6
    )

    result = dispatcher.dispatch(
        vehicles,
        urgent_request,
        requests,
        future_requests=[],
        random_value=0.55
    )

    print("\n---------- EVENT: U* at t=5 ----------")

    print(
        "U* arrival limit:",
        f"{result['arrival_limit']:.4f}"
    )

    print("Escalated:", result["escalated"])
    print("Accepted:", result["accepted"])
    print("U* status:", urgent_request.status)

    # -----------------------------------------
    # Assertions
    # -----------------------------------------

    check(
        isclose(
            result["arrival_limit"],
            11.0,
            abs_tol=1e-4
        ),
        "U* arrival limit equals 11"
    )

    check(
        result["escalated"] is True,
        "U* was escalated"
    )

    check(
        result["accepted"] is False,
        "U* was not accepted"
    )

    check(
        urgent_request.status == "escalated",
        "U* status is escalated"
    )

    check(
        r1.assigned_vehicle_id == "V1",
        "R1 assignment remains on V1"
    )

    check(
        r1.is_locked,
        "R1 remains locked"
    )

    check(
        r2.assigned_vehicle_id == "V1",
        "R2 assignment remains on V1"
    )

    check(
        r2.is_locked,
        "R2 remains locked"
    )

    check(
        v1.next_stop is r2_pickup,
        "V1 next stop remains R2 pickup"
    )

    check(
        v1.tour == [r2_pickup, r2_dropoff],
        "V1 original R2 tour remains unchanged"
    )

    check(
        urgent_request.assigned_vehicle_id is None,
        "U* was not assigned to any vehicle"
    )

    check(
        v2.tour == [],
        "V2 tour remains unchanged"
    )

    print("\n========== FINAL STATE ==========")

    print("R1 assignment:", r1.assigned_vehicle_id)
    print("R2 assignment:", r2.assigned_vehicle_id)
    print("U* status:", urgent_request.status)

    print("\nV1 tour:")

    for stop in v1.tour:
        print(stop.request_id, stop.stop_type, stop.location)

    print("\nV2 tour:", v2.tour)

    print("\nALL ORIGINAL U* ESCALATION TESTS PASSED.")


if __name__ == "__main__":
    main()
