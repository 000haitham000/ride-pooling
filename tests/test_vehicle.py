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


def test_original_example_locking_timing():

    print("\n========== EXAMPLE LOCKING TIMING TEST ==========")

    # Network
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

    # Vehicle
    vehicle = Vehicle(
        vehicle_id="V1",
        current_location="A",
        capacity=4
    )

    # Requests
    R1 = Request("R1", "A", "B", 0, network)
    R2 = Request("R2", "C", "D", 1, network)

    R1.assign_to_vehicle("V1")
    R2.assign_to_vehicle("V1")

    # Stops
    R1_pickup = Stop("R1", "A", "pickup", request=R1)
    R1_dropoff = Stop("R1", "B", "dropoff", request=R1)
    R2_pickup = Stop("R2", "C", "pickup", request=R2)

    # Step 1: Vehicle starts movement toward R1 pickup at t=0
    vehicle.start_movement(
        R1_pickup,
        start_time=0,
        arrival_time=0
    )

    assert R1.is_locked is True
    assert R1.lock_time == 0

    print("Test 1 passed: R1 locked at t=0.")

    # Vehicle reaches R1 pickup
    vehicle.finish_movement()

    # Step 2: Vehicle starts movement toward R1 dropoff
    vehicle.start_movement(
        R1_dropoff,
        start_time=0,
        arrival_time=4
    )

    # At t=1, vehicle is still moving toward R1 dropoff.
    # It has not started moving toward R2 pickup.
    assert R1.is_locked is True
    assert R2.is_locked is False

    print("Test 2 passed: R2 remains unlocked at t=1.")

    # Vehicle reaches R1 dropoff at t=4
    vehicle.finish_movement()

    # Step 3: Vehicle starts movement toward R2 pickup at t=4
    vehicle.start_movement(
        R2_pickup,
        start_time=4,
        arrival_time=7
    )

    assert R2.is_locked is True
    assert R2.lock_time == 4

    print("Test 3 passed: R2 locked when pickup movement starts at t=4.")

    # Assignment must remain unchanged
    assert R1.assigned_vehicle_id == "V1"
    assert R2.assigned_vehicle_id == "V1"

    print("Test 4 passed: Both request assignments preserved.")

    print("\nALL EXAMPLE LOCKING TIMING TESTS PASSED.")


if __name__ == "__main__":

    test_original_example_locking_timing()
