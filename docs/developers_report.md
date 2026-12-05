# Developers' report: paper-fidelity gaps in the RidePooling baseline

**Date:** 2026-12-05

**Repository:** https://github.com/000haitham000/ride-pooling.git

**Branch with the tests, explanations and this report:** `testing-for-gaps`

**Reference paper:** A. Schulz, C. Pfeiffer (2026), *Efficient insertion and reoptimization
algorithms for a customer-oriented dynamic dial-a-ride problem*, OR Spectrum 48:541–586,
DOI [10.1007/s00291-026-00847-0](https://doi.org/10.1007/s00291-026-00847-0) (open access, CC BY 4.0).

---

## 1. Purpose and scope

This report lists where the implementation deviates from the algorithm published in the paper
above, and what has to change. It will also be used by AI agents to re-evaluate the code after
the developers add their fixes, so every section has a fixed status label and, where applicable,
exact test names.

**We are still testing the baseline.** The baseline is the method the paper *proposes*
(insertion into the planned tours and into precomputed alternative tours, scored with the
future-customer potential; Algorithms 1–5). It is not the paper's comparison configurations.
Any new contributions will be discussed once the baseline implementation is sound. For this
reason the urgent-request extension (B3: `urgent_fleet_dispatcher.py`, `urgent_handler.py`,
`request_relocator.py`) is not discussed here. Ideas for future contributions appear only where
needed, because the first round of the implementation already contains some promising ones (see
P06); the scope of that discussion will be wider once the baseline is sound.

**How the code's dispatchers map to the paper.**

| Code | What it is | Paper | Tested against the paper? |
|---|---|---|---|
| B0 = `FleetDispatcher(omega=0)` | best insertion for the current request only | comparison configuration C_B0 | No: a comparison benchmark, correct as it is |
| B1 = `FleetDispatcher(omega>0)` | insertion + potential | proposed method | **Yes** |
| B2 = `PrecomputedFleetDispatcher` | same decisions as B1, faster potential calculation | proposed method | **Yes** |

Note the name clash: the code's "B1" is not the paper's comparison configuration C_B1, and the
code's "B2 – Precomputation" is not the paper's between-requests precomputation (see P06).

## 2. How this document is structured

- **Each section (P01–P13) describes one gap**, i.e. one point where the code was compared with
  the paper.
- **Each section has a summary** in plain language and, where necessary, a **details** paragraph
  (paper references, code locations, expected values).
- **Each section carries a status label:** `Status: NEEDS WORK` or `Status: NO WORK NEEDED`.
- **If applicable, a section lists its failing tests.** These are the tests that must pass once
  the gap is fixed. The same section also lists the passing control tests of that module, which
  check the fixture and the independent oracle and must keep passing.
- **Some sections are explanations only (no tests).** A test was not suitable for them, for
  example because the functionality does not exist yet (there is nothing to call) or because the
  difference is procedural rather than in the results.
- **Some sections describe non-problematic points.** They are worth knowing, but no work is
  needed. Section 4 lists which sections need work and which do not.

## 3. Process and acceptance criteria

1. Create your own branch from `testing-for-gaps`, make the fixes and changes you need, and share
   the branch with us for verification.
2. **Gaps with failing tests:** the acceptance criterion is that those tests pass.
3. **Gaps with an explanation only:** once we receive your branch, we will add further tests.
   Depending on their outcome we may need to iterate. If everything is fine, we can go ahead and
   discuss further contributions.
4. With your branch, please send a short note per gap: what changed and in which files, any
   deviation from the paper or from the decisions recorded in this report, and any gap you did
   not address.

**Ground rules**

- **The tests are the specification; do not edit them to make them pass.** This covers
  `tests/paper_fidelity/`, including the independent oracle `paper_oracle.py`. Gap tests fail
  plainly on purpose (no skip, no xfail). If you believe a test or an expected value is wrong,
  tell us and explain why instead of changing it.
- **Nothing that passes today may break:** the original test suite (pytest and the script-style
  tests), all paper-fidelity control tests, B0's behaviour as the paper's C_B0, the agreement of
  B1 and B2, and B3 must keep running (it is not evaluated now, but it must not break).
- **Suggested order of work:**
  1. P01–P03 together: they share one root cause.
  2. P04, then P05 (P05 depends on P04).
  3. P07, P09, P10 (parameters and plumbing).
  4. P06 and P08 (procedure and speed).
- **The paper is the reference.** Where the paper is ambiguous, this report records the decision
  to follow (P04, P05, P13). A transcription of the relevant algorithms is in
  `docs/paper_algorithm_notes.md`.
- **New parameters keep today's behaviour by default:** party size defaults to 1, the list of
  future customers stays an optional argument with an all-trips default, and the arrival rate
  gets a documented time unit (more details about these parameters in their respective sections below).

**Running the tests** (Windows, project root; Python 3.12 in `.venv`):

```
.venv\Scripts\python.exe -m pytest tests/paper_fidelity -v      # paper-fidelity tests
.venv\Scripts\python.exe -m pytest -q                            # whole pytest suite
```

Current result: `tests/paper_fidelity` → 18 passed, 11 failed (all 11 are the gap tests listed
below). Whole pytest suite → 46 passed, 11 failed.

## 4. Status overview

### 4.1 Which sections need work

| Gap | Topic | Status | Type |
|---|---|---|---|
| P01 | Potential ignores promises (deadlines) later in the plan | **NEEDS WORK** | failing tests |
| P02 | Potential assumes the vehicle parks at its next stop | **NEEDS WORK** | failing tests |
| P03 | Potential discards a vehicle that is full after its next stop | **NEEDS WORK** | failing tests |
| P04 | No alternative tours (moving one waiting customer) in dispatch | **NEEDS WORK** | failing tests |
| P05 | Which potentials to leave out after a change (ruined tours) | **NEEDS WORK** (together with P04) | specification; tests after P04 |
| P06 | Potential computed while the customer waits | **NEEDS WORK** (B1 lifecycle) | explanation |
| P07 | Party size (several passengers per request) | **NEEDS WORK** | feature request |
| P08 | Insertion procedure (forward time slack, pruning) | **NEEDS WORK** (lower priority: results already correct) | explanation |
| P09 | Default set of future customers | **NEEDS WORK** | feature request |
| P10 | Arrival rate cannot be passed to the potential | **NEEDS WORK** | feature request |
| P11 | Cache key of `Precomputation` | NO WORK NEEDED | checked, not a gap |
| P12 | Acceptance, deadlines, rejection, committed next stop | NO WORK NEEDED | checked, correct |
| P13 | Best vehicle per moment vs. per interval | NO WORK NEEDED | paper ambiguous; code is right |

### 4.2 Newly added tests

All tests are in `tests/paper_fidelity/`. Parametrized tests are listed with their parameters.

| Gap | Newly added tests that pass (controls) | Newly added tests that currently fail (until the gap is fixed) |
|---|---|---|
| P01 | `test_p01_full_tour_feasibility.py`: `test_p01_oracle_fixture_is_sound`, `test_p01_production_insertion_agrees_with_oracle`, `test_p01_integration_oracle_is_sound` | `test_p01_future_request_respects_remaining_deadlines`, `test_p01_dispatch_potential_respects_remaining_deadlines` (the latter also needs P02) |
| P02 | `test_p02_tour_after_next_stop.py`: `test_p02_oracle_fixture_is_sound`, `test_p02_production_insertion_agrees_with_oracle[0.5, 3.0, 6.0]`, `test_p02_future_request_before_next_stop_agrees`, `test_p02_integration_oracle_is_sound` | `test_p02_future_request_follows_tour_after_next_stop[3.0, 6.0]`, `test_p02_dispatch_potential_follows_tour_after_next_stop` |
| P03 | `test_p03_capacity_after_next_stop.py`: `test_p03_oracle_fixture_is_sound`, `test_p03_production_insertion_agrees_with_oracle[0.5, 2.0, 4.0]`, `test_p03_integration_oracle_is_sound` | `test_p03_future_request_not_discarded_when_full_after_next_stop[0.5, 2.0, 4.0]`, `test_p03_dispatch_potential_keeps_vehicle_full_after_next_stop` |
| P04 | `test_p04_cross_tour_reinsertion.py`: `test_p04_oracle_tours_as_planned`, `test_p04_oracle_alternative_tour_by_moving_r2`, `test_p04_production_building_blocks_can_do_each_step`, `test_p04_production_insertion_agrees_on_tours_as_planned` | `test_p04_dispatch_considers_tours_with_one_customer_moved[B1 FleetDispatcher, B2 PrecomputedFleetDispatcher]` |
| P05–P13 | — (no tests; see the sections) | — |

Totals: 18 passing controls, 11 failing gap tests.

---

## 5. Background: what the potential is

When a new request arrives, the dispatcher asks two questions:

1. Which vehicle serves this customer best?
2. If this customer is given to vehicle X, how well can the rest of the fleet still serve the
   *next* customer, whoever that turns out to be?

The answer to the second question is the **potential**. To compute it, one has to predict where
each vehicle will be over the coming minutes and what it has already promised to other
passengers. The dispatcher's score is (1−ω)·acceptance + ω·potential (Algorithm 4).

In the code, the potential is computed in `models/potential.py`: `Potential.calculate` (used by
B1) and `Potential.calculate_all_exclusions` (used by B2), both through
`_prepare_vehicle_lines`. **The shared root cause of P01–P03** is
`Potential._get_vehicle_availability`, which reads only the vehicle's **next stop** and ignores
the rest of its plan. The paper instead fits the future customer into the vehicle's **whole
remaining plan** (Algorithm 1, using Algorithm 5) for every moment that customer might call.
(`Potential.evaluate_future_request` uses the same logic; it is not called by any dispatcher, but
the tests use it because it shows the result for a single request time directly.)

---

## P01 — The potential ignores promises to existing passengers

`Status: NEEDS WORK` · failing tests

**Summary.** When the code imagines serving a future customer, it does not check whether doing
so would make passengers already in the plan late. Example (roads A–B 1, B–C 1, B–E 3): a vehicle
is heading to B to pick up R1, who has been promised arrival at C by time 2. A future customer at
B wants to go to E. The code plans "pick up at B, drive straight to E" and delivers at 4
(acceptance 0.92). That would deliver R1 at 8 instead of 2. The only valid plans drop R1 at C
first and deliver the future customer at 6 (acceptance 0.66). So the code makes vehicles that are
tied up by promises look better placed than they are.

**Details.** Paper: Algorithm 1 (p. 558) finds the future customer's best insertion with
Algorithm 5 on the whole tour, keeping every deadline l_j−, the capacity and the committed next
stop (Appendix C, pp. 576–578). Code: `_get_vehicle_availability` (`models/potential.py:16–36`).
Integrated potential (decision time 0, μ = 0.5, λ = 0.5): expected 0.754094, code 0.966457. The
part of the difference that comes from request times before the next stop is P01; the rest comes
from P02, so `test_p01_dispatch_potential_respects_remaining_deadlines` passes only when both are
fixed. The control `test_p01_production_insertion_agrees_with_oracle` shows that the code's own
`InsertionAlgorithm` already finds the correct answer (6): the potential just does not use it.

**Failing tests:** `test_p01_future_request_respects_remaining_deadlines`,
`test_p01_dispatch_potential_respects_remaining_deadlines`.

## P02 — The potential assumes the vehicle parks at its next stop forever

`Status: NEEDS WORK` · failing tests

**Summary.** The code assumes that once a vehicle reaches its next stop, it stays there; every
later stop, including where the plan actually ends, is ignored. Example (roads A–B 1, B–F 4,
F–G 3): a vehicle heads to B (arrives at 1), then drives to F to drop someone off (arrives at 5),
and its plan ends there. A future customer at F wants to go to G.

| Customer calls at time e | Reality (paper) | Code's belief |
|---|---|---|
| before 1 | vehicle reaches F at 5, customer arrives at 8 | same: 8 ✓ |
| between 1 and 5 | vehicle already driving to F: pickup at 5, arrival at 8 | "parked at B": arrival at e + 7 ✗ |
| after 5 | parked at F where the customer is: acceptance 100% | still "parked at B": acceptance ≈ 51% ✗ |

Here the code makes the vehicle look worse than it is; if the plan takes the vehicle away from
where customers are, the code makes it look better than it is (the P01 fixture shows that
direction). Either way the dispatcher compares vehicles using wrong positions.

**Details.** Paper: Algorithm 1 (p. 558): the vehicle is idle only after the **last** stop of its
tour, at that last location (line 12, Eq. 7). Code: `_get_vehicle_availability` and
`_prepare_vehicle_lines` (`models/potential.py:78–136`) build a two-piece curve "busy until the
next stop, then idle there". Integrated potential: expected 0.610855, code 0.496196; the whole
difference comes from request times after the next stop.

**Failing tests:** `test_p02_future_request_follows_tour_after_next_stop[3.0]`,
`test_p02_future_request_follows_tour_after_next_stop[6.0]`,
`test_p02_dispatch_potential_follows_tour_after_next_stop`.

## P03 — The potential discards a vehicle that is full after its next stop

`Status: NEEDS WORK` · failing tests

**Summary.** To decide whether a vehicle could take a future customer, the code checks only how
many seats are free right after its next stop. If none are, the vehicle is dropped from the
potential entirely, for every moment the future customer might call, even long after the
vehicle has emptied out. Example (roads A–B 1, B–C 2, C–D 2; one seat): the vehicle picks up R1
at B (time 1) and drops R1 at C (time 3), where its plan ends. A future customer at C wants to go
to D. In reality the customer can be picked up at C at 3 and delivered at 5 (and with acceptance
100% after time 3, when the vehicle is empty at C). The code counts the vehicle as useless: the
potential is 0 instead of 0.722. In a fleet, such a vehicle simply vanishes from the comparison.

**Details.** Paper: Algorithm 5 checks capacity at every insertion position
(Q_p + q_m ≤ Q, lines 5 and 17, pp. 576–578); a full stretch only rules out a pickup during that
stretch. Code: `load >= vehicle.capacity` after the next stop in `_prepare_vehicle_lines`
(`models/potential.py:96`) and `evaluate_future_request` (line 44). Integrated potential:
expected 0.721603, code 0.000000. Unlike P01 and P02, the code is wrong even for request times
before the next stop.

**Failing tests:** `test_p03_future_request_not_discarded_when_full_after_next_stop[0.5]`,
`[2.0]`, `[4.0]`, `test_p03_dispatch_potential_keeps_vehicle_full_after_next_stop`.

## P04 — Dispatch never moves a waiting customer to another vehicle

`Status: NEEDS WORK` · failing tests

**Summary.** Sometimes the best way to serve a new customer is to hand a waiting customer
(booked, not yet picked up) from one vehicle to another, so that the first vehicle is free for
the newcomer, while the moved customer still arrives by their promised deadline. The paper
prepares such moves between requests and tries every new request against both the planned tours
and these alternative tours. The code only tries the planned tours. Example (a straight line;
W[−3], A[0], B[1], H[9], P[10], Q[12]): V1 is at A, drops R1 at B, then must serve R2 (P → Q,
deadline 14); V2 is empty at H, right next to P. A new customer at B wants to go to W.

| Option | New customer arrives | Acceptance |
|---|---|---|
| V1 as planned (must serve R2 first, otherwise R2 is late) | 27 | 0.056 |
| V2 as planned | 12 | 0.368 |
| **Paper:** move R2 to V2 (R2 arrives at 3 ≤ 14); V1 takes the customer at B | **5** | **0.882** |

The code can only offer 12.

**Details.** Paper: Sect. 4.1–4.2 (pp. 553–555) and Algorithm 4 (p. 561): after each request,
for every customer of every tour, look for a feasible insertion into every other tour with
Algorithm 5, respecting the customer's own deadline (o = l_i− + 1 in line 2); each success gives
an alternative tour in K′; new requests are inserted into every tour of K ∪ K′. Code:
`FleetDispatcher.dispatch` and `PrecomputedFleetDispatcher.dispatch` call
`InsertionAlgorithm.find_best_insertions`, which loops over the existing vehicles only.
(`request_relocator.py` belongs to B3 and is not part of the baseline.) The gap test checks the
best option the dispatcher *evaluated*, so it does not depend on the potential. The control
`test_p04_production_building_blocks_can_do_each_step` shows that the code's own
`InsertionAlgorithm` can do each step (R2 into V2: 3; new customer into V1 without R2: 5).

Decisions on the paper's ambiguities:
- A customer whose pickup is the vehicle's **committed next stop cannot be moved**; neither can a
  customer already on board.
- A moved customer **keeps their original deadline**.
- If the new customer rejects the offer, **both tours stay unchanged**.

The last three points will be tested once the alternative tours exist.

**Failing tests:** `test_p04_dispatch_considers_tours_with_one_customer_moved[B1 FleetDispatcher]`,
`test_p04_dispatch_considers_tours_with_one_customer_moved[B2 PrecomputedFleetDispatcher]`.

## P05 — Which potentials to leave out after a change (ruined tours)

`Status: NEEDS WORK` (together with P04) · specification; tests after P04

**Summary.** When an option changes a vehicle's plan, that vehicle's stored potential is no
longer valid and must be left out when judging how ready the rest of the fleet is. The paper
calls such tours "ruined". With vehicles V1, V2, V3:
- **Direct insertion into V1:** V1 is ruined, and so is every alternative tour built from V1 or
  moving a customer into V1. The potential uses V2, V3 and their remaining alternative tours.
- **Insertion into "V1 with R2 moved to V2":** V1 **and** V2 are ruined, and so is every
  alternative tour built from either or moving a customer into either. The potential uses V3 and
  its remaining alternatives. If R2 could go to V2 or V3, choose the receiving vehicle that leaves
  the higher remaining potential (p. 562).

**Details.** Paper: Algorithm 3 (p. 561), with these decisions on its ambiguities: the original
tour from which an alternative tour was derived is ruined as well; alternative tours that depend
on a changed tour as the *receiver* of a moved customer are ruined as well. Note also that in the
paper the remaining potential includes the untouched vehicles' alternative tours (Algorithm 2
uses (K ∪ K′) minus the ruined set). Code today: B1 passes `excluded_vehicle_id` to
`Potential.calculate`; B2 obtains all single-vehicle exclusions in one pass
(`calculate_all_exclusions`, keeping the best and second-best vehicle). Without alternative tours
(P04), the paper's rule for a direct insertion reduces to "exclude that one vehicle", which is
exactly what the code does; this is why P05 cannot be tested before P04 is fixed. Note that B2's
best-and-second-best shortcut covers single-vehicle exclusions only; insertions that change two
tours need a different calculation.

