
from math import exp, isclose


class Potential:

    def __init__(self, network, mu=0.5, arrival_rate=0.5):

        self.network = network
        self.mu = mu
        self.arrival_rate = arrival_rate

        if self.arrival_rate <= 0:
            raise ValueError("arrival_rate must be greater than zero")

    def _get_vehicle_availability(self, vehicle):

        if vehicle.next_stop is not None:

            location = vehicle.next_stop.location
            available_time = vehicle.next_stop_arrival_time
            load = vehicle.current_load

            if vehicle.next_stop.stop_type == "pickup":
                load += 1

            elif vehicle.next_stop.stop_type == "dropoff":
                load -= 1

        else:

            location = vehicle.current_location
            available_time = vehicle.current_time
            load = vehicle.current_load

        return location, available_time, load

    def evaluate_future_request(self, vehicle, request):

        location, available_time, load = (
            self._get_vehicle_availability(vehicle)
        )

        if load < 0 or load >= vehicle.capacity:
            return None

        if request.direct_time <= 0:
            return None

        travel_time = self.network.get_distance(
            location,
            request.origin
        )

        departure_time = max(
            available_time,
            request.request_time
        )

        pickup_time = departure_time + travel_time
        arrival_time = pickup_time + request.direct_time

        relative_detour = (
            arrival_time
            - request.request_time
            - request.direct_time
        ) / request.direct_time

        probability = exp(-self.mu * relative_detour)

        return {
            "vehicle_id": vehicle.vehicle_id,
            "arrival_time": arrival_time,
            "relative_detour": relative_detour,
            "probability": probability
        }

    def _prepare_vehicle_lines(
        self,
        vehicles,
        request,
        decision_time
    ):

        lines = []

        if request.direct_time <= 0:
            return lines

        for vehicle in vehicles:

            location, available_time, load = (
                self._get_vehicle_availability(vehicle)
            )

            if load < 0 or load >= vehicle.capacity:
                continue

            travel_time = self.network.get_distance(
                location,
                request.origin
            )

            wait = max(
                0.0,
                available_time - decision_time
            )

            busy_intercept = (
                -self.mu
                * (
                    available_time
                    + travel_time
                    - decision_time
                )
                / request.direct_time
            )

            busy_slope = self.mu / request.direct_time

            idle_intercept = (
                -self.mu
                * travel_time
                / request.direct_time
            )

            lines.append({
                "vehicle_id": vehicle.vehicle_id,
                "wait": wait,
                "busy_intercept": busy_intercept,
                "busy_slope": busy_slope,
                "idle_intercept": idle_intercept,
                "idle_slope": 0.0
            })

        return lines

    def _get_active_line(self, vehicle_line, y):

        if y < vehicle_line["wait"]:

            return (
                vehicle_line["busy_intercept"],
                vehicle_line["busy_slope"]
            )

        return (
            vehicle_line["idle_intercept"],
            vehicle_line["idle_slope"]
        )

    def _integrate_line(self, intercept, slope, start, end):

        rate = self.arrival_rate
        exponent = slope - rate

        if isclose(exponent, 0.0, abs_tol=1e-12):

            return (
                rate
                * exp(intercept)
                * (end - start)
            )

        return (
            rate
            * exp(intercept)
            * (
                exp(exponent * end)
                - exp(exponent * start)
            )
            / exponent
        )

    def _integrate_tail(self, lines, start):

        if not lines:
            return 0.0, {}

        best_line = max(
            lines,
            key=lambda line: line["idle_intercept"]
        )

        probability = (
            exp(best_line["idle_intercept"])
            * exp(-self.arrival_rate * start)
        )

        contributions = {
            line["vehicle_id"]: 0.0
            for line in lines
        }

        contributions[best_line["vehicle_id"]] = probability

        return probability, contributions

    def _expected_best_probability(
        self,
        vehicles,
        request,
        decision_time,
        prepared_lines=None,
    ):

        lines = (
            prepared_lines
            if prepared_lines is not None
            else self._prepare_vehicle_lines(vehicles, request, decision_time)
        )

        if not lines:
            return {
                "probability": 0.0,
                "best_vehicle_id": None,
                "vehicle_contributions": {}
            }

        breakpoints = {0.0}

        for line in lines:

            if line["wait"] > 0:
                breakpoints.add(line["wait"])

        base_points = sorted(breakpoints)

        total_probability = 0.0

        contributions = {
            line["vehicle_id"]: 0.0
            for line in lines
        }

        for index in range(len(base_points)):

            start = base_points[index]

            if index < len(base_points) - 1:
                end = base_points[index + 1]
            else:
                end = None

            if end is None:
                tail_probability, tail_contributions = (
                    self._integrate_tail(lines, start)
                )

                total_probability += tail_probability

                for vehicle_id, value in tail_contributions.items():
                    contributions[vehicle_id] += value

                break

            if end <= start:
                continue

            midpoint = (start + end) / 2.0

            active_lines = []

            for line in lines:

                intercept, slope = self._get_active_line(
                    line,
                    midpoint
                )

                active_lines.append({
                    "vehicle_id": line["vehicle_id"],
                    "intercept": intercept,
                    "slope": slope
                })

            interval_points = {start, end}

            for i in range(len(active_lines)):

                for j in range(i + 1, len(active_lines)):

                    line1 = active_lines[i]
                    line2 = active_lines[j]

                    slope_difference = (
                        line1["slope"] - line2["slope"]
                    )

                    if isclose(
                        slope_difference,
                        0.0,
                        abs_tol=1e-12
                    ):
                        continue

                    crossing = (
                        line2["intercept"]
                        - line1["intercept"]
                    ) / slope_difference

                    if start < crossing < end:
                        interval_points.add(crossing)

            interval_points = sorted(interval_points)

            for sub_index in range(
                len(interval_points) - 1
            ):

                sub_start = interval_points[sub_index]
                sub_end = interval_points[sub_index + 1]

                if sub_end <= sub_start:
                    continue

                sub_midpoint = (
                    sub_start + sub_end
                ) / 2.0

                winner = max(
                    active_lines,
                    key=lambda line: (
                        line["intercept"]
                        + line["slope"] * sub_midpoint
                    )
                )

                value = self._integrate_line(
                    winner["intercept"],
                    winner["slope"],
                    sub_start,
                    sub_end
                )

                total_probability += value

                contributions[winner["vehicle_id"]] += value

        best_vehicle_id = max(
            contributions,
            key=contributions.get
        )

        return {
            "probability": total_probability,
            "best_vehicle_id": best_vehicle_id,
            "vehicle_contributions": contributions
        }

    def calculate_all_exclusions(self, vehicles, future_requests, decision_time=None):
        """Compute all leave-one-vehicle-out potentials using a top-two envelope.

        For each future request, the best remaining vehicle after excluding one
        vehicle is either the global best line or the global second-best line.
        B2 therefore integrates the top two response lines once, instead of
        repeating a complete upper-envelope calculation for every exclusion.
        """
        if decision_time is None:
            decision_time = max((v.current_time for v in vehicles), default=0.0)

        results = {
            vehicle.vehicle_id: {"potential": 0.0, "request_results": []}
            for vehicle in vehicles
        }
        if len(vehicles) <= 1 or not future_requests:
            return results

        for request in future_requests:
            lines = self._prepare_vehicle_lines(vehicles, request, decision_time)
            excluded_totals = {v.vehicle_id: 0.0 for v in vehicles}
            excluded_contributions = {
                v.vehicle_id: {line["vehicle_id"]: 0.0 for line in lines}
                for v in vehicles
            }

            if len(lines) == 1:
                only_line = lines[0]
                for excluded_id in excluded_totals:
                    if excluded_id == only_line["vehicle_id"]:
                        continue
                    single = self._expected_best_probability(
                        vehicles=[], request=request, decision_time=decision_time,
                        prepared_lines=lines,
                    )
                    excluded_totals[excluded_id] = single["probability"]
                    excluded_contributions[excluded_id].update(
                        single["vehicle_contributions"]
                    )

            elif len(lines) >= 2:
                breakpoints = {0.0}
                for line in lines:
                    if line["wait"] > 0:
                        breakpoints.add(line["wait"])
                base_points = sorted(breakpoints)

                for index, start in enumerate(base_points):
                    end = base_points[index + 1] if index < len(base_points) - 1 else None
                    if end is None:
                        # In the tail all vehicles use their idle lines.
                        ordered = sorted(lines, key=lambda line: -line["idle_intercept"])
                        first, second = ordered[0], ordered[1]
                        first_value = exp(first["idle_intercept"]) * exp(-self.arrival_rate * start)
                        second_value = exp(second["idle_intercept"]) * exp(-self.arrival_rate * start)
                        for excluded_id in excluded_totals:
                            winner = second if first["vehicle_id"] == excluded_id else first
                            value = second_value if winner is second else first_value
                            excluded_totals[excluded_id] += value
                            excluded_contributions[excluded_id][winner["vehicle_id"]] += value
                        break

                    if end <= start:
                        continue
                    midpoint = (start + end) / 2.0
                    active = []
                    for line in lines:
                        intercept, slope = self._get_active_line(line, midpoint)
                        active.append({
                            "vehicle_id": line["vehicle_id"],
                            "intercept": intercept,
                            "slope": slope,
                        })

                    interval_points = {start, end}
                    for i in range(len(active)):
                        for j in range(i + 1, len(active)):
                            a, b = active[i], active[j]
                            slope_diff = a["slope"] - b["slope"]
                            if isclose(slope_diff, 0.0, abs_tol=1e-12):
                                continue
                            crossing = (b["intercept"] - a["intercept"]) / slope_diff
                            if start < crossing < end:
                                interval_points.add(crossing)

                    points = sorted(interval_points)
                    for sub_start, sub_end in zip(points[:-1], points[1:]):
                        if sub_end <= sub_start:
                            continue
                        sub_mid = (sub_start + sub_end) / 2.0
                        ordered = sorted(
                            active,
                            key=lambda line: -(line["intercept"] + line["slope"] * sub_mid),
                        )
                        first, second = ordered[0], ordered[1]
                        first_value = self._integrate_line(
                            first["intercept"], first["slope"], sub_start, sub_end
                        )
                        second_value = self._integrate_line(
                            second["intercept"], second["slope"], sub_start, sub_end
                        )
                        for excluded_id in excluded_totals:
                            winner = second if first["vehicle_id"] == excluded_id else first
                            value = second_value if winner is second else first_value
                            excluded_totals[excluded_id] += value
                            excluded_contributions[excluded_id][winner["vehicle_id"]] += value

            for excluded_vehicle in vehicles:
                excluded_id = excluded_vehicle.vehicle_id
                contributions = excluded_contributions[excluded_id]
                best_vehicle_id = (
                    max(contributions, key=contributions.get) if contributions else None
                )
                results[excluded_id]["request_results"].append({
                    "request_id": request.request_id,
                    "best_vehicle_id": best_vehicle_id,
                    "probability": excluded_totals[excluded_id],
                    "details": {
                        "decision_time": decision_time,
                        "arrival_rate": self.arrival_rate,
                        "vehicle_contributions": contributions,
                    },
                })

        for excluded_id, data in results.items():
            values = [item["probability"] for item in data["request_results"]]
            data["potential"] = sum(values) / len(values) if values else 0.0
        return results

    def calculate(
        self,
        vehicles,
        excluded_vehicle_id,
        future_requests,
        decision_time=None
    ):

        untouched_vehicles = [
            vehicle
            for vehicle in vehicles
            if vehicle.vehicle_id != excluded_vehicle_id
        ]

        if not untouched_vehicles or not future_requests:

            return {
                "potential": 0.0,
                "request_results": []
            }

        if decision_time is None:

            decision_time = max(
                vehicle.current_time
                for vehicle in vehicles
            )

        request_results = []

        for request in future_requests:

            result = self._expected_best_probability(
                untouched_vehicles,
                request,
                decision_time
            )

            request_results.append({
                "request_id": request.request_id,
                "best_vehicle_id": result["best_vehicle_id"],
                "probability": result["probability"],
                "details": {
                    "decision_time": decision_time,
                    "arrival_rate": self.arrival_rate,
                    "vehicle_contributions": (
                        result["vehicle_contributions"]
                    )
                }
            })

        potential = (
            sum(
                result["probability"]
                for result in request_results
            )
            / len(request_results)
        )

        return {
            "potential": potential,
            "request_results": request_results
        }
