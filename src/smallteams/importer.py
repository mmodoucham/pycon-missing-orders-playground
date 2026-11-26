"""Figure out which source records belong to each bounded fetch."""

from .contracts import Order
from .persistence import accumulate_naive, apply_order
from .reporting import rebuild_totals


MAX_ORDERS = 1_000


def chunk_dates(dates: tuple[str, ...], chunk_days: int) -> tuple[tuple[str, ...], ...]:
    """Divide one job into chunks while preserving the selected date order."""
    return tuple(dates[index : index + chunk_days] for index in range(0, len(dates), chunk_days))


def fetch_orders(
    source: tuple[Order, ...], shop_id: str, dates: tuple[str, ...],
) -> tuple[Order, ...]:
    """Read the requested shop/date records from the synthetic fixture."""
    return tuple(order for order in source if order.shop_id == shop_id and order.report_date in dates)


def persist_orders(
    stored: tuple[Order, ...],
    totals: tuple[tuple[str, int], ...],
    incoming: tuple[Order, ...],
    policy: str,
) -> tuple[tuple[Order, ...], tuple[tuple[str, int], ...]]:
    """Simulate a durable write with either aggregation policy."""
    by_day = dict(totals)
    for order in incoming:
        stored = apply_order(stored, order)
        if len(stored) > MAX_ORDERS:
            raise ValueError(f"Logical order limit ({MAX_ORDERS}) reached")
        if policy == "naive":
            by_day = accumulate_naive(by_day, order)
    if policy == "safe":
        by_day = rebuild_totals(stored)
    return stored, tuple(sorted(by_day.items()))
