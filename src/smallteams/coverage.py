"""Track successful source checks independently of stored orders."""

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Coverage:
    expected: tuple[str, ...]
    checked: tuple[str, ...]
    missing: tuple[str, ...]

    @property
    def complete(self) -> bool:
        return not self.missing


def coverage_status(expected_dates: tuple[str, ...], checked_dates: tuple[str, ...]) -> Coverage:
    """Summarize which expected dates were successfully checked, in report order."""
    expected = tuple(dict.fromkeys(expected_dates))
    checked_set = set(checked_dates)
    checked = tuple(day for day in expected if day in checked_set)
    missing = tuple(day for day in expected if day not in checked_set)
    return Coverage(expected, checked, missing)
