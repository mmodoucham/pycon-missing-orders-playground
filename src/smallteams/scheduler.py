"""Deterministic round-robin work, platform permits and modeled memory."""

from dataclasses import dataclass, replace
from typing import Literal

from .contracts import Order, ScenarioConfig
from .events import Event, EventValue
from .importer import chunk_dates, fetch_orders, persist_orders
from .topology import TOPOLOGIES


type JobStatus = Literal["waiting", "leased", "acknowledged", "failed"]
type JobPhase = Literal["start", "permit", "allocate", "write", "release", "ack", "restart", "expire"]


@dataclass(frozen=True, slots=True)
class Job:
    job_id: str
    shop_id: str
    route: str
    chunks: tuple[tuple[str, ...], ...]
    status: JobStatus = "waiting"
    phase: JobPhase = "start"
    chunk_index: int = 0
    holding_permit: bool = False
    buffer: tuple[Order, ...] = ()
    deliveries: int = 0

    @property
    def active(self) -> bool:
        return self.status in ("waiting", "leased")


@dataclass(frozen=True, slots=True)
class Scheduler:
    jobs: tuple[Job, ...] = ()
    orders: tuple[Order, ...] = ()
    totals: tuple[tuple[str, int], ...] = ()
    checked: frozenset[tuple[str, str]] = frozenset()
    cursor: int = 0
    memory_peak: int = 0
    failure: str | None = None

    @property
    def memory_used(self) -> int:
        return sum(len(job.buffer) for job in self.jobs)

    @property
    def permits_used(self) -> int:
        return sum(job.holding_permit for job in self.jobs)

    @property
    def active(self) -> bool:
        return any(job.active for job in self.jobs)

    def active_for(self, shop_id: str) -> bool:
        return any(job.shop_id == shop_id and job.active for job in self.jobs)


def submit(
    state: Scheduler, shop_id: str, route: str, dates: tuple[str, ...], chunk_days: int,
) -> Scheduler:
    job = Job(f"job-{len(state.jobs) + 1}", shop_id, route, chunk_dates(dates, chunk_days))
    return replace(state, jobs=state.jobs + (job,))


def _job_event(
    job: Job, kind: str, text: str, *, orders: tuple[Order, ...] = (),
    day: str | None = None, **details: EventValue,
) -> Event:
    return Event(
        kind,
        TOPOLOGIES[job.route].component,
        text,
        shop_id=job.shop_id,
        order_id=orders[0].source_order_id if len(orders) == 1 else None,
        date=orders[0].report_date if len(orders) == 1 else day,
        job_id=job.job_id,
        details=details,
    )


def _allocation_failure(state: Scheduler, job: Job, reason: str) -> tuple[Scheduler, Job]:
    return (
        replace(state, failure=state.failure or reason),
        replace(job, status="failed", holding_permit=False, buffer=()),
    )


