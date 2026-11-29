class UrgentRequestHandler:

    def __init__(self, max_direct_time_multiplier=1.5):

        self.max_direct_time_multiplier = max_direct_time_multiplier

    def get_arrival_limit(self, request):

        return (
            request.request_time
            + self.max_direct_time_multiplier * request.direct_time
        )

    def evaluate(self, request, options):

        arrival_limit = self.get_arrival_limit(request)

        eligible_options = []

        for option in options:

            arrival_time = option["insertion"]["arrival_time"]

            if arrival_time <= arrival_limit:

                eligible_options.append(option)

        return {
            "eligible_options": eligible_options,
            "arrival_limit": arrival_limit,
            "escalate": len(eligible_options) == 0
        }