"""P01 - the potential must respect the vehicle's remaining commitments.

Paper: Schulz & Pfeiffer (2026), Sect. 5.2.1, Algorithm 1 (p. 558). For every
possible customer b and tour k, the best insert is found "with Algorithm 5",
i.e. over the whole tour, keeping every accepted customer's deadline l_j-,
the capacity Q and the committed next stop (Appendix C, pp. 576-578).

Code under test: models/potential.py. The root cause is
_get_vehicle_availability (lines 16-36): it reduces a vehicle to its next
stop's location/arrival time, so stops after the next one and their deadlines
are ignored. Two methods use it:
  - evaluate_future_request (lines 38-76): not called by any dispatcher; tested
    here because it exposes the per-request arrival time directly.
  - _prepare_vehicle_lines (lines 78-136) -> calculate / calculate_all_exclusions:
    the potential the B1/B2 dispatchers actually use; tested via calculate.

Fixture (all distances are shortest paths of the road network below):

    roads: A-B 1, B-C 1, B-E 3, C-E 4

    t = 0: vehicle V1 (capacity 2) leaves A, committed next stop B (arrival 1).
    Tour: [pickup R1 @ B (committed), dropoff R1 @ C]
    R1: B -> C, promised arrival 2, delay allowance l = 0 -> deadline 2.
    Possible future customer b: B -> E, direct time 3, request time 0.5, mu = 0.5.

Derivation of the expected value (after serving B at t = 1, load 1):
    B(b+) -> E(b-) -> C(R1-): b at 4, R1 at 8 > 2  -> infeasible
    B(b+) -> C(R1-) -> E(b-): R1 at 2, b at 6       -> feasible
    C(R1-) -> B(b+) -> E(b-): R1 at 2, b at 6       -> feasible
    Earliest feasible delivery of b: 6.
    RD = (6 - 0.5 - 3) / 3 = 0.8333;  p = exp(-0.5 * 0.8333) = 0.659241
    Ignoring R1's deadline gives arrival 4, RD = 0.1667, p = 0.920044.

Integrated potential (what dispatchers use), decision time T = 0, arrival
rate lambda = 0.5, b's request time e = T + y with density lambda*exp(-lambda*y):
    (0, 2]:   best feasible delivery 6 (R1 first, as above; for e in (1, 2]
              the vehicle is committed to C, then appends B -> E)     Eq. (6)
    (2, inf): vehicle idle at C, constant p = exp(-mu * t_CB / t_b)    Eq. (7)
The code instead uses: (0, 1] delivery 4 (deadline ignored, P01) and
(1, inf) idle at B with p = 1 (rest of tour ignored, P02).
"""

from math import exp, isclose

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
LAMBDA = 0.5   # passed explicitly; rate plumbing is a separate gap (P10)
T = 0.0
EXPECTED_ARRIVAL = 6.0
EXPECTED_PROBABILITY = exp(-MU * (EXPECTED_ARRIVAL - 0.5 - 3.0) / 3.0)   # 0.659241
SHORTCUT_ARRIVAL = 4.0                                                   # ignores R1's deadline


def build_fixture():
    network = Network(
        ["A", "B", "C", "E"],
        [("A", "B", 1), ("B", "C", 1), ("B", "E", 3), ("C", "E", 4)],
    )

    r1 = Request("R1", "B", "C", 0.0, network)
    r1.assign_to_vehicle("V1")
    r1.status = "accepted"
    r1.set_promise(arrival_time=2.0, delay_allowance=0.0)   # deadline 2

    vehicle = Vehicle("V1", "A", capacity=2, current_time=0.0)
    pickup_r1 = Stop("R1", "B", "pickup", request=r1)
    dropoff_r1 = Stop("R1", "C", "dropoff", request=r1)
    vehicle.tour = [pickup_r1, dropoff_r1]
    vehicle.start_movement(pickup_r1, start_time=0.0, arrival_time=1.0)

    future = Request("b", "B", "E", 0.5, network)
    return network, vehicle, {"R1": r1}, future


def oracle_candidates(network):
    # Vehicle state right after serving its committed next stop B at t = 1.
    remaining = [OracleStop("R1", "C", "dropoff", deadline=2.0)]
    return enumerate_insertions(
        dist=network.get_distance,
        start_location="B", start_time=1.0, start_load=1, capacity=2,
        remaining_stops=remaining,
        new_request_id="b", new_origin="B", new_destination="E",
        new_request_time=0.5,
        committed_prefix=[(OracleStop("R1", "B", "pickup"), 1.0)],
    )


def test_p01_oracle_fixture_is_sound():
    """Control: the fixture really forces arrival 6, and arrival 4 is infeasible."""
    network, _, _, future = build_fixture()
    assert future.direct_time == 3

    candidates = oracle_candidates(network)
    listing = "\n  ".join(describe(c) for c in candidates)

    best = best_feasible(candidates)
    assert best is not None, f"no feasible insertion:\n  {listing}"
    assert isclose(best.new_delivery, EXPECTED_ARRIVAL), listing

    shortcut = [c for c in candidates if isclose(c.new_delivery, SHORTCUT_ARRIVAL)]
    assert shortcut and all(not c.feasible for c in shortcut), (
        f"arrival {SHORTCUT_ARRIVAL} should only be reachable by violating R1's deadline:\n  {listing}"
    )
    assert isclose(acceptance_probability(best.new_delivery, 0.5, 3.0, MU), EXPECTED_PROBABILITY)


