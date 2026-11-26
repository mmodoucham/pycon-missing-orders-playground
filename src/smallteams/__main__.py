"""Command-line entry point for the deterministic synthetic scenarios."""

from argparse import ArgumentParser
import json

from .contracts import SCENARIO_IDS
from .engine import run_json


def main() -> None:
    parser = ArgumentParser(prog="python -m smallteams")
    commands = parser.add_subparsers(dest="command", required=True)
    run_parser = commands.add_parser("run", help="run a synthetic simulation")
    run_parser.add_argument("scenario_id", choices=SCENARIO_IDS)
    run_parser.add_argument("--policy")
    run_parser.add_argument("--chunk-days", type=int)
    run_parser.add_argument("--concurrency", type=int)
    run_parser.add_argument("--memory-budget", type=int)
    run_parser.add_argument("--topology")
    run_parser.add_argument("--fixture")
    run_parser.add_argument("--json", action="store_true", dest="emit_json")
    args = parser.parse_args()
    config = {
        key: value for key, value in vars(args).items()
        if key not in ("command", "emit_json") and value is not None
    }
    try:
        encoded = run_json(json.dumps(config))
    except ValueError as error:
        parser.error(str(error))
    if args.emit_json:
        print(encoded)
        return

    result = json.loads(encoded)
    title = "Illustrative recovery" if args.scenario_id == "recovery" else args.scenario_id
    print(f"{title} simulation (synthetic data)")
    for event in result["events"]:
        print(f'{event["tick"]:>3} {event["component"]}: {event["explanation"]}')
    report = result["report"]
    coverage = result["coverage"]
    resources = result["resources"]
    print(f'Report total {report["total"]} across {report["order_count"]} logical orders.')
    print(f'Coverage {len(coverage["checked"])}/{len(coverage["expected"])} days.')
    print(f'Peak memory {resources["memory_peak"]} modeled units.')
    print(f'Outcome {result["outcome"]}.')
    if result["reason"]:
        print(result["reason"])


if __name__ == "__main__":
    main()
