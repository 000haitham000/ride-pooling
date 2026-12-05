"""P04 - a new request must also be tried against tours with one customer moved.

Paper: Schulz & Pfeiffer (2026), Sect. 4.1-4.2 (pp. 553-555) and Algorithm 4
(p. 561). Between requests, for every customer of every tour, a feasible
reinsertion into every other tour is searched with Algorithm 5, keeping the
customer's own deadline (o = l_i- + 1 in Alg. 5 line 2). Each success yields an
alternative tour k in K' (the source tour without that customer). A new request
is inserted into every tour of K u K' and the best option is chosen. Only
customers that "have not been and would not have been picked up yet" (p. 555)
may be moved.

Scope: the paper's proposed method (C_omega_chi) uses K'. Its comparison
configuration C_B0 does not; the code's B0 (FleetDispatcher with omega = 0)
corresponds to C_B0 and is therefore not tested here. The code's B1
(FleetDispatcher, omega > 0) and B2 (PrecomputedFleetDispatcher) implement the
proposed method and are tested.

Code under test: models/fleet_dispatcher.py (B1) and
models/precomputed_fleet_dispatcher.py (B2). Both call
InsertionAlgorithm.find_best_insertions (models/insertion.py), which loops over
the existing vehicles only. No alternative tours are built or evaluated. The
only relocation code (models/request_relocator.py) belongs to the B3 urgent
extension and is not part of the baseline.

Fixture: a straight line, positions in brackets; roads between neighbours:

    W[-3] -3- A[0] -1- B[1] -8- H[9] -1- P[10] -2- Q[12]

    t = 0: V1 (capacity 3) leaves A with R1 on board, committed next stop B
           (drop R1, arrival 1). Then pick up R2 at P, drop R2 at Q.
           Tour: [dropoff R1 @ B (committed), pickup R2 @ P, dropoff R2 @ Q].
    t = 0: V2 (capacity 3) empty and idle at H.
    R1: A -> B, on board, deadline 5.
    R2: P -> Q, accepted, not picked up, not the committed next stop
        (so it is movable without the paper's open question), deadline 14.
    New request m: B -> W at t = 0, direct time 4, mu = 0.5.

Derivation of m's best delivery:
    K (tours as planned):
      V1: dropping m at W before serving R2 makes R2 late
          (B@1 -> W@5 -> P@18 -> Q@20 > 14); best feasible: serve R2 first,
          B@1 -> P@10 -> Q@12 -> B@23 -> W@27 (or pick m up at B@1): delivery 27.
      V2: H@0 -> B@8 -> W@12: delivery 12, RD = 2, p = exp(-1) = 0.367879.
    K' (R2 moved from V1 to V2, Sect. 4.2):
      V2 takes R2: H@0 -> P@1 -> Q@3 <= 14: feasible.
      V1 without R2: B@1, pick m up at B, W@5: delivery 5,
          RD = 0.25, p = exp(-0.125) = 0.882497.
    Best option over K u K': delivery 5. The code can only offer 12.

The gap assertion looks at the best acceptance probability among all options
the dispatcher evaluated, so it does not depend on the potential (P01-P03 can
neither hide nor cause this failure).
"""

from math import exp, isclose

import pytest

from models.fleet_dispatcher import FleetDispatcher
from models.insertion import InsertionAlgorithm
from models.network import Network
from models.precomputed_fleet_dispatcher import PrecomputedFleetDispatcher
from models.request import Request
from models.stop import Stop
from models.vehicle import Vehicle

from paper_oracle import (
    OracleStop,
    acceptance_probability,
    best_feasible,
    describe,
    enumerate_insertions,
)

MU = 0.5
OMEGA = 0.5
CAPACITY = 3
T_M = 4.0                  # direct time B -> W
R1_DEADLINE = 5.0
R2_DEADLINE = 14.0
V1_NEXT_STOP_ARRIVAL = 1.0

ARRIVAL_V1_AS_PLANNED = 27.0
ARRIVAL_V2_AS_PLANNED = 12.0
ARRIVAL_R2_IN_V2 = 3.0
ARRIVAL_V1_WITHOUT_R2 = 5.0
EXPECTED_BEST_ARRIVAL = ARRIVAL_V1_WITHOUT_R2
EXPECTED_BEST_PROBABILITY = exp(-MU * (EXPECTED_BEST_ARRIVAL - 0.0 - T_M) / T_M)   # 0.882497
CODE_BEST_PROBABILITY = exp(-MU * (ARRIVAL_V2_AS_PLANNED - 0.0 - T_M) / T_M)       # 0.367879


