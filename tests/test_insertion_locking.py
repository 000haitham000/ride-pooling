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
from models.insertion import InsertionAlgorithm


def test_insertion_with_locked_request():

    network = Network(
        ["A", "B", "C", "D", "E"],
        [
            ("A", "B", 4),
            ("B", "C", 3),
            ("C", "D", 4),
            ("D", "E", 3),
            ("A", "C", 6),
            ("C", "E", 5)
        ]
    )

    vehicle1 = Vehicle("V1", "A", 4)
    vehicle2 = Vehicle("V2", "E", 4)

    R1 = Request("R1", "A", "B", 0, network)
    R2 = Request("R2", "C", "D", 1, network)
    R3 = Request("R3", "B", "D", 2, network)

    R1.assign_to_vehicle("V1")
    R2.assign_to_vehicle("V1")

    R1_pickup = Stop("R1", "A", "pickup", R1)
    R1_dropoff = Stop("R1", "B", "dropoff", R1)

    vehicle1.tour = [R1_pickup, R1_dropoff]

    R1.lock(0)

    requests = {
        "R1": R1,
        "R2": R2,
        "R3": R3
    }

    insertion = InsertionAlgorithm(network)

    # Test 1: Locked request cannot be inserted into V2.
    result = insertion.find_best_insertion(
        vehicle2,
        R1,
        requests
    )

    assert result is None

    print("Test 1 passed: Locked request cannot move to another vehicle.")

    # Test 2: Locked request can be evaluated on its assigned vehicle.
    result = insertion.find_best_insertion(
        vehicle1,
        R3,
        requests
    )

    assert result is not None

    print("Test 2 passed: New request insertion is possible.")

    # Test 3: Original locked stops remain unchanged.
    assert vehicle1.tour[0] is R1_pickup
    assert vehicle1.tour[1] is R1_dropoff

    print("Test 3 passed: Original tour restored.")

    # Test 4: Locked assignment remains unchanged.
    assert R1.assigned_vehicle_id == "V1"

    print("Test 4 passed: Locked request assignment preserved.")

    print("\nALL INSERTION LOCKING TESTS PASSED.")


if __name__ == "__main__":
    test_insertion_with_locked_request()
