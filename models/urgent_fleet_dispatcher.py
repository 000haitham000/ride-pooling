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

    def _reserve_locations(self, vehicles, requests):
        if hasattr(self.network, "locations"):
            return list(self.network.locations)
        if hasattr(self.network, "distances") and isinstance(self.network.distances, dict):
            return list(self.network.distances)
        return sorted(
            {vehicle.current_location for vehicle in vehicles}
            | {location for req in requests.values() for location in (req.origin, req.destination)}
        )

    def _reserve_probe_requests(self, locations, request_time):
        probes = []
        for origin in locations:
            for destination in locations:
                if origin == destination:
                    continue
                probes.append(Request(
                    request_id=f"__RESERVE_{origin}_{destination}",
                    origin=origin, destination=destination,
                    request_time=float(request_time), network=self.network,
                    request_type="urgent",
                ))
        return probes

    def _vehicle_reserve_profile(self, vehicle, future_time, probe_requests, requests):
        """Best hard-cap-feasible urgent probability for one vehicle per OD pair."""
        forecast = self._forecast_vehicle(vehicle, future_time)
        probabilities = []
        for probe_request in probe_requests:
            insertion = self.urgent_insertion.find_best_insertion(
                forecast, probe_request, requests
            )
            limit = (
                future_time
                + self.urgent_handler.max_direct_time_multiplier * probe_request.direct_time
            )
            if insertion is not None and insertion["arrival_time"] <= limit:
                probabilities.append(float(insertion["probability"]))
            else:
                probabilities.append(0.0)
        return probabilities

    @staticmethod
    def _readiness_from_profiles(vehicle_profiles):
        """Combine per-vehicle OD profiles into the robust reserve score."""
        if not vehicle_profiles:
            return {"coverage": 0.0, "quality": 0.0, "lower_tail": 0.0,
                    "readiness": 0.0, "mean_readiness": 0.0, "horizons": []}

        horizon_scores = []
        for future_time, profiles in vehicle_profiles:
            if not profiles:
                pair_probabilities = []
            else:
                pair_count = len(next(iter(profiles.values())))
                pair_probabilities = [
                    max(profile[index] for profile in profiles.values())
                    for index in range(pair_count)
                ]
            covered = sum(value > 0.0 for value in pair_probabilities)
            coverage = covered / len(pair_probabilities) if pair_probabilities else 0.0
            quality = (
                sum(pair_probabilities) / len(pair_probabilities)
                if pair_probabilities else 0.0
            )
            ordered = sorted(pair_probabilities)
            lower_count = max(1, (len(ordered) + 1) // 2)
            lower_tail = sum(ordered[:lower_count]) / lower_count if ordered else 0.0
            horizon_scores.append({
                "time": future_time, "coverage": coverage, "quality": quality,
                "lower_tail": lower_tail,
                "readiness": 0.35 * coverage + 0.40 * quality + 0.25 * lower_tail,
            })

        return {
            "coverage": sum(x["coverage"] for x in horizon_scores) / len(horizon_scores),
            "quality": sum(x["quality"] for x in horizon_scores) / len(horizon_scores),
            "lower_tail": sum(x["lower_tail"] for x in horizon_scores) / len(horizon_scores),
            "readiness": min(x["readiness"] for x in horizon_scores),
            "mean_readiness": sum(x["readiness"] for x in horizon_scores) / len(horizon_scores),
            "horizons": horizon_scores,
        }

    def _urgent_readiness(self, vehicles, requests, request_time):
        """Exact fleet-wide urgent readiness using per-vehicle OD profiles."""
        locations = self._reserve_locations(vehicles, requests)
        profiles_by_horizon = []
        for offset in (4.0, 8.0):
            future_time = float(request_time) + offset
            probes = self._reserve_probe_requests(locations, future_time)
            profiles = {
                vehicle.vehicle_id: self._vehicle_reserve_profile(
                    vehicle, future_time, probes, requests
                )
                for vehicle in vehicles
            }
            profiles_by_horizon.append((future_time, profiles))
        return self._readiness_from_profiles(profiles_by_horizon)

    def _normal_dispatch_with_reserve(self, vehicles, request, requests, future_requests, random_value):
        """Choose a normal insertion while preserving future urgent coverage.

        The baseline OD contribution of every vehicle is evaluated once. For a
        candidate insertion only the modified vehicle's contribution is
        recomputed; all other vehicle profiles are reused exactly.
        """
        insertion_results = self.base_dispatcher.insertion.find_best_insertions(
            vehicles, request, requests
        )
        precomputed = None
        if self.omega != 0:
            precomputed = self.base_dispatcher.precomputation.prepare(
                vehicles, future_requests or [], use_cache=True
            )

        locations = self._reserve_locations(vehicles, requests)
        offsets = (4.0, 8.0)
        baseline_profiles = []
        probe_requests = []
        for offset in offsets:
            future_time = float(request.request_time) + offset
            probes = self._reserve_probe_requests(locations, future_time)
            probe_requests.append((future_time, probes))
            baseline_profiles.append((future_time, {
                vehicle.vehicle_id: self._vehicle_reserve_profile(
                    vehicle, future_time, probes, requests
                )
                for vehicle in vehicles
            }))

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

                candidate_profiles = []
                for (future_time, probes), (_, base_by_vehicle) in zip(
                    probe_requests, baseline_profiles
                ):
                    changed_profile = self._vehicle_reserve_profile(
                        vehicle, future_time, probes, candidate_requests
                    )
                    combined = dict(base_by_vehicle)
                    combined[vehicle.vehicle_id] = changed_profile
                    candidate_profiles.append((future_time, combined))
                readiness = self._readiness_from_profiles(candidate_profiles)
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

                        # A relocation can mutate only its source/target tours
                        # and this request's assignment. Save just those values.
                        source_tour_before = source_vehicle.tour.copy()
                        target_tour_before = target_vehicle.tour.copy()
                        assignment_before = movable_request.assigned_vehicle_id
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
                            source_vehicle.tour = source_tour_before
                            target_vehicle.tour = target_tour_before
                            movable_request.assigned_vehicle_id = assignment_before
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
                        source_vehicle.tour = source_tour_before
                        target_vehicle.tour = target_tour_before
                        movable_request.assigned_vehicle_id = assignment_before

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
