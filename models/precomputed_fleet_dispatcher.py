from models.insertion import InsertionAlgorithm
from models.precomputation import Precomputation
from models.acceptance import AcceptanceDecision


class PrecomputedFleetDispatcher:
    """B2: B1's decision rule with shared top-two potential precomputation."""

    def __init__(self, network, mu=0.5, omega=0.5, delay_allowance=6):
        self.network = network
        self.mu = mu
        self.omega = omega
        self.delay_allowance = delay_allowance
        self.insertion = InsertionAlgorithm(network, mu)
        self.precomputation = Precomputation(network, mu)
        self.acceptance = AcceptanceDecision(delay_allowance)

    def dispatch(self, vehicles, request, requests, future_requests, random_value):
        future_requests = future_requests or []
        insertion_results = self.insertion.find_best_insertions(
            vehicles, request, requests
        )

        precomputed = None
        if self.omega != 0:
            precomputed = self.precomputation.prepare(
                vehicles, future_requests, use_cache=False
            )

        options = []
        for vehicle in vehicles:
            insertion = insertion_results[vehicle.vehicle_id]
            if insertion is None:
                continue

            potential_value = 0.0
            if self.omega != 0:
                potential_value = precomputed[vehicle.vehicle_id]["potential"]

            probability = insertion["probability"]
            score = (1 - self.omega) * probability + self.omega * potential_value
            options.append({
                "vehicle": vehicle,
                "insertion": insertion,
                "probability": probability,
                "potential": potential_value,
                "score": score,
            })

        if not options:
            request.status = "rejected"
            return {"accepted": False, "selected_vehicle": None, "options": []}

        best_option = max(options, key=lambda option: option["score"])
        selected_vehicle = best_option["vehicle"]
        accepted = self.acceptance.decide(
            request, best_option["insertion"], random_value
        )

        if accepted:
            original_tour = selected_vehicle.tour.copy()
            original_assignment = request.assigned_vehicle_id
            try:
                request.assign_to_vehicle(selected_vehicle.vehicle_id)
                selected_vehicle.tour = best_option["insertion"]["tour"].copy()
            except Exception:
                selected_vehicle.tour = original_tour
                request.assigned_vehicle_id = original_assignment
                request.status = "rejected"
                raise

        return {
            "accepted": accepted,
            "selected_vehicle": selected_vehicle.vehicle_id,
            "probability": best_option["probability"],
            "potential": best_option["potential"],
            "score": best_option["score"],
            "options": options,
        }
