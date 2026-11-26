from smallteams.coverage import coverage_status
from smallteams.reporting import rebuild_totals


DATES = ("2026-11-01", "2026-11-02", "2026-11-03")


def test_empty_checked_day_is_complete():
    status = coverage_status(("2026-11-02",), ("2026-11-02",))

    assert rebuild_totals(()) == {}
    assert status.complete
    assert status.missing == ()


def test_unvisited_day_is_missing():
    status = coverage_status(DATES, ("2026-11-01", "2026-11-03"))

    assert status.expected == DATES
    assert status.checked == ("2026-11-01", "2026-11-03")
    assert status.missing == ("2026-11-02",)
    assert not status.complete


def test_coverage_only_counts_distinct_dates_in_the_expected_range():
    status = coverage_status(
        DATES,
        ("2026-11-03", "2026-11-04", "2026-11-01", "2026-11-03"),
    )

    assert status.checked == ("2026-11-01", "2026-11-03")
    assert status.missing == ("2026-11-02",)