def build_network():
    return Network(
        ["W", "A", "B", "H", "P", "Q"],
        [("W", "A", 3), ("A", "B", 1), ("B", "H", 8), ("H", "P", 1), ("P", "Q", 2)],
    )


def build_requests(network):
    r1 = Request("R1", "A", "B", 0.0, network)
    r1.assign_to_vehicle("V1")
    r1.status = "accepted"
    r1.set_promise(arrival_time=V1_NEXT_STOP_ARRIVAL, delay_allowance=R1_DEADLINE - V1_NEXT_STOP_ARRIVAL)
    r1.lock(0.0)                      # on board

    r2 = Request("R2", "P", "Q", 0.0, network)
    r2.assign_to_vehicle("V1")
    r2.status = "accepted"
    r2.set_promise(arrival_time=12.0, delay_allowance=R2_DEADLINE - 12.0)
    return {"R1": r1, "R2": r2}


def build_v1(requests, with_r2=True):
    """V1 at t = 0 leaving A with R1 on board, committed to B (arrival 1)."""
    r1, r2 = requests["R1"], requests["R2"]
    vehicle = Vehicle("V1", "A", capacity=CAPACITY, current_time=0.0, current_load=1)
    dropoff_r1 = Stop("R1", "B", "dropoff", request=r1)
    vehicle.tour = [dropoff_r1]
    if with_r2:
        vehicle.tour += [Stop("R2", "P", "pickup", request=r2), Stop("R2", "Q", "dropoff", request=r2)]
    vehicle.start_movement(dropoff_r1, start_time=0.0, arrival_time=V1_NEXT_STOP_ARRIVAL)
    return vehicle


def build_v2():
    return Vehicle("V2", "H", capacity=CAPACITY, current_time=0.0)


def build_fixture():
    network = build_network()
    requests = build_requests(network)
    vehicles = [build_v1(requests), build_v2()]
    new_request = Request("m", "B", "W", 0.0, network)
    future_requests = [Request("f", "B", "H", 0.0, network)]   # gives the potential something to evaluate
    return network, vehicles, requests, new_request, future_requests


# Oracle views of the tours, from the point after which insertion is allowed.

def oracle_m_into_v1(network, with_r2):
    remaining = []
    if with_r2:
        remaining = [OracleStop("R2", "P", "pickup"), OracleStop("R2", "Q", "dropoff", deadline=R2_DEADLINE)]
    return enumerate_insertions(
        dist=network.get_distance,
        start_location="B", start_time=V1_NEXT_STOP_ARRIVAL, start_load=0, capacity=CAPACITY,
        remaining_stops=remaining,
        new_request_id="m", new_origin="B", new_destination="W", new_request_time=0.0,
        committed_prefix=[(OracleStop("R1", "B", "dropoff", deadline=R1_DEADLINE), V1_NEXT_STOP_ARRIVAL)],
    )


def oracle_into_idle_v2(network, request_id, origin, destination):
    return enumerate_insertions(
        dist=network.get_distance,
        start_location="H", start_time=0.0, start_load=0, capacity=CAPACITY,
        remaining_stops=[],
        new_request_id=request_id, new_origin=origin, new_destination=destination, new_request_time=0.0,
    )


# ---------------------------------------------------------------------------
# Controls
# ---------------------------------------------------------------------------

def test_p04_oracle_tours_as_planned():
    """Control: in the tours as planned (K), m's best delivery is 27 in V1 and 12 in V2;
    anything faster in V1 makes R2 miss its deadline."""
    network = build_network()
    assert network.get_distance("B", "W") == T_M

    v1 = oracle_m_into_v1(network, with_r2=True)
    listing = "\n  ".join(describe(c) for c in v1)
    best_v1 = best_feasible(v1)
    assert best_v1 is not None and isclose(best_v1.new_delivery, ARRIVAL_V1_AS_PLANNED), listing
    faster = [c for c in v1 if c.new_delivery < ARRIVAL_V1_AS_PLANNED]
    assert faster and all(
        not c.feasible and all("R2 delivered" in v for v in c.violations) for c in faster
    ), f"every faster insert into V1 should fail only on R2's deadline:\n  {listing}"

    v2 = oracle_into_idle_v2(network, "m", "B", "W")
    best_v2 = best_feasible(v2)
    assert best_v2 is not None and isclose(best_v2.new_delivery, ARRIVAL_V2_AS_PLANNED), describe(best_v2)


