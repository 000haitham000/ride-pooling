import os
import sys

PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))
)
sys.path.insert(0, PROJECT_ROOT)

from models.network import Network
from models.request import Request
from models.vehicle import Vehicle
from models.stop import Stop
from models.insertion import InsertionAlgorithm


def run_tests():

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

    r1 = Request("R1", "A", "B", 0, network)
    r1.assign_to_vehicle("V1")
    r1.lock(current_time=0)

    r2 = Request("R2", "C", "D", 1, network)
    r2.request_time = 1

    pickup_r1 = Stop("R1", "A", "pickup", r1)
    dropoff_r1 = Stop("R1", "B", "dropoff", r1)

    vehicle = Vehicle("V1", "A", capacity=4)

    vehicle.tour = [
        pickup_r1,
        dropoff_r1
    ]

    requests = {
        "R1": r1
    }

    insertion = InsertionAlgorithm(network, mu=0.5)

    # Test 1: A feasible insertion exists
    result = insertion.find_best_insertion(
        vehicle,
        r2,
        requests
    )

    assert result is not None
    assert result["feasible"] is True

    print("Test 1 passed: Insertion found with locked request.")

    # Test 2: Locked stops are preserved by identity
    candidate_tour = result["tour"]

    assert any(stop is pickup_r1 for stop in candidate_tour)
    assert any(stop is dropoff_r1 for stop in candidate_tour)

    print("Test 2 passed: Original locked stops preserved.")

    # Test 3: Locked stop order is preserved
    pickup_index = candidate_tour.index(pickup_r1)
    dropoff_index = candidate_tour.index(dropoff_r1)

    assert pickup_index < dropoff_index

    print("Test 3 passed: Locked stop order preserved.")

    # Test 4: New stops are linked to the new request
    new_stops = [
        stop for stop in candidate_tour
        if stop.request_id == "R2"
    ]

    assert len(new_stops) == 2
    assert all(stop.request is r2 for stop in new_stops)

    print("Test 4 passed: New stops linked to request.")

    # Test 5: Original vehicle tour is restored
    assert len(vehicle.tour) == 2
    assert vehicle.tour[0] is pickup_r1
    assert vehicle.tour[1] is dropoff_r1

    print("Test 5 passed: Original tour restored.")

    # Test 6: Locked request remains assigned to V1
    assert r1.assigned_vehicle_id == "V1"
    assert r1.is_locked is True

    print("Test 6 passed: Locked request assignment preserved.")

    print("\nALL INSERTION LOCKING TESTS PASSED.")


if __name__ == "__main__":
    run_tests()
