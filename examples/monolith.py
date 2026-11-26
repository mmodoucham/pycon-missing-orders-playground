"""Synthetic import and report running inside the same application."""

import json

from smallteams.contracts import Order
from smallteams.fixtures import FIXTURES
from smallteams.persistence import apply_order
from smallteams.reporting import rebuild_totals


def import_and_report(incoming: tuple[Order, ...]) -> dict[str, int | str]:
    stored: tuple[Order, ...] = ()
    for order in incoming:
        stored = apply_order(stored, order)
    return {
        "total": sum(rebuild_totals(stored).values()),
        "order_count": len(stored),
        "execution": "inline",
    }


if __name__ == "__main__":
    print(json.dumps(import_and_report(FIXTURES["retry"])))