## P06 — The potential is computed while the customer waits

`Status: NEEDS WORK` (B1 lifecycle) · explanation

**Summary.** The paper splits the work in two phases. In the quiet time after a request has been
handled, it prepares the alternative tours (P04) and the potentials of all tours and stores them.
When the next request arrives, it only inserts the request into each tour and *reads* the stored
potentials, so the answer is fast. If the next request arrives before the preparation is
finished, it uses what is done and counts what is missing as zero. The code has no quiet-time
phase: all potential work happens inside `dispatch`, after the request has arrived.

**Details.** Paper: Sect. 5.1 and Fig. 3; Algorithm 4 reads stored values (p. 561). Code: the
event loop in `run_full_scenario.py` only runs `advance_fleet` and then `dispatch`. B1
(`FleetDispatcher.dispatch`) calls `Potential.calculate` once per candidate vehicle; B2
(`PrecomputedFleetDispatcher.dispatch`) calls `Precomputation.prepare(use_cache=False)` →
`Potential.calculate_all_exclusions` once. Despite its name, B2's "precomputation" is not the
paper's precomputation; it is a faster way of doing the same calculation inside `dispatch`.

**Work needed:** B1 must follow the paper's lifecycle — compute the alternative tours and the
potentials in the quiet time between requests, store them, read them in `dispatch`, and handle
interruption (finished values usable, missing values zero). This makes B1 the faithful
reference.

