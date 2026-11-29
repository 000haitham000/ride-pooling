class TourEvaluator:

    def __init__(self, network):
        self.network = network

    def _check_locked_stops(
        self,
        vehicle,
        candidate_tour,
        reference_tour,
        requests
    ):

        locked_stops = []

        for stop in reference_tour:

            request = requests.get(stop.request_id)

            if request is not None and request.is_locked:

                if request.assigned_vehicle_id != vehicle.vehicle_id:
                    return False, (
                        f"Locked request {request.request_id} "
                        "belongs to another vehicle"
                    )

                locked_stops.append(stop)

        # Every original locked stop must remain in the candidate.
        candidate_ids = {id(stop) for stop in candidate_tour}

        for stop in locked_stops:

            if id(stop) not in candidate_ids:
                return False, (
                    f"Cannot remove locked stop of request "
                    f"{stop.request_id}"
                )

        # New stop objects cannot be introduced for locked requests.
        locked_request_ids = {
            stop.request_id for stop in locked_stops
        }

        for stop in candidate_tour:

            if stop.request_id in locked_request_ids:

                if not any(stop is original for original in locked_stops):
                    return False, (
                        f"Cannot replace a locked stop of request "
                        f"{stop.request_id}"
                    )

        # Locked stops must preserve their original relative order.
        locked_positions = []

        for locked_stop in locked_stops:

            position = next(
                (
                    index
                    for index, candidate_stop
                    in enumerate(candidate_tour)
                    if candidate_stop is locked_stop
                ),
                None
            )

            locked_positions.append(position)

        if locked_positions != sorted(locked_positions):
            return False, "Locked stop order changed"

        return True, None

    def evaluate(
        self,
        vehicle,
        requests,
        reference_tour=None
    ):

        if reference_tour is None:
            reference_tour = vehicle.tour.copy()

        locked_feasible, locked_reason = self._check_locked_stops(
            vehicle,
            vehicle.tour,
            reference_tour,
            requests
        )

        if not locked_feasible:

            return {
                "feasible": False,
                "reason": locked_reason,
                "arrival_times": []
            }

        current_location = vehicle.current_location
        current_time = vehicle.current_time
        current_load = vehicle.current_load

        arrival_times = []

        for index, stop in enumerate(vehicle.tour):

            if stop.request_id not in requests:
                raise ValueError(
                    f"Request {stop.request_id} not found"
                )

            request = requests[stop.request_id]

            is_fixed_next_stop = (
                index == 0
                and vehicle.next_stop is stop
            )

            if is_fixed_next_stop:

                current_time = max(
                    current_time,
                    vehicle.next_stop_arrival_time
                )

            else:

                travel_time = self.network.get_distance(
                    current_location,
                    stop.location
                )

                current_time += travel_time

            if stop.stop_type == "pickup":

                current_time = max(
                    current_time,
                    request.request_time
                )

                current_load += 1

            elif stop.stop_type == "dropoff":

                current_load -= 1

            else:

                raise ValueError(
                    f"Invalid stop type: {stop.stop_type}"
                )

            if current_load < 0:

                return {
                    "feasible": False,
                    "reason": "Negative passenger load",
                    "arrival_times": arrival_times
                }

            if current_load > vehicle.capacity:

                return {
                    "feasible": False,
                    "reason": "Vehicle capacity exceeded",
                    "arrival_times": arrival_times
                }

            if (
                stop.stop_type == "dropoff"
                and request.deadline is not None
                and current_time > request.deadline
            ):

                return {
                    "feasible": False,
                    "reason": (
                        f"Request {request.request_id} "
                        "missed its deadline"
                    ),
                    "arrival_times": arrival_times
                }

            arrival_times.append({
                "request_id": stop.request_id,
                "stop_type": stop.stop_type,
                "location": stop.location,
                "arrival_time": current_time,
                "load": current_load
            })

            current_location = stop.location

        return {
            "feasible": True,
            "reason": None,
            "arrival_times": arrival_times
        }
