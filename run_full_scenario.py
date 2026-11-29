import argparse
import json
import time
from pathlib import Path

from models.network import Network
from models.request import Request
from models.vehicle import Vehicle
from models.tour_evaluator import TourEvaluator
from models.fleet_dispatcher import FleetDispatcher
from models.precomputed_fleet_dispatcher import PrecomputedFleetDispatcher
from models.urgent_fleet_dispatcher import UrgentFleetDispatcher
from models.insertion import InsertionAlgorithm


def make_dispatcher(name, network, params):
    common = {
        "network": network,
        "mu": params["mu"],
        "omega": params["omega"],
        "delay_allowance": params["delay_allowance"],
    }
    if name == "B0 - Greedy Insertion":
        return FleetDispatcher(omega=0.0, **{k: v for k, v in common.items() if k != "omega"})
    if name == "B1 - Potential-aware":
        return FleetDispatcher(**common)
    if name == "B2 - Precomputation":
        return PrecomputedFleetDispatcher(**common)
    if name == "B3 - Urgent Extension":
        return UrgentFleetDispatcher(**common)
    raise ValueError(name)


def begin_next_movement(vehicle, network):
    if vehicle.next_stop is not None or not vehicle.tour:
        return
    stop = vehicle.tour[0]
    travel = float(network.get_distance(vehicle.current_location, stop.location))
    vehicle.start_movement(
        stop,
        start_time=vehicle.current_time,
        arrival_time=vehicle.current_time + travel,
    )


def advance_vehicle_to(vehicle, target_time, network):
    """Advance completed stops and preserve an in-progress movement."""
    target_time = float(target_time)
    if target_time < vehicle.current_time:
        raise ValueError("Cannot advance a vehicle backwards in time")

    for _ in range(1000):
        if vehicle.next_stop is None:
            begin_next_movement(vehicle, network)

        if vehicle.next_stop is None:
            vehicle.current_time = target_time
            return

        arrival = float(vehicle.next_stop_arrival_time)
        if arrival > target_time:
            # current_location remains the movement origin; next_stop and its
            # absolute arrival time represent the in-progress leg.
            vehicle.current_time = target_time
            return

        stop = vehicle.next_stop
        vehicle.current_location = stop.location
        vehicle.current_time = arrival

        if stop.stop_type == "pickup":
            vehicle.current_load += 1
        elif stop.stop_type == "dropoff":
            vehicle.current_load -= 1
            if stop.request is not None:
                stop.request.status = "completed"
        else:
            raise ValueError(f"Unknown stop type: {stop.stop_type}")

        if vehicle.tour and vehicle.tour[0] is stop:
            vehicle.tour.pop(0)

        vehicle.next_stop = None
        vehicle.next_stop_arrival_time = None
        vehicle.is_moving = False
        vehicle.movement_start_time = None
        vehicle.movement_origin = None
        vehicle.movement_destination = None
        vehicle.movement_arrival_time = None

    raise RuntimeError(f"Too many consecutive stops for {vehicle.vehicle_id}")


def advance_fleet(vehicles, target_time, network):
    for vehicle in vehicles:
        advance_vehicle_to(vehicle, target_time, network)


def create_future_requests(network, request_data):
    future_time = float(request_data.get("future_time", request_data["time"] + 1))
    return [
        Request(
            request_id=f"F{request_data['request_id']}_{index}",
            origin=origin,
            destination=destination,
            request_time=future_time,
            network=network,
        )
        for index, (origin, destination) in enumerate(
            request_data.get("future_requests", []), 1
        )
    ]