**B2 as a promising contribution (for later discussion).** B2 obtains every "all vehicles
except v" potential in one pass instead of one full pass per vehicle (about 0.13 s instead of
0.80 s on the largest benchmark scenario, per the README). This may make it practical to compute
the potential *at the moment the request arrives*, from the fleet's actual state: for example, a
driver who moved unexpectedly instead of waiting at the final stop, or a vehicle running late,
would be reflected in the decision while the response stays fast. To compare this with the
paper's approach, (1) B1 must follow the paper's lifecycle as above; (2) B2's lifecycle must
receive the up-to-date location, time and load of every vehicle at each request and compute from
it; (3) the simulation must allow deviations from the plan (today `advance_fleet` moves vehicles
exactly along their planned schedule, and in the paper's model vehicles never deviate, so the
"live" and "planned" states are identical and the advantage cannot show). This is an extension
beyond the baseline. B2's speed advantage should be re-measured once P01–P05 are fixed, because
full-tour insertions and alternative tours make every potential calculation more expensive.

## P07 — Party size (several passengers per request)

`Status: NEEDS WORK` · feature request

**Summary.** In the paper a request can be for several people travelling together (1–6 in the
experiments, with vehicle capacity 6). In the code every request is exactly one passenger.

**Details.** Paper: a request is W_i = (i+, i−, e_i+, q_i+), where q_i+ is the number of persons
(Sect. 3, p. 548); capacity is checked as Q_p + q_m ≤ Q at every position (Algorithm 5,
pp. 576–578); party sizes are drawn from Exp(0.9), rounded up, redrawn if > 6 (Sect. 6, p. 563).
Code: `Request` (`models/request.py`) has no passenger count, and every load update assumes one
person — `TourEvaluator.evaluate` (`models/tour_evaluator.py:146,150`),
`Potential._get_vehicle_availability` (`models/potential.py:25,28`), `advance_fleet`
(`run_full_scenario.py:72,74`) and the B3 forecast (`urgent_fleet_dispatcher.py:60,62`).

