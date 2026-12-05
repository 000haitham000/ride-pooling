"""P02 - the potential must follow the vehicle's tour beyond its next stop.

Paper: Schulz & Pfeiffer (2026), Sect. 5.2.1, Algorithm 1 (p. 558). For a
possible customer b arriving at T1 + eps, the best insert into the WHOLE tour
is found with Algorithm 5; the interval ends when the vehicle departs from the
stop before b's pickup, and the next interval starts from there. Only after the
LAST stop of the tour (B_sigma_n) is the vehicle idle, at that last location,
with constant acceptance exp(-mu * t_{sigma_n, b+} / t_b) (Alg. 1 line 12, Eq. 7).

Code under test: models/potential.py. _get_vehicle_availability (lines 16-36)
returns only the next stop's location and arrival time. The dispatch path
_prepare_vehicle_lines (lines 78-136) -> calculate / calculate_all_exclusions
builds a two-piece curve from it: "busy until the next stop", then "idle at the
next stop forever". Every stop after the next one is ignored, so the vehicle is
modelled as parked at the wrong place. evaluate_future_request (lines 38-76,
not called by any dispatcher) uses the same availability and exposes the
per-request arrival time directly.

This module shows the UNDERESTIMATE direction: the tour ends exactly where b
starts, but the code parks the vehicle 4 time units away.

Fixture (all distances are shortest paths of the road network below):

    roads: A-B 1, B-F 4, F-G 3          (B-G = 7 via F)

    t = 0: vehicle V1 (capacity 2) leaves A, committed next stop B (arrival 1).
    Tour: [pickup R1 @ B (committed, t = 1), dropoff R1 @ F (t = 5)]. Tour ends at F.
    R1: B -> F, deadline 15 (not binding in this module; deadlines are P01).
    Possible future customer b: F -> G, direct time t_b = 3, mu = 0.5.

Derivation of b's earliest delivery as a function of its request time e:
    e in (0, 1]: the vehicle reaches B at 1, F at 5; pick b up at F at 5,
                 deliver at G at 8 (before or after dropping R1 at F: same).
    e in (1, 5]: the vehicle is already committed to F (arrival 5); pick b up
                 there, deliver at 8. RD = (5 - e)/3 falls from 4/3 to 0.
    e > 5:       vehicle idle at F (last stop): deliver at e + 3, RD = 0, p = 1.
The code instead uses:
    e in (0, 1]: delivery 1 + t_BF + t_b = 8             (agrees)
    e > 1:       idle at B, delivery e + 4 + 3, RD = 4/3,  p = exp(-2/3) = 0.513417

Integrated potential (what dispatchers use): decision time T = 0, arrival rate
lambda = 0.5, b's request time e = T + y with density lambda*exp(-lambda*y);
pieces integrated with Eqs. (6) and (7).
"""

from math import exp, isclose

import pytest

from models.insertion import InsertionAlgorithm
from models.network import Network
from models.potential import Potential
from models.request import Request
from models.stop import Stop
from models.vehicle import Vehicle

from paper_oracle import (
    OracleStop,
    PotentialPiece,
    acceptance_probability,
    describe_pieces,
    piece_value,
    piece_value_numeric,
    potential_pieces,
    potential_value,
)

MU = 0.5
LAMBDA = 0.5      # passed explicitly; rate plumbing is a separate gap (P10)
T = 0.0
T_B = 3.0         # direct time F -> G
NEXT_STOP_ARRIVAL = 1.0   # committed next stop B
TOUR_END = 5.0            # last stop F
R1_DEADLINE = 15.0


def build_network():
    return Network(
        ["A", "B", "F", "G"],
        [("A", "B", 1), ("B", "F", 4), ("F", "G", 3)],
    )


def build_r1(network):
    r1 = Request("R1", "B", "F", 0.0, network)
    r1.assign_to_vehicle("V1")
    r1.status = "accepted"
    r1.set_promise(arrival_time=5.0, delay_allowance=R1_DEADLINE - 5.0)
    return r1


def build_fixture():
    """Vehicle state at the decision time T = 0 (what Potential sees)."""
    network = build_network()
    r1 = build_r1(network)
    vehicle = Vehicle("V1", "A", capacity=2, current_time=0.0)
    pickup_r1 = Stop("R1", "B", "pickup", request=r1)
    dropoff_r1 = Stop("R1", "F", "dropoff", request=r1)
    vehicle.tour = [pickup_r1, dropoff_r1]
    vehicle.start_movement(pickup_r1, start_time=0.0, arrival_time=NEXT_STOP_ARRIVAL)
    return network, vehicle, {"R1": r1}