def run_algorithm(data, algorithm_name, collect_urgent_probe=True):
    network_data = data["network"]
    network = Network(
        network_data["locations"],
        [tuple(edge) for edge in network_data["roads"]],
    )
    params = data["parameters"]
    vehicles = [
        Vehicle(v["vehicle_id"], v["location"], v["capacity"])
        for v in data["vehicles"]
    ]
    dispatcher = make_dispatcher(algorithm_name, network, params)
    requests = {}
    rows = []
    start = time.perf_counter()

    events = []
    events.extend((float(item["time"]), 0, item) for item in data["normal_requests"])
    events.extend((float(item["time"]), 1, item) for item in data["urgent_requests"])
    events.sort(key=lambda event: (event[0], event[1]))

    evaluator = TourEvaluator(network)
    # Optional diagnostic only. The benchmark disables it so B3 is not charged
    # for an extra insertion search that is not part of its dispatch decision.
    urgent_probe = InsertionAlgorithm(network, mu=1.0) if collect_urgent_probe else None

    for event_time, event_type, item in events:
        advance_fleet(vehicles, event_time, network)
        is_urgent = event_type == 1
        request = Request(
            request_id=item["request_id"],
            origin=item["origin"],
            destination=item["destination"],
            request_time=float(item["time"]),
            network=network,
            request_type="urgent" if is_urgent else "normal",
        )
        future_requests = [] if is_urgent else create_future_requests(network, item)

        urgent_limit = None
        nearest_candidate_arrival = None
        if is_urgent:
            urgent_limit = request.request_time + 1.5 * request.direct_time
            if urgent_probe is not None:
                probe = urgent_probe.find_best_insertions(vehicles, request, requests)
                candidate_arrivals = [
                    float(value["arrival_time"])
                    for value in probe.values()
                    if value is not None
                ]
                nearest_candidate_arrival = min(candidate_arrivals) if candidate_arrivals else None

        result = dispatcher.dispatch(
            vehicles=vehicles,
            request=request,
            requests=requests,
            future_requests=future_requests,
            random_value=float(item["random_value"]),
        )

        accepted = bool(result.get("accepted", False))
        selected_id = result.get("selected_vehicle")
        arrival_time = None
        if accepted:
            if selected_id is None:
                raise RuntimeError(f"Accepted request {request.request_id} has no selected vehicle")
            if request.assigned_vehicle_id != selected_id:
                raise RuntimeError(
                    f"Assignment mismatch for {request.request_id}: "
                    f"{request.assigned_vehicle_id} != {selected_id}"
                )
            requests[request.request_id] = request
            selected = next(v for v in vehicles if v.vehicle_id == selected_id)
            begin_next_movement(selected, network)
            evaluation = evaluator.evaluate(selected, requests)
            if not evaluation["feasible"]:
                raise RuntimeError(
                    f"Committed tour infeasible for {request.request_id}: {evaluation['reason']}"
                )
            for stop_info in evaluation["arrival_times"]:
                if stop_info["request_id"] == request.request_id and stop_info["stop_type"] == "dropoff":
                    arrival_time = float(stop_info["arrival_time"])
                    break
            if arrival_time is None:
                arrival_time = request.promised_arrival
            if request.promised_arrival is not None and arrival_time is not None:
                if abs(arrival_time - request.promised_arrival) > 1e-8:
                    raise RuntimeError(
                        f"Promise/route mismatch for {request.request_id}: "
                        f"{request.promised_arrival} vs {arrival_time}"
                    )

        hard_cap_met = None
        if is_urgent and accepted and arrival_time is not None:
            hard_cap_met = arrival_time <= urgent_limit

        rows.append({
            "request": request.request_id,
            "type": "urgent" if is_urgent else "normal",
            "time": event_time,
            "origin": request.origin,
            "destination": request.destination,
            "selected_vehicle": selected_id,
            "accepted": accepted,
            "escalated": bool(result.get("escalated", False)),
            "probability": result.get("probability"),
            "potential": result.get("potential"),
            "score": result.get("score"),
            "adjusted_score": result.get("adjusted_score"),
            "urgent_readiness": result.get("urgent_readiness"),
            "arrival_time": arrival_time,
            "arrival_limit": result.get("arrival_limit", urgent_limit),
            "urgent_hard_cap_met": hard_cap_met,
            "candidate_hard_cap_met_before_relocation": (
                nearest_candidate_arrival <= urgent_limit
                if is_urgent and nearest_candidate_arrival is not None
                else None
            ),
            "nearest_candidate_arrival_before_relocation": nearest_candidate_arrival,
            "assigned_vehicle": request.assigned_vehicle_id,
            "relocated_request": (
                result.get("relocation", {}).get("request_id")
                if isinstance(result.get("relocation"), dict) else None
            ),
            "relocation_target": (
                result.get("relocation", {}).get("target_vehicle")
                if isinstance(result.get("relocation"), dict) else None
            ),
            "relocation_moves": (
                result.get("relocation", {}).get("moves", [])
                if isinstance(result.get("relocation"), dict) else []
            ),
            "relocation_attempts": result.get("relocation_attempts", []),
        })

    elapsed = time.perf_counter() - start
    accepted_normal = sum(r["accepted"] for r in rows if r["type"] == "normal")
    accepted_urgent = sum(r["accepted"] for r in rows if r["type"] == "urgent")
    escalated_urgent = sum(r["escalated"] for r in rows if r["type"] == "urgent")
    normal_probabilities = [
        r["probability"] for r in rows
        if r["type"] == "normal" and r["probability"] is not None
    ]

    return {
        "algorithm": algorithm_name,
        "requests": rows,
        "summary": {
            "normal_total": len(data["normal_requests"]),
            "normal_accepted": accepted_normal,
            "urgent_total": len(data["urgent_requests"]),
            "urgent_accepted": accepted_urgent,
            "urgent_escalated": escalated_urgent,
            "mean_normal_probability": (
                sum(normal_probabilities) / len(normal_probabilities)
                if normal_probabilities else None
            ),
            "runtime_seconds": elapsed,
        },
        "final_fleet": [
            {
                "vehicle_id": vehicle.vehicle_id,
                "location": vehicle.current_location,
                "current_time": vehicle.current_time,
                "current_load": vehicle.current_load,
                "next_stop": (
                    {
                        "request": vehicle.next_stop.request_id,
                        "stop": vehicle.next_stop.stop_type,
                        "location": vehicle.next_stop.location,
                        "arrival_time": vehicle.next_stop_arrival_time,
                    } if vehicle.next_stop is not None else None
                ),
                "tour": [
                    {"request": stop.request_id, "stop": stop.stop_type, "location": stop.location}
                    for stop in vehicle.tour
                ],
            }
            for vehicle in vehicles
        ],
    }


