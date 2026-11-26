"""Contrast versioned orders with intentionally unsafe retry handling."""

from collections.abc import Mapping

from .contracts import Order


def apply_order(orders: tuple[Order, ...], incoming: Order) -> tuple[Order, ...]:
    """Keep one order per shop and source ID, at its latest known version."""
    identity = (incoming.shop_id, incoming.source_order_id)
    for index, stored in enumerate(orders):
        if (stored.shop_id, stored.source_order_id) != identity:
            continue
        if incoming.source_version < stored.source_version:
            return orders
        if incoming.source_version == stored.source_version:
            if incoming != stored:
                raise ValueError(f"Order {identity!r} has a conflicting payload at the same version")
            return orders
        return orders[:index] + (incoming,) + orders[index + 1 :]
    return orders + (incoming,)


def accumulate_naive(totals: Mapping[str, int], incoming: Order) -> dict[str, int]:
    """Intentionally unsafe teaching policy: count every delivery, including retries."""
    report_date = incoming.report_date
    return {**totals, report_date: totals.get(report_date, 0) + incoming.amount}
