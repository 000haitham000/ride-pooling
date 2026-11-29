# Ride-Pooling Dispatch and Urgent-Service Research Prototype

A deterministic Python research prototype for comparing four online ride-pooling dispatch policies under normal and urgent demand. The project includes the network and vehicle simulation, insertion feasibility, potential-aware assignment, precomputation, urgent hard-cap admission, proactive urgent-reserve scoring, request relocation, regression tests, and multi-scale benchmark generation.

> **Current benchmark:** five workload sizes × five deterministic seeds = 25 independent scenarios. Each scenario is run with B0, B1, B2, and B3 using identical inputs.

---

## 1. What the project studies

The central research question is the trade-off between accepting normal ride requests and maintaining enough fleet flexibility to serve urgent requests within a strict response-time limit.

The four policies are:

| ID | Algorithm | Main decision principle |
|---|---|---|
| B0 | Greedy Insertion | Select the feasible vehicle with the best current-request insertion probability. |
| B1 | Potential-aware | Combine current-request acceptance probability with the expected future-service potential after excluding each candidate vehicle. |
| B2 | Precomputation | Preserve B1's decision rule while computing the shared potential envelope more efficiently. |
| B3 | Urgent Extension | Add a proactive urgent-reserve objective to normal assignment and a bounded relocation search when an urgent request has no direct feasible insertion. |

B3 is designed for urgent-priority operation. It is **not expected to dominate every metric**: its purpose is to improve urgent hard-cap service, potentially at the cost of some normal acceptance and additional computation.

## 2. Repository layout

```text
RidePooling/
├── models/
│   ├── network.py                       # Road network and shortest-path distances
│   ├── vehicle.py                       # Vehicle state, movement, load, and tour
│   ├── request.py                       # Request state, promise, deadline, and locking
│   ├── stop.py                          # Pickup/drop-off stops
│   ├── tour_evaluator.py                # Route feasibility and arrival-time evaluation
│   ├── insertion.py                     # Best feasible pickup/drop-off insertion
│   ├── acceptance.py                    # Probability-based acceptance decision
│   ├── potential.py                     # Expected future-request service potential
│   ├── precomputation.py                # Shared top-two potential computation
│   ├── fleet_dispatcher.py              # B0/B1 dispatcher
│   ├── precomputed_fleet_dispatcher.py  # B2 dispatcher
│   ├── urgent_handler.py                # Urgent hard-cap eligibility rule
│   ├── request_relocator.py             # Feasible relocation of an unlocked request
│   └── urgent_fleet_dispatcher.py       # B3 proactive reserve and urgent relocation
├── scenarios/
│   ├── full_scenario.json               # Small illustrative scenario
│   ├── benchmark/                       # Earlier pilot workload suite
│   ├── benchmark_scaled/                # Earlier 3-size workload suite
│   └── benchmark_five_scale/            # Current 5-size × 5-seed suite
├── benchmarks/                          # Focused timing experiments
├── tests/                               # Unit and regression tests
├── results/
│   └── five_scale_benchmark/            # Current 25-scenario results
├── run_full_scenario.py                 # Run one scenario with all algorithms
├── create_benchmark_scenarios.py        # Generate deterministic workload files
├── run_multi_scenario_benchmark.py      # Run and summarize a scenario directory
├── requirements.txt
└── README.md
```

## 3. Core simulation concepts

### 3.1 Network and travel time

The benchmark uses a five-location undirected road network (A–E). `Network` computes shortest-path distances using Floyd–Warshall. All route and response-time calculations use `network.get_distance(origin, destination)`.

### 3.2 Vehicle tour

A vehicle has a current location/time/load, capacity, an ordered tour, and optionally a fixed next stop representing movement already in progress. `TourEvaluator` checks:

- pickup precedes the corresponding drop-off;
- passenger load never becomes negative or exceeds vehicle capacity;
- a locked request's stops cannot be removed, replaced, reordered, or assigned to another vehicle;
- promised deadlines are not violated;
- the resulting arrival-time sequence is consistent with the vehicle's current movement state.

### 3.3 Insertion probability

`InsertionAlgorithm` tests feasible pickup/drop-off positions and selects the insertion with the highest probability. For a request with direct travel time \(t_d\), request time \(t_r\), and resulting drop-off arrival \(t_a\):

\[
\text{relative detour}=\frac{t_a-t_r-t_d}{t_d}
\]

\[
P(\text{accept})=\exp(-\mu\,\text{relative detour})
\]

The acceptance module compares this probability with the request's fixed random value. The same random value is used by all four algorithms for the corresponding request.

