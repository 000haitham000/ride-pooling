import os
import sys
from math import isclose

PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))
)

if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from models.network import Network
from models.request import Request
from models.vehicle import Vehicle
from models.stop import Stop
from models.potential import Potential


# 1. Network

locations = ["A", "B", "C", "D", "E"]

roads = [
    ("A", "B", 4),
    ("B", "C", 3),
    ("C", "D", 4),
    ("D", "E", 3),
    ("A", "C", 6),
    ("C", "E", 5)
]

network = Network(locations, roads)


# 2. Vehicles at time 1

v1 = Vehicle(
    "V1",
    "A",
    4,
    current_time=1,
    current_load=1
)

r1_dropoff = Stop("R1", "B", "dropoff")

v1.set_next_stop(
    r1_dropoff,
    arrival_time=4
)

v2 = Vehicle(
    "V2",
    "E",
    4,
    current_time=1,
    current_load=0
)

vehicles = [v1, v2]


# 3. Future requests
# All future requests are evaluated at time 3.

future_requests = [
    Request("F1", "D", "E", 3, network),
    Request("F2", "E", "C", 3, network),
    Request("F3", "A", "C", 3, network),
    Request("F4", "B", "D", 3, network)
]


# 4. Calculate potential

potential_model = Potential(
    network,
    mu=0.5
)


# Option 1: Choose V1 for current request.
# V1 is excluded; V2 remains untouched.

result_v1 = potential_model.calculate(
    vehicles,
    excluded_vehicle_id="V1",
    future_requests=future_requests
)


# Option 2: Choose V2 for current request.
# V2 is excluded; V1 remains untouched.

result_v2 = potential_model.calculate(
    vehicles,
    excluded_vehicle_id="V2",
    future_requests=future_requests
)


# 5. Display results

print("\nPotential Results")
print("=" * 45)

print("\nIf V1 is selected:")
for result in result_v1["request_results"]:
    print(
        result["request_id"],
        result["probability"]
    )

print("PT for V1 option:", result_v1["potential"])


print("\nIf V2 is selected:")
for result in result_v2["request_results"]:
    print(
        result["request_id"],
        result["probability"]
    )

print("PT for V2 option:", result_v2["potential"])


# 6. Assertions

assert isclose(
    result_v1["potential"],
    0.6428,
    abs_tol=0.0001
)

assert isclose(
    result_v2["potential"],
    0.5454277649,
    abs_tol=0.0001
)

print("\nAll Potential tests passed successfully!")