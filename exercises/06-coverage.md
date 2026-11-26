# 06 · Repair only the missing date

**Start**

```bash
uv run --locked python -m smallteams run coverage
```

The three orders are worth 25, 30 and 45 units across three dates. Only 1 and 3 November were successfully checked before repair.

**Predict.** What does the report show before and after repair? If 4 November has zero orders, which fact would distinguish checking it from skipping it?

**Edit.** Write `check_fixture()` in a scratch module. Pass the expected dates and successful source checks to `src/smallteams/coverage.py::coverage_status`. Use `missing` to select the replay dates, and use `src/smallteams/reporting.py::rebuild_totals` to compare the report before and after. Represent the empty 4 November twice, once as checked and once as unvisited.

**Check.** Assert 70 with 2/3 coverage before repair, and 100 with 3/3 coverage after the successful replay. Assert the checked empty date is complete and the unvisited date is missing.

[Solution and check command](../solutions/06-coverage.md)