### 3.4 Potential-aware score (B1/B2)

B1/B2 combine current-request probability and future potential:

\[
S=(1-\omega)P_{\text{current}}+\omega\,\Phi_{\text{future}}
\]

The potential module integrates the best remaining vehicle response over the future request-arrival distribution. B2 uses a shared top-two envelope calculation to obtain all leave-one-vehicle-out potential values without repeating the complete calculation for every excluded vehicle. B2 is intended to preserve B1's numerical values and decisions; the benchmark checks this equivalence for every generated scenario.

## 4. B3: Urgent Extension

B3 extends the potential-aware dispatcher in two places.

### 4.1 Proactive reserve during normal-request assignment

For each feasible normal-request vehicle assignment, B3 estimates the fleet's ability to respond to future urgent trips. It forecasts the vehicle tours at two planning offsets (+4 and +8 time units). At each horizon it evaluates every directed origin–destination pair in the network.

For each OD pair, the fleet's reserve contribution is the best insertion probability among vehicles that can meet the urgent hard cap. Infeasible OD pairs contribute zero; they are not removed from the average. The reserve readiness score combines:

- **coverage:** fraction of directed OD pairs with at least one hard-cap-feasible vehicle;
- **quality:** mean best feasible urgent insertion probability across all directed OD pairs;
- **lower-tail quality:** mean of the lower half of OD-pair best probabilities, penalizing plans that leave a large weakly served region.

For each horizon:

\[
R_h=0.35\,C_h+0.40\,Q_h+0.25\,L_h
\]

The robust readiness score is the minimum horizon score, so a strong near-term result cannot hide a weak later horizon. B3 then uses:

\[
S_{B3}=S+\lambda R
\]

where \(\lambda\) is `reserve_weight` (default 4.5). The reserve term changes which feasible vehicle is selected for a normal request; the ordinary probability-based acceptance test is still applied to the selected insertion.

### 4.2 Urgent admission and hard cap

An urgent request is first evaluated using the urgent insertion parameter (\(\mu=1\)). An insertion is eligible only when:

\[
t_{arrival}\leq t_{request}+1.5\,t_{direct}
\]

If at least one vehicle is eligible, B3 selects the eligible option with the highest probability and applies the same fixed random acceptance test. If no direct insertion is eligible, B3 tries a bounded relocation plan.

### 4.3 Bounded relocation

`RequestRelocator` moves an unlocked request from one vehicle to another by testing pickup/drop-off positions and retaining the earliest feasible drop-off that respects capacity, locked stops, and the request deadline. B3 searches relocation sequences up to `max_relocations` (default 3). It commits a plan only if the urgent request becomes hard-cap eligible and is accepted. Otherwise, the original fleet tours and assignments are restored.

The urgent request is not added to the accepted-request registry unless it is actually accepted. This avoids leaving rejected or escalated urgent requests in the fleet state.

### 4.4 Exact-preserving B3 implementation optimizations in this version

The current B3 implementation adds two performance optimizations without changing its scoring rule, hard cap, acceptance test, relocation depth, or route-feasibility rules:

1. **Incremental reserve-profile evaluation.** For one normal request, B3 first computes each vehicle's baseline urgent OD profile once. When testing a candidate assignment, only the candidate vehicle's profile is recomputed; the profiles of all unchanged vehicles are reused, and the fleet-wide maximum is reconstructed for each OD pair. This is exact because the candidate insertion changes only that vehicle's tour; the other vehicles' tours and their feasibility inputs remain unchanged.
2. **Targeted relocation rollback.** Each relocation branch saves only the source tour, target tour, and moved request's assignment. Those are the only objects that `RequestRelocator` can change. The earlier full-fleet snapshot/restore at every branch is avoided. A full snapshot is still retained when a best plan must be committed or the entire search must be rolled back.

The previous exact-state memoization remains enabled: duplicate fleet/assignment states reached through different move orders are not expanded repeatedly. These changes preserve operational request outcomes in the 15 shared Small/Medium/Large scenarios checked before and after the optimization.

## 5. Five-scale benchmark design

The current benchmark contains five workload groups and five independent seeds per group (25 scenarios total):

| Group | Vehicles | Normal requests | Urgent requests | Replicates |
|---|---:|---:|---:|---:|
| Tiny | 2 | 6 | 2 | 5 |
| Small | 3 | 10 | 3 | 5 |
| Medium | 5 | 30 | 6 | 5 |
| Large | 8 | 60 | 12 | 5 |
| Extra Large | 12 | 100 | 20 | 5 |

