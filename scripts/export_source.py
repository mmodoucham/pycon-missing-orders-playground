"""Export the exact Python source and event source map for the browser lab."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def export(output: Path, release_id: str) -> int:
    files = []
    for path in sorted((ROOT / "src/smallteams").rglob("*.py")):
        raw = path.read_bytes()
        files.append({
            "path": path.relative_to(ROOT).as_posix(),
            "sha256": hashlib.sha256(raw).hexdigest(),
            "content": raw.decode("utf-8"),
        })
    manifest = {"schema_version": 1, "release_id": release_id, "files": files}
    output.mkdir(parents=True, exist_ok=True)
    (output / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    shutil.copyfile(ROOT / "scenarios/source-map.json", output / "source-map.json")
    return len(files)


def identify_release() -> str:
    git = shutil.which("git")
    if git is not None:
        checkout = subprocess.run(
            [git, "rev-parse", "--show-toplevel"], cwd=ROOT, capture_output=True, text=True,
        )
        if checkout.returncode == 0 and Path(checkout.stdout.strip()).resolve() == ROOT:
            return subprocess.check_output(
                [git, "rev-parse", "HEAD"], cwd=ROOT, text=True,
            ).strip()

    metadata_path = ROOT / "RELEASE.json"
    if metadata_path.is_file():
        metadata = json.loads(metadata_path.read_bytes())
        if (
            isinstance(metadata, dict)
            and type(metadata.get("schema_version")) is int
            and metadata["schema_version"] == 1
            and isinstance(release_id := metadata.get("release_id"), str)
            and re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", release_id)
        ):
            return release_id
        raise ValueError("Invalid RELEASE.json metadata.")

    raise ValueError("Set LAB_RELEASE_ID or use a Git checkout or release archive.")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "web/public/source")
    parser.add_argument("--release-id", default=os.environ.get("LAB_RELEASE_ID"))
    arguments = parser.parse_args()
    try:
        release_id = arguments.release_id or identify_release()
        count = export(arguments.output, release_id)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.exit(1, f"{error}\n")
    print(f"Exported {count} Python source files for {release_id}.")


if __name__ == "__main__":
    main()
