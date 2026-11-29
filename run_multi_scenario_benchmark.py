import argparse
import json
import statistics
import time
from pathlib import Path

from run_full_scenario import run_algorithm, json_default
from models.insertion import InsertionAlgorithm
from models.urgent_handler import UrgentRequestHandler
from models.acceptance import AcceptanceDecision
from models.network import Network
from models.request import Request
from models.vehicle import Vehicle

ALGORITHMS = [
    "B0 - Greedy Insertion", "B1 - Potential-aware",
    "B2 - Precomputation", "B3 - Urgent Extension",
]


def run_with_common_urgent_policy(data, algorithm):
    """Run one algorithm while applying the same urgent hard-cap gate to B0-B2.

    B3 retains its own urgent handler and relocation extension. The baseline
    algorithms use direct insertion only, but the same mu=1 urgent probability,
    1.5x hard cap, and random acceptance rule.
    """
    if algorithm == "B3 - Urgent Extension":
        # Do not include optional pre-dispatch diagnostic insertion searches
        # in B3 runtime; they do not influence dispatch decisions.
        return run_algorithm(data, algorithm, collect_urgent_probe=False)

    # Reuse the standard runner's normal-request path, but route urgent events
    # through a common hard-cap admission policy by temporarily marking their
    # type and invoking a small, deterministic event loop.
    network_data = data["network"]
    network = Network(network_data["locations"], [tuple(edge) for edge in network_data["roads"]])
    params = data["parameters"]
    vehicles = [Vehicle(v["vehicle_id"], v["location"], v["capacity"]) for v in data["vehicles"]]
    from run_full_scenario import make_dispatcher, advance_fleet, create_future_requests, begin_next_movement
    dispatcher = make_dispatcher(algorithm, network, params)
    urgent_insertion = InsertionAlgorithm(network, mu=1.0)
    urgent_handler = UrgentRequestHandler(max_direct_time_multiplier=1.5)
    urgent_acceptance = AcceptanceDecision(delay_allowance=0)
    requests, rows = {}, []
    evaluator = __import__("models.tour_evaluator", fromlist=["TourEvaluator"]).TourEvaluator(network)
    events = [(float(x["time"]), 0, x) for x in data["normal_requests"]]
    events += [(float(x["time"]), 1, x) for x in data["urgent_requests"]]
    events.sort(key=lambda x: (x[0], x[1]))

    for event_time, event_type, item in events:
        advance_fleet(vehicles, event_time, network)
        is_urgent = event_type == 1
        request = Request(request_id=item["request_id"], origin=item["origin"],
                          destination=item["destination"], request_time=float(item["time"]),
                          network=network, request_type="urgent" if is_urgent else "normal")
        if not is_urgent:
            result = dispatcher.dispatch(vehicles=vehicles, request=request, requests=requests,
                                         future_requests=create_future_requests(network, item),
                                         random_value=float(item["random_value"]))
        else:
            raw = urgent_insertion.find_best_insertions(vehicles, request, requests)
            options = [{"vehicle": v, "insertion": raw[v.vehicle_id],
                        "probability": raw[v.vehicle_id]["probability"],
                        "potential": 0.0, "score": raw[v.vehicle_id]["probability"]}
                       for v in vehicles if raw[v.vehicle_id] is not None]
            gate = urgent_handler.evaluate(request, options)
            eligible = gate["eligible_options"]
            if not eligible:
                request.status = "escalated"
                result = {"accepted": False, "escalated": True, "selected_vehicle": None,
                          "probability": None, "arrival_limit": gate["arrival_limit"],
                          "options": options}
            else:
                best = max(eligible, key=lambda x: x["probability"])
                accepted = urgent_acceptance.decide(request, best["insertion"], float(item["random_value"]))
                if accepted:
                    best["vehicle"].tour = best["insertion"]["tour"].copy()
                    request.assign_to_vehicle(best["vehicle"].vehicle_id)
                    request.deadline = request.promised_arrival
                    requests[request.request_id] = request
                result = {"accepted": accepted, "escalated": False,
                          "selected_vehicle": best["vehicle"].vehicle_id,
                          "probability": best["probability"], "potential": 0.0,
                          "score": best["score"], "arrival_limit": gate["arrival_limit"],
                          "options": options}

        if result.get("accepted"):
            if request.assigned_vehicle_id is None:
                request.assign_to_vehicle(result["selected_vehicle"])
            requests[request.request_id] = request
            selected = next(v for v in vehicles if v.vehicle_id == result["selected_vehicle"])
            begin_next_movement(selected, network)

        arrival_time = None
        if result.get("accepted"):
            selected = next(v for v in vehicles if v.vehicle_id == result["selected_vehicle"])
            evaluation = evaluator.evaluate(selected, requests)
            for stop_info in evaluation["arrival_times"]:
                if stop_info["request_id"] == request.request_id and stop_info["stop_type"] == "dropoff":
                    arrival_time = float(stop_info["arrival_time"])
                    break
            if arrival_time is None:
                arrival_time = request.promised_arrival
        limit = result.get("arrival_limit")
        if is_urgent and limit is None:
            limit = urgent_handler.get_arrival_limit(request)
        rows.append({
            "request": request.request_id, "type": "urgent" if is_urgent else "normal",
            "time": event_time, "origin": request.origin, "destination": request.destination,
            "selected_vehicle": result.get("selected_vehicle"),
            "accepted": bool(result.get("accepted", False)),
            "escalated": bool(result.get("escalated", False)),
            "probability": result.get("probability"), "potential": result.get("potential"),
            "score": result.get("score"), "arrival_time": arrival_time,
            "arrival_limit": limit,
            "urgent_hard_cap_met": (bool(arrival_time <= limit) if is_urgent and arrival_time is not None else None),
        })

    normal_rows = [r for r in rows if r["type"] == "normal"]
    urgent_rows = [r for r in rows if r["type"] == "urgent"]
    probabilities = [r["probability"] for r in normal_rows if r["probability"] is not None]
    return {"algorithm": algorithm, "requests": rows, "summary": {
        "normal_total": len(normal_rows), "normal_accepted": sum(r["accepted"] for r in normal_rows),
        "urgent_total": len(urgent_rows), "urgent_accepted": sum(r["accepted"] for r in urgent_rows),
        "urgent_escalated": sum(r["escalated"] for r in urgent_rows),
        "mean_normal_probability": statistics.mean(probabilities) if probabilities else None,
        "runtime_seconds": 0.0,
    }}


