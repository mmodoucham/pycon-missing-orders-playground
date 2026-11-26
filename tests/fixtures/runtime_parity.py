"""One synthetic order shared by local CPython and Pyodide."""

import json
import sys
from time import monotonic


def run(scenario_id: str, config_json: str) -> str:
    if scenario_id != "runtime-parity":
        raise ValueError(f"Unknown scenario: {scenario_id}")

    config = json.loads(config_json)
    if config.get("check_responsiveness") is True:
        deadline = monotonic() + 1.5
        while monotonic() < deadline:
            pass

    return json.dumps({"order_count": 1, "total": 25}, separators=(",", ":"))


if __name__ == "__main__":
    print(run(*sys.argv[1:]))
