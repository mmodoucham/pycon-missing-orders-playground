"""Estimate the modeled buffer demand before testing the scheduler."""

import json
from collections import Counter

from smallteams.contracts import Order
from smallteams.fixtures import FIXTURES


def peak_day_demand(orders: tuple[Order, ...]) -> int:
    per_day = Counter(order.report_date for order in orders)
    return max(per_day.values(), default=0)


def main() -> None:
    print(json.dumps({
        "whole_window": len(FIXTURES["memory"]),
        "one_day": peak_day_demand(FIXTURES["memory"]),
        "two_active": peak_day_demand(FIXTURES["memory-concurrent"]),
        "busy_day": peak_day_demand(FIXTURES["busy-day"]),
        "budget": 100,
    }))


if __name__ == "__main__":
    main()
