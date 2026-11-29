from models.network import Network
from models.request import Request
from models.vehicle import Vehicle
from models.urgent_fleet_dispatcher import UrgentFleetDispatcher


def test_incremental_reserve_profiles_match_full_fleet_recomputation():
    network = Network(
        ["A", "B", "C", "D", "E"],
        [("A", "B", 4), ("B", "C", 3), ("C", "D", 4),
         ("D", "E", 3), ("A", "C", 6), ("C", "E", 5)],
    )
    vehicles = [Vehicle("V1", "A", 4), Vehicle("V2", "E", 4), Vehicle("V3", "C", 4)]
    dispatcher = UrgentFleetDispatcher(network)
    request = Request("R_TEST", "A", "D", 0.0, network, request_type="normal")

    original_tours = {vehicle.vehicle_id: vehicle.tour.copy() for vehicle in vehicles}
    result = dispatcher.dispatch(vehicles, request, {}, [], random_value=0.0)

    assert result["options"]
    for option in result["options"]:
        for vehicle in vehicles:
            vehicle.tour = original_tours[vehicle.vehicle_id].copy()
        request.assigned_vehicle_id = None
        request.promised_arrival = None
        request.deadline = None
        request.status = "pending"

        candidate_vehicle = option["vehicle"]
        candidate_vehicle.tour = option["insertion"]["tour"].copy()
        request.assign_to_vehicle(candidate_vehicle.vehicle_id)
        request.set_promise(option["insertion"]["arrival_time"], dispatcher.delay_allowance)
        candidate_requests = {request.request_id: request}

        reference = dispatcher._urgent_readiness(
            vehicles, candidate_requests, request.request_time
        )
        incremental = option["urgent_readiness"]
        for key in ("coverage", "quality", "lower_tail", "readiness", "mean_readiness"):
            assert abs(reference[key] - incremental[key]) < 1e-12
        assert len(reference["horizons"]) == len(incremental["horizons"])
        for ref_horizon, inc_horizon in zip(reference["horizons"], incremental["horizons"]):
            assert ref_horizon["time"] == inc_horizon["time"]
            assert abs(ref_horizon["readiness"] - inc_horizon["readiness"]) < 1e-12

