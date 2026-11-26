# 04 · Bounded work solution

[Exercise](../exercises/04-bounded-work.md) · [Runnable solution](exercise_04_bounded_work.py)

Counting records per day gives 10 for a single day and 20 when two 10-record buffers overlap. The whole range needs 300 units and the busy day needs 150, so both exceed the budget of 100. The scheduler trace shows when allocations actually overlap.

```bash
uv run --locked python -m solutions.exercise_04_bounded_work
```
