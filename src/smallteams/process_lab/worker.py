"""Process loop and durable crash-after-write exercise."""

from collections.abc import Callable
import os
import time

from .queue import Queue

CRASH_EXIT = 75


def process_one(queue: Queue, lease_seconds: float, crash_after_write: bool = False) -> bool:
    claim = queue.claim(lease_seconds=lease_seconds)
    if claim is None:
        return False
    if queue.write(claim):
        if crash_after_write and queue.mark_crash(claim):
            print(f"Crash exercise: committed job {claim.id}; exiting before acknowledgement", flush=True)
            os._exit(CRASH_EXIT)
        queue.acknowledge(claim)
    return True


def work(queue: Queue, lease_seconds: float, stop: Callable[[], bool], *, crash_after_write: bool = False) -> None:
    while not stop():
        if not process_one(queue, lease_seconds, crash_after_write):
            time.sleep(0.05)
