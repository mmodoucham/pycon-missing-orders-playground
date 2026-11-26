"""Fixed synthetic source orders used across the lab scenarios."""

from collections.abc import Mapping
from datetime import date
from types import MappingProxyType

from .contracts import Order


SHOP_A = "shop-a"
SHOP_B = "shop-b"
FIXTURE_DATES = tuple(date(2026, 11, day).isoformat() for day in range(1, 31))


def _generated_orders(shop_id: str, days: tuple[str, ...], records_per_day: int) -> tuple[Order, ...]:
    return tuple(
        Order(shop_id, str(day_index * records_per_day + order_index), 1, day, 1)
        for day_index, day in enumerate(days)
        for order_index in range(1, records_per_day + 1)
    )


def _validate_fixture(scenario_id: str, orders: tuple[Order, ...]) -> None:
    identities = {(order.shop_id, order.source_order_id) for order in orders}
    if len(identities) != len(orders):
        raise ValueError(f"Fixture {scenario_id!r} contains duplicate order identities")
    if any(order.report_date not in FIXTURE_DATES for order in orders):
        raise ValueError(f"Fixture {scenario_id!r} contains a date outside November 2026")


_retry_orders = (Order(SHOP_A, "101", 1, FIXTURE_DATES[0], 25),)
_coverage_orders = _retry_orders + (
    Order(SHOP_A, "102", 1, FIXTURE_DATES[1], 30),
    Order(SHOP_A, "103", 1, FIXTURE_DATES[2], 45),
)
_memory_orders = _generated_orders(SHOP_A, FIXTURE_DATES, records_per_day=10)

FIXTURES: Mapping[str, tuple[Order, ...]] = MappingProxyType(
    {
        "retry": _retry_orders,
        "coverage": _coverage_orders,
        "memory": _memory_orders,
        "memory-concurrent": _memory_orders + _generated_orders(SHOP_B, FIXTURE_DATES, 10),
        "busy-day": _generated_orders(SHOP_A, FIXTURE_DATES[:1], records_per_day=150),
    }
)

for _scenario_id, _orders in FIXTURES.items():
    _validate_fixture(_scenario_id, _orders)
