from dataclasses import replace

import pytest

from smallteams.contracts import Order, ScenarioConfig
from smallteams.engine import advance, run, start, step
from smallteams.fixtures import FIXTURE_DATES

DAY_1, DAY_2, DAY_3 = FIXTURE_DATES[:3]


@pytest.mark.parametrize(
    ("fixture", "chunk_days", "concurrency", "outcome", "count", "peak", "requested"),
    [
        ("memory", 30, 1, "failed", 0, 0, 300),
        ("memory", 1, 1, "complete", 300, 10, None),
        ("memory-concurrent", 1, 2, "complete", 600, 20, None),
        ("busy-day", 1, 1, "failed", 0, 0, 150),
    ],
)
def test_memory_fixtures(fixture, chunk_days, concurrency, outcome, count, peak, requested):
    result = run(ScenarioConfig("memory", chunk_days=chunk_days, concurrency=concurrency, fixture=fixture))
    assert result.outcome == outcome
    assert result.report.order_count == count
    assert result.resources.memory_peak == peak
    assert result.resources.memory_used == result.resources.permits_used == 0
    if requested:
        failure = next(event for event in result.trace if event.kind == "allocation_failed")
        assert failure.details["requested"] == requested
        assert failure.details["budget"] == 100
    if count == 600:
        assert result.report.shop_order_counts == {"shop-a": 300, "shop-b": 300}
        first_writes = next(event.sequence for event in result.trace if event.kind == "orders_saved")
        assert {
            event.shop_id
            for event in result.trace
            if event.kind == "buffer_allocated" and event.sequence < first_writes
        } == {"shop-a", "shop-b"}
        assert len(result.queue) == 2


def test_chopping_dates_releases_the_permit_between_chunks_in_the_same_job():
    result = run(ScenarioConfig("memory", chunk_days=1))
    acquired = [event for event in result.trace if event.kind == "permit_acquired"]
    released = [event for event in result.trace if event.kind == "permit_released"]
    assert len(acquired) == len(released) == 30
    assert len({event.job_id for event in acquired + released}) == 1
    assert all(acquired[i].sequence < released[i].sequence < acquired[i + 1].sequence for i in range(29))


def test_allocation_considers_existing_reservations_and_preserves_successful_shops():
    result = run(ScenarioConfig("memory", chunk_days=2, memory_budget=20, fixture="memory-concurrent"))
    failed = next(event for event in result.trace if event.kind == "allocation_failed")
    assert failed.details["used"] == failed.details["requested"] == 20
    assert result.report.shop_order_counts == {"shop-a": 300}
    assert result.coverage.checked == ()


@pytest.mark.parametrize(("policy", "total"), [("naive", 50), ("safe", 25)])
def test_lost_acknowledgement_is_one_shot_and_replays_a_durable_write(policy, total):
    state = start(ScenarioConfig("retry", policy=policy))
    events = []
    while state.outcome == "running":
        state, batch = step(state)
        event, = batch
        events.append(event.kind)
        if event.kind == "worker_restarted":
            assert state.report.total == 25
            assert state.resources.memory_used == 0
            assert state.queue[0].status == "leased"
    assert events.count("worker_restarted") == 1
    assert events.count("lease_expired") == 1
    assert events.count("orders_saved") == 2
    assert events[-1] == "job_acknowledged"
    assert state.report.total == total
    assert state.report.order_count == 1


def test_coverage_distinguishes_missing_dates_from_successfully_checked_empty_dates():
    partial = run(ScenarioConfig("report"))
    assert partial.report.total == 70
    assert partial.coverage.checked == (DAY_1, DAY_3)
    assert partial.coverage.missing == (DAY_2,)

    repaired = run(ScenarioConfig("coverage"))
    assert repaired.report.total == 100
    assert repaired.coverage.checked == (DAY_1, DAY_2, DAY_3)
    checks = [event for event in repaired.trace if event.kind == "empty_day_checked"]
    assert len(checks) == 1
    assert checks[0].details == {"count": 0, "complete": True}
    assert checks[0].date not in repaired.coverage.expected


