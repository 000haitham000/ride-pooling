# RidePooling research handoff

**Date:** 2026-11-29  
**Purpose:** Transfer the research discussion into an IDE/CLI session, reproduce the published baseline, construct developer-facing regression tests, and only then extend the methodology.  
**Code snapshot:** `RidePooling.zip` (uploaded in the original conversation). No source files have been changed and no tests have been executed in this handoff.

## 1. Instructions for the next coding agent

The first objective is fidelity to the published algorithm, not improving it. Treat the existing implementation as a candidate implementation rather than a reference oracle. Read the original paper, including pseudocode and appendices, before editing. Build small deterministic tests that expose each discrepancy below. Prefer a separate test module per issue or clearly named parametrized cases; document the expected value, derivation, actual value, and paper section. Run existing tests first. Preserve the urgent extension separately; it must not contaminate the baseline. Do not silently change the algorithm to make tests pass. Distinguish mathematical equivalence from procedural fidelity and performance fidelity. The user wants to communicate failing tests to developers, not immediately rewrite the production implementation. Use exhaustive feasible insertion and numerical quadrature as independent test oracles, not as claims about the paper's production algorithm. Record reproducible commands and environment.

## 2. Source and evidence status

Arne Schulz and Christian Pfeiffer (2026), *Efficient insertion and reoptimization algorithms for a customer-oriented dynamic dial-a-ride problem*, OR Spectrum 48, 541–586. Published February 2, 2026. DOI: 10.1007/s00291-026-00847-0. Source: https://link.springer.com/article/10.1007/s00291-026-00847-0 (CC BY 4.0). Instance data: https://www.fdr.uni-hamburg.de/record/14276 . The article's prose was reopened for this handoff; pseudocode images were not transcribed or independently checked line by line. Exact implementation details, tie rules and alternative-tour dependencies must be checked against those images before finalizing tests. The prior conversation's code audit is preserved below, with qualifications. Selected source modules were reopened from the archive and line references checked. This is a static review, not executed validation. Earlier skipped conversation turns are represented by the available numerical record, not a guaranteed verbatim transcript.

## 3. Core methodology and reading notes

### Model and notation (Sections 3–5)

- Homogeneous vehicles, fixed stops, triangle inequality, capacity Q, pickup before delivery, no diversion while traveling to the next committed stop. Empty vehicles remain at the last location. Requests arrive individually. A request can represent multiple passengers.
- `W_i=(i+,i-,e_i+,q_i+)`: origin, destination, request time, passenger count. `s_k^i` ordered remaining stops of vehicle k after request i; `p_k^i` its position and remaining travel to committed stop. `B_i-` scheduled arrival at delivery. `t_i` direct travel time.
- Relative detour `RD=(B_i- - e_i+ - t_i)/t_i`; acceptance `p=exp(-mu RD)`, mu>0 (Eqs. 1–2, verified). Total request-to-delivery time includes waiting and onboard time. After acceptance fix deadline `l_i-=B_i-+l`; do not reset on later insertions.
- Sequential decision process: `S_(i-1) -> W_i -> x_i -> Wbar_i -> S_i`. The action x specifies offered insertion; Wbar is binary acceptance. Transition depends on state, request, decision, response. Immediate cost `C_i=1-Wbar_i`; expectation equals rejection probability. If rejection had cost 10, probability .2 would imply expected cost 2, illustrating why cost and probability are not generally identical. Section 3.2 formalizes the process; Section 4 introduces myopic insertion and Section 5 future potential.
- Section 4 / Appendix C Algorithm 5: optimize feasible insertion by earliest new delivery, respecting commitments. Forward time slack (Appendix B) and pruning accelerate insertion; exhaustive enumeration may be functionally equivalent but not procedurally identical. Unconstrained new customer can be appended to a feasible tour.
- Section 4.2: between arrivals, evaluate feasible relocation of individual eligible existing customers to other tours. Original tours K; alternative tours K' remove a customer whose feasible reinsertion elsewhere is known. New requests may use either. Verify eligibility, expiration and destination choice in source. Only commit actual changes after acceptance.
- Section 5: one-step lookahead, using potential of surviving tours rather than recomputing changed tours online. For possible customer b, compute optimal insertion intervals for each tour (Algorithm 1): optimal pickup position persists until departure from its predecessor; proceed to next relevant interval. Paper uses (a1,a2] convention; continuous arrival distributions make endpoint measure zero, but commitment behavior at exact event times still matters. Algorithm 2 evaluates potential for a subset; Algorithm 3 aggregates across possible customers; Algorithm 4 scores a new insertion. Inspect exact integration/selection in pseudocode rather than assuming the general envelope method below is identical. Paper experiments use uniform distinct OD pairs.
- Ruined tours: direct insertion invalidates changed original tour and derived alternatives; relocation-based insertion also affects receiving tour. Verify complete dependency rule. If several feasible relocation destinations, select according to potential impact. Missing potential calculations due to interruption treated as zero; completed values can be used. Recompute potential between requests even on rejection because time advances; reuse still-valid relocation work as appropriate. Online evaluation should read saved potential, not perform the heavy precomputation itself.
- Weighted score maximization `(1-omega)*p_i+omega*PT_remaining` equivalent to minimizing weighted rejection `(1-omega)*(1-p_i)+omega*(1-PT_remaining)`. The paper reports equal weighting performed best in its study; not a universal guarantee.

