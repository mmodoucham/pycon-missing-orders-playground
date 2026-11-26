from dataclasses import FrozenInstanceError, replace

import pytest

from smallteams.contracts import Order
from smallteams.persistence import accumulate_naive, apply_order
from smallteams.reporting import rebuild_totals


ORDER = Order("shop-a", "101", 1, "2026-11-01", 25)


def test_same_order_twice_stays_25():
    orders = apply_order(apply_order((), ORDER), ORDER)

    assert orders == (ORDER,)
    assert rebuild_totals(orders) == {"2026-11-01": 25}


def test_naive_duplicate_delivery_gives_50():
    first_totals = accumulate_naive({}, ORDER)
    second_totals = accumulate_naive(first_totals, ORDER)

    assert first_totals == {"2026-11-01": 25}
    assert second_totals == {"2026-11-01": 50}


def test_newer_version_replaces():
    newer = replace(ORDER, source_version=2, amount=35)
    saved = (ORDER,)

    assert apply_order(saved, newer) == (newer,)
    assert saved == (ORDER,)


def test_older_version_cannot_regress():
    newer = replace(ORDER, source_version=2, amount=35)

    assert apply_order((newer,), ORDER) == (newer,)


def test_changed_date_rebuilds_both_days():
    other = replace(ORDER, source_order_id="102", amount=12)
    original = (ORDER, other)
    moved = replace(ORDER, source_version=2, report_date="2026-11-02", amount=35)

    assert rebuild_totals(original) == {"2026-11-01": 37}
    assert rebuild_totals(apply_order(original, moved)) == {
        "2026-11-01": 12,
        "2026-11-02": 35,
    }
    assert rebuild_totals(apply_order((ORDER,), moved)) == {"2026-11-02": 35}


@pytest.mark.parametrize(
    "changed", [replace(ORDER, amount=50), replace(ORDER, report_date="2026-11-02")]
)
def test_same_version_with_conflicting_payload_raises(changed):
    with pytest.raises(ValueError, match="conflicting payload"):
        apply_order((ORDER,), changed)


def test_source_order_ids_are_scoped_to_the_shop():
    other_shop = replace(ORDER, shop_id="shop-b", amount=35)

    assert apply_order((ORDER,), other_shop) == (ORDER, other_shop)


def test_order_fields_are_immutable():
    with pytest.raises(FrozenInstanceError):
        setattr(ORDER, "amount", 100)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("shop_id", ""),
        ("source_order_id", 101),
        ("source_order_id", ""),
        ("source_version", True),
        ("source_version", 0),
        ("report_date", "2026-11-31"),
        ("report_date", "20261101"),
        ("amount", 1.5),
        ("amount", True),
        ("amount", -1),
    ],
)
def test_order_rejects_invalid_values(field, value):
    with pytest.raises(ValueError, match=field):
        replace(ORDER, **{field: value})
