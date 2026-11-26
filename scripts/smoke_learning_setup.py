"""Run the documented uv and pip setup in temporary Git clones on macOS or Linux."""

import argparse
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
LEARNING_TESTS = "tests/integration/test_learning_paths.py"


def bash_block(path: Path, first_line: str) -> str:
    blocks = re.findall(
        r"^```bash\n(.*?)\n```$",
        path.read_text(encoding="utf-8"),
        re.MULTILINE | re.DOTALL,
    )
    matches = [block for block in blocks if block.splitlines()[0] == first_line]
    if len(matches) != 1:
        raise ValueError(f"{path.name} needs one Bash block starting with {first_line!r}")
    return matches[0]


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__,
        epilog="Requires Git, Bash, Python 3.12, uv and access to the package index.",
    )
    parser.parse_args()

    env = os.environ.copy()
    for variable in ("VIRTUAL_ENV", "PYTHONHOME", "PYTHONPATH", "UV_PROJECT_ENVIRONMENT"):
        env.pop(variable, None)

    with TemporaryDirectory(prefix="missing-orders-learning-") as directory:
        for installer in ("uv", "pip"):
            checkout = Path(directory) / installer
            print(f"Checking documented {installer} setup", flush=True)
            subprocess.run(
                ["git", "clone", "--quiet", "--no-local", "--", str(ROOT), str(checkout)],
                check=True, env=env,
            )
            quickstart = checkout / "docs" / "quickstart.md"
            if installer == "uv":
                commands = [
                    bash_block(checkout / "README.md", "uv sync --locked"),
                    f"uv run --locked python -m pytest {LEARNING_TESTS}",
                ]
            else:
                commands = [
                    bash_block(quickstart, "python3.12 -m venv .venv"),
                    bash_block(quickstart, "python -m pip install --require-hashes -r requirements-dev.txt"),
                ]
            subprocess.run(
                ["bash", "-ec", "\n".join(commands)], cwd=checkout, check=True, env=env,
            )


if __name__ == "__main__":
    main()
