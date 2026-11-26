# 04 · Estimate buffer demand and test the import

**Start**

```bash
uv run --locked python -m smallteams run memory --chunk-days 30 --concurrency 1 --memory-budget 100
```

Shop A has 10 synthetic records on each of 30 dates. The budget is 100 modeled units. One record takes one modeled unit while buffered.

**Predict.** Calculate demand for the entire window, one day, two shops buffering a day at the same time, and a single 150-record day.

**Edit.** In a scratch module, write `peak_day_demand(orders)` to group orders by date and return the largest count. Use the `memory`, `memory-concurrent`, and `busy-day` fixtures in [fixtures.py](../src/smallteams/fixtures.py). Compare your estimate with the scheduler's trace. Follow `src/smallteams/fixtures.py::_generated_orders` to see how both shops get their own order identities. Inspect `src/smallteams/importer.py::chunk_dates`, then open the source view in the memory chapter to find when the shared buffer is reserved.

**Check.** Assert demands of 300 for the whole range, 10 for a day, 20 for two overlapping fetches and 150 for the busy day. Then run these two settings and verify 300 and 600 completed orders, respectively.

```bash
uv run --locked python -m smallteams run memory --chunk-days 1 --concurrency 1 --memory-budget 100
uv run --locked python -m smallteams run memory --fixture memory-concurrent --chunk-days 1 --concurrency 2 --memory-budget 100
```

Repeat the one-day run with the busy-day fixture and confirm the budget stops the import.

```bash
uv run --locked python -m smallteams run memory --fixture busy-day --chunk-days 1 --concurrency 1 --memory-budget 100
```

A per-day cap only helps when each day fits the budget. The figures describe the model's buffer, in units of orders held, without measuring device memory.

[Solution and check command](../solutions/04-bounded-work.md)