def _transition(
    state: Scheduler, job: Job, source: tuple[Order, ...], config: ScenarioConfig,
    policy: str, lose_ack: bool,
) -> tuple[Scheduler, Job, Event]:
    chunk = job.chunks[job.chunk_index]
    match job.phase:
        case "start":
            topology = TOPOLOGIES[job.route]
            if topology.execution == "inline":
                return state, replace(job, phase="permit", status="leased", deliveries=1), _job_event(
                    job, "inline_started",
                    "The report request starts the import inline and waits for it to finish.",
                    route=job.route,
                )
            return state, replace(job, phase="permit"), _job_event(
                job, "job_queued", "The report application queues the import and can serve requests.",
                route=job.route,
            )
        case "permit":
            new_lease = job.status == "waiting"
            job = replace(
                job, phase="allocate", status="leased", holding_permit=True,
                deliveries=job.deliveries + new_lease,
            )
            return state, job, _job_event(
                job, "permit_acquired", "The import acquires a platform permit for the next chunk.",
                day=chunk[0], permits=state.permits_used + 1, limit=config.concurrency,
                delivery=job.deliveries,
            )
        case "allocate":
            orders = fetch_orders(source, job.shop_id, chunk)
            used = state.memory_used
            requested = len(orders)
            if used + requested > config.memory_budget:
                reason = (
                    f"Modeled memory allocation needs {used + requested} units "
                    f"with a budget of {config.memory_budget}."
                )
                state, job = _allocation_failure(state, job, reason)
                return state, job, _job_event(
                    job, "allocation_failed", reason, day=chunk[0],
                    requested=requested, used=used, budget=config.memory_budget,
                )
            state = replace(state, memory_peak=max(state.memory_peak, used + requested))
            return state, replace(job, phase="write", buffer=orders), _job_event(
                job, "buffer_allocated", f"Fetched {requested} source records into the modeled buffer.",
                day=chunk[0], orders=orders, requested=requested, used=used + requested,
                budget=config.memory_budget, days=len(chunk),
            )
        case "write":
            try:
                stored, totals = persist_orders(state.orders, state.totals, job.buffer, policy)
            except ValueError as error:
                state, job = _allocation_failure(state, job, str(error))
                return state, job, _job_event(job, "write_failed", str(error), day=chunk[0])
            state = replace(
                state, orders=stored, totals=totals,
                checked=state.checked.union((job.shop_id, day) for day in chunk),
            )
            phase = "restart" if lose_ack and job.deliveries == 1 else "release"
            return state, replace(job, phase=phase), _job_event(
                job, "orders_saved", f"Committed {len(job.buffer)} source records to durable storage.",
                day=chunk[0], orders=job.buffer, count=len(job.buffer), policy=policy,
                total=sum(amount for _, amount in totals),
            )
        case "restart":
            return state, replace(job, phase="expire", buffer=(), holding_permit=False), _job_event(
                job, "worker_restarted",
                "The import worker restarts after saving and before acknowledging. Volatile buffers are cleared.",
                durable_orders=len(state.orders),
            )
        case "expire":
            return state, replace(job, phase="permit", status="waiting"), _job_event(
                job, "lease_expired", "The lease expires and the same job becomes available for redelivery.",
            )
        case "release":
            next_chunk = job.chunk_index + 1
            next_job = (
                replace(job, phase="permit", chunk_index=next_chunk)
                if next_chunk < len(job.chunks) else replace(job, phase="ack")
            )
            return state, replace(next_job, buffer=(), holding_permit=False), _job_event(
                job, "permit_released", "The import releases its platform permit and clears its buffer.",
                day=chunk[0], permits=state.permits_used - 1,
            )
        case "ack":
            return state, replace(job, status="acknowledged"), _job_event(
                job, "job_acknowledged", "The scheduled import has checked its full date range.",
                deliveries=job.deliveries,
            )


def schedule(
    state: Scheduler, source: tuple[Order, ...], config: ScenarioConfig,
    policy: str, *, lose_ack: bool,
) -> tuple[Scheduler, Event]:
    """Perform one runnable transition, resuming at the next job on the next tick."""
    for offset in range(len(state.jobs)):
        index = (state.cursor + offset) % len(state.jobs)
        job = state.jobs[index]
        if not job.active or (job.phase == "permit" and state.permits_used >= config.concurrency):
            continue
        state, job, event = _transition(state, job, source, config, policy, lose_ack)
        jobs = state.jobs[:index] + (job,) + state.jobs[index + 1 :]
        return replace(state, jobs=jobs, cursor=(index + 1) % len(jobs)), event
    raise RuntimeError("No runnable import job")


def abort(state: Scheduler, reason: str) -> Scheduler:
    """Keep durable writes and discard all unfinished jobs' volatile resources."""
    jobs = tuple(
        replace(job, status="failed", holding_permit=False, buffer=()) if job.active else job
        for job in state.jobs
    )
    return replace(state, jobs=jobs, failure=reason)
