# Architecture

The lab follows synthetic orders from a source through an import to a sales report.

```mermaid
flowchart LR
    Browser[Browser controls] --> Worker[Web Worker with Pyodide]
    Worker --> Core[Shared Python simulation]
    CLI[CPython CLI] --> Core
    Core --> Report[Report and coverage]
    Core --> Trace[Ordered event trace]
```

The Python core owns order identity, versioning, integer totals and coverage. A fixed fixture and virtual scheduler let the browser and CLI produce the same results. The browser sends bounded batches to its worker during continuous playback. Step does one transition. Reset starts a fresh chapter state.

## Follow an order through the code

| File | What to look for |
| --- | --- |
| [fixtures.py](../src/smallteams/fixtures.py) | Fixed November 2026 orders, including order 101 for 25 units. |
| [contracts.py](../src/smallteams/contracts.py) | An order carries a shop, source ID, source version, report date and amount. |
| [persistence.py](../src/smallteams/persistence.py) | Safe writes apply the latest version for each shop and source ID. The naive policy adds every delivery. |
| [reporting.py](../src/smallteams/reporting.py) | Daily totals are recomputed from current stored orders. |
| [coverage.py](../src/smallteams/coverage.py) | A date counts as checked after a successful source read, even when the source returns zero rows. |
| [scheduler.py](../src/smallteams/scheduler.py) and [importer.py](../src/smallteams/importer.py) | Modeled buffers and platform permits. One import makes progress in day chunks and releases its permit between chunks. |
| [topology.py](../src/smallteams/topology.py) | Application, module, worker and service boundaries. |
| [recovery.py](../src/smallteams/recovery.py) | Illustrative recovery through replay, rebuild, reconciliation and the next scheduled import. |

## What a boundary changes

| Example | Change participants can observe |
| --- | --- |
| [Monolith](../examples/monolith.py) | The import and report run inline in one application. |
| [Modular application](../examples/modular.py) | Import and report have separate code interfaces. Both still run inline. |
| [Worker model](../examples/worker.py) | Acceptance and completion happen at separate execution steps. Reporting can read between those steps. |
| [Service contract model](../examples/service_contract.py) | A versioned response defines what the report can receive from an ingestion service with its own deployment and data ownership. The example passes JSON within one Python process. |

The import choices affect resource use independently of the boundary. A 30-day buffer needs 300 modeled units against a budget of 100. A day at a time needs 10. Two overlapping daily buffers share the budget and reach 20. A busy day with 150 orders can still exceed the same budget.

The browser runs in memory and simulation state starts over on a new run or reset. The planned process lab will demonstrate real subprocesses, loopback HTTP and SQLite writes. The memory budget remains modeled there.
