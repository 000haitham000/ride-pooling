# Gap explanations for the development team

Plain-language explanations of each gap between the code and Schulz & Pfeiffer (2026). Each one
names the test module that demonstrates it. Technical details (paper pages, derivations) are in
the test module's docstring and in `docs/paper_algorithm_notes.md`.

## Background: what the "potential" is

When a new request comes in, the dispatcher asks two questions:

1. Which vehicle serves this customer best?
2. If I give this customer to vehicle X, how well can the fleet still serve the *next* customer,
   whoever that turns out to be?

The answer to the second question is the **potential**. To compute it, you have to predict where
each vehicle will be over the coming minutes, and what it has already promised to other
passengers. In the code, this happens in `models/potential.py` (`Potential.calculate` /
`calculate_all_exclusions`, used by the B1/B2 dispatchers).

**Shared root cause of P01–P03:** `Potential._get_vehicle_availability` reads only the vehicle's
**next stop** and ignores the rest of its plan. It's like guessing where a delivery van will be
this afternoon from the first address on its route sheet. The paper instead fits the future
customer into the vehicle's **whole remaining plan** (Algorithm 1, using Algorithm 5), at every
possible moment that customer might call.

---

## P01 — Promises to existing passengers are ignored

Test: `tests/paper_fidelity/test_p01_full_tour_feasibility.py`

**What goes wrong.** When the code imagines serving a future customer, it doesn't check whether
doing so would make passengers already on the plan late. It can count on a ride the vehicle
isn't actually allowed to give.

**Example.** Roads: A–B 1, B–C 1, B–E 3.
- The vehicle is heading to B (arrives at 1) to pick up R1, who has been promised arrival at C by
  time 2.
- A future customer at B wants to go to E (a direct ride of 3).

| | Code's belief | Reality (paper) |
|---|---|---|
| Plan | pick up at B, drive straight to E | must drop R1 at C first, then go to E |
| Customer arrives at E | 4 | 6 |
| Acceptance probability | 0.92 | 0.66 |

The code's plan would deliver R1 at 8 instead of 2, breaking a promise. So the code thinks the
vehicle is **better** placed for the future customer than it really is.

**Effect.** It overvalues vehicles that are tied up by promises. When the request arrives before
the next stop is reached, this gap can only make the vehicle look better than it is, never worse.

---

## P02 — The vehicle is assumed to park at its next stop forever

Test: `tests/paper_fidelity/test_p02_tour_after_next_stop.py`

**What goes wrong.** The code assumes that once the vehicle reaches its next stop, it stays
there. It ignores every later stop, including where the plan actually ends.

**Example.** Roads: A–B 1, B–F 4, F–G 3.
- The vehicle is heading to B (arrives at 1). It will then drive to F to drop someone off
  (arrives at 5), and its plan ends there.
- A future customer at F wants to go to G (a direct ride of 3).

| Customer calls at time e | Reality (paper) | Code's belief |
|---|---|---|
| before 1 | vehicle reaches F at 5, so the customer arrives at 8 | same: 8 ✓ |
| between 1 and 5 | vehicle is already driving to F: pickup at 5, arrival at 8 | vehicle "parked at B": drive B→F→G, arrival at e + 7 ✗ |
| after 5 | vehicle is parked at F, right where the customer is: no detour, acceptance 100% | still "parked at B": acceptance ≈ 51% ✗ |

Integrated over the customer's possible request times, the potential should be **0.611**. The
code gives **0.496**. The whole difference comes from request times after the next stop.

**Effect.** Here the code makes the vehicle look **worse** than it is, because it thinks the
vehicle is stuck in the wrong place. If the plan instead takes the vehicle *away* from where
customers are, the code makes it look **better** than it is. Either way, the dispatcher compares
vehicles using wrong positions and can choose the wrong vehicle.