## 4. Numerical training example (illustrative, not published benchmark)

Time 10:00, two vehicles, capacity 3, zero service times, one passenger/request. V1 at A, customer 1 A→B; V2 at C, customer 2 C→D. Both waiting, deadline 10:30. New request 3 E→F, 10:00. Assume no movement during enumeration and no committed leg preventing the six placements. Symmetric metric matrix (minutes):

| From/to | A | B | C | D | E | F |
|---|---:|---:|---:|---:|---:|---:|
| A | 0 | 10 | 6 | 14 | 4 | 12 |
| B | 10 | 0 | 8 | 6 | 7 | 4 |
| C | 6 | 8 | 0 | 9 | 5 | 10 |
| D | 14 | 6 | 9 | 0 | 11 | 5 |
| E | 4 | 7 | 5 | 11 | 0 | 8 |
| F | 12 | 4 | 10 | 5 | 8 | 0 |

For each vehicle j, enumerate sequences of j+,j-,3+,3- respecting both precedences. Times below are minutes after 10:00, calculated directly from matrix (supersede earlier inconsistent handwritten/assistant values).

| Sequence | V1 existing delivery | V1 new delivery | V2 existing delivery | V2 new delivery |
|---|---:|---:|---:|---:|
| j+ j- 3+ 3- | 10 | 25 | 9 | 28 |
| j+ 3+ j- 3- | 11 | 15 | 16 | 21 |
| j+ 3+ 3- j- | 16 | 12 | 18 | 13 |
| 3+ j+ j- 3- | 18 | 22 | 19 | 24 |
| 3+ j+ 3- j- | 24 | 20 | 25 | 20 |
| 3+ 3- j+ j- | 34 | 12 | 32 | 13 |

Five feasible per vehicle; last sequence violates existing deadline. Best V1 A→E→F→B, arrival 12, RD=.5, acceptance exp(-.25)=.778800783. Best V2 C→E→F→D, arrival 13, RD=.625, acceptance exp(-.3125)=.731615629. Expected rejection .221199217 and .268384371. Myopic selects V1. Caution: if vehicle is already committed to its initial pickup, enumeration must be restricted accordingly. Test fixture must clarify this. Matrix is illustrative; verify triangle inequality explicitly before using pruning (it has violations, e.g. E→D=11 but E→F→D=13 and E→B→D=13; A→F=12 equals A→E→F; C→F=10 vs C→E→F=13; check all triples programmatically). Use exhaustive enumeration for this fixture regardless.

### 4.1 Simplified future-potential exercises

Candidate A modifies V1 (p=.78), B modifies V2 (p=.73), rounded. Future OD weights A→B .6 and C→D .4. First assumed time-averaged table: V1 (.8,.4), V2 (.3,.9). Surviving potential A=.54, B=.64; rejection .46,.36; equal weights give costs .34,.315, so B wins. These future probabilities were assumed, not derived from schedules.

Later table: V1 (.69488,.45), V2 (.35,.85). Individual potentials .596928 and .55; max-after-time-average fleet value .756928 (not necessarily exact fleet potential; see Section 7). Excluding V1 leaves .55, loss .206928, future rejection .45; excluding V2 leaves .596928, loss .16, rejection .403072. Baseline rejection .243072. Loss is not rejection: `1-PT_remaining = (PT_baseline-PT_remaining)+(1-PT_baseline)`. Thus minimizing weighted immediate rejection plus absolute loss has the same argmin if baseline and weights fixed. If losses equal, smaller immediate rejection wins for omega<1, and at omega=1 both tie. User initially reversed a threshold inequality; minimization selects lower objective. Earlier .51546 threshold pertains to an intermediate hypothetical example whose full inputs are not available; do not use as a regression oracle. For this later table and rounded current probabilities, threshold solves .22+.23w=.27+.133072w, giving w≈.51585, A below, B above. Recompute from exact probabilities when needed.