def summarize_detail(result):
    rows = result["requests"]
    normal = [r for r in rows if r["type"] == "normal"]
    urgent = [r for r in rows if r["type"] == "urgent"]
    accepted_normal = [r for r in normal if r["accepted"]]
    accepted_urgent = [r for r in urgent if r["accepted"]]
    valid_urgent = [r for r in accepted_urgent if r.get("urgent_hard_cap_met") is not None and bool(r.get("urgent_hard_cap_met"))]
    outside_cap = [r for r in accepted_urgent if r.get("urgent_hard_cap_met") is not None and not bool(r.get("urgent_hard_cap_met"))]
    rejected_urgent = [r for r in urgent if not r["accepted"]]
    normal_p_all = [r["probability"] for r in normal if r.get("probability") is not None]
    normal_p_accepted = [r["probability"] for r in accepted_normal if r.get("probability") is not None]
    return {
        "normal_total": len(normal), "normal_accepted": len(accepted_normal),
        "normal_acceptance_rate": len(accepted_normal) / len(normal) if normal else None,
        "urgent_total": len(urgent),
        # Raw dispatcher acceptance is reported separately from true urgent service.
        "urgent_dispatcher_accepted": len(accepted_urgent),
        "urgent_accepted_within_hard_cap": len(valid_urgent),
        "urgent_hard_cap_service_rate": len(valid_urgent) / len(urgent) if urgent else None,
        "urgent_accepted_outside_hard_cap": len(outside_cap),
        "urgent_rejected": len(rejected_urgent),
        "urgent_escalated": sum(bool(r.get("escalated")) for r in urgent),
        "urgent_rejected_not_escalated": sum(not r.get("accepted") and not r.get("escalated") for r in urgent),
        "mean_normal_probability_all_candidates": statistics.mean(normal_p_all) if normal_p_all else None,
        "mean_normal_probability_accepted": statistics.mean(normal_p_accepted) if normal_p_accepted else None,
        "runtime_seconds": result["summary"]["runtime_seconds"],
    }


