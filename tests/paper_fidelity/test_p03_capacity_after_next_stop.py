"""P03 - a vehicle that is full after its next stop must not be discarded.

Paper: Schulz & Pfeiffer (2026), Sect. 5.2.1, Algorithm 1 (p. 558). The best
insert of a possible customer b is found with Algorithm 5 on the whole tour,
which checks the capacity at each insertion position (Q_p + q_b <= Q,
Appendix C, Alg. 5 lines 5 and 17, pp. 576-578). A full stretch of the tour
only rules out picking b up during that stretch; b can still be inserted after
a delivery frees a seat, or appended at the end (Alg. 5 line 2).

Code under test: models/potential.py. _get_vehicle_availability (lines 16-36)
returns the load right after the next stop. Both users of it then discard the
vehicle entirely when that load fills the vehicle (`load >= vehicle.capacity`):
  - _prepare_vehicle_lines (lines 78-136, check at line 96) -> calculate /
    calculate_all_exclusions: the dispatch path; the vehicle gets no line, so it
    contributes nothing for ANY request time.
  - evaluate_future_request (lines 38-76, check at line 44): not called by any
    dispatcher; returns None.

Fixture (all distances are shortest paths of the road network below):

    roads: A-B 1, B-C 2, C-D 2

    t = 0: vehicle V1 (capacity 1) leaves A, committed next stop B (arrival 1).
    Tour: [pickup R1 @ B (committed, t = 1), dropoff R1 @ C (t = 3)]. Tour ends at C.
    R1: B -> C, deadline 20 (not binding; deadlines are P01).
    Possible future customer b: C -> D, direct time t_b = 2, mu = 0.5.

Derivation of b's earliest delivery as a function of its request time e:
    e in (0, 1]: after B the vehicle is full (R1 on board), so b cannot be
                 picked up before R1 leaves at C (t = 3): pick b up at C at 3,
                 deliver at D at 5. Picking b up earlier would mean load 2 > 1.
    e in (1, 3]: committed to C (arrival 3): same insert, delivery 5.
    e > 3:       vehicle empty and idle at C: deliver at e + 2, RD = 0, p = 1.
The code: load after the next stop = 1 >= capacity 1 -> vehicle discarded for
all e (potential 0, evaluate_future_request None).

A position error after the next stop (P02) cannot be separated out here: a
vehicle that is full after its next stop must drop someone off elsewhere. It
does not matter, because the code returns nothing at all for this vehicle.

Integrated potential (what dispatchers use): decision time T = 0, arrival rate
lambda = 0.5, b's request time e = T + y with density lambda*exp(-lambda*y);
pieces integrated with Eqs. (6) and (7).
"""

from math import isclose

import pytest

from models.insertion import InsertionAlgorithm
from models.network import Network
from models.potential import Potential
from models.request import Request
from models.stop import Stop
from models.vehicle import Vehicle

from paper_oracle import (
    OracleStop,
    acceptance_probability,
    best_feasible,
    describe,
    describe_pieces,
    enumerate_insertions,
    piece_value,
    piece_value_numeric,
    potential_pieces,
    potential_value,
)

MU = 0.5
LAMBDA = 0.5      # passed explicitly; rate plumbing is a separate gap (P10)
T = 0.0
CAPACITY = 1
T_B = 2.0         # direct time C -> D
NEXT_STOP_ARRIVAL = 1.0   # committed next stop B (pickup R1, vehicle becomes full)
TOUR_END = 3.0            # last stop C (dropoff R1, vehicle empty again)
R1_DEADLINE = 20.0

# Request times probed per customer: before the next stop, while driving
# B -> C (full), and after the tour ended (empty, idle at C).
REQUEST_TIMES = [0.5, 2.0, 4.0]
EXPECTED_ARRIVAL = {0.5: 5.0, 2.0: 5.0, 4.0: 6.0}   # code: None for all


def build_network():
    return Network(
        ["A", "B", "C", "D"],
        [("A", "B", 1), ("B", "C", 2), ("C", "D", 2)],
    )


def build_r1(network):
    r1 = Request("R1", "B", "C", 0.0, network)
    r1.assign_to_vehicle("V1")
    r1.status = "accepted"
    r1.set_promise(arrival_time=TOUR_END, delay_allowance=R1_DEADLINE - TOUR_END)
    return r1


def build_fixture():
    """Vehicle state at the decision time T = 0 (what Potential sees)."""
    network = build_network()
    r1 = build_r1(network)
    vehicle = vehicle_state_at(network, r1, T)
    return network, vehicle, {"R1": r1}


