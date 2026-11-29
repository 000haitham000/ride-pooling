import sys
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from models.network import Network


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

print("Testing Network Class...")

network.display_matrix()

assert network.get_distance("A", "D") == 10
assert network.get_distance("A", "E") == 11
assert network.get_distance("B", "E") == 8
assert network.get_distance("C", "D") == 4

print("\nAll Network tests passed successfully!")
