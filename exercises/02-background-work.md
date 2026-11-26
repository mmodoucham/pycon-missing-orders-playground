# 02 · Accept an import before running it

**Start**

```bash
uv run --locked python -m examples.worker
```

`examples/worker.py::submit_import` creates the job and `examples/worker.py::work_once` processes it. The example runs those steps in one Python process.

**Predict.** Shop A submits order 101 for 25 units. What should a report show immediately after acceptance? When can the interface say the job finished?

**Edit.** Add `accept_import(state, incoming)` and `run_worker(state)` to a copy of [the worker example](../examples/worker.py). Start with an immutable state containing a tuple of pending jobs and a tuple of stored orders. Accept by appending to the pending jobs. Have a worker step take the oldest job, preserve existing stored orders, and return the updated state. Keep the state unchanged if there is no work.

**Check.** Assert that before the worker step there is one pending job and a report total of zero. After a worker step, assert zero pending jobs and a total of 25. Run another step and assert the state is unchanged. Acceptance can return while report data is still pending.

[Solution and check command](../solutions/02-background-work.md)