### 4.2 Exponential arrival time and manual integration

Mean interarrival 10 minutes, lambda=.1/min. Density f(t)=.1 exp(-.1t). P([0,5))=.39346934; P([5,10))=.23865122; P([10,infinity))=.36787944. Illustrative piecewise constant acceptance .5,.7,.9 gives .69488202. Conditional on OD; multiply by OD weights only after integrating if OD independent of time.

Later single-stop exercise: reference time 0, V1 heading to B, arrival at T=10; assume no remaining commitments afterward. A→B direct 10. Before T, vehicle must finish B then drive to A and back to B, absolute delivery 30; elapsed duration 30-t; RD=2-.1t, p(t)=exp(-1+.05t). At t=4, RD=1.6, p=.449328964 (earlier .74 was incorrect for this committed-leg scenario). After T, remains B: duration 20, RD=1, p=exp(-.5)=.60653066. Tail contribution exp(-1)*exp(-.5)=.22313016. First interval contribution integral .1 exp(-1-.05t) dt from 0 to 10 = 2 exp(-1)(1-exp(-.5)). Total approximately .51263 (exact values generated in appendix below). The antiderivative in the earlier user answer omitted division by -.05; acceptance is positive, never a negative exponential.

C→D direct 9, B→C=8, B→D not needed. Before T, delivery 27; RD=(18-t)/9, p=exp(-1+t/18). After T, duration 17, p=exp(-4/9)=.64118039. First contribution integral .1 exp(-1-2t/45) dt = 2.25 exp(-1)(1-exp(-4/9)); tail exp(-1)*exp(-4/9). Overall ≈.533. With OD weights .6,.4, V1 potential ≈.52. These formulas apply to one remaining committed stop and no further obligations; they do not validate a two-segment approximation for a multi-stop tour.

## 5. Code audit — priority for developer handoff

Archive has Python `models/`, `benchmarks/`, README, scenarios/results and existing tests. B0 myopic; B1 potential-aware; B2 shared top-two calculation for B1; B3 urgent reserve/relocation. B1/B2 equivalence cannot establish fidelity to the article. The previous audit identified material baseline gaps; selected source lines rechecked below. Line numbers refer to uploaded snapshot, not a future branch.

| ID | Severity / classification | Evidence and expected behavior |
|---|---|---|
| P01 | Critical correctness | `models/potential.py:16–76,78–136`: `_get_vehicle_availability`, `evaluate_future_request`, `_prepare_vehicle_lines` use only next stop, its arrival and adjusted load. Remaining commitments not evaluated. Full-tour optimal feasible hypothetical insertion required. Can overestimate or underestimate. |
| P02 | Critical correctness | Same module 78–136 gives one busy and one idle segment. After next stop it assumes a stationary vehicle even when tour has remaining stops. Algorithm 1 must track optimal insertion positions and departure boundaries, not just next-stop time. |
| P03 | Critical correctness | `potential.py:44–48,96–100` rejects capacity-full after next stop for entire request/curve. Later dropoff can free capacity; appending is feasible. |
| P04 | Critical missing feature | `precomputed_fleet_dispatcher.py:18–36`; `insertion.py:15–29` loops existing vehicles only. Normal dispatch lacks generated K' and evaluation of single-customer cross-tour relocations. `request_relocator.py` exists in urgent path, not equivalent baseline behavior. |
| P05 | Critical dependency correctness | `potential.py:351–478,480 onward`: single vehicle exclusion/top-two approach insufficient for relocation-based moves and invalidating related alternative tours. Full ruined-tour sets required. |
| P06 | High procedural/performance | `precomputed_fleet_dispatcher.py:20–28`: calls `prepare(...use_cache=False)` *inside* dispatch. Paper computes before next request and reads stored values; partial work has defined semantics. B2 is shared in-call calculation, not temporal precomputation. |
| P07 | High model restriction | `request.py:1–29` lacks passenger count; `tour_evaluator.py:146,150` and potential load adjustment use +/-1. Vehicle state updates also need inspection. Multi-passenger capacity unsupported. |
| P08 | Procedural/performance | `insertion.py:31 onward` exhaustive candidate construction and full evaluator calls. No FTS/pruning found. May be result-equivalent; demonstrate correctness separately from computational work. |
| P09 | Conditional model restriction | `potential.py:531 onward` averages list equally. Correct for uniform OD enumeration or representative equally weighted sampling; arbitrary OD weighting is an extension, not a defect in matching uniform experiments. |
| P10 | Configuration risk | `Potential` and `Precomputation` default lambda=.5; `PrecomputedFleetDispatcher.__init__` does not expose rate. Verify simulation units and plumbing; default alone is not proof of incorrect results. |
| P11 | State/cache risk | `precomputation.py:19–37` state key: verify all tour stops, times, commitments, request deadlines, demand and policy parameters represented. B3 uses cache, B2 disables it. Test stale values; not a confirmed cache bug. |
| P12 | Positive control | `insertion.py` computes RD and exponential acceptance correctly for valid metric, positive direct time; dispatch score at line 41 equivalent to rejection objective. `request.py:31–34` promise/deadline setter correct in isolation. Verify promise not reset and rejection leaves state unmodified. |
| P13 | Positive control with qualification | `potential.py:199 onward` pairwise crossings and envelope integration; 351 onward top-two exclusions. Mathematical idea valid for supplied affine log-probability curves and single exclusions. Inputs incomplete; test integration independently. Not yet established as exactly paper pseudocode. |

