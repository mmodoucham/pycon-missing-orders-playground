"""Report checks for illustrative recovery."""

from collections.abc import Mapping
from dataclasses import dataclass

from .contracts import Order


@dataclass(frozen=True, slots=True)
class Reconciliation:
    source_count: int
    source_total: int
    stored_count: int
    reported_total: int
    coverage_complete: bool
    matches: bool


def reconcile(
    source: tuple[Order, ...],
    stored: tuple[Order, ...],
    reported_totals: Mapping[str, int],
    coverage_complete: bool,
) -> Reconciliation:
    """Check coverage, logical records and independently calculated source totals by date."""
    source_totals: dict[str, int] = {}
    for order in source:
        source_totals[order.report_date] = source_totals.get(order.report_date, 0) + order.amount

    records_match = len(stored) == len(source) and frozenset(stored) == frozenset(source)
    return Reconciliation(
        len(source), sum(source_totals.values()), len(stored), sum(reported_totals.values()),
        coverage_complete, coverage_complete and records_match and reported_totals == source_totals,
    )
