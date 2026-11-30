"""Independent brute-force oracle for test expectations.

This is NOT the paper's production procedure (the paper uses Algorithm 5 with
forward time slack). It enumerates every insertion of a new request into a
tour and keeps the earliest feasible delivery, which is the result Algorithm 5
must return. It deliberately does not reuse TourEvaluator or InsertionAlgorithm
so it can serve as an independent check.

Model (paper Sect. 3.1): no service times, no waiting, the committed next stop
cannot be changed, pickups precede deliveries, every delivery j- must be
reached by its deadline l_j-, the load never exceeds Q.
"""

from dataclasses import dataclass
from itertools import combinations
from math import exp


@dataclass(frozen=True)
class OracleStop:
    request_id: str
    location: str
    kind: str              # "pickup" or "dropoff"
    deadline: float = None  # absolute deadline (dropoffs only)
    passengers: int = 1


@dataclass(frozen=True)
class OracleCandidate:
    sequence: tuple        # tuple of OracleStop after the start point
    arrivals: tuple        # arrival time at each stop in `sequence`
    violations: tuple      # every violated constraint, in tour order; empty when feasible
    new_delivery: float    # arrival at the new request's delivery
    committed: tuple = ()  # display only: ((OracleStop, arrival_time), ...) already fixed before `sequence`

    @property
    def feasible(self):
        return not self.violations


def _simulate(dist, start_location, start_time, start_load, capacity, sequence):
    """Drive `sequence` without waiting; return arrival times and all violations."""
    time = start_time
    location = start_location
    load = start_load
    arrivals = []
    violations = []
    for stop in sequence:
        time += dist(location, stop.location)
        location = stop.location
        load += stop.passengers if stop.kind == "pickup" else -stop.passengers
        arrivals.append(time)
        if load > capacity:
            violations.append(
                f"capacity exceeded at {stop.kind} {stop.request_id} (load {load} > {capacity})"
            )
        if stop.deadline is not None and time > stop.deadline + 1e-9:
            violations.append(
                f"{stop.request_id} delivered at {time:g} after deadline {stop.deadline:g}"
            )
    return tuple(arrivals), tuple(violations)


def enumerate_insertions(dist, start_location, start_time, start_load, capacity,
                         remaining_stops, new_request_id, new_origin, new_destination,
                         new_request_time, new_passengers=1, committed_prefix=()):
    """All insertions of the new request into `remaining_stops`.

    `start_*` describe the vehicle at the point after which insertion is allowed
    (for a moving vehicle: at its committed next stop, after serving it).
    `committed_prefix` is a sequence of (OracleStop, arrival_time) pairs for the
    stops already fixed before that point (e.g. the committed next stop). It is
    for display only: those stops are never moved, simulated or checked here,
    so `start_*` must already reflect having served them.
    The new pickup cannot happen before `new_request_time`; since the vehicle
    never waits and only starts after the request is known, an arrival before
    the request time is treated as a modelling error of the fixture.
    """
    pickup = OracleStop(new_request_id, new_origin, "pickup", passengers=new_passengers)
    dropoff = OracleStop(new_request_id, new_destination, "dropoff", passengers=new_passengers)
    committed = tuple((stop, float(time)) for stop, time in committed_prefix)
    n = len(remaining_stops)
    candidates = []
    for p, d in combinations(range(n + 2), 2):
        sequence = list(remaining_stops)
        sequence.insert(p, pickup)
        sequence.insert(d, dropoff)
        arrivals, violations = _simulate(dist, start_location, start_time, start_load, capacity, sequence)
        pickup_time = arrivals[p]
        if pickup_time < new_request_time - 1e-9:
            raise ValueError("fixture error: pickup before the request is known")
        candidates.append(OracleCandidate(
            sequence=tuple(sequence),
            arrivals=arrivals,
            violations=violations,
            new_delivery=arrivals[d],
            committed=committed,
        ))
    return candidates


def best_feasible(candidates):
    feasible = [c for c in candidates if c.feasible]
    return min(feasible, key=lambda c: c.new_delivery) if feasible else None


def acceptance_probability(arrival, request_time, direct_time, mu):
    """Eqs. (1)-(2): exp(-mu * (B - e - t) / t)."""
    return exp(-mu * (arrival - request_time - direct_time) / direct_time)


@dataclass(frozen=True)
class PotentialPiece:
    """Acceptance of a possible customer b over request times (start, end] (end None = infinity).

    Exactly one of these describes the piece:
      - `arrival`: constant delivery time B_b- (paper Eq. 6),
      - `idle_pickup_leg`: last interval, vehicle idle; detour = this travel time (Eq. 7),
      - `infeasible=True`: no feasible insertion, acceptance 0.
    """
    start: float
    end: float
    arrival: float = None
    idle_pickup_leg: float = None
    infeasible: bool = False
    route: str = ""


