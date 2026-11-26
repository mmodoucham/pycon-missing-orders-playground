"""Rebuild the report after a source order's version and date change."""

import json
from dataclasses import replace

from smallteams.contracts import Order
from smallteams.fixtures import FIXTURE_DATES, FIXTURES
from smallteams.persistence import apply_order
from smallteams.reporting import rebuild_totals


def compare_versions(original: Order, changed: Order) -> dict[str, dict[str, int] | bool]:
    first = apply_order((), original)
    changed_state = apply_order(first, changed)
    after_stale = apply_order(changed_state, original)
    conflict = replace(changed, amount=changed.amount + 1)
    try:
        apply_order(after_stale, conflict)
    except ValueError:
        conflict_rejected = True
    else:
        conflict_rejected = False

    return {
        "before": rebuild_totals(first),
        "after": rebuild_totals(changed_state),
        "after_stale": rebuild_totals(after_stale),
        "same_version_conflict_rejected": conflict_rejected,
    }


if __name__ == "__main__":
    (original,) = FIXTURES["retry"]
    changed = replace(original, source_version=2, report_date=FIXTURE_DATES[1], amount=35)
    result = compare_versions(original, changed)
    assert result["same_version_conflict_rejected"] is True
    print(json.dumps(result))
