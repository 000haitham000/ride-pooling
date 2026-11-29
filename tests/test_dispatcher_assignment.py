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
from models.fleet_dispatcher import FleetDispatcher


def build_environment():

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

    v1 = Vehicle("V1", "A", capacity=4)
    v2 = Vehicle("V2", "E", capacity=4)

    vehicles = [v1, v2]

    return network, vehicles


def create_future_requests(network, request_time):

    return [
        Request("F1", "D", "E", request_time, network),
        Request("F2", "E", "C", request_time, network),
        Request("F3", "A", "C", request_time, network),
        Request("F4", "B", "D", request_time, network)
    ]


def test_accepted_request_assignment():

    print("\n---------- TEST 1: ACCEPTED REQUEST ----------")

    network, vehicles = build_environment()

    request = Request(
        "R1", "A", "B", 0, network
    )

    requests = {"R1": request}

    future_requests = create_future_requests(
        network,
        request_time=2
    )

    dispatcher = FleetDispatcher(
        network,
        mu=0.5,
        omega=0.5,
        delay_allowance=6
    )

    result = dispatcher.dispatch(
        vehicles,
        request,
        requests,
        future_requests,
        random_value=0.42
    )

    print("Selected vehicle:", result["selected_vehicle"])
    print("Acceptance:", result["accepted"])
    print("Request status:", request.status)
    print("Assigned vehicle:", request.assigned_vehicle_id)

    assert result["accepted"] is True
    assert result["selected_vehicle"] == "V1"
    assert request.assigned_vehicle_id == "V1"
    assert request.status == "accepted"

    print("Test 1 passed: Accepted request assigned correctly.")


def test_rejected_request_not_assigned():

    print("\n---------- TEST 2: REJECTED REQUEST ----------")

    network, vehicles = build_environment()

    request = Request(
        "R1", "A", "B", 0, network
    )

    requests = {"R1": request}

    future_requests = create_future_requests(
        network,
        request_time=2
    )

    dispatcher = FleetDispatcher(
        network,
        mu=0.5,
        omega=0.5,
        delay_allowance=6
    )

    result = dispatcher.dispatch(
        vehicles,
        request,
        requests,
        future_requests,
        random_value=1.1
    )

    print("Selected vehicle:", result["selected_vehicle"])
    print("Acceptance:", result["accepted"])
    print("Request status:", request.status)
    print("Assigned vehicle:", request.assigned_vehicle_id)

    assert result["accepted"] is False
    assert request.assigned_vehicle_id is None
    assert request.status == "rejected"

    print("Test 2 passed: Rejected request remains unassigned.")


def test_locked_request_assignment_preserved():

    print("\n---------- TEST 3: LOCKED REQUEST ----------")

    network, vehicles = build_environment()

    request = Request(
        "R1", "A", "B", 0, network
    )

    request.assign_to_vehicle("V1")
    request.lock(0)

    try:
        request.assign_to_vehicle("V2")

    except ValueError:
        print("Changing locked assignment was prevented.")

    else:
        raise AssertionError(
            "Locked request assignment was changed."
        )

    assert request.assigned_vehicle_id == "V1"
    assert request.is_locked is True

    print("Test 3 passed: Locked request assignment preserved.")


def test_rejected_request_does_not_change_tours():

    print("\n---------- TEST 4: TOUR PRESERVATION ----------")

    network, vehicles = build_environment()

    request = Request(
        "R1", "A", "B", 0, network
    )

    requests = {"R1": request}

    future_requests = create_future_requests(
        network,
        request_time=2
    )

    original_tours = {
        vehicle.vehicle_id: vehicle.tour.copy()
        for vehicle in vehicles
    }

    dispatcher = FleetDispatcher(
        network,
        mu=0.5,
        omega=0.5,
        delay_allowance=6
    )

    result = dispatcher.dispatch(
        vehicles,
        request,
        requests,
        future_requests,
        random_value=1.1
    )

    assert result["accepted"] is False

    for vehicle in vehicles:
        assert (
            vehicle.tour
            == original_tours[vehicle.vehicle_id]
        )

    assert request.assigned_vehicle_id is None

    print("Test 4 passed: Rejection does not change vehicle tours.")


if __name__ == "__main__":

    print("\n========== DISPATCHER ASSIGNMENT TEST ==========")

    test_accepted_request_assignment()
    test_rejected_request_not_assigned()
    test_locked_request_assignment_preserved()
    test_rejected_request_does_not_change_tours()

    print("\nALL DISPATCHER ASSIGNMENT TESTS PASSED.")
