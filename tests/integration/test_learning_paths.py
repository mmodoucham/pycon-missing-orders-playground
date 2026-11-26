"""Smoke checks for the commands and source references shipped to participants."""

import ast
import hashlib
import json
import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]
QUICKSTART = ROOT / "docs" / "quickstart.md"
PROCESS_ENTRYPOINT = ("-m", "smallteams.process_lab")
SIMULATION_ENTRYPOINTS = {
    ("-m", "smallteams"),
    ("-m", "examples.monolith"),
    ("-m", "examples.modular"),
}

EXAMPLES = (
    ("monolith", {"total": 25, "order_count": 1, "execution": "inline"}),
    ("modular", {"total": 25, "order_count": 1, "execution": "inline"}),
    ("worker", {"before_work": 0, "after_work": 25, "phase": "complete"}),
    ("service_contract", {"schema_version": 1, "total": 25, "order_count": 1}),
)

SOLUTIONS = (
    ("01-boundary", "exercise_01_boundary", {"shop_a": 25, "shop_b": 40}),
    ("02-background-work", "exercise_02_background_work", {
        "empty": 0, "queued": 1, "complete": 25,
        "pending_after_work": 0, "empty_step_unchanged": True,
    }),
    ("03-migration", "exercise_03_migration", {
        "migrated_a": "service", "unmigrated_b": "monolith", "rollback_a": "monolith",
        "busy_rollback_blocked": True, "source_matches_destination": True,
    }),
    ("04-bounded-work", "exercise_04_bounded_work", {
        "whole_window": 300, "one_day": 10, "two_active": 20, "busy_day": 150, "budget": 100,
    }),
    ("05-repetition", "exercise_05_repetition", {
        "naive": 50, "safe": 25, "logical_orders": 1, "safe_after_third": 25,
        "logical_orders_after_third": 1,
    }),
    ("06-coverage", "exercise_06_coverage", {
        "partial": 70, "partial_coverage": [2, 3], "repaired": 100, "repaired_coverage": [3, 3],
        "empty_complete": True, "unchecked_complete": False,
    }),
    ("07-versions", "exercise_07_versions", {
        "before": {"2026-11-01": 25}, "after": {"2026-11-02": 35},
        "after_stale": {"2026-11-02": 35}, "same_version_conflict_rejected": True,
    }),
)


def run_python(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, *args], cwd=ROOT, capture_output=True, text=True, timeout=30,
    )


@pytest.mark.parametrize(("name", "expected"), EXAMPLES)
def test_examples_run_from_repository_root(name: str, expected: dict[str, object]) -> None:
    result = run_python("-m", f"examples.{name}")
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == expected


@pytest.mark.parametrize(("slug", "module", "expected"), SOLUTIONS)
def test_exercise_solution_runs_and_matches_guide(
    slug: str, module: str, expected: dict[str, object],
) -> None:
    exercise = ROOT / "exercises" / f"{slug}.md"
    solution = ROOT / "solutions" / f"{slug}.md"
    exercise_text = exercise.read_text(encoding="utf-8")
    solution_text = solution.read_text(encoding="utf-8")
    assert f"](../solutions/{slug}.md)" in exercise_text
    assert f"](../exercises/{slug}.md)" in solution_text
    assert f"python -m solutions.{module}" in solution_text

    references = re.findall(r"`([a-z_/]+\.py)::([a-z_]+)`", exercise_text)
    assert references, f"{exercise.name} needs at least one file and function reference"
    for filename, function in references:
        syntax = ast.parse((ROOT / filename).read_text(encoding="utf-8"))
        assert any(
            isinstance(node, ast.FunctionDef) and node.name == function for node in syntax.body
        ), f"{exercise.name} points to missing {filename}::{function}"

    result = run_python("-m", f"solutions.{module}")
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == expected


def documented_commands(path: Path) -> list[tuple[str, ...]]:
    prefix = "uv run --locked python "
    return [
        tuple(shlex.split(line.removeprefix(prefix)))
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.startswith(prefix)
    ]


def documented_process_commands(path: Path) -> list[tuple[str, ...]]:
    return [command[2:] for command in documented_commands(path) if command[:2] == PROCESS_ENTRYPOINT]


def run_documented_simulations(path: Path) -> dict[tuple[str, ...], str]:
    commands = [command for command in documented_commands(path) if command[:2] in SIMULATION_ENTRYPOINTS]
    assert commands, f"{path.name} should contain runnable Python simulation commands"
    observed: dict[tuple[str, ...], str] = {}
    for command in commands:
        result = run_python(*command)
        assert result.returncode == 0, result.stderr
        observed[command] = result.stdout
    return observed


def test_setup_command_blocks_are_complete() -> None:
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    quickstart = QUICKSTART.read_text(encoding="utf-8")
    assert re.findall(r"^```bash\n(.*?)\n```$", readme, re.MULTILINE | re.DOTALL) == [
        "\n".join((
            "git clone https://github.com/mmodoucham/pycon-missing-orders-playground.git",
            "cd pycon-missing-orders-playground",
        )),
        "\n".join((
            "uv sync --locked",
            "uv run --locked python -m smallteams run retry --policy naive",
            "uv run --locked python -m smallteams run retry --policy safe",
        )),
    ]
    assert set(documented_commands(ROOT / "README.md")) <= set(
        documented_commands(QUICKSTART)
    )
    assert {command[:2] for command in documented_commands(QUICKSTART)} == {*SIMULATION_ENTRYPOINTS, PROCESS_ENTRYPOINT}
    assert documented_process_commands(QUICKSTART) == [("run", "--mode", "service"), ("status",)]
    assert "`uv run --locked python -m smallteams.process_lab stop`" in quickstart
    assert "```bash\nuv sync --locked\n```" in quickstart
    assert "\n".join((
        "```bash", "python3.12 -m venv .venv", "source .venv/bin/activate",
        "export PYTHONPATH=src", "python -m smallteams run retry --policy safe", "```",
    )) in quickstart
    assert "\n".join((
        "```powershell", "py -3.12 -m venv .venv", r".\.venv\Scripts\Activate.ps1",
        '$env:PYTHONPATH = "src"', "python -m smallteams run retry --policy safe", "```",
    )) in quickstart
    assert "\n".join((
        "```bash", "python -m pip install --require-hashes -r requirements-dev.txt",
        "python -m pytest tests/integration/test_learning_paths.py", "```",
    )) in quickstart


