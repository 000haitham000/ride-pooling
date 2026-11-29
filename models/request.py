from dataclasses import dataclass, field


@dataclass
class Request:

    request_id: str
    origin: str
    destination: str
    request_time: float
    network: object

    request_type: str = "normal"
    status: str = "pending"

    direct_time: float = field(init=False)
    promised_arrival: float = None
    deadline: float = None

    assigned_vehicle_id: str = None
    is_locked: bool = False
    lock_time: float = None

    def __post_init__(self):

        self.direct_time = self.network.get_distance(
            self.origin,
            self.destination
        )

    def set_promise(self, arrival_time, delay_allowance):

        self.promised_arrival = arrival_time
        self.deadline = arrival_time + delay_allowance

    def assign_to_vehicle(self, vehicle_id):

        if vehicle_id is None:
            raise ValueError("Vehicle ID cannot be None")

        if self.is_locked:

            if self.assigned_vehicle_id != vehicle_id:
                raise ValueError(
                    f"Request {self.request_id} is locked "
                    "and cannot be reassigned"
                )

        self.assigned_vehicle_id = vehicle_id

    def reassign_to_vehicle(self, vehicle_id):

        if self.is_locked:
            raise ValueError(
                f"Request {self.request_id} is locked "
                "and cannot be relocated"
            )

        if vehicle_id is None:
            raise ValueError("Vehicle ID cannot be None")

        self.assigned_vehicle_id = vehicle_id

    def lock(self, current_time=None):

        if self.assigned_vehicle_id is None:
            raise ValueError(
                "Cannot lock a request without an assigned vehicle"
            )

        self.is_locked = True
        self.lock_time = current_time

    def unlock(self):

        self.is_locked = False
        self.lock_time = None

    def display(self):

        print(f"Request ID: {self.request_id}")
        print(f"Route: {self.origin} -> {self.destination}")
        print(f"Request time: {self.request_time}")
        print(f"Request type: {self.request_type}")
        print(f"Status: {self.status}")
        print(f"Direct time: {self.direct_time}")
        print(f"Assigned vehicle: {self.assigned_vehicle_id}")
        print(f"Locked: {self.is_locked}")
        print(f"Lock time: {self.lock_time}")
        print(f"Promised arrival: {self.promised_arrival}")
        print(f"Deadline: {self.deadline}")