**Requested change:** add a passenger count to `Request` (default 1, so existing scenarios keep
working); read it from the scenario files; use it in every load update and capacity check,
including the potential's check whether a possible future customer fits (load + q ≤ capacity);
reject or flag a party larger than the vehicle capacity. Tests will follow (e.g. capacity 3, load
2: a party of 2 cannot ride alongside but can be added after a drop-off; pickup adds 2, drop-off
subtracts 2). The independent oracle already supports party sizes.

## P08 — Insertion procedure: same result, slower method

`Status: NEEDS WORK` (lower priority: results already correct) · explanation

**Summary.** The paper finds a request's best insertion with Algorithm 5, which uses *forward
time slack* — how much extra delay each point of the plan can absorb before a later passenger
misses a deadline — so that checking a detour is one comparison, and it skips positions that
cannot beat the best delivery found so far. The code tries every pickup/drop-off pair and
re-simulates the whole plan for each. Both return the same earliest delivery; the code just does
more work.

**Details.** Paper: Appendix B (forward time slack) and Appendix C, Algorithm 5 (pp. 576–578).
Code: `InsertionAlgorithm.find_best_insertion` (`models/insertion.py`) with
`TourEvaluator.evaluate`: about n² candidates × n steps per vehicle for a plan of n stops, versus
at most about n² for Algorithm 5 and usually much less. Every control test of P01–P04 shows the
code's insertion agreeing with the independent oracle. Neither the paper nor the code defines
tie-breaking, so the chosen route may differ between equally fast options, but the delivery time
cannot. This becomes important once P01–P04 are fixed: the potential will then run a full
insertion for every vehicle, possible future customer and time interval, and the alternative
tours add one insertion per movable customer and receiving vehicle. Implementing Algorithm 5 is
recommended; keep the exhaustive search available, since it serves as a test oracle.