Earlier audit also described B0/B1 direct insertion and preservation of committed stop as largely correct, but this is not certification. `insertion.py` uses object identity for first stop and passes reference tour to evaluator. Test equivalent copied stops and actual commitment handling. Inspect `tour_evaluator.py`, `vehicle.py`, `acceptance.py`, `fleet_dispatcher.py`, simulation entry points and benchmark scripts before making further claims. Fixed deadline allowance is supported in setter; lifecycle must be verified. No evidence yet of differential agreement with published results.

## 6. Proposed unit-test plan (not executed; expected outcomes are test specifications)

Use minimal metric networks, deterministic acceptance random draws, explicit event times, and snapshots of mutable state. For each case save a developer-facing failure message with expected and actual values. Establish independent exhaustive oracle that advances a copy of vehicle along the original schedule to hypothetical arrival, freezes the next committed stop, enumerates all feasible pickup/dropoff pairs, checks load and absolute deadlines, and selects earliest delivery. Integrate with numerical quadrature split at known schedule boundaries; use analytic cases for precise values. Never use the production Potential as its own oracle.

| Test name | Fixture and assertion |
|---|---|
| test_full_tour_deadline_not_ignored (P01) | Line metric A=0,B=1,C=2,D=3,E=4. Vehicle en route to B at t=1, existing onboard passenger delivery C deadline 2, future B→E at t=0, capacity 2. Direct B→E would delay existing C delivery beyond 2; but pickup B then C then E is feasible and equally fast, so **this naive fixture does not demonstrate failure**. Use explicit off-route branch instead: B=(0,0), C=(1,0), E=(0,3) with Manhattan distances; existing C deadline 2, future B→E, vehicle reaches B at 1. Picking up at B then serving C and E arrives 6, direct ignoring C arrives 4. Existing C first then returning B also arrives 6. Expected p=exp(-mu*(6-3)/3), versus shortcut exp(-mu*(4-3)/3). Confirm fixture's committed B stop is a legitimate stop and loads/requests consistent. |
| test_full_after_next_stop_can_serve_later (P03) | Capacity 1, next pickup at B t=1 fills vehicle, existing dropoff C t=3, hypothetical C→D direct 2 at time 0. Feasible append delivery t=5, p=exp(-mu*1.5)>0. Existing implementation may return None/zero. Use line metric B=0,C=2,D=4; vehicle starts one unit before B. |
| test_multi_stop_tail_location (P02) | Vehicle travels to B at 1 then C at 3, finishes at C. Hypothetical C→D after t=3: expected RD=0, p=1. Current two-piece curve can retain B as idle location and give p<1. Test the curve and integrated value; include appropriate committed stop and passenger state. |
| test_interval_boundaries_follow_optimal_pickup (P02) | Multi-stop tour with at least two genuine changes in optimal pickup position; compare boundary list and best arrival on each side against exhaustive oracle and Algorithm 1. Do not assume every stop is a boundary. Test exact departures separately. |
| test_normal_request_uses_feasible_cross_tour_reinsertion (P04) | Construct two metric tours, one containing movable unpicked customer, so removal allows an earlier new delivery and other tour can take customer within original deadline. Verify by exhaustive search that relocated option strictly improves score (start omega=0). Assert normal policy enumerates K' and selects it. Freeze resulting fixture and expected route times once confirmed. |
| test_relocation_eligibility_and_rollback (P04) | Cannot transfer onboard/committed customer when prohibited by paper; eligible unpicked customer transferable. Rejected new offer must leave both original tours and obligations unchanged. Accepted relocation preserves original deadline. |
| test_ruined_sets_original_and_alternatives (P05) | Synthetic K={1,2,3}, K' includes alternatives derived from each. On direct change of 1, no potential from 1 or its alternatives; on relocation involving 1 and 2, remove both and applicable alternatives. Verify exact dependency rules using Algorithms 2–4 before fixing expected subset. |
| test_precomputation_runs_before_dispatch (P06) | Spy/inject scheduler: calculate relocation and potential after prior response and before next request. Online dispatcher reads stored values; expensive potential calls absent online. A call to prepare within dispatch fails procedural spec even if score matches. |
| test_interruption_uses_partial_results (P06) | Fake clock/cancellation after one precomputed subset; completed values retained, absent potential zero, incomplete relocation candidates not used. Test rejection followed by updated time and stale relocation expiry. |
| test_party_size_capacity (P07) | Capacity 3; existing load 2; request size 2 cannot overlap, but may be appended after dropoff. Assert pickup adds 2, dropoff subtracts 2. Test one party exceeding total capacity as invalid input or infeasible (define contract). |
| test_fts_matches_exhaustive (P08) | Compare optimized Algorithm 5 against exhaustive enumeration over small metric fixtures and random seeds, including tight deadlines and capacity. Assert earliest arrival equality, not a specific tie-breaking route unless paper defines tie convention. Instrument candidate evaluations separately; avoid fragile wall-clock assertions. |
| test_arrival_rate_plumbing (P10) | One busy vehicle, expected potential varies with lambda; instantiate simulator with lambda=.1 and .5 and confirm evaluator receives each rate. Analytic single-stop fixture in Section 4.2. |
| test_cache_invalidation (P11) | Vary remaining tour/deadline/time/arrival rate one at a time; assert stored value invalidated when relevant. Inspect key before declaring bug. |
| test_acceptance_and_deadline_controls (P12) | RD=.5, mu=.5 gives .778800783. Use fixed draws below/above acceptance probability. Set deadline once accepted; later feasible insertion never resets it. Test score equivalence and omega endpoint behavior. |
| test_committed_next_stop (P12) | Vehicle already en route to B; insertion cannot divert before B. With cloned equivalent next stop ensure invariant does not rely incorrectly on identity. |
| test_envelope_integrator_and_exclusions (P13) | Synthetic curves and known analytic integration. Compare B2 all-exclusions results to independent recomputation of surviving envelope for each vehicle, including zero/one/two vehicles, ties, crossing and disjoint intervals. Passing only validates integrator. |
| test_uniform_od_aggregation (P09) | Two OD values .2,.8 equal weights yield .5. Optional extension test: weights .6,.4 yield .44, but do not demand arbitrary weights for paper's uniform experiment. |

