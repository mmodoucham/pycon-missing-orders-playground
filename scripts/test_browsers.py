"""Run Playwright, with isolated macOS application data for the pinned Firefox."""

import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


def main() -> int:
    # npm adds the project's node_modules/.bin to PATH for package scripts.
    command = ["playwright.cmd" if os.name == "nt" else "playwright", "test", *sys.argv[1:]]
    if sys.platform != "darwin" or "firefox" not in os.environ.get("LAB_TEST_BROWSERS", "chromium").split(","):
        return subprocess.call(command)
    with TemporaryDirectory(prefix="missing-orders-firefox-") as data:
        (Path(data) / "Library/Application Support").mkdir(parents=True)
        try:
            return subprocess.call(command, env={**os.environ, "CFFIXED_USER_HOME": data})
        finally:
            # macOS adds deny-delete ACLs to standard folders in this temporary home.
            # Physical traversal keeps symlinks from reaching outside the test directory.
            subprocess.run(["/bin/chmod", "-R", "-P", "-N", data], check=True)


if __name__ == "__main__":
    raise SystemExit(main())
