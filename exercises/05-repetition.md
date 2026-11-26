# 05 · Make a repeated delivery safe

**Start**

```bash
uv run --locked python -m smallteams run retry --policy naive
```

One Shop A order with source ID 101 and amount 25 is saved. The acknowledgement is lost, so the worker receives the same order again.

**Predict.** After the second delivery, what totals do you expect from a counter and from a report based on current order state?

**Edit.** Write `compare_deliveries(deliveries)` in a scratch module. Maintain one state using `src/smallteams/persistence.py::accumulate_naive` and another using `src/smallteams/persistence.py::apply_order`. Calculate the safe report from the stored orders with `src/smallteams/reporting.py::rebuild_totals`. Inspect which identity fields the safe path uses.

**Check.** Deliver the retry fixture twice and assert the two totals are 50 and 25, with one logical order in safe state. Add a third delivery and check that safe state still has one order worth 25.

[Solution and check command](../solutions/05-repetition.md)