Suggested delivery order: P01–P03 first (potential input correctness), P04–P05 (alternative tours/dependencies), P06 (execution lifecycle), P07 (general model), P08 (procedural speed), P10–P13 (configuration/control tests). Keep tests with currently failing expectations separate from passing controls. Label unimplemented APIs as capability gaps rather than confusing import errors with mathematical failures. No test above has been run; some fixtures require adapting constructor signatures, and relocation fixture must be concretized before submission. Run existing suite and benchmark B1/B2 only after inspecting dependencies. Suggested CLI commands: `unzip -l RidePooling.zip`, `python -m pytest -q` (if pytest installed), `python -m pytest -q tests/test_paper_fidelity.py` (after creating it). Do not overwrite archive.

## 7. Separate section — extensions, deviations and mathematical explorations

These must not be mistaken for required published baseline behavior.

### 7.1 Research ideas recorded during reading

- Compared with Keferkamp (2024), one-step future acceptance versus approximate future routing/acceptance value; verify literature attribution before publication. Fixed customer-independent delivery slack versus direct-trip-dependent slack. Individual arrivals rather than batching.
- Distinguish waiting from onboard time in customer utility. Price differentiation for slower offers; shorter travel for premium price. Some of these are also suggested in the paper's conclusion. Customer priorities, OD demand weights, and customer-dependent slack are open directions.
- Idle relocation to high-demand locations; continuous origins/destinations or grid discretization instead of fixed stops. Always offering some feasible ride rather than rejecting on hard new-request windows is a baseline strength. Scalability of OD pairs O(V²), clustering/sampling/parallelization are already paper ideas, not novel extensions by themselves.
- Compare simple remove/reinsert with LNS and intratour 2-opt between requests; dummy future requests versus next-request distribution. Literature comparisons are research notes, not independently verified citations.

