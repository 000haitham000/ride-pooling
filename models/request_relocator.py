from models.tour_evaluator import TourEvaluator


class RequestRelocator:
    """Move one unlocked request while exhaustively testing valid insertions."""

    def __init__(self, network):
        self.network = network
        self.evaluator = TourEvaluator(network)

    def relocate(self, request, source_vehicle, target_vehicle, requests):
        if request.is_locked:
            return {"success": False, "reason": "Request is locked"}
        if source_vehicle.vehicle_id == target_vehicle.vehicle_id:
            return {"success": False, "reason": "Source and target vehicles are identical"}
        if request.assigned_vehicle_id != source_vehicle.vehicle_id:
            return {"success": False, "reason": "Request is not assigned to source vehicle"}

        original_source_tour = source_vehicle.tour.copy()
        original_target_tour = target_vehicle.tour.copy()
        request_stops = [s for s in original_source_tour if s.request_id == request.request_id]
        pickups = [s for s in request_stops if s.stop_type == "pickup"]
        dropoffs = [s for s in request_stops if s.stop_type == "dropoff"]

        if len(pickups) != 1 or len(dropoffs) != 1:
            return {"success": False, "reason": "Request must have exactly one pickup and one dropoff"}
        if source_vehicle.next_stop is not None and source_vehicle.next_stop.request_id == request.request_id:
            return {"success": False, "reason": "Request is the vehicle's next stop"}

        source_candidate = [s for s in original_source_tour if s.request_id != request.request_id]
        best = None
        n = len(original_target_tour)
        first_position = 1 if (
            target_vehicle.next_stop is not None
            and original_target_tour
            and original_target_tour[0] is target_vehicle.next_stop
        ) else 0

        try:
            source_vehicle.tour = source_candidate
            source_eval = self.evaluator.evaluate(
                source_vehicle, requests, reference_tour=original_source_tour
            )
            if not source_eval["feasible"]:
                return {"success": False, "reason": f"Source vehicle infeasible: {source_eval['reason']}"}

            for pickup_pos in range(first_position, n + 1):
                for dropoff_pos in range(pickup_pos + 1, n + 2):
                    candidate = original_target_tour.copy()
                    candidate.insert(pickup_pos, pickups[0])
                    candidate.insert(dropoff_pos, dropoffs[0])
                    target_vehicle.tour = candidate
                    target_eval = self.evaluator.evaluate(
                        target_vehicle, requests, reference_tour=original_target_tour
                    )
                    if not target_eval["feasible"]:
                        continue

                    arrival = next((
                        item["arrival_time"] for item in target_eval["arrival_times"]
                        if item["request_id"] == request.request_id
                        and item["stop_type"] == "dropoff"
                    ), None)
                    if arrival is None:
                        continue
                    if request.deadline is not None and arrival > request.deadline:
                        continue

                    # Earliest feasible drop-off is the relocation objective.
                    if best is None or arrival < best["arrival_time"]:
                        best = {
                            "arrival_time": arrival,
                            "target_tour": candidate.copy(),
                            "target_evaluation": target_eval,
                        }

            if best is None:
                return {"success": False, "reason": "No feasible insertion position in target tour"}

            source_vehicle.tour = source_candidate
            target_vehicle.tour = best["target_tour"]
            request.reassign_to_vehicle(target_vehicle.vehicle_id)
            return {
                "success": True,
                "request_id": request.request_id,
                "source_vehicle": source_vehicle.vehicle_id,
                "target_vehicle": target_vehicle.vehicle_id,
                "arrival_time": best["arrival_time"],
                "source_evaluation": source_eval,
                "target_evaluation": best["target_evaluation"],
            }
        except Exception:
            source_vehicle.tour = original_source_tour
            target_vehicle.tour = original_target_tour
            raise
        finally:
            # If relocation did not commit, restore both original tours.
            if request.assigned_vehicle_id == source_vehicle.vehicle_id:
                source_vehicle.tour = original_source_tour
                target_vehicle.tour = original_target_tour
