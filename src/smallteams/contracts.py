"""Data shared by source, persistence and reporting."""

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True, slots=True)
class Order:
    shop_id: str
    source_order_id: str
    source_version: int
    report_date: str
    amount: int

    def __post_init__(self) -> None:
        if type(self.shop_id) is not str or not self.shop_id.strip():
            raise ValueError("shop_id must be a nonempty string")
        if type(self.source_order_id) is not str or not self.source_order_id.strip():
            raise ValueError("source_order_id must be a nonempty string")
        if type(self.source_version) is not int or self.source_version < 1:
            raise ValueError("source_version must be a positive integer")
        if type(self.amount) is not int or self.amount < 0:
            raise ValueError("amount must be a nonnegative integer")

        try:
            report_date = date.fromisoformat(self.report_date)
        except (TypeError, ValueError) as error:
            raise ValueError("report_date must be a date in YYYY-MM-DD format") from error
        if report_date.isoformat() != self.report_date:
            raise ValueError("report_date must be a date in YYYY-MM-DD format")


SCENARIO_IDS = ("report", "boundaries", "memory", "coverage", "retry", "recovery")
MEMORY_FIXTURES = ("memory", "memory-concurrent", "busy-day")
TOPOLOGY_IDS = ("monolith", "modular", "worker", "service")


def validate_bounded_int(field: str, value: int, minimum: int, maximum: int) -> None:
    if type(value) is not int or not minimum <= value <= maximum:
        raise ValueError(f"{field} must be an integer from {minimum} through {maximum}")


@dataclass(frozen=True, slots=True, init=False)
class ScenarioConfig:
    """Validated settings with defaults resolved for the selected fixture."""

    scenario_id: str
    chunk_days: int
    concurrency: int
    memory_budget: int
    policy: str
    topology: str
    fixture: str

    def __init__(
        self,
        scenario_id: str,
        chunk_days: int | None = None,
        concurrency: int | None = None,
        memory_budget: int = 100,
        policy: str = "safe",
        topology: str = "worker",
        fixture: str | None = None,
    ) -> None:
        if scenario_id not in SCENARIO_IDS:
            raise ValueError(f"scenario_id must be one of {', '.join(SCENARIO_IDS)}")

        fixtures = MEMORY_FIXTURES if scenario_id == "memory" else ("default",)
        fixture = fixtures[0] if fixture is None else fixture
        if fixture not in fixtures:
            raise ValueError(f"fixture for {scenario_id} must be one of {', '.join(fixtures)}")

        default_chunk = 30 if scenario_id == "memory" and fixture == "memory" else 1
        chunk_days = default_chunk if chunk_days is None else chunk_days
        concurrency = (2 if fixture == "memory-concurrent" else 1) if concurrency is None else concurrency
        validate_bounded_int("chunk_days", chunk_days, 1, 30)
        validate_bounded_int("concurrency", concurrency, 1, 8)
        validate_bounded_int("memory_budget", memory_budget, 20, 500)
        if policy not in ("naive", "safe"):
            raise ValueError("policy must be naive or safe")
        if topology not in TOPOLOGY_IDS:
            raise ValueError(f"topology must be one of {', '.join(TOPOLOGY_IDS)}")

        object.__setattr__(self, "scenario_id", scenario_id)
        object.__setattr__(self, "chunk_days", chunk_days)
        object.__setattr__(self, "concurrency", concurrency)
        object.__setattr__(self, "memory_budget", memory_budget)
        object.__setattr__(self, "policy", policy)
        object.__setattr__(self, "topology", topology)
        object.__setattr__(self, "fixture", fixture)