def test_recovery_selects_safe_policy_reconciles_and_runs_another_import():
    result = run(ScenarioConfig("recovery", policy="naive"))
    assert result.outcome == "complete"
    kinds = [event.kind for event in result.trace]
    assert kinds.index("policy_selected") < kinds.index("gap_replayed")
    assert kinds.index("gap_replayed") < kinds.index("totals_rebuilt")
    assert kinds.index("totals_rebuilt") < kinds.index("report_reconciled")
    assert kinds.index("report_reconciled") < kinds.index("scheduled_import_verified")
    assert result.report.total == 100
    assert result.report.order_count == 3
    assert result.coverage.complete


@pytest.mark.parametrize(
    ("topology", "execution", "releases", "processes"),
    [
        ("monolith", "inline", 1, 1),
        ("modular", "inline", 1, 1),
        ("worker", "queued", 1, 2),
        ("service", "queued", 2, 2),
    ],
)
def test_boundaries_change_execution_and_release_but_preserve_record_correctness(
    topology, execution, releases, processes
):
    result = run(ScenarioConfig("boundaries", topology=topology))
    boundary = next(event for event in result.trace if event.kind == "topology_selected")
    assert boundary.details["execution"] == execution
    assert boundary.details["releases"] == releases
    assert boundary.details["processes"] == processes
    first_import = [event.kind for event in result.trace if event.job_id == "job-1"]
    assert first_import[0] == ("inline_started" if execution == "inline" else "job_queued")
    assert result.report.total == 25
    assert result.report.order_count == 1


@pytest.mark.parametrize("topology", ["monolith", "modular", "worker", "service"])
def test_boundary_submissions_follow_authoritative_routes_and_restore_the_previous_route(topology):
    state = start(ScenarioConfig("boundaries", topology=topology))
    assert state.workflow.routes.route_for("shop-a") == topology
    events = {}
    while state.outcome == "running":
        state, (event,) = step(state)
        events[event.kind] = event
        if event.kind in {"import_planned", "service_import"}:
            job = state.queue[-1]
            assert job.route == state.workflow.routes.route_for(job.shop_id)
        assert state.workflow.routes.route_for("shop-b") == "monolith"

    assert state.queue[0].route == topology
    assert state.workflow.routes.route_for("shop-a") == topology
    if topology == "service":
        assert len(state.queue) == 1
        assert "already imports through the service" in events["topology_selected"].explanation
        assert "contract_read" in events
        assert not {"route_cutover", "rollback_waiting", "route_rolled_back"} & events.keys()
        return

    cutover = events["route_cutover"]
    rollback = events["route_rolled_back"]
    assert cutover.shop_id == rollback.shop_id == "shop-a"
    assert cutover.details["previous_route"] == rollback.details["route"] == topology
    assert cutover.details["route"] == state.queue[1].route == "service"
    assert cutover.details["other_shop_route"] == rollback.details["other_shop_route"] == "monolith"
    assert cutover.sequence < events["rollback_waiting"].sequence < rollback.sequence


def test_ingestion_contract_reports_the_same_total_as_the_current_report_snapshot():
    result = run(ScenarioConfig("boundaries", topology="worker", policy="naive"))
    reading = next(event for event in result.trace if event.kind == "contract_read")
    assert reading.details["total"] == result.report.total == 50
    assert reading.details["order_count"] == result.report.order_count == 1


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"chunk_days": 0}, "chunk_days"),
        ({"chunk_days": 31}, "chunk_days"),
        ({"concurrency": 0}, "concurrency"),
        ({"concurrency": 9}, "concurrency"),
        ({"memory_budget": 19}, "memory_budget"),
        ({"memory_budget": 501}, "memory_budget"),
        ({"policy": "wrong"}, "policy"),
        ({"topology": "wrong"}, "topology"),
        ({"fixture": "wrong"}, "fixture"),
    ],
)
def test_invalid_configuration_is_rejected(kwargs, message):
    with pytest.raises(ValueError, match=message):
        ScenarioConfig("memory", **kwargs)


def test_unknown_scenario_and_negative_money_are_rejected():
    with pytest.raises(ValueError, match="scenario_id"):
        ScenarioConfig("wrong")
    with pytest.raises(ValueError, match="amount"):
        Order("shop-a", "101", 1, DAY_1, -1)