def test_clean_clone_setup_smoke_is_an_opt_in_script() -> None:
    result = run_python("scripts/smoke_learning_setup.py", "--help")
    assert result.returncode == 0, result.stderr
    assert "temporary Git clones" in result.stdout


def test_simulation_smoke_never_dispatches_the_process_lab(monkeypatch: pytest.MonkeyPatch) -> None:
    def capture_command(*args: str) -> subprocess.CompletedProcess[str]:
        assert args[:2] != PROCESS_ENTRYPOINT, "Simulation smoke must not start a live lab at ROOT"
        return subprocess.CompletedProcess(args, 0, stdout="", stderr="")

    monkeypatch.setattr(sys.modules[__name__], "run_python", capture_command)
    observed = run_documented_simulations(QUICKSTART)
    assert list(observed) == [
        ("-m", "smallteams", "run", "retry", "--policy", "naive"),
        ("-m", "smallteams", "run", "retry", "--policy", "safe"),
        ("-m", "smallteams", "run", "coverage"),
        ("-m", "examples.monolith"),
        ("-m", "examples.modular"),
        ("-m", "smallteams", "run", "recovery"),
    ]


def test_quickstart_commands_run_and_show_retry_and_coverage_outcomes() -> None:
    observed = run_documented_simulations(QUICKSTART)
    for command, total, count, coverage in [
        (("retry", "--policy", "naive"), 50, 1, "1/1"),
        (("retry", "--policy", "safe"), 25, 1, "1/1"),
        (("coverage",), 100, 3, "3/3"),
        (("recovery",), 100, 3, "3/3"),
    ]:
        output = observed[("-m", "smallteams", "run", *command)]
        assert f"Report total {total} across {count} logical orders." in output
        assert f"Coverage {coverage} days." in output
        assert "Outcome complete." in output


def test_bounded_work_exercise_matches_the_scheduler() -> None:
    observed = run_documented_simulations(ROOT / "exercises" / "04-bounded-work.md")
    by_flag = {
        command[command.index("--fixture") + 1] if "--fixture" in command
        else command[command.index("--chunk-days") + 1]: output
        for command, output in observed.items()
    }
    assert "needs 300 units with a budget of 100" in by_flag["30"]
    assert "Outcome failed." in by_flag["30"]
    assert "Report total 300 across 300 logical orders." in by_flag["1"]
    assert "Peak memory 10 modeled units." in by_flag["1"]
    assert "Report total 600 across 600 logical orders." in by_flag["memory-concurrent"]
    assert "Peak memory 20 modeled units." in by_flag["memory-concurrent"]
    assert "needs 150 units with a budget of 100" in by_flag["busy-day"]
    assert "Outcome failed." in by_flag["busy-day"]


@pytest.mark.parametrize(
    ("stale", "release_url_tag", "expected_error"),
    [
        (False, None, None),
        (True, None, "does not match tagged source"),
        (False, "lab-v1", None),
        (False, "main", "Source URL does not resolve"),
    ],
)
def test_release_source_manifest_matches_git_tag(
    tmp_path: Path, stale: bool, release_url_tag: str | None, expected_error: str | None,
) -> None:
    def git(*args: str) -> None:
        subprocess.run(
            ["git", "-c", "core.autocrlf=false", *args], cwd=tmp_path, check=True, capture_output=True,
        )

    source = tmp_path / "src" / "smallteams" / "reporting.py"
    source.parent.mkdir(parents=True)
    tagged_content = "def total():\n    return 25\n"
    source.write_bytes(tagged_content.encode("utf-8"))
    git("init")
    git("add", ".")
    git("-c", "user.name=Test", "-c", "user.email=test@example.test", "commit", "-m", "fixture")
    git("tag", "lab-v1")
    source.write_bytes(b"def total():\n    return 50\n")

    content = source.read_bytes().decode("utf-8") if stale else tagged_content
    entry = {
        "path": "src/smallteams/reporting.py",
        "content": content,
        "sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
    }
    repository_url = "https://example.test/example/repository"
    url_args: list[str] = []
    if release_url_tag is not None:
        entry["url"] = f"{repository_url}/blob/{release_url_tag}/{entry['path']}"
        url_args = ["--repository-url", repository_url]
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({
        "schema_version": 1,
        "release_id": "lab-v1",
        "files": [entry],
    }), encoding="utf-8")

    result = run_python(
        "scripts/check_release_sources.py", "--repo-root", str(tmp_path),
        "--manifest", str(manifest), "--tag", "lab-v1", *url_args,
    )
    if expected_error:
        assert result.returncode == 1
        assert expected_error in result.stderr
    else:
        assert result.returncode == 0, result.stderr
