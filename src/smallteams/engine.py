"""Step a deterministic simulation and expose versioned JSON for adapters."""

from collections import Counter
from dataclasses import asdict, dataclass, fields, replace
import json
from typing import Literal, NamedTuple, cast

from .contracts import ScenarioConfig, validate_bounded_int
from .coverage import Coverage, coverage_status
from .events import Event
from .scenarios import Scenario, Workflow, checked_dates, enact, scenario_for, workflow_for, workflow_ready
from .scheduler import Job, Scheduler, abort, schedule


SCHEMA_VERSION = 1
MAX_STEPS = 10_000
MAX_EVENTS = 5_000
MAX_BATCH_STEPS = 50


type Outcome = Literal["running", "complete", "failed"]


@dataclass(frozen=True, slots=True)
class Report:
    total: int
    order_count: int
    totals: dict[str, int]
    shop_order_counts: dict[str, int]


@dataclass(frozen=True, slots=True)
class Resources:
    memory_used: int
    memory_peak: int
    permits_used: int


@dataclass(frozen=True, slots=True)
class SimulationState:
    config: ScenarioConfig
    scenario: Scenario
    workflow: Workflow
    scheduler: Scheduler = Scheduler()
    outcome: Outcome = "running"
    reason: str | None = None
    tick: int = 0
    event_count: int = 0

    @property
    def report(self) -> Report:
        totals = dict(self.scheduler.totals)
        return Report(
            sum(totals.values()), len(self.scheduler.orders), totals,
            dict(Counter(order.shop_id for order in self.scheduler.orders)),
        )

    @property
    def coverage(self) -> Coverage:
        return coverage_status(self.scenario.dates, checked_dates(self.scenario, self.scheduler))

    @property
    def resources(self) -> Resources:
        return Resources(self.scheduler.memory_used, self.scheduler.memory_peak, self.scheduler.permits_used)

    @property
    def queue(self) -> tuple[Job, ...]:
        return self.scheduler.jobs


class StepResult(NamedTuple):
    state: SimulationState
    events: tuple[Event, ...]


@dataclass(frozen=True, slots=True)
class RunResult:
    state: SimulationState
    trace: tuple[Event, ...]

    @property
    def report(self) -> Report:
        return self.state.report

    @property
    def coverage(self) -> Coverage:
        return self.state.coverage

    @property
    def outcome(self) -> Outcome:
        return self.state.outcome

    @property
    def resources(self) -> Resources:
        return self.state.resources

    @property
    def queue(self) -> tuple[Job, ...]:
        return self.state.queue

    @property
    def reason(self) -> str | None:
        return self.state.reason


def start(config: ScenarioConfig) -> SimulationState:
    """Create the initial state without executing any simulation transitions."""
    scenario = scenario_for(config)
    return SimulationState(config, scenario, workflow_for(config, scenario))


def step(state: SimulationState) -> StepResult:
    """Perform one scheduler or scenario transition and emit its event."""
    if state.outcome != "running":
        return StepResult(state, ())
    limit = None
    if state.tick >= MAX_STEPS:
        limit = f"step limit ({MAX_STEPS})"
    elif state.event_count >= MAX_EVENTS:
        limit = f"event limit ({MAX_EVENTS})"
    if limit:
        reason = f"Simulation {limit} reached."
        return StepResult(
            replace(state, scheduler=abort(state.scheduler, reason), outcome="failed", reason=reason), (),
        )

    scheduler = state.scheduler
    workflow = state.workflow
    if workflow_ready(workflow, scheduler):
        workflow, scheduler, event = enact(workflow, scheduler, state.scenario, state.config)
    else:
        scheduler, event = schedule(
            scheduler, state.scenario.source, state.config, workflow.policy, lose_ack=state.scenario.lose_ack,
        )

    outcome: Outcome = "running"
    if not scheduler.active:
        if scheduler.failure:
            outcome = "failed"
        elif not workflow.remaining:
            outcome = "complete"

    tick = state.tick + 1
    event_count = state.event_count + 1
    event = replace(event, sequence=event_count, tick=tick)
    return StepResult(
        replace(
            state, tick=tick, event_count=event_count, scheduler=scheduler,
            workflow=workflow, outcome=outcome, reason=scheduler.failure,
        ),
        (event,),
    )


