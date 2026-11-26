# 06 · Coverage solution

[Exercise](../exercises/06-coverage.md) · [Runnable solution](exercise_06_coverage.py)

Only 2 November is missing, so the repair adds its 30 units to the initial 70. Coverage moves from 2/3 to 3/3. A successful check can mark 4 November complete with zero returned orders. A missing successful check leaves the date incomplete.

```bash
uv run --locked python -m solutions.exercise_06_coverage
```