def vehicle_state_at(network, r1, e):
    """The real vehicle state at time e, for the InsertionAlgorithm control.

    e <= 1: as at T (heading to B); 1 < e <= 5: served B, committed to F;
    e > 5: idle at F, clock advanced to e (as advance_fleet does).
    """
    if e <= NEXT_STOP_ARRIVAL:
        vehicle = Vehicle("V1", "A", capacity=2, current_time=0.0)
        pickup_r1 = Stop("R1", "B", "pickup", request=r1)
        dropoff_r1 = Stop("R1", "F", "dropoff", request=r1)
        vehicle.tour = [pickup_r1, dropoff_r1]
        vehicle.start_movement(pickup_r1, start_time=0.0, arrival_time=NEXT_STOP_ARRIVAL)
    elif e <= TOUR_END:
        vehicle = Vehicle("V1", "B", capacity=2, current_time=NEXT_STOP_ARRIVAL, current_load=1)
        dropoff_r1 = Stop("R1", "F", "dropoff", request=r1)
        vehicle.tour = [dropoff_r1]
        vehicle.start_movement(dropoff_r1, start_time=NEXT_STOP_ARRIVAL, arrival_time=TOUR_END)
    else:
        vehicle = Vehicle("V1", "F", capacity=2, current_time=e, current_load=0)
    return vehicle


def paper_pieces(network):
    planned = [
        (OracleStop("R1", "B", "pickup"), NEXT_STOP_ARRIVAL),            # committed next stop
        (OracleStop("R1", "F", "dropoff", deadline=R1_DEADLINE), TOUR_END),
    ]
    return potential_pieces(
        dist=network.get_distance, T=T, planned=planned, load_at_T=0, capacity=2,
        location_at_T="A", origin="F", destination="G",
    )


def next_stop_model_pieces():
    """The code's model, written out only to explain its number in the message."""
    return [
        PotentialPiece(0.0, NEXT_STOP_ARRIVAL, arrival=8.0, route="reach B at 1, drive to F, then G"),
        PotentialPiece(NEXT_STOP_ARRIVAL, None, idle_pickup_leg=4.0,
                       route="assumed idle at B forever: drive 4 to F, then G"),
    ]


def arrival_from_pieces(pieces, e):
    """b's earliest delivery for request time e, read from the piece containing e."""
    for piece in pieces:
        if e > piece.start and (piece.end is None or e <= piece.end):
            if piece.arrival is not None:
                return piece.arrival, piece.route
            return e + piece.idle_pickup_leg + T_B, piece.route
    raise AssertionError(f"no piece contains e = {e}")


# Request times probed per customer: one before the next stop (control), one
# while the vehicle drives B -> F, one after the tour ended (gap cases).
BEFORE_NEXT_STOP = 0.5
AFTER_NEXT_STOP = [3.0, 6.0]
EXPECTED_ARRIVAL = {0.5: 8.0, 3.0: 8.0, 6.0: 9.0}   # code: 8, 10, 13


def future_request(network, e):
    return Request("b", "F", "G", e, network)


# ---------------------------------------------------------------------------
# Controls
# ---------------------------------------------------------------------------

def test_p02_oracle_fixture_is_sound():
    """Control: the oracle gives delivery 8 up to the tour end at 5, then idle at F (p = 1)."""
    network = build_network()
    assert network.get_distance("F", "G") == T_B
    assert network.get_distance("B", "F") == 4

    pieces = paper_pieces(network)
    listing = describe_pieces(pieces, T, MU, LAMBDA, T_B)

    assert len(pieces) == 3, listing
    (p1, p2, tail) = pieces
    assert (p1.start, p1.end, p1.arrival) == (0.0, 1.0, 8.0), listing
    assert (p2.start, p2.end, p2.arrival) == (1.0, 5.0, 8.0), listing
    assert tail.start == TOUR_END and tail.end is None and tail.idle_pickup_leg == 0, listing

    for e, expected in EXPECTED_ARRIVAL.items():
        assert isclose(arrival_from_pieces(pieces, e)[0], expected), (e, listing)


