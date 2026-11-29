import os
import sys
from types import SimpleNamespace

PROJECT_ROOT = os.path.dirname(
    os.path.dirname(os.path.abspath(__file__))
)

if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from models.urgent_handler import UrgentRequestHandler


handler = UrgentRequestHandler()

request = SimpleNamespace(
    request_time=10,
    direct_time=4
)

# Arrival limit = 10 + 1.5 * 4 = 16

options = [
    {
        "vehicle": "V1",
        "insertion": {"arrival_time": 14}
    },
    {
        "vehicle": "V2",
        "insertion": {"arrival_time": 16}
    },
    {
        "vehicle": "V3",
        "insertion": {"arrival_time": 17}
    }
]

print("\n========== URGENT HANDLER TEST ==========")

# Test 1: Arrival limit
arrival_limit = handler.get_arrival_limit(request)

assert arrival_limit == 16

print("Test 1: Arrival limit calculation PASSED.")

# Test 2: Filter eligible vehicles
result = handler.evaluate(request, options)

eligible_vehicles = [
    option["vehicle"]
    for option in result["eligible_options"]
]

assert eligible_vehicles == ["V1", "V2"]

print("Test 2: Urgent vehicle filtering PASSED.")

# Test 3: No eligible vehicle -> Escalation
late_options = [
    {
        "vehicle": "V3",
        "insertion": {"arrival_time": 17}
    }
]

result = handler.evaluate(request, late_options)

assert result["escalate"] is True
assert len(result["eligible_options"]) == 0

print("Test 3: Escalation when no vehicle qualifies PASSED.")

# Test 4: Exact arrival limit is accepted
boundary_options = [
    {
        "vehicle": "V2",
        "insertion": {"arrival_time": 16}
    }
]

result = handler.evaluate(request, boundary_options)

assert result["escalate"] is False
assert len(result["eligible_options"]) == 1

print("Test 4: Boundary condition PASSED.")

print("\n========================================")
print("ALL URGENT HANDLER TESTS PASSED")
print("========================================")