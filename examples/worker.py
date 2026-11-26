"""Model a queue handoff in one Python process."""

import json
from dataclasses import dataclass
from typing import Literal

from examples.modular import import_orders, report
from smallteams.contracts import Order
from smallteams.fixtures import FIXTURES


@dataclass(frozen=True)
class ImportJob:
    incoming: tuple[Order, ...]


def submit_import(incoming: tuple[Order, ...]) -> ImportJob:
    return ImportJob(incoming)


def work_once(job: ImportJob) -> tuple[Order, ...]:
    return import_orders(job.incoming)


def run_example(incoming: tuple[Order, ...]) -> dict[str, int | Literal["complete"]]:
    job = submit_import(incoming)
    before_work = report(())["total"]
    stored = work_once(job)
    return {"before_work": before_work, "after_work": report(stored)["total"], "phase": "complete"}


if __name__ == "__main__":
    print(json.dumps(run_example(FIXTURES["retry"])))
