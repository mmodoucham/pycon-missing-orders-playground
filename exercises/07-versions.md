# 07 · Move a changed order and ignore stale arrivals

**Start**

```bash
uv run --locked python -m smallteams run retry --policy safe
```

Use the retry fixture order worth 25 on 1 November. For this exercise, version 2 moves that same order to 2 November and changes the amount to 35.

**Predict.** What happens to both dates when version 2 arrives? What happens if version 1 arrives again after it?

**Edit.** Write `compare_versions(original, changed)` in a scratch module. Use `dataclasses.replace` to create version 2, then feed versions 1, 2 and 1 through `src/smallteams/persistence.py::apply_order`. Use `src/smallteams/reporting.py::rebuild_totals` after each delivery. Think about which dates a persisted report would have to refresh when an order changes date.

**Check.** Assert that 1 November begins with 25. After version 2, 1 November has no remaining order and 2 November has 35. The final stale delivery leaves the same report. Try a second conflicting payload with version 2 and verify the safe write rejects it.

[Solution and check command](../solutions/07-versions.md)
