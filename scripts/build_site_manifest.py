"""Generate the reviewed static asset inventory and its versioned service worker."""

from __future__ import annotations

import argparse
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from zipfile import BadZipFile, ZipFile

from build_release import (
    Asset, RUNTIME_MANIFEST, SITE_INVENTORY, SOURCE_MANIFEST,
    json_bytes, parse_assets, read_manifest, read_public_files, site_paths,
)
from export_source import identify_release
from package_runtime import RUNTIME_FILES

ROOT = Path(__file__).resolve().parents[1]
VITE_MANIFEST = ".vite/manifest.json"
SOURCE_MAP = "source/source-map.json"
NOTICE = "THIRD_PARTY_NOTICES.md"
SERVICE_WORKER = "sw.js"
WORKER_TEMPLATE = Path(__file__).with_name("offline_worker.js")
STATIC_FILES = {"recorded.html", "recorded-fr.html", "index.html", RUNTIME_MANIFEST, SOURCE_MANIFEST, SOURCE_MAP}


def record(path: str, content: bytes) -> Asset:
    return {"path": path, "sha256": hashlib.sha256(content).hexdigest(), "bytes": len(content)}


def browser_assets(data: bytes) -> set[str]:
    manifest = json.loads(data)
    if not isinstance(manifest, dict) or not isinstance(manifest.get("index.html"), dict):
        raise ValueError("Vite manifest must contain the index.html entry")
    assets: set[str] = set()
    for entry in manifest.values():
        if not isinstance(entry, dict):
            raise ValueError("Invalid Vite manifest entry")
        paths = [entry.get("file")]
        for key in ("css", "assets"):
            items = entry.get(key, [])
            if not isinstance(items, list):
                raise ValueError(f"Invalid Vite {key} array")
            paths.extend(items)
        for name in paths:
            if not isinstance(name, str) or not re.fullmatch(r"assets/[\w.-]+", name, re.ASCII):
                raise ValueError(f"Invalid Vite output path: {name!r}")
            assets.add(name)
    return assets


def runtime_assets(data: bytes) -> dict[str, Asset]:
    manifest = read_manifest(data, "schemaVersion", "runtime manifest")
    root = "runtime/0.27.7/"
    core = manifest.get("corePath")
    if (
        manifest.get("runtimeVersion") != "0.27.7" or manifest.get("pythonVersion") != "3.12.7"
        or manifest.get("runtimePath") != root
        or not isinstance(core, str) or not re.fullmatch(r"core/python-[0-9a-f]{64}\.zip", core)
    ):
        raise ValueError("Invalid pinned runtime manifest identity")
    assets = parse_assets(manifest, "Runtime manifest")
    if assets.keys() != {core, *(root + name for name in RUNTIME_FILES)}:
        raise ValueError("Runtime manifest must describe the pinned Pyodide assets and Python zip")
    if core != f"core/python-{assets[core]['sha256']}.zip":
        raise ValueError(f"Python zip must use its SHA-256 as its name: {core}")
    identity = hashlib.sha256(json.dumps(
        list(assets.values()), sort_keys=True, separators=(",", ":"),
    ).encode()).hexdigest()
    if manifest.get("releaseId") != identity:
        raise ValueError("Runtime manifest release ID does not match its asset inventory")
    return assets


def verify_python_zip(data: bytes, source: dict) -> None:
    files = source.get("files")
    if not isinstance(files, list) or not files:
        raise ValueError("Source manifest must contain Python files")
    originals = {"runtime_parity.py": (ROOT / "tests/fixtures/runtime_parity.py").read_bytes()}
    for item in files:
        if not isinstance(item, dict):
            raise ValueError("Invalid source entry")
        path, content = item.get("path"), item.get("content")
        if (
            not isinstance(path, str) or not re.fullmatch(r"src/smallteams/(?:[a-zA-Z0-9_]+/)*[a-zA-Z0-9_]+\.py", path)
            or not isinstance(content, str) or path[4:] in originals
        ):
            raise ValueError(f"Invalid or duplicate Python source entry: {path!r}")
        encoded = content.encode("utf-8")
        if hashlib.sha256(encoded).hexdigest() != item.get("sha256"):
            raise ValueError(f"Invalid Python source hash: {path}")
        originals[path[4:]] = encoded
    with ZipFile(BytesIO(data)) as archive:
        if sorted(archive.namelist()) != sorted(originals):
            raise ValueError("Python zip contents must match the source manifest and parity fixture")
        for name, original in originals.items():
            if archive.read(name) != original:
                raise ValueError(f"Python zip source differs from the corresponding release source: {name}")


def write_atomic(path: Path, data: bytes) -> None:
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
        staged = Path(temporary.name)
        try:
            temporary.write(data)
            temporary.close()
            staged.chmod(0o644)
            staged.replace(path)
        finally:
            staged.unlink(missing_ok=True)


def build_manifest(site: Path, release_id: str) -> int:
    if not re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", release_id):
        raise ValueError("Expected a full Git commit ID for the site release")
    metadata = read_public_files(site, [VITE_MANIFEST, RUNTIME_MANIFEST, SOURCE_MANIFEST])
    source = read_manifest(metadata[SOURCE_MANIFEST], "schema_version", "source manifest")
    if source.get("release_id") != release_id:
        raise ValueError("Source manifest release ID does not match the site release")
    runtime = runtime_assets(metadata[RUNTIME_MANIFEST])
    names = STATIC_FILES | browser_assets(metadata[VITE_MANIFEST]) | runtime.keys()
    extra = site_paths(site) - names - {VITE_MANIFEST}
    if extra:
        raise ValueError("Unexpected site files: " + ", ".join(sorted(extra)))
    content = read_public_files(site, sorted(names))
    for name, expected in runtime.items():
        if record(name, content[name]) != expected:
            raise ValueError(f"Runtime asset does not match its manifest: {name}")

    core_path = next(name for name in runtime if name.startswith("core/"))
    verify_python_zip(content[core_path], source)

    content[NOTICE] = (ROOT / NOTICE).read_bytes()
    assets = [record(name, data) for name, data in sorted(content.items())]
    offline = {"releaseId": release_id, "assets": assets}
    template = WORKER_TEMPLATE.read_bytes()
    version = hashlib.sha256(json_bytes(offline) + template).hexdigest()
    prefix = f'const CACHE_VERSION = "{version}";\n'.encode()
    worker = prefix + b"const RELEASE = " + json_bytes(offline).rstrip() + b";\n\n" + template
    assets.append(record(SERVICE_WORKER, worker))
    inventory = {"schema_version": 1, "release_id": release_id, "assets": assets}
    write_atomic(site / NOTICE, content[NOTICE])
    write_atomic(site / SERVICE_WORKER, worker)
    (site / VITE_MANIFEST).unlink()
    (site / VITE_MANIFEST).parent.rmdir()
    write_atomic(site / SITE_INVENTORY, json_bytes(inventory))
    return len(assets)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--site", type=Path, default=ROOT / "web/dist")
    parser.add_argument("--release-id", default=os.environ.get("LAB_RELEASE_ID"))
    args = parser.parse_args()
    try:
        count = build_manifest(args.site, args.release_id or identify_release())
    except (OSError, ValueError, BadZipFile) as error:
        parser.exit(1, f"{error}\n")
    print(f"Inventoried {count} static assets.")


if __name__ == "__main__":
    main()
