import os
import sys

PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))
)

if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from models.request import Request
from models.vehicle import Vehicle
from models.precomputed_fleet_dispatcher import PrecomputedFleetDispatcher
from models.urgent_fleet_dispatcher import UrgentFleetDispatcher


class TestNetwork:

    distances = {
        "A": {"A": 0, "B": 4, "C": 6, "D": 10, "E": 11},
        "B": {"A": 4, "B": 0, "C": 3, "D": 7, "E": 8},
        "C": {"A": 6, "B": 3, "C": 0, "D": 4, "E": 5},
        "D": {"A": 10, "B": 7, "C": 4, "D": 0, "E": 3},
        "E": {"A": 11, "B": 8, "C": 5, "D": 3, "E": 0}
    }

    def get_distance(self, start, end):
        return self.distances[start][end]


def create_fleet():

    v1 = Vehicle("V1", "A", 4)
    v2 = Vehicle("V2", "E", 4)

    return [v1, v2]


# ==================================================
# TEST 1: NORMAL REQUEST - B2 VS B3
# ==================================================

def test_normal_request():

    network = TestNetwork()

    vehicles_b2 = create_fleet()
    vehicles_b3 = create_fleet()

    request_b2 = Request(
        "R1", "A", "B", 0, network
    )

    request_b3 = Request(
        "R1", "A", "B", 0, network,
        request_type="normal"
    )

    b2 = PrecomputedFleetDispatcher(network)
    b3 = UrgentFleetDispatcher(network)

    result_b2 = b2.dispatch(
        vehicles_b2,
        request_b2,
        {},
        [],
        0.42
    )

    result_b3 = b3.dispatch(
        vehicles_b3,
        request_b3,
        {},
        [],
        0.42
    )

    assert (
        result_b2["selected_vehicle"]
        == result_b3["selected_vehicle"]
    )

    assert result_b2["accepted"] == result_b3["accepted"]

    assert abs(
        result_b2["probability"]
        - result_b3["probability"]
    ) < 1e-10

    assert (
        vehicles_b2[0].display_tour()
        == vehicles_b3[0].display_tour()
    )

    print("Test 1: Normal request B2 vs B3 PASSED.")


# ==================================================
# TEST 2: URGENT REQUEST - ELIGIBLE VEHICLE
# ==================================================

def test_urgent_eligible_vehicle():

    network = TestNetwork()
    vehicles = create_fleet()

    request = Request(
        "U1",
        "C",
        "D",
        1,
        network,
        request_type="urgent"
    )

    dispatcher = UrgentFleetDispatcher(network)

    # Controlled insertion results for testing
    dispatcher.urgent_insertion.find_best_insertions = (
        lambda vehicles, request, requests: {
            "V1": {
                "arrival_time": 6,
                "probability": 0.9,
                "tour": ["V1_test_tour"]
            },
            "V2": {
                "arrival_time": 8,
                "probability": 0.95,
                "tour": ["V2_test_tour"]
            }
        }
    )

    result = dispatcher.dispatch(
        vehicles,
        request,
        {},
        [],
        0.1
    )

    assert result["accepted"] is True
    assert result["selected_vehicle"] == "V1"
    assert result["escalated"] is False
    assert result["arrival_limit"] == 7

    assert request.deadline == request.promised_arrival

    print("Test 2: Urgent eligible vehicle selection PASSED.")


# ==================================================
# TEST 3: URGENT REQUEST - ESCALATION
# ==================================================

def test_urgent_escalation():

    network = TestNetwork()
    vehicles = create_fleet()

    request = Request(
        "U2",
        "C",
        "D",
        1,
        network,
        request_type="urgent"
    )

    dispatcher = UrgentFleetDispatcher(network)

    # All vehicles arrive after the urgent limit
    dispatcher.urgent_insertion.find_best_insertions = (
        lambda vehicles, request, requests: {
            "V1": {
                "arrival_time": 8,
                "probability": 0.9,
                "tour": ["V1_test_tour"]
            },
            "V2": {
                "arrival_time": 9,
                "probability": 0.95,
                "tour": ["V2_test_tour"]
            }
        }
    )

    accepted_requests = {}
    result = dispatcher.dispatch(
        vehicles,
        request,
        accepted_requests,
        [],
        0.1
    )

    assert result["accepted"] is False
    assert result["escalated"] is True
    assert result["selected_vehicle"] is None
    assert request.status == "escalated"
    assert request.request_id not in accepted_requests

    print("Test 3: Urgent escalation PASSED.")


# ==================================================
# MAIN
# ==================================================

if __name__ == "__main__":

    print("\n========== B3 INTEGRATION TEST ==========\n")

    test_normal_request()

    test_urgent_eligible_vehicle()

    test_urgent_escalation()

    print("\n========================================")
    print("ALL B3 INTEGRATION TESTS PASSED")
    print("========================================")


def test_max_relocations_must_be_positive():
    network = TestNetwork()
    try:
        UrgentFleetDispatcher(network, max_relocations=0)
    except ValueError:
        return
    raise AssertionError("max_relocations=0 should raise ValueError")
