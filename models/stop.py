class Stop:

    def __init__(
        self,
        request_id,
        location,
        stop_type,
        request=None
    ):

        self.request_id = request_id
        self.location = location
        self.stop_type = stop_type

        self.request = request

    @property
    def is_locked(self):

        if self.request is None:
            return False

        return self.request.is_locked

    def display(self):

        print(f"Request ID: {self.request_id}")
        print(f"Location: {self.location}")
        print(f"Stop Type: {self.stop_type}")

        if self.request is not None:
            print(f"Request Locked: {self.request.is_locked}")
