# The Missing Orders Lab

*Microservices and Distributed Systems for Small Teams · PyCon Senegambia*

It is 9am. The report loads. Yesterday’s sales are missing. Follow a synthetic Shop A order through an import, then work out what went wrong and how to prove the report is complete.

**Open the playground.** Visit [marxlo.gm](https://marxlo.gm/) with no installation or login. During the talk, wait for the presenter’s invitation, then follow the chapter and control names. You run your own experiments; browsers are not synchronized.

**Choose your language.** Select English or Français in the welcome guide or the header. The lab remembers the choice on this device; changing it keeps the current experiment. Python code and exported run files are identical in both languages. The recorded walkthrough is also available in both languages.

**Start fresh.** Use **Start fresh / Tout recommencer** in the footer to clear the lab’s saved settings, language, guide completion and current experiment, then reopen chapter 1 and the welcome guide. **Reset chapter / Réinitialiser le chapitre** resets only the current chapter. Starting fresh keeps downloaded offline assets and does not clear other sites’ storage.

**Read the Python.** Open the code panel to follow the highlighted line during playback. When playback stops, scroll vertically or horizontally to read the full file. Use **Expand code / Agrandir le code** for a larger view, then close it or press Escape to return. The footer’s GitHub link opens the repository in a new tab.

**Explore the code after the talk.** Clone this repository for the Python experiments, exercises, solutions and actual local process lab:

```bash
git clone https://github.com/mmodoucham/pycon-missing-orders-playground.git
cd pycon-missing-orders-playground
```

**Run locally.** Start at the root of this standalone checkout. With Python 3.12 and uv installed, run the same two retry experiments used on stage.

```bash
uv sync --locked
uv run --locked python -m smallteams run retry --policy naive
uv run --locked python -m smallteams run retry --policy safe
```

The naive report adds the same 25-unit order twice, reaching **50**. The safe report rebuilds from the one logical order and totals **25**.

- [15-minute quickstart and 60–90-minute exploration](docs/quickstart.md)
- [Architecture and code map](docs/architecture.md)
- [Troubleshooting and reset](docs/troubleshooting.md)
- [Actual local processes and crash recovery](docs/process-lab.md)

The browser and CLI use the same deterministic Python simulation. All orders and dates are synthetic, and resource limits and process boundaries are modeled. The runnable examples illustrate the architecture in one Python process. The separate actual-process lab uses loopback HTTP and SQLite to make the worker and service boundaries observable.

[MIT License](LICENSE) for original lab code. Bundled dependencies retain their own licenses.
