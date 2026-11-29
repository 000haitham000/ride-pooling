import os
import sys

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from models.network import Network
from models.vehicle import Vehicle
from models.request import Request
from models.potential import Potential


def test_all_exclusions_match_individual_potential_calculations():
    network = Network(
        ["A", "B", "C", "D", "E"],
        [("A", "B", 4), ("B", "C", 3), ("C", "D", 4),
         ("D", "E", 3), ("A", "C", 6), ("C", "E", 5)],
    )
    potential = Potential(network, mu=0.5, arrival_rate=0.5)
    future = [
        Request("F1", "D", "E", 5, network),
        Request("F2", "A", "C", 6, network),
        Request("F3", "B", "D", 7, network),
    ]

    for count in (2, 3, 5, 10):
        vehicles = [
            Vehicle(f"V{i}", ["A", "B", "C", "D", "E"][i % 5], 4,
                    current_time=2 + i * 0.25)
            for i in range(count)
        ]
        fast = potential.calculate_all_exclusions(vehicles, future)
        for vehicle in vehicles:
            reference = potential.calculate(
                vehicles, vehicle.vehicle_id, future
            )
            actual = fast[vehicle.vehicle_id]
            assert abs(reference["potential"] - actual["potential"]) < 1e-12
            assert len(reference["request_results"]) == len(actual["request_results"])
            for ref_item, actual_item in zip(
                reference["request_results"], actual["request_results"]
            ):
                assert abs(ref_item["probability"] - actual_item["probability"]) < 1e-12
                assert ref_item["best_vehicle_id"] == actual_item["best_vehicle_id"]


def test_all_exclusions_match_when_only_one_vehicle_is_available():
    network = Network(["A", "B"], [("A", "B", 4)])
    potential = Potential(network)
    vehicles = [Vehicle("V1", "A", 1), Vehicle("V2", "B", 1)]
    vehicles[0].current_load = 1
    future = [Request("F1", "A", "B", 1, network)]
    fast = potential.calculate_all_exclusions(vehicles, future)
    reference = potential.calculate(vehicles, "V1", future)
    assert abs(fast["V1"]["potential"] - reference["potential"]) < 1e-12
