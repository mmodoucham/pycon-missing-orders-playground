import json
import subprocess
import sys

import pytest

from smallteams.engine import advance_json, run_json, start_json


def cli(*args):
    return subprocess.run(
        [sys.executable, "-m", "smallteams", "run", *args],
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )


@pytest.mark.parametrize("scenario", ["report", "boundaries", "memory", "coverage", "retry", "recovery"])
def test_cli_and_worker_batch_export_match_the_engine_trace(scenario):
    config_json = json.dumps({"scenario_id": scenario})
    result = cli(scenario, "--json")
    assert result.returncode == 0, result.stderr
    expected = json.loads(run_json(config_json))
    assert json.loads(result.stdout) == expected
    assert json.loads(cli(scenario, "--json").stdout) == expected

    snapshot = json.loads(start_json(config_json))
    assert snapshot["outcome"] == "running"
    assert snapshot["events"] == []
    events = []
    while snapshot["outcome"] == "running":
        snapshot = json.loads(advance_json(2))
        assert len(snapshot["events"]) <= 2
        events.extend(snapshot["events"])
    snapshot["events"] = events
    assert snapshot == expected


def test_cli_applies_bounded_settings():
    result = cli("memory", "--fixture", "memory-concurrent", "--chunk-days", "1", "--concurrency", "2", "--memory-budget", "20", "--topology", "service", "--json")
    assert result.returncode == 0, result.stderr
    payload = json.loads(result.stdout)
    assert payload["report"]["order_count"] == 600
    assert payload["resources"]["memory_peak"] == 20


def test_human_output_labels_simulation_and_recovery():
    result = cli("recovery")
    assert result.returncode == 0
    assert "simulation" in result.stdout.lower()
    assert "illustrative recovery" in result.stdout.lower()
    assert "100" in result.stdout


def test_invalid_cli_input_returns_field_error():
    result = cli("memory", "--concurrency", "0")
    assert result.returncode == 2
    assert "concurrency" in result.stderr


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("[]", "object"),
        ("{", "JSON"),
        ('{"scenario_id":"retry","schema_version":2}', "schema_version"),
        ('{"scenario_id":"retry","schema_version":true}', "schema_version"),
        ('{"scenario_id":"retry","concurrency":true}', "concurrency"),
        ('{"scenario_id":"retry","chunk_days":"2"}', "chunk_days"),
        ('{"scenario_id":"retry","typo":0}', "typo"),
    ],
)
def test_wire_rejects_invalid_json_schema(text, message):
    with pytest.raises(ValueError, match=message):
        run_json(text)


def test_catalog_and_source_map_match_the_engine():
    import ast
    from pathlib import Path

    root = Path(__file__).resolve().parents[2]
    catalog = json.loads((root / "scenarios" / "catalog.json").read_text())
    source_map = json.loads((root / "scenarios" / "source-map.json").read_text())
    assert catalog["schema_version"] == source_map["schema_version"] == 1

    observed = set()
    for scenario in catalog["scenarios"]:
        assert scenario["config"]["scenario_id"] == scenario["id"]
        variants = [scenario["config"], *(preset["config"] for preset in scenario["presets"])]
        for config in variants:
            output = json.loads(run_json(json.dumps(config)))
            assert output["outcome"] in ("complete", "failed")
            observed.update(event["kind"] for event in output["events"])

    assert observed <= source_map["events"].keys()
    for reference in source_map["events"].values():
        path = root / reference["path"]
        definitions = ast.parse(path.read_text()).body
        assert any(
            isinstance(node, ast.FunctionDef) and node.name == reference["function"]
            for node in definitions
        ), reference
