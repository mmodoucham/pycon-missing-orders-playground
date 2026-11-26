"""Incremental choreography for the six synthetic teaching scenarios."""

from dataclasses import dataclass, replace
from typing import Literal

from .contracts import Order, ScenarioConfig
from .events import Event
from .fixtures import FIXTURES, FIXTURE_DATES, SHOP_A, SHOP_B
from .recovery import reconcile
from .reporting import rebuild_totals
from .scheduler import Scheduler, submit
from .topology import TOPOLOGIES, ShopRoutes


type Action = Literal[
    "initial_import", "topology_selected", "route_cutover", "service_import",
    "rollback_waiting", "route_rolled_back", "contract_read", "partial_report",
    "repair", "empty_day_check", "empty_day_checked", "policy_selected",
    "gap_replayed", "totals_rebuilt", "report_reconciled",
    "scheduled_import", "scheduled_import_verified",
]


@dataclass(frozen=True, slots=True)
class Scenario:
    source: tuple[Order, ...]
    dates: tuple[str, ...]
    shops: tuple[str, ...]
    actions: tuple[Action, ...]
    initial_dates: tuple[str, ...]
    lose_ack: bool = False


DAY_1, DAY_2, DAY_3, EMPTY_DAY = FIXTURE_DATES[:4]
REPORT_DATES = (DAY_1, DAY_2, DAY_3)
PARTIAL_DATES = (DAY_1, DAY_3)


def scenario_for(config: ScenarioConfig) -> Scenario:
    match config.scenario_id:
        case "report":
            return Scenario(
                FIXTURES["coverage"], REPORT_DATES, (SHOP_A,),
                ("initial_import", "partial_report"), PARTIAL_DATES,
            )
        case "boundaries":
            follow_up: tuple[Action, ...] = (
                ("contract_read",)
                if config.topology == "service"
                else ("route_cutover", "service_import", "rollback_waiting", "contract_read", "route_rolled_back")
            )
            return Scenario(
                FIXTURES["retry"], (DAY_1,), (SHOP_A,),
                ("topology_selected", "initial_import", *follow_up), (DAY_1,),
            )
        case "memory":
            days = (DAY_1,) if config.fixture == "busy-day" else FIXTURE_DATES
            shops = (SHOP_A, SHOP_B) if config.fixture == "memory-concurrent" else (SHOP_A,)
            return Scenario(FIXTURES[config.fixture], days, shops, ("initial_import",), days)
        case "coverage":
            return Scenario(
                FIXTURES["coverage"], REPORT_DATES, (SHOP_A,),
                ("initial_import", "partial_report", "repair", "empty_day_check", "empty_day_checked"),
                PARTIAL_DATES,
            )
        case "retry":
            return Scenario(FIXTURES["retry"], (DAY_1,), (SHOP_A,), ("initial_import",), (DAY_1,), True)
        case "recovery":
            return Scenario(
                FIXTURES["coverage"], REPORT_DATES, (SHOP_A,),
                ("initial_import", "partial_report", "policy_selected", "repair", "gap_replayed",
                 "totals_rebuilt", "report_reconciled", "scheduled_import", "scheduled_import_verified"),
                PARTIAL_DATES,
            )
        case _:
            raise ValueError(f"Unrecognized scenario {config.scenario_id}")


@dataclass(frozen=True, slots=True)
class Workflow:
    policy: str
    remaining: tuple[Action, ...]
    routes: ShopRoutes
    previous_route: str | None = None


def workflow_for(config: ScenarioConfig, scenario: Scenario) -> Workflow:
    shop_b_route = "monolith" if config.scenario_id == "boundaries" else config.topology
    return Workflow(config.policy, scenario.actions, ShopRoutes(config.topology, shop_b_route))


def checked_dates(scenario: Scenario, scheduler: Scheduler) -> tuple[str, ...]:
    return tuple(
        day for day in scenario.dates
        if all((shop, day) in scheduler.checked for shop in scenario.shops)
    )


def workflow_ready(workflow: Workflow, scheduler: Scheduler) -> bool:
    if not scheduler.active:
        return True
    return workflow.remaining[:1] == ("rollback_waiting",) and scheduler.jobs[-1].status == "leased"


