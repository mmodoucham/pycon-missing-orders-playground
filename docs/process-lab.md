# Actual local processes

Run these commands from the lab root after `uv sync --locked`. They use Python standard-library HTTP servers on loopback, SQLite, and synthetic November 2026 fixtures. The processes, database commits, HTTP calls, and worker exit are real. Memory exhaustion remains modeled.

| Mode | Processes | Database ownership |
| --- | --- | --- |
| `monolith` | One report and import HTTP process on 18080. A synchronous import holds the listener while it does its work. | `.lab/monolith.sqlite3` |
| `worker` | A report and import HTTP process on 18080 and a separate queue worker. | They share `.lab/worker.sqlite3`. |
| `service` | A report process on 18080 and an ingestion process on 18081 with a queue runner. | Ingestion owns `.lab/ingestion.sqlite3`. Report owns `.lab/report.sqlite3` and reads results through HTTP. |

## Start and manage the lab

The examples below use Bash and curl. Use a common `--state-dir` pointing to a dedicated directory to isolate an exercise, and use `--report-port` and `--ingestion-port` on startup to override the defaults. Update the curl URLs to match. The process integration tests have been run on macOS. Linux and Windows have yet to be verified.

```bash
uv run --locked python -m smallteams.process_lab run --mode service
uv run --locked python -m smallteams.process_lab status
```

`run` returns after its components are ready. `status` lists their PIDs and whether they are running. Running the same mode again starts components that have stopped and keeps the live ones. To change a running worker’s `--lease-seconds` or `--crash-after-write`, use `stop --component worker` and repeat `run` with the desired flags. In service mode, use `stop --component ingestion` to change its lease. The report process can continue serving during either restart. Stop a mode before switching modes or ports. A port conflict reports the port and leaves its owner running.

Use `stop` for all components or `stop --component ingestion` for one. The launcher records a unique start identity with each PID. Components only accept shutdown requests addressed to their own recorded start, and the CLI waits for the process to release its lock. `reset` requires all components stopped and deletes the lab databases, logs and runtime records under the state directory.

## Import and read through the service boundary

Send an import to ingestion, then watch the report process fetch the result. The first request returns HTTP 202 and a job ID. Copy that ID into the job lookup. A repeat with the same key and payload returns the original job. A different payload with the same key returns HTTP 409.

```bash
curl -sS http://127.0.0.1:18081/v1/imports \
  -H 'Content-Type: application/json' \
  -d '{"schema_version":1,"shop_id":"shop-a","start_date":"2026-11-01","end_date":"2026-11-04","request_key":"service-demo"}'

JOB_ID=replace_with_the_returned_id
curl -sS "http://127.0.0.1:18081/v1/imports/$JOB_ID"
curl -sS 'http://127.0.0.1:18080/v1/report?shop_id=shop-a'
```

Once the job is complete, the report shows totals 25, 30, 45, and 0 for the first four days. The report lists 4 November as checked and the remaining 26 dates as missing. Shop B has no fixture orders, so every successfully checked date for Shop B has total 0.

Stop ingestion while the report is open. The report process uses a one-second upstream deadline and serves its persisted snapshot with `freshness: stale` and `upstream: unavailable`. If this shop has no snapshot, the response is HTTP 503 with `freshness: unavailable` and null totals and coverage. Restart ingestion and repeat the report request to see `freshness: fresh`. The report PID stays the same.

```bash
uv run --locked python -m smallteams.process_lab stop --component ingestion
curl -sS 'http://127.0.0.1:18080/v1/report?shop_id=shop-a'
uv run --locked python -m smallteams.process_lab run --mode service
curl -sS 'http://127.0.0.1:18080/v1/report?shop_id=shop-a'
uv run --locked python -m smallteams.process_lab stop
```

To start the service components independently, run `serve-ingestion` and `serve-report` in separate terminals. Both default to service mode and stay in the foreground. Use `serve-worker` with `serve-report --mode worker` for the shared-database mode. In worker and monolith modes, submit imports and look up jobs on the report port.

## Crash after commit, then replay

Start with an empty worker database. The reset clears data from earlier exercises under this state directory.

```bash
uv run --locked python -m smallteams.process_lab stop
uv run --locked python -m smallteams.process_lab reset
uv run --locked python -m smallteams.process_lab run --mode worker --crash-after-write

curl -sS http://127.0.0.1:18080/v1/imports \
  -H 'Content-Type: application/json' \
  -d '{"schema_version":1,"shop_id":"shop-a","start_date":"2026-11-01","end_date":"2026-11-01","request_key":"crash-demo"}'
```

Copy the returned ID into the variable below.

```bash
JOB_ID=replace_with_the_crash_job_id
```

Use `status` to wait for the worker to show `running: false`. Its log in `.lab/worker.log` records the commit and the exit before acknowledgement. The report already shows one order worth 25. The job shows its date checked and stays `running` with one attempt until acknowledgement.

Restart worker mode and repeat the job lookup on port 18080. After the two-second lease expires, a new claim gets a fresh token. The old claim can no longer acknowledge the job. The crash marker persists in SQLite, so the crash flag can stay set for the exercise restart.

```bash
uv run --locked python -m smallteams.process_lab run --mode worker --crash-after-write
curl -sS "http://127.0.0.1:18080/v1/imports/$JOB_ID"
curl -sS 'http://127.0.0.1:18080/v1/report?shop_id=shop-a'
uv run --locked python -m smallteams.process_lab stop
```

Look for `status: complete`, two attempts, and one order worth 25. The replay uses the same latest-version order rule and rebuilds totals from the stored orders.

## Version 1 HTTP contract

| Request | Body or query | Result |
| --- | --- | --- |
| `POST /v1/imports` | JSON object with `schema_version: 1`, `shop_id`, `start_date`, `end_date`, and `request_key` | `id` and current `status`. HTTP 202 for a newly queued job, 200 for a synchronous result or repeat. |
| `GET /v1/imports/{id}` | 32-character job ID | `status`, `attempts`, and coverage for the requested dates. |
| `GET /v1/report?shop_id=shop-a` | One shop ID | `order_count`, dated `totals`, `coverage`, `freshness`, `upstream`, and `memory`. |

Every JSON response includes `schema_version: 1`. Shops are `shop-a` or `shop-b`. The inclusive date range must fall within 1–30 November 2026. Use up to 128 ASCII letters, digits, dots, hyphens or underscores for the request key. Imports require `application/json` and a body of at most 64 KiB. The listeners accept loopback Hosts and matching browser Origins. Keep the lab on loopback when running the exercises.
