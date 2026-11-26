# 03 · Migration solution

[Exercise](../exercises/03-migration.md) · [Runnable solution](exercise_03_migration.py)

The routing function grants one route to each shop. Rollback keeps Shop A on the service until its accepted work has settled. Shop B's pending work has no bearing on switching Shop A. The original and service reports agree on one order worth 25 before cutover. Expect Shop B to stay on the original route at every step.

```bash
uv run --locked python -m solutions.exercise_03_migration
```
