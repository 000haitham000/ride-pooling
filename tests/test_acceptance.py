import os
import sys

PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))
)

if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from models.network import Network
from models.request import Request
from models.acceptance import AcceptanceDecision


def test_acceptance():

    locations = ["A", "B"]

    roads = [
        ("A", "B", 4)
    ]

    network = Network(locations, roads)

    request = Request(
        request_id="R1",
        origin="A",
        destination="B",
        request_time=0,
        network=network
    )

    decision = AcceptanceDecision(
        delay_allowance=6
    )

    insertion_result = {
        "probability": 0.8,
        "arrival_time": 4
    }

    # Test 1: Request should be accepted
    accepted = decision.decide(
        request,
        insertion_result,
        random_value=0.5
    )

    assert accepted is True
    assert request.status == "accepted"
    assert request.promised_arrival == 4
    assert request.deadline == 10

    print("Test 1 passed: Request accepted correctly.")

    # Test 2: Request should be rejected
    request2 = Request(
        request_id="R2",
        origin="A",
        destination="B",
        request_time=0,
        network=network
    )

    rejected = decision.decide(
        request2,
        insertion_result,
        random_value=0.9
    )

    assert rejected is False
    assert request2.status == "rejected"

    print("Test 2 passed: Request rejected correctly.")

    # Test 3: No feasible insertion
    request3 = Request(
        request_id="R3",
        origin="A",
        destination="B",
        request_time=0,
        network=network
    )

    rejected = decision.decide(
        request3,
        insertion_result=None,
        random_value=0.1
    )

    assert rejected is False
    assert request3.status == "rejected"

    print("Test 3 passed: Request rejected when no insertion exists.")

    print("\nAll Acceptance tests passed.")


if __name__ == "__main__":
    test_acceptance()