def json_default(value):
    if hasattr(value, "item"):
        return value.item()
    raise TypeError(f"Object of type {type(value).__name__} is not JSON serializable")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", default="scenarios/full_scenario.json")
    parser.add_argument("--output", default="results/full_comparison.json")
    args = parser.parse_args()

    scenario_path = Path(args.scenario)
    output_path = Path(args.output)
    data = json.loads(scenario_path.read_text(encoding="utf-8"))

    algorithms = [
        "B0 - Greedy Insertion",
        "B1 - Potential-aware",
        "B2 - Precomputation",
        "B3 - Urgent Extension",
    ]
    report = {
        "scenario": data["scenario_name"],
        "inputs": {
            "vehicles": len(data["vehicles"]),
            "normal_requests": len(data["normal_requests"]),
            "urgent_requests": len(data["urgent_requests"]),
        },
        "results": [],
    }

    for name in algorithms:
        print(f"\n========== {name} ==========")
        result = run_algorithm(data, name)
        report["results"].append(result)
        for row in result["requests"]:
            print(row)
        print("SUMMARY:", result["summary"])

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(report, indent=2, default=json_default),
        encoding="utf-8",
    )

    print("\n========== FOUR-ALGORITHM SUMMARY ==========")
    print(f"{'Algorithm':32s} {'Normal':>8s} {'Urgent Acc.':>12s} {'Escalated':>10s} {'Mean P':>10s} {'Runtime(s)':>12s}")
    for result in report["results"]:
        summary = result["summary"]
        print(
            f"{result['algorithm']:32s} "
            f"{summary['normal_accepted']:>8d} "
            f"{summary['urgent_accepted']:>12d} "
            f"{summary['urgent_escalated']:>10d} "
            f"{summary['mean_normal_probability']:>10.4f} "
            f"{summary['runtime_seconds']:>12.6f}"
        )
    print(f"\nSaved report: {output_path.resolve()}")


if __name__ == "__main__":
    main()
