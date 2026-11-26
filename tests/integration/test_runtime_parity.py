"""Compare the same synthetic Python fixture across both environments."""

import json
import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[2]
FIXTURE = ROOT / "tests" / "fixtures" / "runtime_parity.py"


def test_browser_python_matches_cpython(tmp_path):
    local = subprocess.check_output(
        [
            sys.executable,
            str(FIXTURE),
            "runtime-parity",
            '{"check_responsiveness":true}',
        ],
        text=True,
    )
    assert json.loads(local) == {"order_count": 1, "total": 25}

    result = tmp_path / "browser-result.json"
    browser = subprocess.run(
        ["npm", "--prefix", "web", "test", "--", "--grep", "runtime returns"],
        cwd=ROOT,
        env={**os.environ, "PARITY_RESULT_PATH": str(result)},
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    assert browser.returncode == 0, browser.stdout + browser.stderr
    assert result.read_text() == local.strip()
