import json
from pathlib import Path

from run_full_scenario import run_algorithm


def test_b3_proactively_preserves_capacity_for_both_urgent_requests():
    project_root = Path(__file__).resolve().parents[1]
    scenario_path = project_root / "scenarios" / "full_scenario.json"
    data = json.loads(scenario_path.read_text(encoding="utf-8"))

    result = run_algorithm(data, "B3 - Urgent Extension")
    urgent_rows = [row for row in result["requests"] if row["type"] == "urgent"]
    normal_rows = [row for row in result["requests"] if row["type"] == "normal"]

    assert len(urgent_rows) == 2
    assert all(row["accepted"] for row in urgent_rows)
    assert all(bool(row["urgent_hard_cap_met"]) for row in urgent_rows)
    assert result["summary"]["urgent_escalated"] == 0
    assert result["summary"]["normal_accepted"] == 8
    assert all(row["urgent_readiness"] is not None for row in normal_rows)
    assert all(row["adjusted_score"] is not None for row in normal_rows)