def vehicle_state_at(network, r1, e):
    """The real vehicle state at time e.

    e <= 1: heading to B (empty); 1 < e <= 3: served B (full), committed to C;
    e > 3: empty and idle at C, clock advanced to e (as advance_fleet does).
    """
    if e <= NEXT_STOP_ARRIVAL:
        vehicle = Vehicle("V1", "A", capacity=CAPACITY, current_time=0.0)
        pickup_r1 = Stop("R1", "B", "pickup", request=r1)
        dropoff_r1 = Stop("R1", "C", "dropoff", request=r1)
        vehicle.tour = [pickup_r1, dropoff_r1]
        vehicle.start_movement(pickup_r1, start_time=0.0, arrival_time=NEXT_STOP_ARRIVAL)
    elif e <= TOUR_END:
        vehicle = Vehicle("V1", "B", capacity=CAPACITY, current_time=NEXT_STOP_ARRIVAL, current_load=1)
        dropoff_r1 = Stop("R1", "C", "dropoff", request=r1)
        vehicle.tour = [dropoff_r1]
        vehicle.start_movement(dropoff_r1, start_time=NEXT_STOP_ARRIVAL, arrival_time=TOUR_END)
    else:
        vehicle = Vehicle("V1", "C", capacity=CAPACITY, current_time=e, current_load=0)
    return vehicle


def future_request(network, e):
    return Request("b", "C", "D", e, network)


def paper_pieces(network):
    planned = [
        (OracleStop("R1", "B", "pickup"), NEXT_STOP_ARRIVAL),            # committed next stop
        (OracleStop("R1", "C", "dropoff", deadline=R1_DEADLINE), TOUR_END),
    ]
    return potential_pieces(
        dist=network.get_distance, T=T, planned=planned, load_at_T=0, capacity=CAPACITY,
        location_at_T="A", origin="C", destination="D",
    )


def arrival_from_pieces(pieces, e):
    """b's earliest delivery for request time e, read from the piece containing e."""
    for piece in pieces:
        if e > piece.start and (piece.end is None or e <= piece.end):
            if piece.arrival is not None:
                return piece.arrival, piece.route
            return e + piece.idle_pickup_leg + T_B, piece.route
    raise AssertionError(f"no piece contains e = {e}")


# ---------------------------------------------------------------------------
# Controls
# ---------------------------------------------------------------------------

def test_p03_oracle_fixture_is_sound():
    """Control: the vehicle is full after B, picking b up before R1's dropoff
    breaks capacity, and the best feasible insert appends b after C (delivery 5).
    """
    network = build_network()
    assert network.get_distance("C", "D") == T_B

    # Insertions right after serving the committed next stop B (t = 1, load 1).
    candidates = enumerate_insertions(
        dist=network.get_distance,
        start_location="B", start_time=NEXT_STOP_ARRIVAL, start_load=1, capacity=CAPACITY,
        remaining_stops=[OracleStop("R1", "C", "dropoff", deadline=R1_DEADLINE)],
        new_request_id="b", new_origin="C", new_destination="D",
        new_request_time=0.5,
        committed_prefix=[(OracleStop("R1", "B", "pickup"), NEXT_STOP_ARRIVAL)],
    )
    listing = "\n  ".join(describe(c) for c in candidates)
    best = best_feasible(candidates)
    assert best is not None and isclose(best.new_delivery, 5.0), listing
    infeasible = [c for c in candidates if not c.feasible]
    assert infeasible and all(
        all("capacity exceeded" in v for v in c.violations) for c in infeasible
    ), f"only capacity should rule out the other inserts:\n  {listing}"

    pieces = paper_pieces(network)
    listing = describe_pieces(pieces, T, MU, LAMBDA, T_B)
    assert len(pieces) == 3, listing
    (p1, p2, tail) = pieces
    assert (p1.start, p1.end, p1.arrival) == (0.0, 1.0, 5.0), listing
    assert (p2.start, p2.end, p2.arrival) == (1.0, 3.0, 5.0), listing
    assert tail.start == TOUR_END and tail.end is None and tail.idle_pickup_leg == 0, listing

    for e, expected in EXPECTED_ARRIVAL.items():
        assert isclose(arrival_from_pieces(pieces, e)[0], expected), (e, listing)


