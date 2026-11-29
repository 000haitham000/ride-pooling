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
from models.tour_evaluator import TourEvaluator


def run_tests():

    locations = ["A", "B", "C", "D"]

    roads = [
        ("A", "B", 4),
        ("B", "C", 3),
        ("C", "D", 4)
    ]

    network = Network(locations, roads)

    r1 = Request("R1", "A", "D", 0, network)
    r2 = Request("R2", "B", "C", 0, network)

    r1.assign_to_vehicle("V1")
    r1.lock(current_time=0)

    r2.assign_to_vehicle("V1")

    vehicle = Vehicle("V1", "A", capacity=4)

    pickup_r1 = Stop("R1", "A", "pickup", r1)
    dropoff_r1 = Stop("R1", "D", "dropoff", r1)

    pickup_r2 = Stop("R2", "B", "pickup", r2)
    dropoff_r2 = Stop("R2", "C", "dropoff", r2)

    original_tour = [
        pickup_r1,
        dropoff_r1
    ]

    vehicle.tour = original_tour.copy()

    evaluator = TourEvaluator(network)

    requests = {
        "R1": r1,
        "R2": r2
    }

    # Test 1: Original locked tour is feasible
    result = evaluator.evaluate(
        vehicle,
        requests,
        reference_tour=original_tour
    )

    assert result["feasible"] is True

    print("Test 1 passed: Original locked tour is feasible.")

    # Test 2: Removing a locked stop is rejected
    vehicle.tour = [pickup_r1]

    result = evaluator.evaluate(
        vehicle,
        requests,
        reference_tour=original_tour
    )

    assert result["feasible"] is False
    assert "Cannot remove locked stop" in result["reason"]

    print("Test 2 passed: Locked stop removal prevented.")

    # Test 3: Reordering locked stops is rejected
    vehicle.tour = [
        dropoff_r1,
        pickup_r1
    ]

    result = evaluator.evaluate(
        vehicle,
        requests,
        reference_tour=original_tour
    )

    assert result["feasible"] is False

    print("Test 3 passed: Locked stop reordering prevented.")

    # Test 4: Adding unlocked request stops is allowed
    vehicle.tour = [
        pickup_r1,
        pickup_r2,
        dropoff_r2,
        dropoff_r1
    ]

    result = evaluator.evaluate(
        vehicle,
        requests,
        reference_tour=original_tour
    )

    assert result["feasible"] is True

    print("Test 4 passed: Unlocked request insertion allowed.")

    # Test 5: Locked request cannot belong to another vehicle
    vehicle2 = Vehicle("V2", "A", capacity=4)

    vehicle2.tour = [
        pickup_r1,
        dropoff_r1
    ]

    result = evaluator.evaluate(
        vehicle2,
        requests,
        reference_tour=vehicle2.tour.copy()
    )

    assert result["feasible"] is False
    assert "belongs to another vehicle" in result["reason"]

    print("Test 5 passed: Locked request reassignment prevented.")

    # Test 6: Original tour remains unchanged
    assert original_tour == [pickup_r1, dropoff_r1]

    print("Test 6 passed: Original reference tour preserved.")

    print("\nALL TOUR EVALUATOR LOCKING TESTS PASSED.")


if __name__ == "__main__":
    run_tests()
