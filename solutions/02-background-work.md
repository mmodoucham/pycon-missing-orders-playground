# 02 · Background work solution

[Exercise](../exercises/02-background-work.md) · [Runnable solution](exercise_02_background_work.py)

Acceptance appends a pending job. Report state stays unchanged until the worker step applies the order. Expect zero before work, one queued job at acceptance and 25 after work. The completed queue is empty, and another worker step leaves the state unchanged.

```bash
uv run --locked python -m solutions.exercise_02_background_work
```