@pytest.mark.parametrize("e", REQUEST_TIMES)
def test_p03_production_insertion_agrees_with_oracle(e):
    """Control: the code's own InsertionAlgorithm, given the real vehicle state at
    time e, finds a feasible insert after R1's dropoff. The repository handles
    capacity along the whole tour; Potential just does not.
    """
    network = build_network()
    r1 = build_r1(network)
    vehicle = vehicle_state_at(network, r1, e)
    future = future_request(network, e)

    result = InsertionAlgorithm(network, mu=MU).find_best_insertion(vehicle, future, {"R1": r1})
    assert result is not None
    assert isclose(result["arrival_time"], EXPECTED_ARRIVAL[e]), result
    assert isclose(result["probability"],
                   acceptance_probability(EXPECTED_ARRIVAL[e], e, T_B, MU), rel_tol=1e-9), result


def test_p03_integration_oracle_is_sound():
    """Control: Eqs. (6)/(7) match numerical quadrature for every piece used here."""
    network = build_network()
    for piece in paper_pieces(network):
        closed = piece_value(piece, T, MU, LAMBDA, T_B)
        numeric = piece_value_numeric(piece, T, MU, LAMBDA, T_B)
        assert isclose(closed, numeric, rel_tol=1e-7, abs_tol=1e-10), (piece, closed, numeric)


# ---------------------------------------------------------------------------
# Gap tests (expected to FAIL against the current implementation)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("e", REQUEST_TIMES)
def test_p03_future_request_not_discarded_when_full_after_next_stop(e):
    """GAP P03: a vehicle full after its next stop can still take b later in the tour."""
    network, vehicle, _ = build_fixture()
    pieces = paper_pieces(network)
    expected_arrival, expected_route = arrival_from_pieces(pieces, e)
    expected_p = acceptance_probability(expected_arrival, e, T_B, MU)

    actual = Potential(network, mu=MU).evaluate_future_request(vehicle, future_request(network, e))

    message = (
        "P03: Potential discards a vehicle that is full right after its next stop.\n"
        "Paper: Alg. 1 (p. 558) inserts b into the whole tour with Alg. 5, which checks\n"
        "       capacity per position (pp. 576-578): b can be picked up after R1 leaves at C.\n"
        f"Request time e = {e:g}.\n"
        f"Expected: delivery {expected_arrival:g}, probability {expected_p:.6f}  [{expected_route}]\n"
        f"Actual:   {actual}\n"
        f"Cause: load after next stop B = 1 >= capacity {CAPACITY} (potential.py line 44)."
    )
    assert actual is not None, message
    assert isclose(actual["arrival_time"], expected_arrival), message
    assert isclose(actual["probability"], expected_p, rel_tol=1e-9), message


def test_p03_dispatch_potential_keeps_vehicle_full_after_next_stop():
    """GAP P03: Potential.calculate must not drop a vehicle that frees a seat later."""
    network, vehicle, _ = build_fixture()
    future = future_request(network, 0.0)   # calculate ignores request_time; integrates over e

    pieces = paper_pieces(network)
    expected = potential_value(pieces, T, MU, LAMBDA, T_B)

    result = Potential(network, mu=MU, arrival_rate=LAMBDA).calculate(
        [vehicle], excluded_vehicle_id="<none>", future_requests=[future], decision_time=T,
    )
    actual = result["potential"]
    best_vehicle = result["request_results"][0]["best_vehicle_id"]

    breakdown = "\n".join(
        f"  {label:<10} expected {piece_value(p, T, MU, LAMBDA, T_B):.6f}   code 0.000000"
        for label, p in zip(["(0, 1]", "(1, 3]", "(3, inf)"], pieces)
    )
    message = (
        "P03: the potential used by the dispatchers drops a vehicle that is full after its\n"
        "next stop, for every request time, although a seat frees up at C (t = 3).\n"
        "Paper: Alg. 1 (p. 558) with Alg. 5 checks capacity per insertion position\n"
        "       (pp. 576-578); Eqs. (6)-(7) (p. 559) integrate the acceptance.\n"
        f"Expected potential for b = C->D: {expected:.6f}\n"
        f"{describe_pieces(pieces, T, MU, LAMBDA, T_B)}\n"
        f"Actual Potential.calculate:       {actual:.6f}  (best vehicle: {best_vehicle})\n"
        f"Breakdown by request time:\n{breakdown}\n"
        f"Cause: load after next stop B = 1 >= capacity {CAPACITY}, so _prepare_vehicle_lines\n"
        "(potential.py line 96) gives V1 no line at all; in a fleet it would simply vanish\n"
        "from the comparison, even after it is empty and idle at C."
    )
    assert isclose(actual, expected, rel_tol=1e-9), message