def potential_pieces(dist, T, planned, load_at_T, capacity, location_at_T,
                     origin, destination, passengers=1):
    """Best feasible insertion of b as a function of its request time e > T.

    Brute force, independent of the paper's Algorithm 1: the request-time axis is
    cut at every planned stop arrival. Inside one cut, the set of stops the
    vehicle has not yet reached is fixed, so b's earliest delivery is constant
    (paper Sect. 5.2.1). Per the paper (p. 557), b's pickup may follow stop s
    only if e <= B_s; the first such stop is the committed next stop.

    `planned`: [(OracleStop, arrival_time), ...] remaining tour at time T, in
    order, including the committed next stop. `load_at_T`: onboard load at T.
    `location_at_T`: vehicle location if `planned` is empty (idle vehicle).
    """
    times = [t for _, t in planned]
    cuts = [T] + [t for t in times if t > T]
    pieces = []
    for a1, a2 in zip(cuts[:-1], cuts[1:]):
        if a2 <= a1:
            continue
        e = a2  # any e in (a1, a2] gives the same result; a2 is in the interval
        h = next(i for i, t in enumerate(times) if t >= e)
        served = planned[:h + 1]
        load = load_at_T + sum(
            s.passengers if s.kind == "pickup" else -s.passengers for s, _ in served
        )
        candidates = enumerate_insertions(
            dist=dist,
            start_location=planned[h][0].location, start_time=planned[h][1],
            start_load=load, capacity=capacity,
            remaining_stops=[s for s, _ in planned[h + 1:]],
            new_request_id="b", new_origin=origin, new_destination=destination,
            new_request_time=e, new_passengers=passengers,
            committed_prefix=served,
        )
        best = best_feasible(candidates)
        if best is None:
            pieces.append(PotentialPiece(a1, a2, infeasible=True, route="no feasible insertion"))
        else:
            pieces.append(PotentialPiece(a1, a2, arrival=best.new_delivery, route=describe(best)))

    # Last interval (paper Alg. 1 line 12): vehicle idle at its last location.
    last_location = planned[-1][0].location if planned else location_at_T
    pickup_leg = dist(last_location, origin)
    pieces.append(PotentialPiece(
        cuts[-1], None, idle_pickup_leg=pickup_leg,
        route=f"idle at {last_location}: drive {pickup_leg:g} to {origin}, then direct to {destination}",
    ))
    return pieces


def piece_value(piece, T, mu, lam, direct_time):
    """Expected acceptance contributed by one piece: paper Eqs. (6) and (7).

    y = request time - T, density lam * exp(-lam * y). Eq. (6) has a removable
    singularity at lam * t_b == mu, where the integrand is constant in y.
    """
    t_b = direct_time
    y1 = piece.start - T
    y2 = None if piece.end is None else piece.end - T
    if piece.infeasible:
        return 0.0
    if piece.idle_pickup_leg is not None:                      # Eq. (7)
        p = exp(-mu * piece.idle_pickup_leg / t_b)
        upper = 0.0 if y2 is None else exp(-lam * y2)
        return p * (exp(-lam * y1) - upper)
    if y2 is None:
        raise ValueError("an arrival piece must be bounded")
    k = lam * t_b - mu                                          # Eq. (6)
    front = lam * exp(-mu * (piece.arrival - T - t_b) / t_b)
    if abs(k) < 1e-12:
        return front * (y2 - y1)
    return front * t_b * (exp(-k * y1 / t_b) - exp(-k * y2 / t_b)) / k


def piece_value_numeric(piece, T, mu, lam, direct_time, steps=20000, horizon=200.0):
    """Composite Simpson check of piece_value, integrating Eq. (2) x pdf directly."""
    t_b = direct_time
    a = piece.start
    b = piece.end if piece.end is not None else piece.start + horizon / lam

    def integrand(e):
        if piece.infeasible:
            return 0.0
        if piece.idle_pickup_leg is not None:
            p = exp(-mu * piece.idle_pickup_leg / t_b)
        else:
            p = acceptance_probability(piece.arrival, e, t_b, mu)
        return p * lam * exp(-lam * (e - T))

    n = steps if steps % 2 == 0 else steps + 1
    h = (b - a) / n
    total = integrand(a) + integrand(b)
    for i in range(1, n):
        total += (4 if i % 2 else 2) * integrand(a + i * h)
    return total * h / 3


def potential_value(pieces, T, mu, lam, direct_time):
    return sum(piece_value(p, T, mu, lam, direct_time) for p in pieces)


def describe_pieces(pieces, T, mu, lam, direct_time):
    lines = []
    for p in pieces:
        interval = f"({p.start:g}, inf)" if p.end is None else f"({p.start:g}, {p.end:g}]"
        if p.infeasible:
            what = "infeasible"
        elif p.idle_pickup_leg is not None:
            what = f"constant p = {exp(-mu * p.idle_pickup_leg / direct_time):.6f}"
        else:
            what = f"delivery at {p.arrival:g}"
        value = piece_value(p, T, mu, lam, direct_time)
        lines.append(f"{interval}: {what}, contributes {value:.6f}  [{p.route}]")
    return "\n".join(lines)


def _label(stop):
    return f"{stop.kind[0].upper()}{stop.request_id}@{stop.location}"


def describe(candidate):
    parts = [f"[{_label(s)} t={t:g} committed]" for s, t in candidate.committed]
    parts += [_label(s) for s in candidate.sequence]
    route = " -> ".join(parts)
    times = ", ".join(f"{t:g}" for t in candidate.arrivals)
    status = "feasible" if candidate.feasible else f"INFEASIBLE ({'; '.join(candidate.violations)})"
    return f"{route} | arrivals [{times}] | new delivery {candidate.new_delivery:g} | {status}"
