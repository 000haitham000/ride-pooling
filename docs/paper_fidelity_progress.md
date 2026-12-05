# Paper-fidelity progress log

Last updated: 2026-12-05 (end of session 2). Branch `testing-for-gaps`. All gaps P01–P13 reviewed;
the developers' report is `docs/developers_report.md` (committed).

## Working method (agreed with the user)

Go **gap by gap**: (1) explain the gap clearly with a concrete example, (2) propose the fixture and
test, (3) implement only after the user agrees, (4) run it and show the failure output. The user
reviews code closely and commits/pushes themselves. Plain-language explanations for the
development team live in `docs/developers_report.md` (one section per gap: summary + details,
status label; written all together at the end for consistency). Gaps about functionality that
does not exist get an explanation or feature request instead of a test. Be precise about *which* component a statement
refers to (e.g. `InsertionAlgorithm` vs `Potential`, used vs unused method) — mixing them confused
the discussion once.

## Baseline facts established

- Original suite: `pytest -q` → 28 passed. Running every test file as a script → all 27 exit 0.
  `test_vehicle.py` ≈ copy of `test_example_locking_timing.py`; `test_insertion.py` ≈
  `test_insertion_locking.py`.
- Gap confirmation from code reading (details in the handoff, Sect. 5):
  P01, P02, P03, P04, P05, P06, P07, P13 confirmed. P10 confirmed and worse: dispatchers never pass
  an arrival rate, so `Potential` always uses 0.5 (scenario arrival rate is 1/time unit; paper uses
  per-second rates 0.011–0.033). P09: future customers are a short per-request list from the
  scenario file (4 OD pairs in `full_scenario.json`), equally weighted — closer to the paper's
  sampling variant than to "all V(V−1) pairs".
- **Baseline = the paper's proposed method** (C_ω_χ: K ∪ K′ + potential), not its comparison
  configs (user decision, session 2). Code B0 = `FleetDispatcher(omega=0)` ≈ paper C_B0 (comparison);
  code B1 (`FleetDispatcher`, omega>0) and B2 (`PrecomputedFleetDispatcher`) implement the proposed
  method; paper C_B1 (K′ without potential) has no code counterpart. Name clash: code B1 ≠ paper C_B1.
- Not a gap: idle vehicles' clocks are advanced to the event time by `advance_fleet`
  (`run_full_scenario.py`). Eq. 6 singular case λ·t_b = μ is handled (`potential.py:157`).
- In `potential.py`, `_get_vehicle_availability` (next stop only) is the shared root cause.
  `evaluate_future_request` is **not called by any dispatcher**; the dispatch path is
  `_prepare_vehicle_lines` → `calculate` / `calculate_all_exclusions`.

## Gap status

Report labels: NEEDS WORK = P01–P10 (P05 together with P04; P06 = B1 lifecycle; P08 lower
priority); NO WORK NEEDED = P11–P13. Current results: `tests/paper_fidelity` 18 passed / 11 failed
(all 11 = gap tests of P01–P04); whole pytest suite 46 passed / 11 failed.

