# 01 · Boundary solution

[Exercise](../exercises/01-boundary.md) · [Runnable solution](exercise_01_boundary.py)

A report read calls a shop-scoped reader. The storage logic keeps two orders with the same source ID because each belongs to a different shop. Expect 25 for Shop A and 40 for Shop B.

```bash
uv run --locked python -m solutions.exercise_01_boundary
```