def test_p01_production_insertion_agrees_with_oracle():
    """Control: the code's own InsertionAlgorithm already finds arrival 6.

    This shows the repository has full-tour insertion logic; Potential just
    does not use it.
    """
    network, vehicle, requests, future = build_fixture()
    result = InsertionAlgorithm(network, mu=MU).find_best_insertion(vehicle, future, requests)
    assert result is not None
    assert isclose(result["arrival_time"], EXPECTED_ARRIVAL), result
    assert isclose(result["probability"], EXPECTED_PROBABILITY, rel_tol=1e-9), result


def test_p01_future_request_respects_remaining_deadlines():
    """GAP P01: Potential must evaluate b against the full tour (Alg. 1 -> Alg. 5)."""
    network, vehicle, _, future = build_fixture()
    actual = Potential(network, mu=MU).evaluate_future_request(vehicle, future)

    assert actual is not None, "Potential found no insertion for b, but a feasible one exists (arrival 6)"
    message = (
        "P01: Potential ignores the vehicle's remaining commitments.\n"
        "Paper: Alg. 1 line 6 finds b's best insert into the whole tour with Alg. 5 (p. 558),\n"
        "       which must keep R1's deadline l_R1- = 2.\n"
        f"Expected: arrival {EXPECTED_ARRIVAL:g}, probability {EXPECTED_PROBABILITY:.6f} "
        "(B -> C deliver R1 at 2, then B -> E).\n"
        f"Actual:   arrival {actual['arrival_time']:g}, probability {actual['probability']:.6f}.\n"
        f"Arrival {SHORTCUT_ARRIVAL:g} would deliver R1 at 8, missing its deadline of 2."
    )
    assert isclose(actual["arrival_time"], EXPECTED_ARRIVAL), message
    assert isclose(actual["probability"], EXPECTED_PROBABILITY, rel_tol=1e-9), message


# ---------------------------------------------------------------------------
# Integrated potential: the value the B1/B2 dispatchers actually use
# ---------------------------------------------------------------------------

def paper_pieces(network):
    planned = [
        (OracleStop("R1", "B", "pickup"), 1.0),                 # committed next stop
        (OracleStop("R1", "C", "dropoff", deadline=2.0), 2.0),
    ]
    return potential_pieces(
        dist=network.get_distance, T=T, planned=planned, load_at_T=0, capacity=2,
        location_at_T="A", origin="B", destination="E",
    )


def next_stop_model_pieces():
    """The code's model, written out only to explain its number in the message."""
    return [
        PotentialPiece(0.0, 1.0, arrival=SHORTCUT_ARRIVAL, route="pickup at B at 1, straight to E"),
        PotentialPiece(1.0, None, idle_pickup_leg=0.0, route="assumed idle at B forever"),
    ]


def test_p01_integration_oracle_is_sound():
    """Control: oracle pieces are as derived, and Eqs. (6)/(7) match numerical quadrature."""
    network, _, _, future = build_fixture()
    pieces = paper_pieces(network)
    listing = describe_pieces(pieces, T, MU, LAMBDA, future.direct_time)

    arrival_pieces = [p for p in pieces if p.arrival is not None]
    assert all(isclose(p.arrival, EXPECTED_ARRIVAL) for p in arrival_pieces), listing
    assert isclose(arrival_pieces[0].start, 0.0) and isclose(arrival_pieces[-1].end, 2.0), listing
    tail = pieces[-1]
    assert tail.end is None and isclose(tail.start, 2.0) and tail.idle_pickup_leg == 1, listing

    for piece in pieces + next_stop_model_pieces():
        closed = piece_value(piece, T, MU, LAMBDA, future.direct_time)
        numeric = piece_value_numeric(piece, T, MU, LAMBDA, future.direct_time)
        assert isclose(closed, numeric, rel_tol=1e-7, abs_tol=1e-10), (piece, closed, numeric)


def test_p01_dispatch_potential_respects_remaining_deadlines():
    """GAP P01 (+P02): Potential.calculate must integrate b over the full-tour insertions."""
    network, vehicle, _, future = build_fixture()
    t_b = future.direct_time

    pieces = paper_pieces(network)
    expected = potential_value(pieces, T, MU, LAMBDA, t_b)

    actual = Potential(network, mu=MU, arrival_rate=LAMBDA).calculate(
        [vehicle], excluded_vehicle_id="<none>", future_requests=[future], decision_time=T,
    )["potential"]

    model = next_stop_model_pieces()
    model_value = potential_value(model, T, MU, LAMBDA, t_b)
    p01_part = piece_value(model[0], T, MU, LAMBDA, t_b) - potential_value(
        [p for p in pieces if p.end is not None and p.end <= 1.0], T, MU, LAMBDA, t_b)

    message = (
        "P01: the potential used by the dispatchers ignores the vehicle's remaining commitments.\n"
        "Paper: Alg. 1 (p. 558) evaluates b with Alg. 5 on the whole tour for every request\n"
        "       time; Eqs. (6)-(7) (p. 559) integrate the resulting acceptance.\n"
        f"Expected potential for b = B->E: {expected:.6f}\n"
        f"{describe_pieces(pieces, T, MU, LAMBDA, t_b)}\n"
        f"Actual Potential.calculate:       {actual:.6f}\n"
        f"Next-stop model reproduces it:    {model_value:.6f}\n"
        f"{describe_pieces(model, T, MU, LAMBDA, t_b)}\n"
        f"Of the difference {actual - expected:+.6f}, {p01_part:+.6f} comes from (0, 1]\n"
        "(R1's deadline ignored, P01); the rest from (1, inf) (tour after the next stop\n"
        "ignored, P02)."
    )
    assert isclose(actual, expected, rel_tol=1e-9), message
