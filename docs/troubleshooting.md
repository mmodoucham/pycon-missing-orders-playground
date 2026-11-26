# Troubleshooting

## Python

- **`No module named smallteams`.** Run from the standalone lab checkout. Run `uv sync --locked`, then start the command with `uv run --locked`. If you use a raw venv, activate it and set `PYTHONPATH=src` as shown in the [pip setup](quickstart.md#use-python-and-pip-without-uv).
- **Wrong Python version.** Check `uv run --locked python --version` or `python --version` in your venv. The local baseline is Python 3.12.
- **The dependency lock needs updating.** Match the checkout to the release shown by the browser and retry `uv sync --locked`. For a pip environment use the requirements file from that same checkout.
- **Unexpected totals.** Use `--policy naive` for the 50-unit result and `--policy safe` for 25. Each command starts a fresh simulation. During exploration, check the scenario and input flags before comparing numbers.
- **The process launcher is missing.** Run commands from the cloned repository root after `uv sync --locked`. Use `uv run --locked python -m smallteams.process_lab --help` and follow the [local process lab guide](process-lab.md).

## Browser

- **Waiting for the runtime.** Let the first load finish. Use **Retry** if loading fails, or select **Read the walkthrough** for the recorded walkthrough.
- **Python code fails to load.** The code panel shows a source-loading error and **Reload source / Recharger le code source** when a request fails. In local development, if a pull, commit or build regenerated source assets while Vite was already running, stop and restart `npm run dev` from `web`, then reload the page. The running server embeds source checksums at startup; refreshing only the page cannot update stale server checksums. Keep integrity checks enabled so code and simulation stay on the same release.
- **Blank when opened directly.** Serve the web build over HTTP from `web/dist` using the [local setup](quickstart.md#local-browser-playground). The worker needs fetchable same-origin assets.
- **A chapter is partway through.** Use **Reset chapter** to clear the run before making a new prediction. A new tab starts its own run.
- **Offline.** For a fresh load, use the online site or a previously built local copy. During a talk, the presenter can step through the recorded result if the browser runtime fails.
- **The import exceeded the budget.** Try a shorter chunk or fewer overlapping fetches. The units represent modeled records in the buffer. A single oversized day may still exceed the budget.

## What the report tells you

A partial total means the report contains only orders processed so far. Check which dates were successfully visited. A complete day can have zero source orders. Inspect the event trace to distinguish a skipped day, a failed attempt and a successfully checked empty day.