def advance(state: SimulationState, max_steps: int = MAX_BATCH_STEPS) -> StepResult:
    """Run a bounded batch and return the new state with only newly emitted events."""
    validate_bounded_int("max_steps", max_steps, 1, MAX_BATCH_STEPS)
    events: list[Event] = []
    for _ in range(max_steps):
        if state.outcome != "running":
            break
        state, batch = step(state)
        events.extend(batch)
    return StepResult(state, tuple(events))


def run(config: ScenarioConfig) -> RunResult:
    """Run the same incremental engine to completion for the CLI or test."""
    state = start(config)
    events: list[Event] = []
    while state.outcome == "running":
        state, batch = advance(state)
        events.extend(batch)
    return RunResult(state, tuple(events))


def _decode_config(config_json: str) -> ScenarioConfig:
    try:
        raw: object = json.loads(config_json)
    except json.JSONDecodeError as error:
        raise ValueError("Invalid configuration JSON") from error
    if not isinstance(raw, dict):
        raise ValueError("Configuration must be a JSON object")

    # JSON object keys are always strings. Values must be checked before use.
    config = cast(dict[str, object], raw)
    allowed = {field.name for field in fields(ScenarioConfig)} | {"schema_version"}
    for key in config:
        if key not in allowed:
            raise ValueError(f"Unexpected configuration field: {key}")
    version = config.get("schema_version", SCHEMA_VERSION)
    if type(version) is not int or version != SCHEMA_VERSION:
        raise ValueError(f"schema_version must be {SCHEMA_VERSION}")

    def string(field: str, default: str) -> str:
        value = config.get(field, default)
        if not isinstance(value, str):
            raise ValueError(f"{field} must be a string")
        return value

    def integer(field: str, default: int | None = None) -> int | None:
        if field not in config:
            return default
        value = config[field]
        if type(value) is not int:
            raise ValueError(f"{field} must be an integer")
        return value

    memory_budget = integer("memory_budget", 100)
    fixture = string("fixture", "") if "fixture" in config else None
    assert memory_budget is not None
    return ScenarioConfig(
        string("scenario_id", ""), chunk_days=integer("chunk_days"),
        concurrency=integer("concurrency"), memory_budget=memory_budget,
        policy=string("policy", "safe"), topology=string("topology", "worker"),
        fixture=fixture,
    )


def _encode(state: SimulationState, events: tuple[Event, ...]) -> str:
    coverage = state.coverage
    payload = {
        "schema_version": SCHEMA_VERSION,
        "config": asdict(state.config),
        "outcome": state.outcome,
        "reason": state.reason,
        "tick": state.tick,
        "report": asdict(state.report),
        "coverage": {**asdict(coverage), "complete": coverage.complete},
        "resources": asdict(state.resources),
        "queue": [
            {"job_id": job.job_id, "shop_id": job.shop_id, "route": job.route, "status": job.status}
            for job in state.queue
        ],
        "events": [
            {
                "sequence": event.sequence, "tick": event.tick, "kind": event.kind,
                "component": event.component, "shop_id": event.shop_id, "order_id": event.order_id,
                "date": event.date, "job_id": event.job_id, "explanation": event.explanation,
                "details": dict(event.details),
            }
            for event in events
        ],
    }
    return json.dumps(payload, sort_keys=True, separators=(",", ":"))


def run_json(config_json: str) -> str:
    result = run(_decode_config(config_json))
    return _encode(result.state, result.trace)


_browser_state: SimulationState | None = None


def start_json(config_json: str) -> str:
    """Start one run in a dedicated Python worker interpreter."""
    global _browser_state
    _browser_state = start(_decode_config(config_json))
    return _encode(_browser_state, ())


def advance_json(max_steps: int = MAX_BATCH_STEPS) -> str:
    """Advance the worker interpreter's current run by a bounded number of steps."""
    global _browser_state
    if _browser_state is None:
        raise ValueError("Start a simulation before advancing")
    _browser_state, events = advance(_browser_state, max_steps)
    return _encode(_browser_state, events)
