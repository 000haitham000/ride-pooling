from models.insertion import InsertionAlgorithm
from models.request_relocator import RequestRelocator
from models.urgent_handler import UrgentRequestHandler
from models.precomputed_fleet_dispatcher import PrecomputedFleetDispatcher
from models.acceptance import AcceptanceDecision
from models.request import Request
import copy


class UrgentFleetDispatcher:
    def __init__(self, network, mu=0.5, omega=0.5, delay_allowance=6, max_relocations=3, reserve_weight=4.5):
        self.network = network
        self.mu = mu
        self.omega = omega
        self.delay_allowance = delay_allowance
        self.reserve_weight = float(reserve_weight)
        if self.reserve_weight < 0:
            raise ValueError("reserve_weight must be non-negative")
        if max_relocations < 1:
            raise ValueError("max_relocations must be at least 1")
        self.max_relocations = int(max_relocations)
        self.base_dispatcher = PrecomputedFleetDispatcher(
            network=network, mu=mu, omega=omega,
            delay_allowance=delay_allowance,
        )
        self.urgent_insertion = InsertionAlgorithm(network=network, mu=1.0)
        self.relocator = RequestRelocator(network)
        self.urgent_handler = UrgentRequestHandler(max_direct_time_multiplier=1.5)
        self.acceptance = AcceptanceDecision(delay_allowance)


    def _forecast_vehicle(self, vehicle, target_time):
        """Return a shallow vehicle copy advanced to a future planning time."""
        forecast = copy.copy(vehicle)
        forecast.tour = vehicle.tour.copy()
        target_time = float(target_time)

        for _ in range(1000):
            if forecast.next_stop is None:
                if not forecast.tour:
                    forecast.current_time = target_time
                    break
                stop = forecast.tour[0]
                arrival = forecast.current_time + float(
                    self.network.get_distance(forecast.current_location, stop.location)
                )
                forecast.next_stop = stop
                forecast.next_stop_arrival_time = arrival
            else:
                stop = forecast.next_stop
                arrival = float(forecast.next_stop_arrival_time)

            if arrival > target_time:
                forecast.current_time = target_time
                break

            forecast.current_time = arrival
            forecast.current_location = stop.location
            if stop.stop_type == "pickup":
                forecast.current_load += 1
            else:
                forecast.current_load -= 1
            if forecast.tour and forecast.tour[0] is stop:
                forecast.tour.pop(0)
            forecast.next_stop = None
            forecast.next_stop_arrival_time = None
        else:
            raise RuntimeError(f"Forecast did not converge for {vehicle.vehicle_id}")

        return forecast

    def _urgent_readiness(self, vehicles, requests, request_time):
        """Estimate future urgent coverage over several possible arrival times.

        Probing only the current instant misses the main point of a reserve
        policy: a vehicle may be available now but committed by the time an
        urgent request arrives. We therefore forecast the existing tours at
        several short horizons and measure directed-OD coverage at each one.
        """
        if hasattr(self.network, "locations"):
            locations = list(self.network.locations)
        elif hasattr(self.network, "distances") and isinstance(self.network.distances, dict):
            locations = list(self.network.distances)
        else:
            locations = sorted(
                {vehicle.current_location for vehicle in vehicles}
                | {location for req in requests.values() for location in (req.origin, req.destination)}
            )

        offsets = (4.0, 8.0)
        horizon_scores = []
        probe = self.urgent_insertion

        for offset in offsets:
            future_time = float(request_time) + offset
            forecast_fleet = [
                self._forecast_vehicle(vehicle, future_time)
                for vehicle in vehicles
            ]
            covered = 0
            pair_probabilities = []

            for origin in locations:
                for destination in locations:
                    if origin == destination:
                        continue
                    probe_request = Request(
                        request_id=f"__RESERVE_{origin}_{destination}",
                        origin=origin, destination=destination,
                        request_time=future_time, network=self.network,
                        request_type="urgent",
                    )
                    options = probe.find_best_insertions(
                        forecast_fleet, probe_request, requests
                    )
                    limit = (
                        future_time
                        + self.urgent_handler.max_direct_time_multiplier
                        * probe_request.direct_time
                    )
                    eligible = [
                        option["probability"]
                        for option in options.values()
                        if option is not None and option["arrival_time"] <= limit
                    ]
                    best_probability = max(eligible) if eligible else 0.0
                    pair_probabilities.append(best_probability)
                    if eligible:
                        covered += 1

            total = len(locations) * max(0, len(locations) - 1)
            coverage = covered / total if total else 0.0
            # Expected urgent acceptance probability under a uniform directed-OD
            # forecast. Infeasible OD pairs contribute zero instead of being
            # silently excluded from the average.
            quality = (
                sum(pair_probabilities) / len(pair_probabilities)
                if pair_probabilities else 0.0
            )
            # Lower-half mean penalizes a fleet plan that leaves a substantial
            # subset of OD pairs with no urgent-feasible vehicle.
            ordered = sorted(pair_probabilities)
            lower_count = max(1, (len(ordered) + 1) // 2)
            lower_tail = (
                sum(ordered[:lower_count]) / lower_count
                if ordered else 0.0
            )
            horizon_scores.append({
                "time": future_time,
                "coverage": coverage,
                "quality": quality,
                "lower_tail": lower_tail,
                "readiness": 0.35 * coverage + 0.40 * quality + 0.25 * lower_tail,
            })

        return {
            "coverage": sum(item["coverage"] for item in horizon_scores) / len(horizon_scores),
            "quality": sum(item["quality"] for item in horizon_scores) / len(horizon_scores),
            "lower_tail": sum(item["lower_tail"] for item in horizon_scores) / len(horizon_scores),
            # Robust reserve objective: protect the weakest forecast horizon
            # instead of allowing a strong near-term score to hide a later gap.
            "readiness": min(item["readiness"] for item in horizon_scores),
            "mean_readiness": sum(item["readiness"] for item in horizon_scores) / len(horizon_scores),
            "horizons": horizon_scores,
        }

    def _normal_dispatch_with_reserve(self, vehicles, request, requests, future_requests, random_value):
        """B3 normal-request policy: preserve fleet-wide urgent response slack."""
        insertion_results = self.base_dispatcher.insertion.find_best_insertions(
            vehicles, request, requests
        )
        precomputed = None
        if self.omega != 0:
            precomputed = self.base_dispatcher.precomputation.prepare(
                vehicles, future_requests or [], use_cache=True
            )

        options = []
        for vehicle in vehicles:
            insertion = insertion_results[vehicle.vehicle_id]
            if insertion is None:
                continue
            potential = (
                precomputed[vehicle.vehicle_id]["potential"]
                if precomputed is not None else 0.0
            )
            probability = insertion["probability"]
            score = (1 - self.omega) * probability + self.omega * potential

            old_tour = vehicle.tour.copy()
            old_assignment = request.assigned_vehicle_id
            old_promise, old_deadline = request.promised_arrival, request.deadline
            old_status = request.status
            try:
                vehicle.tour = insertion["tour"].copy()
                request.assign_to_vehicle(vehicle.vehicle_id)
                request.set_promise(insertion["arrival_time"], self.delay_allowance)
                candidate_requests = dict(requests)
                candidate_requests[request.request_id] = request
                readiness = self._urgent_readiness(
                    vehicles, candidate_requests, request.request_time
                )
            finally:
                vehicle.tour = old_tour
                request.assigned_vehicle_id = old_assignment
                request.promised_arrival = old_promise
                request.deadline = old_deadline
                request.status = old_status

            adjusted_score = score + self.reserve_weight * readiness["readiness"]
            options.append({
                "vehicle": vehicle, "insertion": insertion,
                "probability": probability, "potential": potential,
                "score": score, "urgent_readiness": readiness,
                "adjusted_score": adjusted_score,
            })

        if not options:
            request.status = "rejected"
            return {"accepted": False, "selected_vehicle": None, "options": [], "urgent_readiness": None}

        best_option = max(options, key=lambda item: item["adjusted_score"])
        accepted = self.acceptance.decide(request, best_option["insertion"], random_value)
        if accepted:
            selected_vehicle = best_option["vehicle"]
            request.assign_to_vehicle(selected_vehicle.vehicle_id)
            selected_vehicle.tour = best_option["insertion"]["tour"].copy()

        return {
            "accepted": accepted,
            "selected_vehicle": best_option["vehicle"].vehicle_id,
            "probability": best_option["probability"],
            "potential": best_option["potential"],
            "score": best_option["score"],
            "adjusted_score": best_option["adjusted_score"],
            "urgent_readiness": best_option["urgent_readiness"],
            "options": options,
        }

    def _get_urgent_options(self, vehicles, request, requests):
        insertion_results = self.urgent_insertion.find_best_insertions(
            vehicles, request, requests
        )
        options = []
        for vehicle in vehicles:
            insertion = insertion_results[vehicle.vehicle_id]
            if insertion is None:
                continue
            probability = insertion["probability"]
            options.append({
                "vehicle": vehicle,
                "insertion": insertion,
                "probability": probability,
                "potential": 0.0,
                "score": probability,
            })
        return options

    def _get_eligible_options(self, request, options):
        return self.urgent_handler.evaluate(request, options)

    @staticmethod
    def _save_state(vehicles, requests):
        return {
            "vehicle_tours": {v.vehicle_id: v.tour.copy() for v in vehicles},
            "assignments": {r.request_id: r.assigned_vehicle_id for r in requests.values()},
        }

    @staticmethod
    def _restore_state(vehicles, requests, saved_state):
        for vehicle in vehicles:
            vehicle.tour = saved_state["vehicle_tours"][vehicle.vehicle_id].copy()
        for request_id, vehicle_id in saved_state["assignments"].items():
            requests[request_id].assigned_vehicle_id = vehicle_id

    def _try_relocation(self, vehicles, urgent_request, requests):
        """Search bounded sequences of unlocked-request relocations.

        The previous implementation considered only one move. This version
        explores valid sequences up to max_relocations, restoring state after
        every branch. All route feasibility, capacity, lock, and deadline
        checks remain delegated to RequestRelocator/TourEvaluator.
        """
        baseline = self._save_state(vehicles, requests)
        attempts = []
        best_plan = None
        max_relocations = self.max_relocations

        # The same relocation state can be reached through different move
        # orders. Cache its signature to avoid expanding duplicate branches.
        visited_states = set()

        def state_signature(moved_request_ids):
            fleet_signature = tuple(
                (vehicle.vehicle_id,
                 tuple((stop.request_id, stop.stop_type, stop.location) for stop in vehicle.tour))
                for vehicle in vehicles
            )
            assignments = tuple(sorted(
                (request_id, req.assigned_vehicle_id)
                for request_id, req in requests.items()
            ))
            return fleet_signature, assignments, tuple(sorted(moved_request_ids))

        def evaluate_current_state(moves, options, urgent_result):
            nonlocal best_plan
            eligible = urgent_result["eligible_options"]
            if not eligible:
                return
            candidate = max(
                eligible,
                key=lambda option: (
                    option["probability"],
                    -option["insertion"]["arrival_time"],
                ),
            )
            rank = (
                candidate["probability"],
                -candidate["insertion"]["arrival_time"],
                -len(moves),
            )
            if best_plan is None or rank > best_plan["rank"]:
                best_plan = {
                    "rank": rank,
                    "state": self._save_state(vehicles, requests),
                    "moves": [dict(move) for move in moves],
                    "options": options,
                    "urgent_result": urgent_result,
                }

        def search(moves, moved_request_ids):
            signature = state_signature(moved_request_ids)
            if signature in visited_states:
                return
            visited_states.add(signature)
            if len(moves) >= max_relocations:
                return

            for source_vehicle in vehicles:
                movable_requests = [
                    req for req in requests.values()
                    if req.assigned_vehicle_id == source_vehicle.vehicle_id
                    and not req.is_locked
                    and req.request_id not in moved_request_ids
                    and any(stop.request_id == req.request_id for stop in source_vehicle.tour)
                ]
                for movable_request in movable_requests:
                    for target_vehicle in vehicles:
                        if target_vehicle.vehicle_id == source_vehicle.vehicle_id:
                            continue

                        parent_state = self._save_state(vehicles, requests)
                        relocation = self.relocator.relocate(
                            movable_request, source_vehicle, target_vehicle, requests
                        )
                        attempt = {
                            "request_id": movable_request.request_id,
                            "source_vehicle": source_vehicle.vehicle_id,
                            "target_vehicle": target_vehicle.vehicle_id,
                            "success": bool(relocation["success"]),
                            "reason": relocation.get("reason"),
                            "relocated_arrival_time": relocation.get("arrival_time"),
                            "relocation_depth": len(moves) + 1,
                        }
                        attempts.append(attempt)
                        if not relocation["success"]:
                            self._restore_state(vehicles, requests, parent_state)
                            continue

                        move = {
                            "request_id": movable_request.request_id,
                            "source_vehicle": source_vehicle.vehicle_id,
                            "target_vehicle": target_vehicle.vehicle_id,
                            "arrival_time": relocation["arrival_time"],
                        }
                        next_moves = moves + [move]
                        options = self._get_urgent_options(vehicles, urgent_request, requests)
                        urgent_result = self._get_eligible_options(urgent_request, options)
                        best_arrival = min(
                            (o["insertion"]["arrival_time"] for o in options),
                            default=None,
                        )
                        best_probability = max(
                            (o["probability"] for o in options), default=None
                        )
                        attempt["urgent_best_arrival_after_relocation"] = best_arrival
                        attempt["urgent_best_probability_after_relocation"] = best_probability
                        attempt["urgent_eligible_after_relocation"] = bool(
                            urgent_result["eligible_options"]
                        )

                        # Reuse the urgent insertion evaluation already made
                        # for diagnostics above; the old path recalculated it
                        # immediately inside evaluate_current_state.
                        evaluate_current_state(next_moves, options, urgent_result)
                        search(next_moves, moved_request_ids | {movable_request.request_id})
                        self._restore_state(vehicles, requests, parent_state)

        search([], set())
        self._restore_state(vehicles, requests, baseline)

        if best_plan is None:
            return {
                "success": False, "options": [], "urgent_result": None,
                "attempts": attempts,
            }

        self._restore_state(vehicles, requests, best_plan["state"])
        return {
            "success": True,
            "relocated_request": requests[best_plan["moves"][0]["request_id"]],
            "relocation_result": {
                "success": True,
                **best_plan["moves"][0],
                "moves": best_plan["moves"],
            },
            "saved_state": baseline,
            "options": best_plan["options"],
            "urgent_result": best_plan["urgent_result"],
            "attempts": attempts,
        }

    def dispatch(self, vehicles, request, requests, future_requests=None, random_value=0.0):
        if request.request_type != "urgent":
            result = self._normal_dispatch_with_reserve(
                vehicles=vehicles, request=request, requests=requests,
                future_requests=future_requests or [], random_value=random_value,
            )
            result["escalated"] = False
            result["request_type"] = "normal"
            return result

        # Do not register an urgent request until it is actually accepted.
        options = self._get_urgent_options(vehicles, request, requests)
        urgent_result = self._get_eligible_options(request, options)
        relocation_info = None

        if not urgent_result["eligible_options"]:
            relocation_info = self._try_relocation(vehicles, request, requests)
            if relocation_info["success"]:
                options = relocation_info["options"]
                urgent_result = relocation_info["urgent_result"]

        if not urgent_result["eligible_options"]:
            request.status = "escalated"
            return {
                "accepted": False,
                "escalated": True,
                "selected_vehicle": None,
                "arrival_limit": urgent_result["arrival_limit"],
                "options": options,
                "eligible_options": [],
                "relocation": None,
                "relocation_attempts": (
                    relocation_info.get("attempts", [])
                    if relocation_info is not None else []
                ),
            }

        best_option = max(
            urgent_result["eligible_options"],
            key=lambda option: option["probability"],
        )
        selected_vehicle = best_option["vehicle"]
        accepted = self.acceptance.decide(
            request, best_option["insertion"], random_value
        )

        if accepted:
            selected_vehicle.tour = best_option["insertion"]["tour"].copy()
            request.assign_to_vehicle(selected_vehicle.vehicle_id)
            request.deadline = request.promised_arrival
            requests[request.request_id] = request
        elif relocation_info is not None and relocation_info["success"]:
            self._restore_state(vehicles, requests, relocation_info["saved_state"])

        return {
            "accepted": accepted,
            "escalated": False,
            "selected_vehicle": selected_vehicle.vehicle_id,
            "probability": best_option["probability"],
            "potential": 0.0,
            "score": best_option["score"],
            "arrival_limit": urgent_result["arrival_limit"],
            "options": options,
            "eligible_options": urgent_result["eligible_options"],
            "relocation": (
                relocation_info["relocation_result"]
                if relocation_info is not None and relocation_info["success"]
                else None
            ),
            "relocation_attempts": (
                relocation_info.get("attempts", [])
                if relocation_info is not None else []
            ),
        }
