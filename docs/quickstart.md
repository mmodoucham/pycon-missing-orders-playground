# Quickstart

The experiments use synthetic orders and integer monetary units. You can complete the Python path with Python 3.12 and uv. Node is needed only for the web build. Run commands from the standalone lab checkout.

## 15 minutes

**0–3 minutes.** Verify `python3.12 --version` and `uv --version`, then install the locked environment.

```bash
uv sync --locked
```

**3–8 minutes.** Order 101 is worth 25 units. Predict the report after a successful write followed by a lost acknowledgement and another delivery. Run both policies.

```bash
uv run --locked python -m smallteams run retry --policy naive
uv run --locked python -m smallteams run retry --policy safe
```

Look for the report totals **50** and **25**. Follow the versioned write in [persistence.py](../src/smallteams/persistence.py) and the recomputation in [reporting.py](../src/smallteams/reporting.py).

**8–12 minutes.** Run the missing-day scenario and find the date that gets replayed.

```bash
uv run --locked python -m smallteams run coverage
```

The report starts at 70 with 2/3 dates checked. After the successful check of 2 November, it ends at **100** with **3/3** dates checked.

**12–15 minutes.** Try the two versions of the inline import. Find the point where the import hands orders to the report. Explain why the boundary changes the code structure while both commands still produce one order and 25 units.

```bash
uv run --locked python -m examples.monolith
uv run --locked python -m examples.modular
```

## 60–90 minutes

| Time | Work |
| --- | --- |
| 15 minutes | Complete the quick path above. |
| 15–25 minutes | Isolate report reads in [01 · Boundary](../exercises/01-boundary.md), then queue a modeled import in [02 · Background work](../exercises/02-background-work.md). |
| 10–15 minutes | Choose a migration route and rollback condition in [03 · Migration](../exercises/03-migration.md). |
| 10–15 minutes | Compare whole-window, day-chunk and overlapping buffers in [04 · Bounded work](../exercises/04-bounded-work.md). |
| 10–20 minutes | Replay [05 · Repetition](../exercises/05-repetition.md), check empty days in [06 · Coverage](../exercises/06-coverage.md), then move an order across dates in [07 · Versions](../exercises/07-versions.md). |

Each exercise has a prediction, an editing prompt, a passing check and a separate runnable solution. Save exploratory edits in scratch files. The published checks run the completed reference behaviors.

Finish by reading the replay, rebuild, reconciliation and next scheduled import events. The illustrative recovery ends at 100 with complete coverage.

```bash
uv run --locked python -m smallteams run recovery
```

## Use Python and pip without uv

Create and activate a venv from the lab root. The Python core needs only the standard library. Set `PYTHONPATH` so Python can load the checkout directly.

### macOS and Linux

```bash
python3.12 -m venv .venv
source .venv/bin/activate
export PYTHONPATH=src
python -m smallteams run retry --policy safe
```

### Windows PowerShell

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
$env:PYTHONPATH = "src"
python -m smallteams run retry --policy safe
```

With the environment active and `PYTHONPATH` set, use `python` in place of `uv run --locked python` in the exercises. To run the development checks, install [requirements-dev.txt](../requirements-dev.txt), which is exported from the lockfile with hashes.

```bash
python -m pip install --require-hashes -r requirements-dev.txt
python -m pytest tests/integration/test_learning_paths.py
```

## Actual-process lab

Start a report process and an ingestion process with the standard-library HTTP and SQLite lab.

```bash
uv run --locked python -m smallteams.process_lab run --mode service
uv run --locked python -m smallteams.process_lab status
```

Follow the [local process exercises](process-lab.md) to submit a synthetic import, stop and restart ingestion, and replay a job after a real worker crash. Use `uv run --locked python -m smallteams.process_lab stop` when finished.

## Verify setup in clean clones

On macOS or Linux, maintainers can run both installation paths in temporary clones of the current commit. This check requires Git, Bash, Python 3.12, uv and package-index access.

```bash
python3.12 scripts/smoke_learning_setup.py
```

## Local browser playground

Install Python 3.12 and Node 24, then run these commands from the repository root:

```bash
npm --prefix web ci
npm --prefix web run build
npm --prefix web run preview -- --host 127.0.0.1
```

Open the loopback URL printed by Vite. For development, use `npm --prefix web run dev` instead. The first build prepares the bundled Python runtime and recorded walkthroughs; internet access is needed to install dependencies. The browser and CLI use the same Python core.
