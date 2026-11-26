"""Give reporting an explicit, shop-scoped read interface."""

import json
from collections.abc import Callable
from dataclasses import replace

from examples.modular import import_orders, report
from smallteams.contracts import Order
from smallteams.fixtures import FIXTURES, SHOP_A, SHOP_B


def run_report(shop_id: str, read_shop_orders: Callable[[str], tuple[Order, ...]]) -> int:
    return report(read_shop_orders(shop_id))["total"]


def make_order_reader(orders: tuple[Order, ...]) -> Callable[[str], tuple[Order, ...]]:
    def read_shop_orders(shop_id: str) -> tuple[Order, ...]:
        return tuple(order for order in orders if order.shop_id == shop_id)

    return read_shop_orders


def main() -> None:
    (order_a,) = FIXTURES["retry"]
    order_b = replace(order_a, shop_id=SHOP_B, amount=40)
    stored = import_orders((order_a, order_b))
    read_shop_orders = make_order_reader(stored)
    print(json.dumps({
        "shop_a": run_report(SHOP_A, read_shop_orders),
        "shop_b": run_report(SHOP_B, read_shop_orders),
    }))


if __name__ == "__main__":
    main()
