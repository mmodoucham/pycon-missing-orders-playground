"""Repair one missed day and track successful empty source checks."""

import json

from examples.modular import import_orders
from smallteams.coverage import coverage_status
from smallteams.fixtures import FIXTURE_DATES, FIXTURES
from smallteams.reporting import rebuild_totals


def check_fixture() -> dict[str, bool | int | tuple[int, int]]:
    first, missing, last, empty = FIXTURE_DATES[:4]
    expected = (first, missing, last)
    checked = (first, last)
    orders = FIXTURES["coverage"]

    partial = tuple(order for order in orders if order.report_date in checked)
    before = coverage_status(expected, checked)
    repair_dates = before.missing
    repair = tuple(order for order in orders if order.report_date in repair_dates)
    repaired = import_orders(partial + repair)
    after = coverage_status(expected, checked + repair_dates)
    partial_coverage = (len(before.checked), len(before.expected))
    repaired_coverage = (len(after.checked), len(after.expected))
    assert partial_coverage == (2, 3)
    assert repaired_coverage == (3, 3) and after.complete
    return {
        "partial": sum(rebuild_totals(partial).values()),
        "repaired": sum(rebuild_totals(repaired).values()),
        "partial_coverage": partial_coverage,
        "repaired_coverage": repaired_coverage,
        "empty_complete": coverage_status((empty,), (empty,)).complete,
        "unchecked_complete": coverage_status((empty,), ()).complete,
    }


if __name__ == "__main__":
    print(json.dumps(check_fixture()))