@pytest.mark.parametrize("e", [BEFORE_NEXT_STOP] + AFTER_NEXT_STOP)
def test_p02_production_insertion_agrees_with_oracle(e):
    """Control: the code's own InsertionAlgorithm, given the real vehicle state at
    time e, finds the oracle's delivery time. The repository can compute the
    right answer; Potential just does not look past the next stop.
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


def test_p02_future_request_before_next_stop_agrees():
    """Control: for a request before the next stop is reached, the code and the
    paper agree (delivery 8). The gap starts only after the next stop.
    """
    network, vehicle, _ = build_fixture()
    actual = Potential(network, mu=MU).evaluate_future_request(
        vehicle, future_request(network, BEFORE_NEXT_STOP))
    assert actual is not None
    assert isclose(actual["arrival_time"], EXPECTED_ARRIVAL[BEFORE_NEXT_STOP]), actual


def test_p02_integration_oracle_is_sound():
    """Control: Eqs. (6)/(7) match numerical quadrature for every piece used here."""
    network = build_network()
    for piece in paper_pieces(network) + next_stop_model_pieces():
        closed = piece_value(piece, T, MU, LAMBDA, T_B)
        numeric = piece_value_numeric(piece, T, MU, LAMBDA, T_B)
        assert isclose(closed, numeric, rel_tol=1e-7, abs_tol=1e-10), (piece, closed, numeric)


# ---------------------------------------------------------------------------
# Gap tests (expected to FAIL against the current implementation)
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("e", AFTER_NEXT_STOP)
def test_p02_future_request_follows_tour_after_next_stop(e):
    """GAP P02: for a request after the next stop, the vehicle is not parked at B."""
    network, vehicle, _ = build_fixture()
    pieces = paper_pieces(network)
    expected_arrival, expected_route = arrival_from_pieces(pieces, e)
    expected_p = acceptance_probability(expected_arrival, e, T_B, MU)

    actual = Potential(network, mu=MU).evaluate_future_request(vehicle, future_request(network, e))
    assert actual is not None, f"Potential found no insertion for b, but delivery at {expected_arrival:g} is feasible"

    where = "driving B -> F (committed to F, arrival 5)" if e <= TOUR_END else "idle at F (tour ended at 5)"
    message = (
        "P02: Potential treats the vehicle as parked at its next stop B forever.\n"
        "Paper: Alg. 1 (p. 558) inserts b into the whole remaining tour with Alg. 5;\n"
        "       only after the LAST stop is the vehicle idle, at that last location.\n"
        f"Request time e = {e:g}: the vehicle is really {where}.\n"
        f"Expected: delivery {expected_arrival:g}, probability {expected_p:.6f}  [{expected_route}]\n"
        f"Actual:   delivery {actual['arrival_time']:g}, probability {actual['probability']:.6f}"
        "  [code: idle at B, drive 4 to F, then 3 to G]"
    )
    assert isclose(actual["arrival_time"], expected_arrival), message
    assert isclose(actual["probability"], expected_p, rel_tol=1e-9), message


def test_p02_dispatch_potential_follows_tour_after_next_stop():
    """GAP P02: Potential.calculate must integrate b over the whole tour, not a
    'busy until next stop, then parked there' curve.
    """
    network, vehicle, _ = build_fixture()
    future = future_request(network, 0.0)   # calculate ignores request_time; integrates over e

    pieces = paper_pieces(network)
    expected = potential_value(pieces, T, MU, LAMBDA, T_B)

    actual = Potential(network, mu=MU, arrival_rate=LAMBDA).calculate(
        [vehicle], excluded_vehicle_id="<none>", future_requests=[future], decision_time=T,
    )["potential"]

    model = next_stop_model_pieces()
    model_value = potential_value(model, T, MU, LAMBDA, T_B)

    def part(ps, a, b):
        """Value of the pieces restricted to request times (a, b] (b None = inf)."""
        total = 0.0
        for p in ps:
            lo = max(p.start, a)
            hi = p.end if b is None else (b if p.end is None else min(p.end, b))
            if hi is not None and hi <= lo:
                continue
            total += piece_value(PotentialPiece(lo, hi, p.arrival, p.idle_pickup_leg, p.infeasible),
                                 T, MU, LAMBDA, T_B)
        return total

    breakdown = "\n".join(
        f"  {label:<10} expected {part(pieces, a, b):.6f}   code {part(model, a, b):.6f}"
        f"   diff {part(model, a, b) - part(pieces, a, b):+.6f}"
        for label, a, b in [("(0, 1]", 0.0, 1.0), ("(1, 5]", 1.0, 5.0), ("(5, inf)", 5.0, None)]
    )
    message = (
        "P02: the potential used by the dispatchers ignores the tour after the next stop.\n"
        "Paper: Alg. 1 (p. 558) follows the whole tour; the vehicle is idle only after its\n"
        "       last stop F (t = 5); Eqs. (6)-(7) (p. 559) integrate the acceptance.\n"
        f"Expected potential for b = F->G: {expected:.6f}\n"
        f"{describe_pieces(pieces, T, MU, LAMBDA, T_B)}\n"
        f"Actual Potential.calculate:       {actual:.6f}\n"
        f"Next-stop model reproduces it:    {model_value:.6f}\n"
        f"{describe_pieces(model, T, MU, LAMBDA, T_B)}\n"
        f"Breakdown by request time:\n{breakdown}\n"
        "All of the difference comes after the next stop (e > 1): the code keeps the\n"
        "vehicle parked at B, 4 units from b's pickup, although it ends its tour at F."
    )
    assert isclose(actual, expected, rel_tol=1e-9), message
