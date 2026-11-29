import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, PROJECT_ROOT)

from models.network import Network
from models.request import Request


def run_tests():

    locations = ["A", "B", "C"]

    roads = [
        ("A", "B", 4),
        ("B", "C", 3)
    ]

    network = Network(locations, roads)

    # Test 1: Create request
    request = Request(
        request_id="R1",
        origin="A",
        destination="B",
        request_time=0,
        network=network
    )

    assert request.direct_time == 4
    assert request.assigned_vehicle_id is None
    assert request.is_locked is False

    print("Test 1 passed: Request creation.")

    # Test 2: Initial vehicle assignment
    request.assign_to_vehicle("V1")

    assert request.assigned_vehicle_id == "V1"

    print("Test 2 passed: Initial vehicle assignment.")

    # Test 3: Reassign before locking
    request.reassign_to_vehicle("V2")

    assert request.assigned_vehicle_id == "V2"

    print("Test 3 passed: Reassignment before locking.")

    # Test 4: Lock request
    request.lock(current_time=3)

    assert request.is_locked is True
    assert request.lock_time == 3

    print("Test 4 passed: Request locking.")

    # Test 5: Prevent reassignment after locking
    try:
        request.reassign_to_vehicle("V1")
        assert False, "Locked request was reassigned"

    except ValueError:
        assert request.assigned_vehicle_id == "V2"

    print("Test 5 passed: Locked request cannot be relocated.")

    # Test 6: Same vehicle assignment is allowed
    request.assign_to_vehicle("V2")

    assert request.assigned_vehicle_id == "V2"

    print("Test 6 passed: Same vehicle assignment is allowed.")

    # Test 7: Unlock request
    request.unlock()

    assert request.is_locked is False
    assert request.lock_time is None

    request.reassign_to_vehicle("V1")

    assert request.assigned_vehicle_id == "V1"

    print("Test 7 passed: Unlocked request can be relocated.")

    # Test 8: Cannot lock without assignment
    new_request = Request(
        request_id="R2",
        origin="A",
        destination="B",
        request_time=1,
        network=network
    )

    try:
        new_request.lock()
        assert False, "Unassigned request was locked"

    except ValueError:
        pass

    print("Test 8 passed: Unassigned request cannot be locked.")

    print("\nALL REQUEST TESTS PASSED.")


if __name__ == "__main__":
    run_tests()
