import argparse
import json
import random
from pathlib import Path

NETWORK = {
    "locations": ["A", "B", "C", "D", "E"],
    "roads": [["A", "B", 4], ["B", "C", 3], ["C", "D", 4],
              ["D", "E", 3], ["A", "C", 6], ["C", "E", 5]],
}
PARAMETERS = {"mu": 0.5, "omega": 0.5, "delay_allowance": 6}
FUTURE_OD = [["D", "E"], ["E", "C"], ["A", "C"], ["B", "D"]]
# Five workload scales. Each scale receives five independent deterministic seeds.
CONFIGS = [
    {"name": "tiny", "vehicles": 2, "normal": 6, "urgent": 2, "seed": 4105},
    {"name": "small", "vehicles": 3, "normal": 10, "urgent": 3, "seed": 5105},
    {"name": "medium", "vehicles": 5, "normal": 30, "urgent": 6, "seed": 6205},
    {"name": "large", "vehicles": 8, "normal": 60, "urgent": 12, "seed": 7305},
    {"name": "extra_large", "vehicles": 12, "normal": 100, "urgent": 20, "seed": 8405},
]


def build_scenario(cfg):
    rng = random.Random(cfg["seed"])
    nodes = NETWORK["locations"]
    vehicles = [
        {"vehicle_id": f"V{i+1}", "location": nodes[i % len(nodes)], "capacity": 4}
        for i in range(cfg["vehicles"])
    ]
    normal = []
    # Requests arrive at a fixed rate. All algorithms receive this exact stream.
    interval = 0.75 if cfg["normal"] <= 20 else 0.60
    for i in range(cfg["normal"]):
        origin = nodes[rng.randrange(len(nodes))]
        destination = nodes[rng.randrange(len(nodes) - 1)]
        if nodes.index(destination) >= nodes.index(origin):
            destination = nodes[nodes.index(destination) + 1]
        t = round(i * interval, 4)
        normal.append({
            "request_id": f"R{i+1}", "origin": origin, "destination": destination,
            "time": t, "random_value": round(rng.random(), 6),
            "future_requests": FUTURE_OD, "future_time": round(t + 1.0, 4),
        })

    # Urgent events are interleaved through the normal-request horizon, not
    # artificially postponed until every normal request has been processed.
    urgent = []
    horizon = max(interval, (cfg["normal"] - 1) * interval)
    for j in range(cfg["urgent"]):
        fraction = (j + 1) / (cfg["urgent"] + 1)
        t = round(fraction * horizon + interval * 0.35, 4)
        origin = nodes[rng.randrange(len(nodes))]
        destination = nodes[rng.randrange(len(nodes) - 1)]
        if nodes.index(destination) >= nodes.index(origin):
            destination = nodes[nodes.index(destination) + 1]
        urgent.append({
            "request_id": f"U{j+1}", "origin": origin, "destination": destination,
            "time": t, "random_value": round(rng.random(), 6),
            "case": "urgent", 
        })

    return {
        "scenario_name": f"{cfg['name']}_{cfg['vehicles']}vehicles_{cfg['normal']}normal_{cfg['urgent']}urgent",
        "description": (
            "Deterministic benchmark scenario generated from a fixed seed. "
            "All four algorithms receive identical requests, event times, random values, "
            "network, capacities, and constraints. Urgent events are interleaved."
        ),
        "seed": cfg["seed"], "network": NETWORK, "parameters": PARAMETERS,
        "vehicles": vehicles, "normal_requests": normal, "urgent_requests": urgent,
        "generation": {"normal_interval": interval, "urgent_interleaved": True},
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", default="scenarios/benchmark")
    args = parser.parse_args()
    out = Path(args.output)
    out.mkdir(parents=True, exist_ok=True)
    manifest = []
    for cfg in CONFIGS:
        for replicate in range(1, 6):
            run_cfg = dict(cfg)
            run_cfg["seed"] = cfg["seed"] + (replicate - 1) * 10000
            run_cfg["replicate"] = replicate
            run_cfg["group"] = cfg["name"]
            data = build_scenario(run_cfg)
            data["scenario_name"] = f"{cfg['name']}_seed{replicate:02d}_{cfg['vehicles']}v_{cfg['normal']}n_{cfg['urgent']}u"
            data["scenario_group"] = cfg["name"]
            data["replicate"] = replicate
            path = out / f"{cfg['name']}_seed{replicate:02d}.json"
            path.write_text(json.dumps(data, indent=2), encoding="utf-8")
            manifest.append({"file": path.name, "scenario": data["scenario_name"],
                             "group": cfg["name"], "replicate": replicate,
                             "seed": run_cfg["seed"], "vehicles": cfg["vehicles"],
                             "normal_requests": cfg["normal"], "urgent_requests": cfg["urgent"]})
            print(f"Created {path}: {cfg['vehicles']} vehicles, {cfg['normal']} normal, {cfg['urgent']} urgent, seed={run_cfg['seed']}")
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
