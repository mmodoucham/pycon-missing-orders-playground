from collections import Counter
from datetime import date

import pytest

from smallteams.contracts import Order
from smallteams.coverage import coverage_status
from smallteams.fixtures import FIXTURES, FIXTURE_DATES
from smallteams.reporting import rebuild_totals


def test_retry_fixture_is_shop_a_order_101_for_25():
    assert FIXTURES["retry"] == (Order("shop-a", "101", 1, "2026-11-01", 25),)


def test_coverage_fixture_repair_moves_70_to_100():
    orders = FIXTURES["coverage"]
    dates = ("2026-11-01", "2026-11-02", "2026-11-03")
    checked_dates = ("2026-11-01", "2026-11-03")
    partial_orders = tuple(order for order in orders if order.report_date in checked_dates)
    partial_totals = rebuild_totals(partial_orders)
    partial = coverage_status(dates, checked_dates)
    repaired_totals = rebuild_totals(orders)
    repaired = coverage_status(dates, dates)

    assert len(orders) == 3
    assert partial_totals == {"2026-11-01": 25, "2026-11-03": 45}
    assert sum(partial_totals.values()) == 70
    assert (len(partial.checked), len(partial.expected)) == (2, 3)
    assert repaired_totals == {"2026-11-01": 25, "2026-11-02": 30, "2026-11-03": 45}
    assert sum(repaired_totals.values()) == 100
    assert (len(repaired.checked), len(repaired.expected)) == (3, 3)
    assert repaired.complete


@pytest.mark.parametrize(
    ("fixture", "shops"), [("memory", ("shop-a",)), ("memory-concurrent", ("shop-a", "shop-b"))]
)
def test_memory_fixtures_have_10_distinct_orders_per_shop_day(fixture, shops):
    orders = FIXTURES[fixture]
    expected_dates = tuple(date(2026, 11, day).isoformat() for day in range(1, 31))

    assert FIXTURE_DATES == expected_dates
    assert Counter((order.shop_id, order.report_date) for order in orders) == {
        (shop, day): 10 for shop in shops for day in expected_dates
    }
    assert len({(order.shop_id, order.source_order_id) for order in orders}) == len(orders)


def test_busy_day_fixture_has_150_orders_on_one_day():
    orders = FIXTURES["busy-day"]

    assert Counter((order.shop_id, order.report_date) for order in orders) == {
        ("shop-a", "2026-11-01"): 150
    }
    assert len({order.source_order_id for order in orders}) == 150


def test_fixture_registry_cannot_be_changed():
    with pytest.raises(TypeError):
        FIXTURES["retry"] = ()