## P09 — Default set of future customers

`Status: NEEDS WORK` · feature request

**Summary.** The potential is an average over possible next customers. The paper averages over
**every possible trip** (all ordered pairs of different stops, equally weighted). The benchmark
scenarios instead pass the same four hand-picked trips to every request, while real requests are
drawn uniformly from all 20 possible trips of the 5-stop network. A vehicle near C, for example,
gets no credit for trips starting at C. This is mainly a fix to the benchmark scenarios, not to
the potential calculation.

**Details.** Paper: PC = all V(V−1) ordered pairs, each weighted 1/|PC| (Algorithm 3, p. 561);
a clustered variant is in Appendix G. Code: `Potential.calculate` / `calculate_all_exclusions`
average the given list with equal weights — that is correct, and taking the list as an argument
is useful because it allows other demand models (sampled, clustered or weighted trips) without
changing the potential code. The inputs are the problem: `create_benchmark_scenarios.py` writes
`FUTURE_OD = [D→E, E→C, A→C, B→D]` into every request, and
`run_full_scenario.create_future_requests` passes them on.

**Requested change:** keep the current signature, and add a variant (e.g.
`future_requests=None`) that generates all ordered pairs of distinct stops of the network
internally, weights them equally, and is the default when no list is given; let the baseline
benchmark use that default. The per-request `future_time` field is unused by the potential (it
integrates over all arrival times) and is harmless. Tests will follow (e.g. the default set
equals all V(V−1) pairs).