The road network, vehicle capacity (4), `mu=0.5`, `omega=0.5`, normal delay allowance (6), request-generation method, and hard-cap multiplier (1.5) are held constant. Each size has a base seed; replicate seeds are separated by 10,000. All four algorithms receive the exact same scenario JSON, including vehicle starting locations, request OD pairs, event times, and per-request random values.

Normal and urgent events are merged into one chronological event stream. When event times tie, normal events are processed before urgent events. Urgent requests are distributed across the normal-request time horizon rather than appended after all normal requests.

### Comparable urgent-service metric

The reported urgent hard-cap service rate is:

\[
\text{Urgent service rate}=\frac{\text{urgent requests accepted and arriving within hard cap}}{\text{all urgent requests}}
\]

It is **not** divided by only the accepted urgent requests. Raw urgent acceptance, escalations, accepted requests outside the hard cap, and valid hard-cap service are reported separately in the detailed results.

B0/B1/B2 use the common direct-insertion urgent admission gate with \(\mu=1\), the same 1.5× hard cap, and the same random acceptance value. They do not use B3's proactive reserve or relocation. B3 uses that same urgent hard cap and acceptance test plus its reserve and relocation extension.

### Generate and run the five-scale suite

From the project root:

```bash
python -m pip install -r requirements.txt
python create_benchmark_scenarios.py --output scenarios/benchmark_five_scale
python run_multi_scenario_benchmark.py --scenario-dir scenarios/benchmark_five_scale --output-dir results/five_scale_benchmark --repeats 1
python -m pytest -q
```

`--repeats 1` is sufficient for the five-seed workload comparison. To measure runtime stability, use a larger value such as `--repeats 5`; this repeats execution of each fixed scenario and does not create additional independent demand seeds.

### Run one scenario

```bash
python run_full_scenario.py --scenario scenarios/full_scenario.json --output results/full_comparison.json
```

### Run tests

```bash
python -m pytest -q
```

Expected current result: **28 passed**.

## 6. Current five-scale results

The checked-in `results/five_scale_benchmark/by_size_summary.csv` contains mean and sample standard deviation across the five independent scenarios in each group. The table below reports the means from the current run.

| Group | Algorithm | Normal acceptance | Urgent hard-cap service | Mean normal accepted | Mean urgent served | Median runtime (s) |
|---|---|---:|---:|---:|---:|---:|
| Tiny | B0 | 50.0% | 20.0% | 3.0 | 0.4 | 0.0005 |
| Tiny | B1 | 50.0% | 20.0% | 3.0 | 0.4 | 0.0008 |
| Tiny | B2 | 50.0% | 20.0% | 3.0 | 0.4 | 0.0008 |
| Tiny | B3 | 50.0% | 20.0% | 3.0 | 0.4 | 0.0168 |
| Small | B0 | 66.0% | 13.3% | 6.6 | 0.4 | 0.0017 |
| Small | B1 | 66.0% | 13.3% | 6.6 | 0.4 | 0.0026 |
| Small | B2 | 66.0% | 13.3% | 6.6 | 0.4 | 0.0027 |
| Small | B3 | 50.0% | 33.3% | 5.0 | 1.0 | 0.0556 |
| Medium | B0 | 70.0% | 43.3% | 21.0 | 2.6 | 0.0082 |
| Medium | B1 | 70.0% | 43.3% | 21.0 | 2.6 | 0.0253 |
| Medium | B2 | 70.0% | 43.3% | 21.0 | 2.6 | 0.0155 |
| Medium | B3 | 55.3% | 53.3% | 16.6 | 3.2 | 0.9238 |
| Large | B0 | 79.0% | 63.3% | 47.4 | 7.6 | 0.0169 |
| Large | B1 | 77.7% | 60.0% | 46.6 | 7.2 | 0.1493 |
| Large | B2 | 77.7% | 60.0% | 46.6 | 7.2 | 0.0522 |
| Large | B3 | 63.3% | 66.7% | 38.0 | 8.0 | 0.9828 |
| Extra Large | B0 | 87.2% | 70.0% | 87.2 | 14.0 | 0.0218 |
| Extra Large | B1 | 87.6% | 70.0% | 87.6 | 14.0 | 0.7998 |
| Extra Large | B2 | 87.6% | 70.0% | 87.6 | 14.0 | 0.1252 |
| Extra Large | B3 | 79.4% | 81.0% | 79.4 | 16.2 | 1.5924 |

### Interpretation

