"""Keep subprocess coverage configured when a test launches Python elsewhere."""

import os
from pathlib import Path
import shlex
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]


def test_ci_coverage_combines_children_outside_the_checkout(tmp_path: Path) -> None:
    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
    command = next(
        line.strip().removeprefix("- run: ")
        for line in workflow.splitlines()
        if line.strip().startswith("- run: uv run --locked pytest ")
    )
    arguments = shlex.split(command.replace("${{ github.workspace }}", str(ROOT)))[4:]
    child_directory = tmp_path / "child"
    child_directory.mkdir()
    probe = tmp_path / "test_child.py"
    probe.write_text(
        "import subprocess, sys\n"
        "from smallteams.reporting import rebuild_totals\n"
        "def test_child():\n"
        "    rebuild_totals(())\n"
        f"    subprocess.run([sys.executable, '-c', "
        "'from smallteams.reporting import rebuild_totals; rebuild_totals(())'], "
        f"cwd={str(child_directory)!r}, check=True)\n",
        encoding="utf-8",
    )
    # Isolate this probe from any outer pytest-cov session. Its own pytest invocation
    # must propagate the workflow's coverage settings to the child process.
    environment = {
        key: value for key, value in os.environ.items()
        if not key.startswith("COV_CORE_") and key != "COVERAGE_PROCESS_START"
    }
    environment.update({
        "COVERAGE_FILE": str(tmp_path / ".coverage"),
        "PYTHONPATH": str(ROOT / "src"),
    })
    result = subprocess.run(
        [sys.executable, "-m", "pytest", *arguments, str(probe), "--cov-fail-under=0", "-q"],
        cwd=ROOT, env=environment, capture_output=True, text=True, timeout=30,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "1 passed" in result.stdout
