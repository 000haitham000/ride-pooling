from math import exp

from models.stop import Stop
from models.tour_evaluator import TourEvaluator


class InsertionAlgorithm:

    def __init__(self, network, mu=0.5):

        self.network = network
        self.mu = mu
        self.evaluator = TourEvaluator(network)

    def find_best_insertions(self, vehicles, request, requests):

        results = {}

        for vehicle in vehicles:

            results[vehicle.vehicle_id] = (
                self.find_best_insertion(
                    vehicle,
                    request,
                    requests
                )
            )

        return results

    def find_best_insertion(self, vehicle, request, requests):

        # A locked request cannot be inserted into another vehicle.
        if (
            request.is_locked
            and request.assigned_vehicle_id != vehicle.vehicle_id
        ):
            return None

        existing_tour = vehicle.tour.copy()

        all_requests = requests.copy()
        all_requests[request.request_id] = request

        best_result = None
        n = len(existing_tour)

        # Preserve the fixed next stop.
        if (
            vehicle.next_stop is not None
            and existing_tour
            and existing_tour[0] is vehicle.next_stop
        ):
            first_position = 1
        else:
            first_position = 0

        try:

            for pickup_position in range(
                first_position,
                n + 1
            ):

                for dropoff_position in range(
                    pickup_position + 1,
                    n + 2
                ):

                    candidate_tour = existing_tour.copy()

                    pickup = Stop(
                        request.request_id,
                        request.origin,
                        "pickup",
                        request=request
                    )

                    dropoff = Stop(
                        request.request_id,
                        request.destination,
                        "dropoff",
                        request=request
                    )

                    candidate_tour.insert(
                        pickup_position,
                        pickup
                    )

                    candidate_tour.insert(
                        dropoff_position,
                        dropoff
                    )

                    vehicle.tour = candidate_tour

                    evaluation = self.evaluator.evaluate(
                        vehicle,
                        all_requests,
                        reference_tour=existing_tour
                    )

                    if not evaluation["feasible"]:
                        continue

                    dropoff_info = next(
                        stop
                        for stop in evaluation["arrival_times"]
                        if (
                            stop["request_id"] == request.request_id
                            and stop["stop_type"] == "dropoff"
                        )
                    )

                    arrival_time = dropoff_info["arrival_time"]

                    relative_detour = (
                        arrival_time
                        - request.request_time
                        - request.direct_time
                    ) / request.direct_time

                    probability = exp(
                        -self.mu * relative_detour
                    )

                    if (
                        best_result is None
                        or probability > best_result["probability"]
                    ):

                        best_result = {
                            "feasible": True,
                            "vehicle_id": vehicle.vehicle_id,
                            "tour": candidate_tour.copy(),
                            "pickup_position": pickup_position,
                            "dropoff_position": dropoff_position,
                            "arrival_time": arrival_time,
                            "relative_detour": relative_detour,
                            "probability": probability
                        }

        finally:

            # Restore the original tour after testing.
            vehicle.tour = existing_tour

        return best_result