| Gap | Status | Tests |
|---|---|---|
| P01 remaining deadlines ignored | **Done** | `tests/paper_fidelity/test_p01_full_tour_feasibility.py`: 3 controls pass, 2 gap tests fail (arrival 4 vs 6; potential 0.966457 vs 0.754094, of which +0.102 from P01 and the rest from P02) |
| P02 vehicle treated as parked at next stop | **Done (underestimate case)** | `tests/paper_fidelity/test_p02_tour_after_next_stop.py`: 6 controls pass, 3 gap tests fail (e=3: delivery 10 vs 8; e=6: 13 vs 9; potential 0.496196 vs 0.610855, all from e > 1). Overestimate case skipped by user decision: same gap, other direction |
| P03 full-after-next-stop vehicle discarded | **Done** | `tests/paper_fidelity/test_p03_capacity_after_next_stop.py`: 5 controls pass, 4 gap tests fail (evaluate_future_request None at e = 0.5/2/4 vs delivery 5/5/6; potential 0 vs 0.721603) |
| P04 no cross-tour relocation (K′) in normal dispatch | **Done** | `tests/paper_fidelity/test_p04_cross_tour_reinsertion.py`: 4 controls pass, 2 gap tests fail (B1 and B2: best option probability 0.367879 (V2, delivery 12) vs 0.882497 (V1 with R2 moved to V2, delivery 5)). Eligibility/rollback tests deferred as specs until relocation exists |
| P05 ruined-tour sets | **Spec only** (untestable until P04 is fixed; see below) | — |
| P06 potential computed inside dispatch | **Explanation only** (user decision: no test; see below) | — |
| P07 party size / capacity | **Feature request only** (user decision: no test; feature absent) | — |
| P08 FTS / pruned Alg. 5 vs exhaustive | **Explanation only** (user decision: no test; results match, procedure differs) | — |
| P09 future-customer set / weights | **Feature request only** (user decision: no test; default overload absent) | — |
| P10 arrival-rate plumbing | **Feature request only** (user decision: no test; rate cannot be passed in) | — |
| P11 cache key | **Dropped** (user decision: not a gap — cache only used by B3; key covers the current potential's inputs) | — |
| P12 acceptance/deadline controls | **Checked, correct** (user decision: no test). RD/acceptance, accept if draw < p, deadline set once at acceptance and never reset (only B3 calls `set_promise` elsewhere), rejection leaves tours unchanged, committed next stop kept (identity always holds in the simulation), score formula right | — |
| P13 per-interval best tour vs envelope | **Not a gap** (user decision): the paper is ambiguous; the code's cutting at crossings (best vehicle at each moment) is the right approach, and the user reads the paper as intending it too. Example: V1 rising 0.43→0.85 vs V2 flat 0.60 on (0, 4], crossing at 1.94: one-tour-per-interval 0.519, code 0.542 | — |

## Insight recorded for P01 (do not re-derive)

Under the triangle inequality, P01 on its own (request times before the committed next stop) can
only **overestimate**: the code's delivery B_next + t(next,b+) + t_b is a lower bound on any real
insertion. Underestimation comes from P02 (vehicle position after the next stop) and P03
(capacity). The user chose **not** to add a note about this to the P01 test file.

## Decisions on paper ambiguities (user, session 2)

1. Alg. 3, k ∈ K′: the **original** tour k₀ that k was derived from is ruined (it changes).
2. Alternatives that depend on a changed tour as **receiver** are ruined too. Example: if the
   offer changes V1 and V2, the alternative "V3 without R5, R5 moved into V2" is unusable (V3's
   original tour itself stays valid).
3. A customer whose pickup is the committed next stop **cannot** be moved (not in K′).

## P05 — pending specification (not testable before P04 is fixed)

Rule (Alg. 3, p. 561, with the decisions above): when scoring an option, leave out the potential
of every tour the option changes, plus every alternative tour derived from or depending on them.
Example with V1, V2, V3:
- Direct insert into V1 → ruined: V1 and all alternatives built from V1 or moving a customer into
  V1. The future potential uses V2, V3 and their remaining alternatives.
- Insert into "V1 with R2 moved to V2" → ruined: V1, V2 and all alternatives built from or moving
  a customer into V1 or V2. The potential uses V3 and its remaining alternatives. If R2 could go
  to V2 or V3, pick the receiver leaving the higher remaining potential (p. 562).

Why no test now: the code has no alternative tours (P04). Without them, Alg. 3 for a direct
insert reduces to "exclude k only", which is exactly what B1 (`Potential.calculate` with
`excluded_vehicle_id`) and B2 (`calculate_all_exclusions`) do. A P05 test would fail only
because of P04. Also pending from P04: eligibility (onboard / committed-next-stop customers not
movable) and rollback (a rejected offer leaves both tours unchanged; a moved customer keeps its
deadline).

## P06 — explanation (no test, by user decision)

**The gap.** The paper splits the work into two phases (Sect. 5.1, Fig. 3; Alg. 4, p. 561). In
the quiet time after a request has been handled, it precomputes the alternative tours K′
(Sect. 4.2) and the intervals and potentials of all tours (Algs. 1–3) and stores them. When the
next request arrives, it only inserts the request into each tour (Alg. 5) and *reads* the stored
potentials. If the next request arrives before the precomputation finishes, it uses what is done
and treats missing potentials as zero. The code has no quiet-time phase: the event loop in
`run_full_scenario.py` only runs `advance_fleet` and then `dispatch`. All potential work happens
inside `dispatch`, after the request has arrived. B1 (`FleetDispatcher.dispatch`) calls
`Potential.calculate` once per candidate vehicle; B2 (`PrecomputedFleetDispatcher.dispatch`) calls
`Precomputation.prepare(use_cache=False)` → `Potential.calculate_all_exclusions` once. Despite its
name, B2's "precomputation" is not the paper's precomputation: it is a faster way of doing the
same in-dispatch calculation.

**B2 as a potential contribution.** B2 gets every "all vehicles except v" potential in one pass
(keeping the best and second-best vehicle for each time interval) instead of one full pass per
vehicle; on the largest benchmark scenario it takes about 0.13 s instead of B1's 0.80 s (README).
That reduction may make it practical to compute the potential *at the moment the request
arrives*, from the fleet's actual state at that moment, instead of reading values computed from
the state after the previous request. The benefit is more up-to-date information: for example, a
driver who moved unexpectedly instead of waiting at the final stop, or a vehicle running late,
would be reflected in the decision, while the response stays fast.

**What is needed to compare the two approaches fairly.**
1. *B1 must follow the paper's lifecycle*: compute K′ and the potentials in the quiet time
   between requests, store them, read them in `dispatch`, and handle interruption (finished
   values usable, missing values zero). Today B1 computes inside `dispatch`, so it is not the
   paper's procedure and cannot serve as the reference.
2. *B2's lifecycle must take live fleet state*: at each request, receive the up-to-date location
   (and time/load) of every vehicle and compute the potential from it. Today `advance_fleet` only
   moves vehicles along their planned schedule, so "current state" and "planned state" are always
   identical and B2's advantage cannot show.
3. *The simulation must allow deviations from the plan* (delays, unexpected moves, drivers not
   waiting at their last stop). In the paper's model vehicles never deviate (Sect. 3.1), so with
   no deviations both approaches see the same state; the comparison only becomes informative
   once the real state can differ from the planned one.

**Caveats.** Live-state evaluation is an extension of the paper, not part of the baseline; keep
it separate (handoff Sect. 7). B2's speed advantage must be re-measured once P01–P03 and P04 are
fixed: full-tour insertions per interval and alternative tours make each potential calculation
much more expensive, and the top-two trick only covers single-vehicle exclusions, not the
two-tour ruined sets of P05.

## P07 — feature request for the developers (no test, by user decision)

**Add party size (number of passengers per request).** In the paper a request is
W_i = (i+, i−, e_i+, q_i+), where q_i+ is the number of persons travelling together (Sect. 3,
p. 548). Capacity is checked as Q_p + q_m ≤ Q at every position (Alg. 5, pp. 576–578), and the
experiments use Q = 6 with party sizes 1–6 (drawn from Exp(0.9), rounded up, redrawn if > 6;
Sect. 6, p. 563). The code has no passenger count: `Request` (`models/request.py`) has no such
field, and every load update assumes exactly one person — `TourEvaluator.evaluate`
(`models/tour_evaluator.py:146,150`), `Potential._get_vehicle_availability`
(`models/potential.py:25,28`), `advance_fleet` (`run_full_scenario.py:72,74`) and the B3 forecast
(`urgent_fleet_dispatcher.py:60,62`). Requested change: add a passenger count to `Request`
(default 1, so existing scenarios keep working), read it from the scenario files, and use it in
every load update and capacity check, including the potential's check for whether a possible
future customer fits (`load + q_b <= capacity` rather than `load < capacity`). Reject or flag a
request whose party exceeds the vehicle capacity. Once the field exists, tests can follow the
handoff plan: capacity 3, load 2, a party of 2 cannot ride alongside but can be appended after a
dropoff; pickup adds 2 and dropoff subtracts 2. The independent oracle
(`tests/paper_fidelity/paper_oracle.py`) already supports `passengers`.

## P08 — explanation (no test, by user decision)

**Same result, different procedure.** The paper finds a request's best insertion with
Algorithm 5 (Appendix C, pp. 576–578): it uses forward time slack (Appendix B) — the extra delay
each point of the tour can absorb before a later passenger misses a deadline — so that the
feasibility of a detour is one comparison, and it prunes positions that cannot beat the best
delivery found so far. The code (`InsertionAlgorithm.find_best_insertion`, `models/insertion.py`)
tries every pickup/dropoff pair and re-simulates the whole tour for each with
`TourEvaluator.evaluate`: about n² candidates × n steps per vehicle for a tour of n stops,
versus at most about n² for Algorithm 5 and usually much less. Both must return the same
earliest delivery; every control test so far (P01–P04) shows the code agreeing with the
independent oracle. Neither the paper nor the code defines tie-breaking, so the chosen route
may differ between equally fast options, but the delivery time cannot. This is a performance
gap, not a correctness gap, but it becomes important once P01–P04 are fixed: the potential will
then run a full insertion for every vehicle, every possible future customer and every time
interval, and the alternative tours of P04 add one insertion per movable customer and receiving
tour. Implementing Algorithm 5 (with the exhaustive search kept as a test oracle) is then
strongly recommended.

## P09 — feature request (no test, by user decision)

**Keep the argument, add a paper default.** The paper evaluates the potential over every possible
trip: all V(V−1) ordered pairs of distinct stops, each weighted 1/|PC| (Alg. 3, p. 561), matching
its uniform demand (clustered variant in Appendix G). The code's `Potential.calculate` /
`calculate_all_exclusions` average, with equal weights, the list of future customers they are
given — that averaging is correct, and taking the list as an argument is useful: it allows other
demand models (sampled, clustered or weighted trips) without changing the potential code. The
problem is in the benchmark inputs: `create_benchmark_scenarios.py` writes the same four trips
(`FUTURE_OD = [D→E, E→C, A→C, B→D]`) into every request, and `run_full_scenario.create_future_requests`
passes them on, while real requests are drawn uniformly from all 20 ordered pairs of the 5-stop
network. A vehicle near C, for example, gets no credit for trips starting at C. Requested change:
keep the current signature, and add a variant (an "overload", e.g. `future_requests=None`) that
generates all ordered pairs of distinct stops of the network internally, weights them equally,
and is the default when no list is given; then let the baseline benchmark use that default (and
regenerate or stop relying on the `future_requests` field in the scenario files). The unused
`future_time` field is harmless: the potential integrates over all arrival times. A test can be
added once the default exists (e.g. the default set equals all V(V−1) pairs; two trips with values
0.2 and 0.8 average to 0.5).

## P10 — feature request (no test, by user decision)

**Pass the real arrival rate to the potential.** The potential weights each possible request
time of the next customer by the arrival density λe^{−λy} (Eqs. 5–7, p. 559), so λ must match
the actual demand, in the same time unit as the travel times (the paper uses seconds:
λ ∈ {0.0111, 0.0167, 0.0333} s⁻¹, Sect. 6, p. 563). In the code, `Potential` and `Precomputation`
accept `arrival_rate` with a default of 0.5, but nothing ever sets it: `FleetDispatcher` builds
`Potential(network, mu)`, `PrecomputedFleetDispatcher` builds `Precomputation(network, mu)`, B3
reuses B2's precomputation, and none of the dispatcher constructors or `make_dispatcher`
(`run_full_scenario.py`) accept a rate. So λ = 0.5 per time unit is always used, while the
scenarios generate requests at a different rate (`full_scenario.json`: one per time unit;
benchmark scenarios: one every 0.75 or 0.60 units, i.e. about 1.33–1.67 per unit, plus urgent
requests). Requested change: add an `arrival_rate` parameter to the dispatchers and pass it on to
`Potential` / `Precomputation`; state it in the scenario file (or derive it from the scenario's
request generation) and pass it through `make_dispatcher`; document the time unit. A test can
follow once the rate can be set: e.g. the handoff's analytic single-stop example (Sect. 4.2 of
the handoff), checking that the dispatcher's potential changes with λ as computed by hand.

## Next step: wait for the developers' branch

The developers' report is `docs/developers_report.md` (labels, test table, process, acceptance
criteria). When the developers share their branch: run the paper-fidelity suite (the 11 gap tests
must pass, the 18 controls must keep passing, plus the original suite), then add tests for the
explanation-only / feature-request gaps (P04 eligibility and rollback, P05, P06 lifecycle, P07,
P09, P10) and iterate.