def assert_b1_b2_equivalent(algorithm_entries, scenario_name):
    by_name = {entry["algorithm"]: entry["first_run_detail"] for entry in algorithm_entries}
    b1 = by_name["B1 - Potential-aware"]["requests"]
    b2 = by_name["B2 - Precomputation"]["requests"]
    fields = ("request", "type", "selected_vehicle", "accepted", "probability", "potential", "score", "arrival_time")
    if len(b1) != len(b2):
        raise AssertionError(f"B1/B2 request count differs in {scenario_name}")
    for index, (left, right) in enumerate(zip(b1, b2)):
        for field in fields:
            a, b = left.get(field), right.get(field)
            if isinstance(a, (int, float)) and isinstance(b, (int, float)):
                if abs(a - b) > 1e-10:
                    raise AssertionError(f"B1/B2 mismatch in {scenario_name}, row {index}, {field}: {a} != {b}")
            elif a != b:
                raise AssertionError(f"B1/B2 mismatch in {scenario_name}, row {index}, {field}: {a} != {b}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario-dir", default="scenarios/benchmark")
    parser.add_argument("--output-dir", default="results/multi_scenario")
    parser.add_argument("--repeats", type=int, default=1)
    args = parser.parse_args()
    if args.repeats < 1:
        raise ValueError("--repeats must be >= 1")
    scenario_dir, output_dir = Path(args.scenario_dir), Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    scenario_files = sorted(p for p in scenario_dir.glob("*.json") if p.name != "manifest.json")
    if not scenario_files:
        raise FileNotFoundError(f"No scenario JSON files found in {scenario_dir}")

    overall = {"repeats": args.repeats, "scenarios": []}
    print("\nMULTI-SCENARIO FOUR-ALGORITHM BENCHMARK")
    for scenario_path in scenario_files:
        data = json.loads(scenario_path.read_text(encoding="utf-8"))
        item = {"scenario": data["scenario_name"], "scenario_group": data.get("scenario_group"),
                "replicate": data.get("replicate"), "seed": data.get("seed"),
                "inputs": {"vehicles": len(data["vehicles"]),
                           "normal_requests": len(data["normal_requests"]),
                           "urgent_requests": len(data["urgent_requests"])},
                "algorithms": []}
        print(f"\n--- {data['scenario_name']} ---")
        for algorithm in ALGORITHMS:
            repeat_summaries = []
            detailed_result = None
            for rep in range(args.repeats):
                run_start = time.perf_counter()
                result = run_with_common_urgent_policy(data, algorithm)
                measured_runtime = time.perf_counter() - run_start
                result["summary"]["runtime_seconds"] = measured_runtime
                summary = summarize_detail(result)
                repeat_summaries.append(summary)
                if rep == 0:
                    detailed_result = result
            runtimes = [s["runtime_seconds"] for s in repeat_summaries]
            aggregate = dict(repeat_summaries[0])
            aggregate["runtime_median_seconds"] = statistics.median(runtimes)
            aggregate["runtime_mean_seconds"] = statistics.mean(runtimes)
            aggregate["runtime_stdev_seconds"] = statistics.stdev(runtimes) if len(runtimes) > 1 else 0.0
            entry = {"algorithm": algorithm, "metrics": aggregate,
                     "repeat_runtime_seconds": runtimes,
                     "first_run_detail": detailed_result}
            item["algorithms"].append(entry)
            print(f"{algorithm:<28} normal={aggregate['normal_accepted']:>3}/{aggregate['normal_total']:<3} "
                  f"urgent-valid={aggregate['urgent_accepted_within_hard_cap']:>2}/{aggregate['urgent_total']:<2} "
                  f"(raw={aggregate['urgent_dispatcher_accepted']:>2}) escalated={aggregate['urgent_escalated']:>2} "
                  f"runtime_med={aggregate['runtime_median_seconds']:.6f}s")
        assert_b1_b2_equivalent(item["algorithms"], data["scenario_name"])
        overall["scenarios"].append(item)
        out_file = output_dir / f"{scenario_path.stem}_comparison.json"
        out_file.write_text(json.dumps(item, indent=2, default=json_default), encoding="utf-8")

    summary_rows = []
    for scenario in overall["scenarios"]:
        for entry in scenario["algorithms"]:
            m = entry["metrics"]
            summary_rows.append({"scenario": scenario["scenario"], "algorithm": entry["algorithm"], **m})
    overall["summary"] = summary_rows
    # Aggregate independent generated scenarios by workload size. These are
    # scenario-level statistics; repeated runtime timings are not treated as
    # independent workload replications.
    grouped = {}
    for row in summary_rows:
        group = next(x["scenario_group"] for x in overall["scenarios"] if x["scenario"] == row["scenario"])
        grouped.setdefault((group, row["algorithm"]), []).append(row)
    overall["by_size"] = []
    for (group, algorithm), rows in sorted(grouped.items()):
        def mean_sd(key):
            values = [float(r[key]) for r in rows if r.get(key) is not None]
            return {"mean": statistics.mean(values) if values else None,
                    "stdev": statistics.stdev(values) if len(values) > 1 else 0.0 if values else None}
        overall["by_size"].append({
            "scenario_group": group, "algorithm": algorithm, "replicates": len(rows),
            "normal_acceptance_rate": mean_sd("normal_acceptance_rate"),
            "urgent_hard_cap_service_rate": mean_sd("urgent_hard_cap_service_rate"),
            "normal_accepted": mean_sd("normal_accepted"),
            "urgent_accepted_within_hard_cap": mean_sd("urgent_accepted_within_hard_cap"),
            "runtime_median_seconds": statistics.median([r["runtime_median_seconds"] for r in rows]),
            "runtime_max_seconds": max(r["runtime_median_seconds"] for r in rows),
        })
    report_path = output_dir / "all_scenarios_summary.json"
    report_path.write_text(json.dumps(overall, indent=2, default=json_default), encoding="utf-8")

    csv_path = output_dir / "all_scenarios_summary.csv"
    columns = ["scenario", "algorithm", "normal_total", "normal_accepted", "normal_acceptance_rate",
               "urgent_total", "urgent_dispatcher_accepted", "urgent_accepted_within_hard_cap",
               "urgent_hard_cap_service_rate", "urgent_accepted_outside_hard_cap", "urgent_rejected",
               "urgent_escalated", "urgent_rejected_not_escalated", "mean_normal_probability_all_candidates",
               "mean_normal_probability_accepted", "runtime_median_seconds", "runtime_mean_seconds",
               "runtime_stdev_seconds"]
    import csv
    with csv_path.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=columns)
        writer.writeheader()
        for row in summary_rows:
            writer.writerow({k: row.get(k) for k in columns})
    grouped_csv = output_dir / "by_size_summary.csv"
    group_columns = ["scenario_group", "algorithm", "replicates",
                     "normal_acceptance_mean", "normal_acceptance_sd",
                     "urgent_hard_cap_service_mean", "urgent_hard_cap_service_sd",
                     "normal_accepted_mean", "normal_accepted_sd",
                     "urgent_valid_mean", "urgent_valid_sd", "runtime_median_seconds", "runtime_max_seconds"]
    with grouped_csv.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=group_columns)
        writer.writeheader()
        for row in overall["by_size"]:
            writer.writerow({
                "scenario_group": row["scenario_group"], "algorithm": row["algorithm"],
                "replicates": row["replicates"],
                "normal_acceptance_mean": row["normal_acceptance_rate"]["mean"],
                "normal_acceptance_sd": row["normal_acceptance_rate"]["stdev"],
                "urgent_hard_cap_service_mean": row["urgent_hard_cap_service_rate"]["mean"],
                "urgent_hard_cap_service_sd": row["urgent_hard_cap_service_rate"]["stdev"],
                "normal_accepted_mean": row["normal_accepted"]["mean"],
                "normal_accepted_sd": row["normal_accepted"]["stdev"],
                "urgent_valid_mean": row["urgent_accepted_within_hard_cap"]["mean"],
                "urgent_valid_sd": row["urgent_accepted_within_hard_cap"]["stdev"],
                "runtime_median_seconds": row["runtime_median_seconds"],
                "runtime_max_seconds": row["runtime_max_seconds"],
            })
    print(f"\nSaved: {report_path}")
    print(f"Saved: {csv_path}")
    print(f"Saved: {grouped_csv}")


if __name__ == "__main__":
    main()
