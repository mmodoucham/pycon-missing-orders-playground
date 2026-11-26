"""Compare a delivery counter with a report rebuilt from order state."""

import json

from smallteams.contracts import Order
from smallteams.fixtures import FIXTURES
from smallteams.persistence import accumulate_naive, apply_order
from smallteams.reporting import rebuild_totals


def compare_deliveries(deliveries: tuple[Order, ...]) -> dict[str, int]:
    stored: tuple[Order, ...] = ()
    naive: dict[str, int] = {}
    for incoming in deliveries:
        naive = accumulate_naive(naive, incoming)
        stored = apply_order(stored, incoming)

    return {
        "naive": sum(naive.values()),
        "safe": sum(rebuild_totals(stored).values()),
        "logical_orders": len(stored),
    }


if __name__ == "__main__":
    retry_fixture = FIXTURES["retry"]
    after_second = compare_deliveries(retry_fixture * 2)
    after_third = compare_deliveries(retry_fixture * 3)
    assert after_third["safe"] == 25
    assert after_third["logical_orders"] == 1
    print(json.dumps({
        **after_second,
        "safe_after_third": after_third["safe"],
        "logical_orders_after_third": after_third["logical_orders"],
    }))