def test_p04_oracle_alternative_tour_by_moving_r2():
    """Control: R2 fits into V2 within its deadline (Sect. 4.2), and V1 without R2
    delivers m at 5 - the best option over K u K'."""
    network = build_network()

    r2_in_v2 = best_feasible(oracle_into_idle_v2(network, "R2", "P", "Q"))
    assert r2_in_v2 is not None and isclose(r2_in_v2.new_delivery, ARRIVAL_R2_IN_V2), describe(r2_in_v2)
    assert r2_in_v2.new_delivery <= R2_DEADLINE

    v1_without_r2 = best_feasible(oracle_m_into_v1(network, with_r2=False))
    assert v1_without_r2 is not None and isclose(v1_without_r2.new_delivery, ARRIVAL_V1_WITHOUT_R2), (
        describe(v1_without_r2))

    best = min(ARRIVAL_V1_AS_PLANNED, ARRIVAL_V2_AS_PLANNED, v1_without_r2.new_delivery)
    assert isclose(best, EXPECTED_BEST_ARRIVAL)
    assert isclose(acceptance_probability(best, 0.0, T_M, MU), EXPECTED_BEST_PROBABILITY)


def test_p04_production_building_blocks_can_do_each_step():
    """Control: the code's own InsertionAlgorithm can insert R2 into V2 (delivery 3,
    deadline kept) and m into V1 without R2 (delivery 5). The dispatchers just
    never combine the two steps."""
    network = build_network()
    requests = build_requests(network)
    insertion = InsertionAlgorithm(network, mu=MU)

    r2_into_v2 = insertion.find_best_insertion(build_v2(), requests["R2"], {})
    assert r2_into_v2 is not None
    assert isclose(r2_into_v2["arrival_time"], ARRIVAL_R2_IN_V2), r2_into_v2

    m = Request("m", "B", "W", 0.0, network)
    m_into_v1_without_r2 = insertion.find_best_insertion(
        build_v1(requests, with_r2=False), m, {"R1": requests["R1"]})
    assert m_into_v1_without_r2 is not None
    assert isclose(m_into_v1_without_r2["arrival_time"], ARRIVAL_V1_WITHOUT_R2), m_into_v1_without_r2
    assert isclose(m_into_v1_without_r2["probability"], EXPECTED_BEST_PROBABILITY, rel_tol=1e-9)


def test_p04_production_insertion_agrees_on_tours_as_planned():
    """Control: on the tours as planned, the code's insertion matches the oracle (27, 12)."""
    network, vehicles, requests, m, _ = build_fixture()
    results = InsertionAlgorithm(network, mu=MU).find_best_insertions(vehicles, m, requests)
    assert isclose(results["V1"]["arrival_time"], ARRIVAL_V1_AS_PLANNED), results["V1"]
    assert isclose(results["V2"]["arrival_time"], ARRIVAL_V2_AS_PLANNED), results["V2"]


# ---------------------------------------------------------------------------
# Gap test (expected to FAIL against the current implementation)
# ---------------------------------------------------------------------------

DISPATCHERS = {
    "B1 FleetDispatcher": FleetDispatcher,
    "B2 PrecomputedFleetDispatcher": PrecomputedFleetDispatcher,
}


@pytest.mark.parametrize("name", list(DISPATCHERS))
def test_p04_dispatch_considers_tours_with_one_customer_moved(name):
    """GAP P04: the dispatcher must also evaluate m against V1 with R2 moved to V2."""
    network, vehicles, requests, m, future_requests = build_fixture()
    dispatcher = DISPATCHERS[name](network, mu=MU, omega=OMEGA)

    # random_value 1.0 > any probability: the offer is rejected, so no state changes.
    result = dispatcher.dispatch(vehicles, m, requests, future_requests, random_value=1.0)

    options = result["options"]
    listing = "\n".join(
        f"  {o['vehicle'].vehicle_id}: delivery {o['insertion']['arrival_time']:g}, "
        f"probability {o['probability']:.6f}, potential {o['potential']:.6f}, score {o['score']:.6f}"
        for o in options
    ) or "  (none)"
    best_probability = max((o["probability"] for o in options), default=0.0)

    message = (
        f"P04 ({name}): the dispatcher only tries the tours as planned (K), never the\n"
        "alternative tours with one waiting customer moved to another vehicle (K').\n"
        "Paper: Sect. 4.1-4.2 (pp. 553-555), Alg. 4 (p. 561): insert into every tour of K u K'.\n"
        f"Expected best option: V1 with R2 moved to V2 (R2 then arrives at {ARRIVAL_R2_IN_V2:g} <= "
        f"deadline {R2_DEADLINE:g}),\n"
        f"  m delivered at {EXPECTED_BEST_ARRIVAL:g}, probability {EXPECTED_BEST_PROBABILITY:.6f}.\n"
        f"Actual best option among those evaluated: probability {best_probability:.6f}.\n"
        f"Options evaluated:\n{listing}"
    )
    assert isclose(best_probability, EXPECTED_BEST_PROBABILITY, rel_tol=1e-9), message