## P10 — The arrival rate cannot be passed to the potential

`Status: NEEDS WORK` · feature request

**Summary.** The potential weights each moment the next customer might call by how likely a call
is then, which depends on the arrival rate λ (requests per time unit). The code always uses
λ = 0.5, whatever the scenario's actual demand.

**Details.** Paper: arrival density λe^{−λy} (Eqs. 5–7, p. 559); in the experiments
λ ∈ {0.0111, 0.0167, 0.0333} per second, in the same time unit as the travel times (Sect. 6,
p. 563). Code: `Potential` and `Precomputation` accept `arrival_rate` (default 0.5), but nothing
sets it — `FleetDispatcher` builds `Potential(network, mu)`, `PrecomputedFleetDispatcher` builds
`Precomputation(network, mu)`, and neither the dispatcher constructors nor `make_dispatcher`
(`run_full_scenario.py`) accept a rate. The scenarios produce about one request per time unit
(`full_scenario.json`) or about 1.33–1.67 per unit (benchmark scenarios, plus urgent requests).

**Requested change:** add an `arrival_rate` parameter to the dispatchers and pass it on to
`Potential` / `Precomputation`; state it in the scenario file (or derive it from the scenario's
request generation) and pass it through `make_dispatcher`; document the time unit. Tests will
follow (e.g. a hand-computed single-vehicle example whose potential changes with λ).