def enact(
    workflow: Workflow, scheduler: Scheduler, scenario: Scenario, config: ScenarioConfig,
) -> tuple[Workflow, Scheduler, Event]:
    """Perform the next scenario action once preceding import work settles."""
    action, *remaining = workflow.remaining
    workflow = replace(workflow, remaining=tuple(remaining))
    match action:
        case "initial_import":
            for shop in scenario.shops:
                scheduler = submit(
                    scheduler, shop, workflow.routes.route_for(shop), scenario.initial_dates, config.chunk_days,
                )
            event = Event(
                "import_planned", "scheduler", "Schedule one import per shop for the selected dates.",
                details={"jobs": len(scenario.shops), "days": len(scenario.initial_dates),
                         "chunk_days": config.chunk_days},
            )
        case "topology_selected":
            route = workflow.routes.route_for(SHOP_A)
            topology = TOPOLOGIES[route]
            explanation = topology.explanation
            if route == "service":
                explanation += " Shop A already imports through the service."
            event = Event(
                action, topology.component, explanation,
                details={"topology": route, "execution": topology.execution,
                         "ownership": topology.ownership, "releases": topology.releases,
                         "processes": topology.processes},
            )
        case "route_cutover":
            previous_route = workflow.routes.route_for(SHOP_A)
            routes = workflow.routes.change(SHOP_A, "service", in_flight=scheduler.active_for(SHOP_A))
            workflow = replace(workflow, routes=routes, previous_route=previous_route)
            event = Event(
                action, "import routing", "In this migration example, move only shop A from the application to ingestion.",
                shop_id=SHOP_A, details={"route": routes.route_for(SHOP_A), "previous_route": previous_route,
                                          "other_shop_route": routes.route_for(SHOP_B)},
            )
        case "service_import":
            route = workflow.routes.route_for(SHOP_A)
            scheduler = submit(scheduler, SHOP_A, route, (DAY_1,), config.chunk_days)
            job = scheduler.jobs[-1]
            event = Event(
                action, "import routing", "Send shop A's next import to its authoritative route.",
                shop_id=SHOP_A, job_id=job.job_id, details={"route": route},
            )
        case "rollback_waiting":
            active = scheduler.active_for(SHOP_A)
            if not active:
                raise RuntimeError("The rollback demonstration needs an active shop A import")
            event = Event(
                action, "import routing", "Keep the service route until shop A's import settles.",
                shop_id=SHOP_A, details={"route": workflow.routes.route_for(SHOP_A)},
            )
        case "route_rolled_back":
            if workflow.previous_route is None:
                raise RuntimeError("The rollback demonstration needs a previous shop A route")
            routes = workflow.routes.change(
                SHOP_A, workflow.previous_route, in_flight=scheduler.active_for(SHOP_A),
            )
            workflow = replace(workflow, routes=routes, previous_route=None)
            event = Event(
                action, "import routing", "Shop A's import has settled. Restore its previous route.",
                shop_id=SHOP_A, details={"route": routes.route_for(SHOP_A),
                                          "other_shop_route": routes.route_for(SHOP_B)},
            )
        case "contract_read":
            event = Event(
                action, "report application", "Read the report through the versioned ingestion contract.",
                shop_id=SHOP_A, order_id="101", date=DAY_1,
                details={"schema_version": 1, "order_count": len(scheduler.orders),
                         "total": sum(amount for _, amount in scheduler.totals)},
            )
        case "partial_report":
            event = Event(
                action, "reporting", "The report contains the first and third source days. Day two is missing.",
                date=DAY_2, details={"total": sum(amount for _, amount in scheduler.totals), "checked_days": 2},
            )
        case "repair":
            missing = tuple(day for day in scenario.dates if day not in checked_dates(scenario, scheduler))
            route = workflow.routes.route_for(SHOP_A)
            scheduler = submit(scheduler, SHOP_A, route, missing, config.chunk_days)
            event = Event(action, "coverage", "Schedule an import for the missing date only.",
                          date=DAY_2, details={"missing_days": len(missing)})
        case "empty_day_check":
            route = workflow.routes.route_for(SHOP_A)
            scheduler = submit(scheduler, SHOP_A, route, (EMPTY_DAY,), config.chunk_days)
            event = Event(
                action, "coverage", "Check an additional source date to demonstrate an empty day.",
                date=EMPTY_DAY,
            )
        case "empty_day_checked":
            event = Event(
                action, "coverage", "The source check succeeded with zero orders.",
                date=EMPTY_DAY, details={"count": 0, "complete": (SHOP_A, EMPTY_DAY) in scheduler.checked},
            )
        case "policy_selected":
            workflow = replace(workflow, policy="safe")
            event = Event(
                action, "persistence", "Select versioned writes before replaying missing dates.",
                details={"policy": workflow.policy},
            )
        case "gap_replayed":
            event = Event(action, "coverage", "The import has checked the previously missing date.", date=DAY_2)
        case "totals_rebuilt":
            scheduler = replace(scheduler, totals=tuple(sorted(rebuild_totals(scheduler.orders).items())))
            event = Event(
                action, "reporting", "Rebuild dated totals from the durable orders.",
                details={"total": sum(amount for _, amount in scheduler.totals)},
            )
        case "report_reconciled" | "scheduled_import_verified":
            check = reconcile(
                scenario.source, scheduler.orders, dict(scheduler.totals),
                checked_dates(scenario, scheduler) == scenario.dates,
            )
            if not check.matches:
                scheduler = replace(scheduler, failure="Report reconciliation failed.")
            explanation = (
                "Compare the report and coverage with the synthetic source." if action == "report_reconciled"
                else "The next scheduled import ran. Compare the report and coverage again."
            )
            event = Event(
                action, "recovery", explanation,
                details={"matches": check.matches, "source_count": check.source_count,
                         "source_total": check.source_total, "stored_count": check.stored_count,
                         "reported_total": check.reported_total, "coverage_complete": check.coverage_complete},
            )
        case "scheduled_import":
            route = workflow.routes.route_for(SHOP_A)
            scheduler = submit(scheduler, SHOP_A, route, scenario.dates, config.chunk_days)
            event = Event(action, "scheduler", "Run the next scheduled import over the same date range.")
    return workflow, scheduler, event
