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


def test_request_locks_when_pickup_movement_starts():

    network = Network(["A", "B"], [("A", "B", 4)])

    request = Request("R1", "A", "B", 0, network)
    request.assign_to_vehicle("V1")

    vehicle = Vehicle("V1", "A", capacity=4)

    pickup = Stop("R1", "A", "pickup", request=request)

    vehicle.start_movement(
        pickup,
        start_time=0,
        arrival_time=0
    )

    assert request.is_locked is True
    assert request.lock_time == 0
    assert request.assigned_vehicle_id == "V1"

    print("Test 1 passed: Request locked when pickup movement starts.")


def test_request_assignment_cannot_change_after_movement():

    network = Network(["A", "B"], [("A", "B", 4)])

    request = Request("R1", "A", "B", 0, network)
    request.assign_to_vehicle("V1")

    vehicle = Vehicle("V1", "A", capacity=4)

    pickup = Stop("R1", "A", "pickup", request=request)

    vehicle.start_movement(
        pickup,
        start_time=1,
        arrival_time=2
    )

    try:
        request.reassign_to_vehicle("V2")
    except ValueError:
        pass
    else:
        raise AssertionError("Locked request was reassigned.")

    assert request.assigned_vehicle_id == "V1"

    print("Test 2 passed: Locked request cannot be reassigned.")


def test_dropoff_movement_does_not_lock_request():

    network = Network(["A", "B"], [("A", "B", 4)])

    request = Request("R1", "A", "B", 0, network)
    request.assign_to_vehicle("V1")

    vehicle = Vehicle("V1", "A", capacity=4)

    dropoff = Stop("R1", "B", "dropoff", request=request)

    vehicle.start_movement(
        dropoff,
        start_time=0,
        arrival_time=4
    )

    assert request.is_locked is False

    print("Test 3 passed: Dropoff movement does not create a new lock.")


if __name__ == "__main__":

    print("\n========== AUTOMATIC REQUEST LOCKING TEST ==========")

    test_request_locks_when_pickup_movement_starts()
    test_request_assignment_cannot_change_after_movement()
    test_dropoff_movement_does_not_lock_request()

    print("\nALL AUTOMATIC REQUEST LOCKING TESTS PASSED.")
