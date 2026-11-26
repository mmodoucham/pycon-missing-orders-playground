"""Build dated totals from stored orders."""

from .contracts import Order


def rebuild_totals(orders: tuple[Order, ...]) -> dict[str, int]:
    """Recompute integer totals from current order dates and amounts."""
    totals: dict[str, int] = {}
    for order in orders:
        totals[order.report_date] = totals.get(order.report_date, 0) + order.amount
    return totals
