# 05 · Repetition solution

[Exercise](../exercises/05-repetition.md) · [Runnable solution](exercise_05_repetition.py)

The naive counter adds 25 twice. The safe path keeps one current version of the order by shop and source ID, then rebuilds the report. Expect 50 naive, 25 safe and one logical order. After a third delivery, the safe result remains one order worth 25.

```bash
uv run --locked python -m solutions.exercise_05_repetition
```
