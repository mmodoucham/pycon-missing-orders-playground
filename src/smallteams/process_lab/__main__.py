"""Command line entrypoints for the standalone process lab."""

import argparse
import json
import math
import os
from pathlib import Path
import sys

from . import supervisor


def port(value: str) -> int:
    result = int(value)
    if not 1024 <= result <= 65535:
        raise argparse.ArgumentTypeError("use a port from 1024 through 65535")
    return result


def lease(value: str) -> float:
    result = float(value)
    if not math.isfinite(result) or not 0.1 <= result <= 300:
        raise argparse.ArgumentTypeError("use a lease from 0.1 through 300 seconds")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Actual local processes and HTTP. Memory exhaustion is modeled.")
    commands = parser.add_subparsers(dest="command", required=True)
    defaults = {"serve-report": "service", "serve-ingestion": "service", "serve-worker": "worker"}
    for name in ("run", *defaults, "status", "stop", "reset"):
        command = commands.add_parser(name)
        command.add_argument("--state-dir", type=Path, default=Path(".lab"))
        command.add_argument("--report-port", type=port, default=18080)
        command.add_argument("--ingestion-port", type=port, default=18081)
        if name == "run" or name in defaults:
            command.add_argument("--mode", choices=supervisor.MODE_ROLES, default=defaults.get(name), required=name == "run")
            command.add_argument("--lease-seconds", type=lease, default=2.0)
            command.add_argument("--crash-after-write", action="store_true")
        if name == "stop":
            command.add_argument("--component", choices=supervisor.ROLES)
    args = parser.parse_args()
    root = args.state_dir.absolute()
    try:
        if args.command == "status":
            print(json.dumps(supervisor.status(root), indent=2))
        elif args.command == "stop":
            supervisor.stop(root, (args.component,) if args.component else supervisor.ROLES)
        elif args.command == "reset":
            supervisor.reset(root)
        else:
            if args.report_port == args.ingestion_port and args.mode == "service":
                parser.error("Report and ingestion must use different ports")
            if args.crash_after_write and args.mode != "worker":
                parser.error("--crash-after-write is available in worker mode")
            config = supervisor.Config(
                root, args.mode, args.report_port, args.ingestion_port, args.lease_seconds, args.crash_after_write,
            )
            if args.command == "run":
                supervisor.run(config)
                print(json.dumps(supervisor.status(root), indent=2))
            else:
                role = args.command.removeprefix("serve-")
                if role not in supervisor.MODE_ROLES[args.mode]:
                    parser.error(f"{role} is not part of {args.mode} mode")
                supervisor.serve(config, role, os.environ.pop("SMALLTEAMS_LAB_START_ID", None))
    except (OSError, RuntimeError) as error:
        print(error, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
