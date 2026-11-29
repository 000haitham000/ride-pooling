from models.potential import Potential


class Precomputation:
    """B2 shared-intermediate precomputation with exact B1 equivalence."""

    def __init__(self, network, mu=0.5, arrival_rate=0.5):
        self.network = network
        self.mu = mu
        self.arrival_rate = arrival_rate
        self.potential = Potential(network, mu, arrival_rate)
        self.cache_key = None
        self.precomputed_results = None
        self.cache_hits = 0
        self.cache_misses = 0
        self.preparation_count = 0
        self.vehicle_line_builds = 0

    def _get_state_key(self, vehicles, future_requests):
        vehicle_states = []
        for vehicle in vehicles:
            next_stop_state = None
            if vehicle.next_stop is not None:
                next_stop_state = (
                    vehicle.next_stop.request_id, vehicle.next_stop.location,
                    vehicle.next_stop.stop_type, float(vehicle.next_stop_arrival_time),
                )
            vehicle_states.append((
                vehicle.vehicle_id, vehicle.current_location, float(vehicle.current_time),
                vehicle.current_load, vehicle.capacity, next_stop_state,
                tuple((s.request_id, s.location, s.stop_type) for s in vehicle.tour),
            ))
        request_states = tuple((
            r.request_id, r.origin, r.destination, float(r.request_time), float(r.direct_time)
        ) for r in future_requests)
        decision_time = max((float(v.current_time) for v in vehicles), default=0.0)
        return (self.mu, self.arrival_rate, decision_time, tuple(vehicle_states), request_states)

    def prepare(self, vehicles, future_requests, use_cache=True):
        # A dispatcher prepares once per decision. Building a large state key
        # solely for a cache lookup would add overhead without any opportunity
        # for reuse, so the online B2 path can bypass that lookup. The public
        # cached path remains available for repeated same-state calculations.
        key = self._get_state_key(vehicles, future_requests) if use_cache else None
        if use_cache:
            if key == self.cache_key:
                self.cache_hits += 1
                return self.precomputed_results
            self.cache_misses += 1
        self.preparation_count += 1
        results = self.potential.calculate_all_exclusions(vehicles, future_requests)
        if use_cache:
            self.precomputed_results = results
            self.cache_key = key
        return results

    def calculate(self, vehicles, excluded_vehicle_id, future_requests):
        results = self.prepare(vehicles, future_requests)
        if excluded_vehicle_id not in results:
            raise KeyError(f"Unknown vehicle: {excluded_vehicle_id}")
        return results[excluded_vehicle_id]

    def clear_cache(self):
        self.cache_key = None
        self.precomputed_results = None
