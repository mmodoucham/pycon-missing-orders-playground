"""Package reviewed source and an already-built static site for participants."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import tempfile
from typing import TypedDict
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from check_release_sources import check_commit_sources, git

ROOT = Path(__file__).resolve().parents[1]
PRIVATE_PARTS = frozenset({
    ".git", ".superpowers", ".venv", ".lab", "node_modules", "__pycache__",
    "private", "presenter", "presentation", "test-results", "playwright-report", ".pytest_cache",
})
ROOT_FILES = frozenset({
    "README.md", "LICENSE", "THIRD_PARTY_NOTICES.md", "pyproject.toml", "uv.lock",
    ".python-version", ".gitignore", "requirements-dev.txt",
})
AUDIENCE_DOCS = frozenset({
    "docs/architecture.md", "docs/process-lab.md", "docs/quickstart.md",
    "docs/runtime-compatibility.md", "docs/troubleshooting.md",
})
SOURCE_DIRS = frozenset({
    "src", "tests", "examples", "exercises", "solutions", "scenarios", "scripts", ".github",
})
WEB_SOURCE_FILES = frozenset({
    "index.html", "package.json", "package-lock.json", "playwright.config.ts",
    "tsconfig.json", "vite.config.ts",
})
SITE_INVENTORY = "site-manifest.json"
RUNTIME_MANIFEST = "runtime/manifest.json"
SOURCE_MANIFEST = "source/manifest.json"
REQUIRED_SITE_FILES = frozenset({"index.html", "recorded.html", "recorded-fr.html", RUNTIME_MANIFEST, SOURCE_MANIFEST})


class Asset(TypedDict):
    path: str
    sha256: str
    bytes: int


def is_public_path(name: str) -> bool:
    path = PurePosixPath(name)
    return (
        bool(path.parts)
        and path.as_posix() == name
        and not path.is_absolute()
        and ".." not in path.parts
        and not any(char in name for char in ("\\", ":", "\x00"))
        and not any(part in PRIVATE_PARTS or part.startswith(".env") for part in path.parts)
    )


def source_paths(tracked: list[str]) -> list[str]:
    """Export application code and learning material from the reviewed tree."""
    names: list[str] = []
    for name in tracked:
        if not is_public_path(name):
            continue
        parts = PurePosixPath(name).parts
        if (
            name in ROOT_FILES
            or parts[0] in SOURCE_DIRS
            or name in AUDIENCE_DOCS
            or (
                parts[0] == "web"
                and len(parts) >= 2
                and (parts[1] in ("src", "tests") or (len(parts) == 2 and parts[1] in WEB_SOURCE_FILES))
            )
        ):
            names.append(name)
    return sorted(names)


def public_path(root: Path, name: str) -> Path:
    if not is_public_path(name):
        raise ValueError(f"Path is not public: {name}")
    path = root
    for part in PurePosixPath(name).parts:
        path = path / part
        if path.is_symlink():
            raise ValueError(f"Symlinks are not supported in release bundles: {name}")
    return path


def read_public_files(root: Path, names: list[str]) -> dict[str, bytes]:
    if root.is_symlink():
        raise ValueError(f"Symlinks are not supported in release roots: {root}")
    files = {}
    for name in sorted(set(names)):
        path = public_path(root, name)
        if not path.is_file():
            raise ValueError(f"Expected a regular release file: {name}")
        files[name] = path.read_bytes()
    if not files:
        raise ValueError("Cannot package an empty release")
    return files


def write_archive(target: Path, files: dict[str, bytes]) -> None:
    with ZipFile(target, "w") as archive:
        for name, content in sorted(files.items()):
            info = ZipInfo(name)
            info.external_attr = 0o644 << 16
            archive.writestr(info, content, compress_type=ZIP_DEFLATED)


def archive_files(root: Path, names: list[str], target: Path) -> None:
    files = read_public_files(root, names)
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent) as temporary:
        staged = Path(temporary) / target.name
        write_archive(staged, files)
        staged.replace(target)


def parse_assets(manifest: dict, label: str) -> dict[str, Asset]:
    assets = manifest.get("assets")
    if not isinstance(assets, list) or not assets:
        raise ValueError(f"{label} must list assets")
    records: dict[str, Asset] = {}
    for item in assets:
        if not isinstance(item, dict):
            raise ValueError(f"{label} has an invalid asset record")
        name, sha256, size = item.get("path"), item.get("sha256"), item.get("bytes")
        if (
            not isinstance(name, str)
            or not is_public_path(name)
            or name in records
            or not isinstance(sha256, str)
            or re.fullmatch(r"[a-f0-9]{64}", sha256) is None
            or type(size) is not int
            or size < 0
        ):
            raise ValueError(f"{label} has an invalid or duplicate asset record for {name!r}")
        records[name] = {"path": name, "sha256": sha256, "bytes": size}
    return records


def read_manifest(data: bytes, schema_key: str, label: str) -> dict:
    manifest = json.loads(data)
    if (
        not isinstance(manifest, dict)
        or type(manifest.get(schema_key)) is not int
        or manifest[schema_key] != 1
    ):
        raise ValueError(f"Invalid {label} schema")
    return manifest


def site_paths(site: Path) -> set[str]:
    files: set[str] = set()
    pending = [site]
    while pending:
        for path in pending.pop().iterdir():
            name = path.relative_to(site).as_posix()
            if path.is_symlink():
                raise ValueError(f"Symlinks are not supported in release bundles: {name}")
            if not is_public_path(name):
                raise ValueError(f"Path is not public: {name}")
            if path.is_dir():
                pending.append(path)
            elif path.is_file():
                files.add(name)
            else:
                raise ValueError(f"Expected a regular release file: {name}")
    return files


def check_runtime_assets(manifest: bytes, site_assets: dict[str, Asset]) -> None:
    runtime = read_manifest(manifest, "schemaVersion", "runtime manifest")
    runtime_assets = parse_assets(runtime, "Runtime manifest")
    expected = {
        name: asset
        for name, asset in site_assets.items()
        if name != RUNTIME_MANIFEST and name.startswith(("runtime/", "core/"))
    }
    if runtime_assets != expected:
        raise ValueError("Runtime assets do not match the site inventory")


def read_site(root: Path, release_id: str) -> dict[str, bytes]:
    if root.is_symlink():
        raise ValueError(f"Symlinks are not supported in release roots: {root}")
    site = public_path(root, "web/dist")
    if not site.is_dir():
        raise ValueError("Build the browser application before packaging")

    inventory = read_public_files(site, [SITE_INVENTORY])[SITE_INVENTORY]
    manifest = read_manifest(inventory, "schema_version", "site manifest")
    if manifest.get("release_id") != release_id:
        raise ValueError(f"Site inventory release ID must match Git commit {release_id}")
    assets = parse_assets(manifest, "Site inventory")
    if SITE_INVENTORY in assets:
        raise ValueError("Site inventory must omit its own file")
    missing_required = REQUIRED_SITE_FILES - assets.keys()
    if missing_required:
        raise ValueError("Site inventory is missing required files: " + ", ".join(sorted(missing_required)))

    actual = site_paths(site) - {SITE_INVENTORY}
    missing = assets.keys() - actual
    extra = actual - assets.keys()
    if missing:
        raise ValueError("Site files are missing: " + ", ".join(sorted(missing)))
    if extra:
        raise ValueError("Site files are not listed in the inventory: " + ", ".join(sorted(extra)))

    files = read_public_files(site, sorted(assets))
    for name, content in files.items():
        if len(content) != assets[name]["bytes"]:
            raise ValueError(f"Site asset byte count does not match: {name}")
        if hashlib.sha256(content).hexdigest() != assets[name]["sha256"]:
            raise ValueError(f"Site asset SHA-256 does not match: {name}")
    check_runtime_assets(files[RUNTIME_MANIFEST], assets)
    check_commit_sources(root, files[SOURCE_MANIFEST], release_id)
    return {**files, SITE_INVENTORY: inventory}


def json_bytes(value: dict) -> bytes:
    return (json.dumps(value, indent=2) + "\n").encode("utf-8")


def package_release(root: Path, names: list[str], release_id: str, output: Path) -> Path:
    if output.exists() or output.is_symlink():
        raise ValueError(f"Release output already exists: {output}")

    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent, prefix=".release-") as temporary:
        staged = Path(temporary) / "release"
        staged.mkdir()
        source_files = read_public_files(root, names)
        source_files["RELEASE.json"] = json_bytes({"schema_version": 1, "release_id": release_id})
        write_archive(staged / "missing-orders-source.zip", source_files)
        write_archive(staged / "missing-orders-site.zip", read_site(root, release_id))
        archives = []
        for name in ("missing-orders-source.zip", "missing-orders-site.zip"):
            data = (staged / name).read_bytes()
            archives.append({"file": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()})
        (staged / "release.json").write_bytes(
            json_bytes({"schema_version": 1, "release_id": release_id, "archives": archives}),
        )
        # Renaming within one filesystem publishes the complete directory.
        # A concurrent packager's nonempty release directory cannot be replaced.
        staged.rename(output)
    return output / "release.json"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="New release directory (default: artifacts/release/<commit>)")
    args = parser.parse_args()
    try:
        release_id = git(ROOT, "rev-parse", "--verify", "HEAD").decode().strip()
        if subprocess.run(["git", "diff", "--quiet", release_id, "--"], cwd=ROOT).returncode:
            raise ValueError("Commit reviewed tracked changes before packaging a release")
        output = args.output or (ROOT / "artifacts" / "release" / release_id)
        tracked = git(ROOT, "ls-tree", "-rz", "--name-only", release_id).decode().split("\0")
        result = package_release(ROOT, source_paths(tracked), release_id, output.absolute())
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    print(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
