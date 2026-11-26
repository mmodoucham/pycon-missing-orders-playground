"""Separate import and report interfaces inside one running application."""

import json

from smallteams.contracts import Order
from smallteams.fixtures import FIXTURES
from smallteams.persistence import apply_order
from smallteams.reporting import rebuild_totals


def import_orders(incoming: tuple[Order, ...]) -> tuple[Order, ...]:
    stored: tuple[Order, ...] = ()
    for order in incoming:
        stored = apply_order(stored, order)
    return stored


def report(stored: tuple[Order, ...]) -> dict[str, int]:
    return {"total": sum(rebuild_totals(stored).values()), "order_count": len(stored)}


if __name__ == "__main__":
    print(json.dumps({**report(import_orders(FIXTURES["retry"])), "execution": "inline"}))
