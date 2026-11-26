# 01 · Give reporting a read interface

**Start**

```bash
uv run --locked python -m examples.monolith
uv run --locked python -m examples.modular
```

Both versions report one Shop A order worth 25 units. The modular example still calls import and report inline.

**Predict.** Add a Shop B order worth 40 with the same source ID as Shop A. What would Shop A see if reporting receives the full store?

**Edit.** Add `run_report(shop_id, read_shop_orders)` and `make_order_reader(orders)` to a copy of [the modular example](../examples/modular.py). Use `examples/modular.py::import_orders` for storage and `examples/modular.py::report` for the subtotal. The reader takes a shop ID and returns only that shop's rows. Keep shop filtering behind the reader so report code never needs to know the storage layout.

**Check.** Create Shop B's order from the retry fixture with `dataclasses.replace`. Read each shop and assert Shop A shows 25 and Shop B shows 40. The report still runs inline. Moving it behind a read interface changes how it gets data.

[Solution and check command](../solutions/01-boundary.md)