def test_advance_produces_only_a_bounded_prefix_and_preserves_input_state():
    initial = start(ScenarioConfig("memory", chunk_days=1))
    state, first = advance(initial, max_steps=3)
    assert initial.tick == 0 and initial.report.order_count == 0
    assert len(first) == state.tick == 3
    assert state.outcome == "running"
    assert state.report.order_count == 0
    assert [event.sequence for event in first] == [1, 2, 3]
    assert advance(state).events == run(initial.config).trace[3:53]
    with pytest.raises(ValueError, match="max_steps"):
        advance(initial, max_steps=51)


@pytest.mark.parametrize(
    ("kwargs", "reason"),
    [({"event_count": 5000}, "event limit"), ({"tick": 10000}, "step limit")],
)
def test_scheduler_and_trace_caps_stop_before_another_transition(kwargs, reason):
    state = replace(start(ScenarioConfig("retry")), **kwargs)
    next_state, events = step(state)
    assert not events
    assert next_state.outcome == "failed"
    assert reason in next_state.reason


def test_hitting_a_bound_releases_volatile_resources_and_marks_unfinished_jobs_failed():
    state = start(ScenarioConfig("retry"))
    while state.resources.memory_used == 0:
        state = step(state).state
    stopped = step(replace(state, event_count=5000)).state
    assert stopped.outcome == "failed"
    assert stopped.resources.memory_used == stopped.resources.permits_used == 0
    assert stopped.resources.memory_peak == 1
    assert stopped.queue[0].status == "failed"


def test_maximum_logical_orders_preserves_store_when_a_write_exceeds_the_bound():
    from smallteams.importer import MAX_ORDERS, persist_orders

    orders = tuple(Order("shop-a", str(index), 1, DAY_1, 1) for index in range(MAX_ORDERS))
    with pytest.raises(ValueError, match="Logical order limit"):
        persist_orders(orders, ((DAY_1, MAX_ORDERS),), (Order("shop-a", "additional", 1, DAY_1, 1),), "safe")
    assert len(orders) == MAX_ORDERS
    _, totals = persist_orders(orders, (), (Order("shop-a", "0", 2, DAY_2, 1),), "safe")
    assert dict(totals) == {DAY_1: MAX_ORDERS - 1, DAY_2: 1}


def test_an_in_flight_shop_route_cannot_change():
    from smallteams.topology import ShopRoutes

    original = ShopRoutes()
    migrated = original.change("shop-a", "service", in_flight=False)
    with pytest.raises(ValueError, match="settle"):
        migrated.change("shop-a", "monolith", in_flight=True)
    assert migrated.route_for("shop-a") == "service"
    assert migrated.route_for("shop-b") == original.route_for("shop-b")


def test_reconciliation_fails_when_report_total_matches_but_coverage_is_incomplete():
    from smallteams.fixtures import FIXTURES
    from smallteams.recovery import reconcile

    source = FIXTURES["coverage"]
    result = reconcile(source, source, {DAY_1: 25, DAY_2: 30, DAY_3: 45}, coverage_complete=False)
    assert result.reported_total == result.source_total
    assert not result.matches


def test_migration_keeps_service_route_until_leased_work_and_contract_read_settle():
    state = start(ScenarioConfig("boundaries", topology="monolith"))
    events = []
    while state.outcome == "running":
        state, (event,) = step(state)
        events.append(event.kind)
        if event.kind == "rollback_waiting":
            assert state.queue[-1].route == "service"
            assert state.queue[-1].status == "leased"
        if event.kind == "contract_read":
            assert state.queue[-1].status == "acknowledged"
            assert event.details["total"] == 25
    assert events.index("rollback_waiting") < events.index("contract_read") < events.index("route_rolled_back")


def test_reconciliation_detects_swapped_dated_totals_with_an_unchanged_grand_total():
    from smallteams.fixtures import FIXTURES
    from smallteams.recovery import reconcile

    source = FIXTURES["coverage"]
    correct = reconcile(source, source, {DAY_1: 25, DAY_2: 30, DAY_3: 45}, coverage_complete=True)
    swapped = reconcile(source, source, {DAY_1: 30, DAY_2: 25, DAY_3: 45}, coverage_complete=True)
    assert correct.reported_total == swapped.reported_total == swapped.source_total == 100
    assert correct.matches
    assert not swapped.matches
