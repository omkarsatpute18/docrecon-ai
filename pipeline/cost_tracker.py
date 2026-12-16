from decimal import Decimal

class CostTracker:

    def __init__(self, settings):

        self.settings = settings

        self.attempts = []

    # Remaining document-level request budget
    @property
    def remaining(self):

        return (
            self.settings.max_vision_calls
            - len(self.attempts)
        )

    # Record provider request attempts
    def record(self, page, attempts):

        if len(attempts) > self.remaining:

            raise RuntimeError(
                "Vision call budget exceeded"
            )

        self.attempts.extend(

            {
                "page": page,
                **attempt
            }

            for attempt in attempts
        )

    # Generate usage and cost metrics
    def summary(self):

        a = self.attempts

        known = [

            x for x in a

            if x["input_tokens"] is not None
            and x["output_tokens"] is not None
        ]

        ins = sum(

            x["input_tokens"]

            for x in a

            if x["input_tokens"] is not None
        )

        outs = sum(

            x["output_tokens"]

            for x in a

            if x["output_tokens"] is not None
        )

        s = self.settings

        priced = (

            s.input_usd_per_million is not None

            and

            s.output_usd_per_million is not None
        )

        cost = None

        if not a:

            cost = Decimal(0)

        elif priced and any(

            x["input_tokens"] is not None

            or x["output_tokens"] is not None

            for x in a
        ):

            cost = (

                ins * s.input_usd_per_million

                + outs * s.output_usd_per_million

            ) / Decimal(1_000_000)

        return {

            "api_calls": len(a),

            "remaining_calls": self.remaining,

            "reported_input_tokens": ins,

            "reported_output_tokens": outs,

            "unknown_usage_calls": (
                len(a) - len(known)
            ),

            "estimated_known_cost_usd": (
                str(cost)
                if cost is not None
                else None
            ),

            "estimate_complete": (
                not a
                or (
                    priced
                    and len(known) == len(a)
                )
            ),

            "attempts": a.copy()
        }