## P11 — Cache key of `Precomputation`

`Status: NO WORK NEEDED` · checked, not a gap

**Summary.** `Precomputation` can reuse its last result when the fleet state is unchanged,
identified by `_get_state_key`. The key covers every input of the current potential, and the
cache is not on the baseline path: B2 calls `prepare(..., use_cache=False)` and B1 does not use
`Precomputation`; only B3 uses the cache.

## P12 — Acceptance, deadlines, rejection, committed next stop

`Status: NO WORK NEEDED` · checked, correct

**Summary.** The basic mechanics match the paper:
- **Acceptance:** acceptance probability exp(−μ·RD) with RD = (delivery − request time − direct
  time) / direct time (Eqs. 1–2), confirmed by every control test of P01–P04. A customer accepts
  if their random draw is below that probability (`AcceptanceDecision.decide`).
- **Deadlines:** set once, right after acceptance, as promised delivery + allowance
  (`Request.set_promise`), and never reset by later insertions. Outside B3, `set_promise` is only
  called for the request being decided.
- **Rejection:** a rejected offer leaves all plans unchanged.
- **Committed next stop:** never moved. The insertion relies on the next stop being the same
  object as the first stop of the tour, which always holds in the simulation.
- **Score:** the formula (1−ω)·acceptance + ω·potential is right; the potential's *value* is
  what P01–P03 are about.

## P13 — Best vehicle at each moment vs. one vehicle per interval

`Status: NO WORK NEEDED` · paper ambiguous; the code takes the right approach

**Summary.** Over time, one vehicle can be best for a future customer early on and another one
later (their acceptance curves cross). The paper's Algorithm 2 (p. 560) says to "find the best
tour for the interval", which could be read as one vehicle per interval. The code also cuts at
the crossing point and always uses whichever vehicle is better at each moment. This is the right
approach (it computes exactly the expected acceptance when the customer gets the best vehicle at
the moment they call), and we read the paper as intending it too. Example: over an interval
(0, 4], a busy vehicle whose acceptance rises from 0.43 to 0.85 and a parked vehicle with
constant 0.60 cross at about 1.94; one vehicle for the whole interval gives 0.519, the code gives
0.542. No change needed. The integration itself is checked by the oracle's formulas against
numerical integration.

---

## Appendix: files on the branch

- `tests/paper_fidelity/` — the tests listed in Section 4.2; `paper_oracle.py` is the
  independent brute-force oracle (insertion enumeration, potential pieces, Eqs. 6–7 with a
  numerical-integration check); `conftest.py` puts the project root on `sys.path`.
- `docs/paper_algorithm_notes.md` — transcription of the paper's Algorithms 1–5, equations,
  lifecycle and settings, with the decisions on ambiguities.
- `docs/paper_fidelity_progress.md` — the working log of this review.
- `RidePooling_research_handoff_2026-11-29.md` — the original handoff with the initial gap list.
