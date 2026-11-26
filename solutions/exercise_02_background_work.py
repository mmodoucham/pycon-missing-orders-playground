"""Observe acceptance and completion as separate steps."""

import json
from dataclasses import dataclass

from examples.modular import report
from examples.worker import ImportJob, submit_import, work_once
from smallteams.contracts import Order
from smallteams.fixtures import FIXTURES


@dataclass(frozen=True)
class State:
    pending: tuple[ImportJob, ...] = ()
    stored: tuple[Order, ...] = ()


def accept_import(state: State, incoming: tuple[Order, ...]) -> State:
    return State(pending=state.pending + (submit_import(incoming),), stored=state.stored)


def run_worker(state: State) -> State:
    if not state.pending:
        return state

    job, *remaining = state.pending
    return State(pending=tuple(remaining), stored=work_once(ImportJob(state.stored + job.incoming)))


def main() -> None:
    queued = accept_import(State(), FIXTURES["retry"])
    complete = run_worker(queued)
    empty_step = run_worker(complete)
    assert not complete.pending
    assert empty_step == complete
    print(json.dumps({
        "empty": report(queued.stored)["total"],
        "queued": len(queued.pending),
        "complete": report(complete.stored)["total"],
        "pending_after_work": len(complete.pending),
        "empty_step_unchanged": empty_step == complete,
    }))


if __name__ == "__main__":
    main()
