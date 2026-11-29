class AcceptanceDecision:

    def __init__(self, delay_allowance=6):

        self.delay_allowance = delay_allowance

    def decide(
        self,
        request,
        insertion_result,
        random_value
    ):

        if insertion_result is None:

            request.status = "rejected"
            return False

        probability = insertion_result["probability"]

        if random_value < probability:

            request.status = "accepted"

            request.set_promise(
                insertion_result["arrival_time"],
                self.delay_allowance
            )

            return True

        request.status = "rejected"

        return False