### 7.2 Explicit two-branch lookahead (not established as paper's objective)

`J(x)=p_3(x)+p_3(x)F_A(x)+(1-p_3(x))F_R(x)` maximizes expected accepted count over current and next request, including both current acceptance and rejection branches. Illustrative B (V1) p=.646, C (V2) p=.732. Future C→D .7, A→B .3; F_A(B)=.84 from (.9,.7), F_A(C)=.49 from (.4,.7); F_R=.85. Future B=.84354, C=.58648; J(B)=1.48954 vs J(C)=1.31848. Assumed numbers, not computed from network. Paper's ruined-tour proxy is distinct. Earlier separate example: potential table C→D .7 V1=.30 V2=.90, A→B .3 V1=.70 V2=.40, baseline .84, remaining if V1 changed=.75, if V2 changed=.42; equal weights costs .302,.424; threshold omega=.086/.416. Again assumed numbers.

### 7.3 Upper-envelope mathematics and possible computational refinement

For OD b with probability q_b and arrival density f, exact expected best acceptance in a model allowing selection at observed time is `sum_b q_b integral max_k p_kb(t) f(t) dt`. In general `E[max X] >= max E[X]`. Example two equally probable intervals: V1 (.9,.3), V2 (.3,.9). Average then max=.6; max then average=.9 (not .45). Equality if a common vehicle is optimal almost everywhere for that OD, allowing ties. Constant vehicle acceptance is sufficient but unnecessary. Individual vehicle averages alone insufficient.

Common partition example V1 boundaries 0,5,10,infinity; V2 0,7,12,infinity; union yields [0,5),[5,7),[7,10),[10,12),[12,infinity). Crossovers within intervals can matter. **Correction to earlier assistant:** p1=exp(-.8+.05t), p2=exp(-.2-.05t) intersect at t=6, yes; V2 better before, V1 after. Split only when optimal vehicle changes; ignore crossings outside interval or below upper envelope (e.g. two curves cross at .5 while third remains .9). If log probabilities affine, exploit `max exp(a+bt)=exp(max(a+bt))` to construct upper envelope of lines. This last optimization and general crossover discussion were independently introduced, not verified as paper algorithms. The code itself contains this machinery. Do not replace published procedure until exact comparison established.

### 7.4 Urgent extension in existing code (B3)

`urgent_fleet_dispatcher.py` contains forecasting, reserve probes, readiness and bounded relocation search; normal score adds `reserve_weight*readiness` at line 243 to base score (line 212). `urgent_handler.py` and `request_relocator.py` support urgent logic. Earlier audit described hard urgent travel-duration cap, separate acceptance rules and multiple horizons; inspect actual definitions before specifying limits. This is a substantive independent extension, not merely a request flag. Keep B3 intact while validating baseline; test isolation of urgent logic and compare after baseline fixed. Paper itself already considers single-customer relocation, so relocation per se is not a novel urgent feature.

## 8. Next steps and open questions

1. Read exact pseudocode Algorithms 1–5 and Appendix B/E; map each operation to source functions and specify timing conventions. Verify probability integration and alternative-tour dependencies, rather than relying on earlier illustrative calculations.
2. Build a deterministic test harness and independent oracle. Execute first P01–P03 and capture expected/actual failures. Then cross-tour, lifecycle, capacity, and performance fidelity tests.
3. Deliver failures and minimal fixtures to developers; avoid production changes until agreed. Once fixed, compare paper's original instance data and parameter settings; distinguish statistical replication from exact deterministic equality.
4. Resume manual reproduction of the paper's alternative-tour generation, subset potential and reinsertion destination choice. The conversation had reached upper-envelope discussion before switching to code audit; full manual cross-tour procedure not completed.
5. Only after faithful baseline, explore extensions in Section 7. Maintain separate branches and experimental controls; document differences from original method.

## Appendix: checked numerical constants

A→B integral = 0.512628722194; C→D integral = 0.532882388904; weighted V1 = 0.520730188878. Constant-probability interval example = 0.694882020177.
