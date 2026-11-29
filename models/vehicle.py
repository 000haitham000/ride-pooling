class Vehicle:

    def __init__(
        self,
        vehicle_id,
        current_location,
        capacity,
        current_time=0,
        current_load=0
    ):

        self.vehicle_id = vehicle_id
        self.current_location = current_location
        self.capacity = capacity
        self.current_time = current_time
        self.current_load = current_load

        self.tour = []

        self.next_stop = None
        self.next_stop_arrival_time = None

        # Movement state
        self.is_moving = False
        self.movement_start_time = None
        self.movement_origin = None
        self.movement_destination = None
        self.movement_arrival_time = None

    def has_capacity(self, additional_passengers=1):

        return (
            self.current_load + additional_passengers
            <= self.capacity
        )

    def set_next_stop(self, stop, arrival_time):

        self.next_stop = stop
        self.next_stop_arrival_time = arrival_time

        if not self.tour or self.tour[0] is not stop:
            self.tour.insert(0, stop)

    def start_movement(self, stop, start_time, arrival_time):

        if self.is_moving:
            raise ValueError(
                f"Vehicle {self.vehicle_id} is already moving"
            )

        if start_time < self.current_time:
            raise ValueError("Movement cannot start in the past")

        if arrival_time < start_time:
            raise ValueError(
                "Arrival time cannot be earlier than start time"
            )

        self.is_moving = True

        self.movement_start_time = start_time
        self.movement_origin = self.current_location
        self.movement_destination = stop.location
        self.movement_arrival_time = arrival_time

        self.set_next_stop(stop, arrival_time)

        # Automatically lock the request when movement toward pickup begins.
        if (
            stop.stop_type == "pickup"
            and stop.request is not None
        ):

            stop.request.lock(start_time)

    def finish_movement(self):

        if not self.is_moving:
            raise ValueError(
                f"Vehicle {self.vehicle_id} is not moving"
            )

        self.current_location = self.movement_destination
        self.current_time = self.movement_arrival_time

        if self.tour and self.tour[0] is self.next_stop:
            self.tour.pop(0)

        self.next_stop = None
        self.next_stop_arrival_time = None

        self.is_moving = False
        self.movement_start_time = None
        self.movement_origin = None
        self.movement_destination = None
        self.movement_arrival_time = None

    def add_stop(self, stop, position=None):

        if position is None:
            self.tour.append(stop)
        else:
            self.tour.insert(position, stop)

    def display_tour(self):

        print(f"\nVehicle: {self.vehicle_id}")
        print("Tour:")

        if not self.tour:
            print("No scheduled stops.")
            return

        for index, stop in enumerate(self.tour, start=1):

            lock_status = (
                " [FIXED]"
                if stop is self.next_stop
                else ""
            )

            print(
                f"{index}. {stop.stop_type.upper()} "
                f"Request {stop.request_id} "
                f"at {stop.location}"
                f"{lock_status}"
            )

    def display(self):

        print(f"\nVehicle ID: {self.vehicle_id}")
        print(f"Current Location: {self.current_location}")
        print(f"Capacity: {self.capacity}")
        print(f"Current Load: {self.current_load}")
        print(f"Current Time: {self.current_time}")
        print(f"Is Moving: {self.is_moving}")

        if self.is_moving:
            print(f"Movement Origin: {self.movement_origin}")
            print(
                f"Movement Destination: "
                f"{self.movement_destination}"
            )
            print(
                f"Movement Start Time: "
                f"{self.movement_start_time}"
            )
            print(
                f"Movement Arrival Time: "
                f"{self.movement_arrival_time}"
            )

        if self.next_stop is not None:
            print(
                f"Next Stop: {self.next_stop.location} "
                f"at {self.next_stop_arrival_time}"
            )

        self.display_tour()
