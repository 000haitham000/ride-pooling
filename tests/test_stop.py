import os
import sys

PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))
)
sys.path.insert(0, PROJECT_ROOT)

from models.network import Network
from models.request import Request
from models.stop import Stop


def run_tests():

    network = Network(
        ["A", "B"],
        [("A", "B", 4)]
    )

    request = Request(
        request_id="R1",
        origin="A",
        destination="B",
        request_time=0,
        network=network
    )

    # Test 1: Old constructor compatibility
    stop1 = Stop("R1", "A", "pickup")

    assert stop1.request_id == "R1"
    assert stop1.location == "A"
    assert stop1.stop_type == "pickup"
    assert stop1.request is None

    print("Test 1 passed: Old Stop constructor compatibility.")

    # Test 2: Stop linked to request
    stop2 = Stop(
        "R1",
        "A",
        "pickup",
        request=request
    )

    assert stop2.request is request
    assert stop2.is_locked is False

    print("Test 2 passed: Request linked to stop.")

    # Test 3: Lock status follows request
    request.assign_to_vehicle("V1")
    request.lock(current_time=2)

    assert stop2.is_locked is True

    print("Test 3 passed: Stop reflects request locking.")

    # Test 4: Unlock status follows request
    request.unlock()

    assert stop2.is_locked is False

    print("Test 4 passed: Stop reflects request unlocking.")

    # Test 5: Different stops share the same request
    pickup = Stop("R1", "A", "pickup", request)
    dropoff = Stop("R1", "B", "dropoff", request)

    assert pickup.request is dropoff.request
    assert pickup.is_locked == dropoff.is_locked

    print("Test 5 passed: Pickup and dropoff share request state.")

    print("\nALL STOP TESTS PASSED.")


if __name__ == "__main__":
    run_tests()
