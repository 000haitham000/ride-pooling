# RidePooling — paper-fidelity testing

Python implementation of a dynamic dial-a-ride / ride-pooling dispatcher, checked against
Schulz & Pfeiffer (2026), *Efficient insertion and reoptimization algorithms for a
customer-oriented dynamic dial-a-ride problem*, OR Spectrum 48:541–586,
DOI 10.1007/s00291-026-00847-0 (open access, CC BY 4.0;
PDF: https://link.springer.com/content/pdf/10.1007/s00291-026-00847-0.pdf).

## Read first (in this order)

1. `docs/paper_fidelity_progress.md` — **current status, decisions, and the exact next step.**
2. `docs/paper_algorithm_notes.md` — transcription of the paper's Algorithms 1–5, Eqs. 6–7,
   FTS, lifecycle, settings, and marked ambiguities. Use this instead of re-reading the PDF.
3. `RidePooling_research_handoff_2026-11-29.md` — original handoff: gap list P01–P13 (Sect. 5),
   test plan (Sect. 6), extensions kept separate from the baseline (Sect. 7).

## Goal and ground rules

- Goal: **expose** where the code deviates from the published algorithm with small deterministic
  tests that developers can read. **Do not change production code** (`models/`, `run_*.py`,
  `benchmarks/`) unless the user explicitly asks.
- Treat the code as a candidate implementation, never as its own oracle. Expected values come from
  the paper + the independent brute-force oracle in `tests/paper_fidelity/paper_oracle.py`.
- Keep the urgent extension (B3: `urgent_*`, `request_relocator.py`) out of baseline conclusions.
- Distinguish result fidelity, procedural fidelity and performance fidelity.

## Layout

- `models/` — `insertion.py` (exhaustive insertion, current customer; correct per P01 control),
  `potential.py` (future-customer potential; next-stop-only model = P01/P02/P03 root cause in
  `_get_vehicle_availability`), `precomputation.py`, `fleet_dispatcher.py` (B0/B1),
  `precomputed_fleet_dispatcher.py` (B2), `urgent_fleet_dispatcher.py` (B3), `tour_evaluator.py`,
  `vehicle.py`, `request.py`, `network.py` (Floyd–Warshall over roads → metric distances).
- `run_full_scenario.py`, `run_multi_scenario_benchmark.py` — simulation drivers.
- `tests/` — original tests, mostly script-style (`run_tests()` / module-level asserts; pytest only
  collects 28 tests, run files directly to execute all checks).
- `tests/paper_fidelity/` — our tests. `conftest.py` puts the project root on `sys.path`;
  `paper_oracle.py` is the independent oracle (insertion enumeration, `potential_pieces`,
  Eqs. 6–7 + Simpson check, readable `describe*` output).

## Commands (Windows, project root)

```
.venv\Scripts\python.exe -m pytest tests/paper_fidelity -v      # paper-fidelity tests
.venv\Scripts\python.exe -m pytest -q                            # whole pytest suite
$env:PYTHONPATH='.'; .venv\Scripts\python.exe tests\test_xxx.py  # one original script-style test
```

Environment: Python 3.12.10, numpy 2.5.5, pytest 9.2.0 in `.venv`.

## Test conventions (agreed with the user)

- One module per gap: `tests/paper_fidelity/test_pXX_<topic>.py`. Docstring states paper section/
  page, code location, fixture, and the hand derivation of expected values.
- Each module has passing **control** tests (fixture/oracle soundness) and **gap** tests that are
  expected to FAIL. Gap tests fail plainly — no skip, no xfail (user chose this explicitly).
- Failure messages quote the paper, give expected vs actual, and break the difference down
  (e.g. per request-time interval).
- Test through the code path dispatchers actually use (e.g. `Potential.calculate`), not only
  through unused helpers.

## Git

Repo: https://github.com/000haitham000/ride-pooling — work branch `testing-for-gaps`.
Repo-local identity: Haitham Seada <000haitham000@gmail.com>. Ask before committing or pushing;
the user often commits and pushes themselves.
