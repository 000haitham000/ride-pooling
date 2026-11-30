# Paper-fidelity progress log

Last updated: 2026-11-29 (end of session 1). Branch `testing-for-gaps`, last commit `1136a28`.

## Working method (agreed with the user)

Go **gap by gap**: (1) explain the gap clearly with a concrete example, (2) propose the fixture and
test, (3) implement only after the user agrees, (4) run it and show the failure output. The user
reviews code closely and commits/pushes themselves. Be precise about *which* component a statement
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
- Not a gap: idle vehicles' clocks are advanced to the event time by `advance_fleet`
  (`run_full_scenario.py`). Eq. 6 singular case λ·t_b = μ is handled (`potential.py:157`).
- In `potential.py`, `_get_vehicle_availability` (next stop only) is the shared root cause.
  `evaluate_future_request` is **not called by any dispatcher**; the dispatch path is
  `_prepare_vehicle_lines` → `calculate` / `calculate_all_exclusions`.

## Gap status

| Gap | Status | Tests |
|---|---|---|
| P01 remaining deadlines ignored | **Done** (commit `1136a28`) | `tests/paper_fidelity/test_p01_full_tour_feasibility.py`: 3 controls pass, 2 gap tests fail (arrival 4 vs 6; potential 0.966457 vs 0.754094, of which +0.102 from P01 and the rest from P02) |
| P02 vehicle treated as parked at next stop | **Next** | — |
| P03 full-after-next-stop vehicle discarded | To do | — |
| P04 no cross-tour relocation (K′) in normal dispatch | To do | — |
| P05 ruined-tour sets | To do (paper Alg. 3 ambiguities — see notes) | — |
| P06 potential computed inside dispatch | To do | — |
| P07 party size / capacity | To do | — |
| P08 FTS / pruned Alg. 5 vs exhaustive | To do | — |
| P09 future-customer set / weights | To do (clarified above) | — |
| P10 arrival-rate plumbing | To do (confirmed) | — |
| P11 cache key | To do | — |
| P12 acceptance/deadline controls | To do | — |
| P13 per-interval best tour vs envelope | To do (paper Alg. 2 picks one tour per interval; code switches at crossings) | — |

## Insight recorded for P01 (do not re-derive)

Under the triangle inequality, P01 on its own (request times before the committed next stop) can
only **overestimate**: the code's delivery B_next + t(next,b+) + t_b is a lower bound on any real
insertion. Underestimation comes from P02 (vehicle position after the next stop) and P03
(capacity). The user chose **not** to add a note about this to the P01 test file.

## Next step: P02 (agreed plan, not started)

1. P02 underestimate test, same structure as P01 (oracle control tests + failing gap test through
   `Potential.calculate`, failure message broken down per request-time interval). Fixture:
   ```
   roads: B–F 4, F–G 3  (B–G = 7 via F); add an origin location for the vehicle (e.g. A–B 1)
   vehicle heading to B (arrive 1, committed), then dropoff at F (arrive 5); tour ends at F
   future customer b: F → G, direct 3, mu = 0.5, T = 0, lambda passed explicitly (0.5)
   ```
   Expected: e ≤ 1: both deliver at 8; e in (1,5]: paper delivers at 8 (pickup at F at 5), code
   e + 7 (constant RD 4/3); e > 5: paper idle at F, p = 1; code idle at B, p = exp(−2/3) ≈ 0.513.
   Build the planned tour with `potential_pieces(...)` from `paper_oracle.py`.
2. Later (discuss first): a separate P02 **overestimate** case (tour moves the vehicle away from
   b's pickup). The P01 integrated test already shows this direction in its (1, ∞) part.