- **Tiny:** all four methods have the same average urgent service. B3's reserve overhead is not justified by an observed urgent-service gain at this size.
- **Small:** B3 raises urgent service from 13.3% to 33.3% relative to B0/B1/B2, while accepting fewer normal requests.
- **Medium:** B3 reaches 53.3% urgent service, 10 percentage points above the common baseline result (43.3%), while normal acceptance falls to 55.3%.
- **Large:** B3 reaches 66.7% urgent service versus 63.3% for B0 and 60.0% for B1/B2. The urgent-service gain over B0 is modest (3.4 percentage points), with a larger normal-acceptance reduction.
- **Extra Large:** B3 reaches 81.0% urgent service versus 70.0% for all three baselines, an 11-point gain, while normal acceptance is 79.4% versus 87.2–87.6%.
- **B2:** its request decisions remain equivalent to B1; precomputation reduces potential-calculation time, especially in Large and Extra Large.
- **B3:** the incremental reserve-profile and targeted-rollback optimizations substantially reduce runtime, but B3 remains more computationally expensive than B0/B1/B2. It should be presented as an urgent-priority extension, not as a universal winner.

These results are exploratory averages from five seeds per group. They do not establish statistical significance. A publication-grade study should increase the number of seeds and include sensitivity analyses for urgent-demand density, event timing, OD distribution, reserve weight, and relocation depth.

## 7. B3 optimization validation (before vs after)

The optimized B3 dispatcher was compared against the prior implementation on the same 15 Small/Medium/Large scenario files. The operational request rows were identical for all 15 scenarios: selected vehicle, acceptance/rejection/escalation, probability, arrival, and urgent hard-cap outcomes did not change. The reported timing values are from one paired run in this environment; they are indicative, not a statistical runtime claim. The paired scenario outputs and exact previous dispatcher source are retained under `results/b3_optimization_validation/`.

| Group | Previous B3 mean runtime (s) | Optimized B3 mean runtime (s) | Runtime reduction | Speedup |
|---|---:|---:|---:|---:|
| Small | 0.0604 | 0.0522 | 13.6% | 1.16× |
| Medium | 1.3998 | 0.9939 | 29.0% | 1.41× |
| Large | 2.5143 | 1.1491 | 54.3% | 2.19× |

Runtime is measured around the complete scenario execution in the benchmark runner, including setup and dispatch. The optional diagnostic urgent insertion probe is disabled in the benchmark for B3 because it is not part of the dispatch decision. Wall-clock timings vary with hardware and background load; compare repeated medians rather than one run.

## 8. Output files

After running the five-scale benchmark, the following files are created under `results/five_scale_benchmark/`:

| File | Contents |
|---|---|
| `all_scenarios_summary.json` | Complete benchmark summary, all scenario metadata, per-algorithm metrics, and aggregate-by-size results. |
| `all_scenarios_summary.csv` | One row per scenario and algorithm, including normal/urgent outcomes and runtime. |
| `by_size_summary.csv` | Mean and sample standard deviation across the five seeds for each size and algorithm. |
| `REPORT_FIVE_SCALE.txt` | Human-readable summary and interpretation of the five-scale results. |
| `*_comparison.json` | Detailed result for one generated scenario, including request-level decisions. |

The scenario generator also writes `manifest.json`, recording each scenario filename, seed, size, fleet size, and request counts.

## 9. Reproducibility and reporting guidance

1. Keep the generated scenario JSON files unchanged when comparing algorithms.
2. Run all four algorithms on the same scenario files.
3. Do not compare a different seed set for one algorithm.
4. Report both normal acceptance and urgent hard-cap service; reporting only one hides the service trade-off.
5. Report runtime separately from service quality.
6. Treat the five seeds as independent workload replications. `--repeats` is for timing stability, not a substitute for more workload seeds.
7. Do not claim statistical significance without a suitable paired statistical analysis over a larger set of independent scenarios.
8. Do not claim B3 always wins. The evidence supports a conditional claim: B3 improves urgent service in several workload regimes, with an associated normal-service and runtime cost.

## 10. Configuration notes

The main B3 defaults are defined in `UrgentFleetDispatcher`:

- `mu=0.5`
- `omega=0.5`
- `delay_allowance=6`
- `max_relocations=3`
- `reserve_weight=4.5`
- urgent hard-cap multiplier = `1.5`
- reserve forecast offsets = `(4.0, 8.0)`

Change one parameter at a time and regenerate a clearly named experiment output directory. Preserve the original scenario files and baseline result folders so that each experiment remains reproducible.
