# 03 · Move one shop and roll it back

**Start**

```bash
uv run --locked python -m examples.service_contract
```

Start with Shops A and B on the original route. Shop A has order 101 worth 25 units. `examples/service_contract.py::encode_report` and `examples/service_contract.py::decode_report` demonstrate the versioned response that report readers can reconcile before switching.

**Predict.** Shop A has an accepted import still running on the service route. What could happen if the original route accepts new work for Shop A now?

**Edit.** Add `route_for(shop_id, migrated_shop)` and `rollback(migrated_shop, unsettled_shops)` to a copy of [the service example](../examples/service_contract.py). Give Shop A the service route and Shop B the original route. Keep the service authoritative while Shop A has unsettled work. In a real cutover, stop accepting new Shop A submissions, settle accepted work, then reconcile coverage and totals before reopening submissions on the destination route.

**Check.** Assert Shop A uses the service while Shop B stays on the original route. Rollback with Shop A unsettled must leave its route unchanged. Rollback with only Shop B unsettled must restore Shop A to the original route. Compare Shop A's report through both interfaces and confirm one order and 25 units before switching.

[Solution and check command](../solutions/03-migration.md)
