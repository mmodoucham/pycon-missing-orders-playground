"""Stage the pinned browser runtime and shared Python source for Vite."""

import hashlib
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
WEB = ROOT / "web"
PUBLIC = WEB / "public"
PYODIDE = WEB / "node_modules" / "pyodide"
RUNTIME_FILES = (
    "pyodide.mjs",
    "pyodide.asm.js",
    "pyodide.asm.wasm",
    "pyodide-lock.json",
    "python_stdlib.zip",
)


def record(path: Path) -> dict[str, str | int]:
    data = path.read_bytes()
    return {
        "path": path.relative_to(PUBLIC).as_posix(),
        "sha256": hashlib.sha256(data).hexdigest(),
        "bytes": len(data),
    }


def package() -> dict:
    if not PYODIDE.is_dir():
        raise SystemExit("Install browser dependencies with npm --prefix web ci first.")

    metadata = json.loads((PYODIDE / "pyodide-lock.json").read_text())["info"]
    version = metadata["version"]
    runtime_dir = PUBLIC / "runtime" / version
    runtime_dir.mkdir(parents=True, exist_ok=True)

    source_dir = ROOT / "src"
    core_dir = PUBLIC / "core"
    core_dir.mkdir(parents=True, exist_ok=True)
    fixture = ROOT / "tests" / "fixtures" / "runtime_parity.py"
    sources = [
        (path.relative_to(source_dir).as_posix(), path)
        for path in sorted((source_dir / "smallteams").rglob("*.py"))
    ]
    sources.append((fixture.name, fixture))
    with TemporaryDirectory(dir=WEB, prefix=".runtime-build-") as temporary:
        stage = Path(temporary)
        for filename in RUNTIME_FILES:
            staged = stage / filename
            shutil.copyfile(PYODIDE / filename, staged)
            staged.replace(runtime_dir / filename)

        core = stage / "python.zip"
        with ZipFile(core, "w") as archive:
            for name, path in sources:
                archive.writestr(ZipInfo(name), path.read_bytes(), compress_type=ZIP_DEFLATED)
        core_hash = hashlib.sha256(core.read_bytes()).hexdigest()
        versioned_core = core_dir / f"python-{core_hash}.zip"
        core.replace(versioned_core)

        assets = [record(runtime_dir / name) for name in RUNTIME_FILES]
        assets.append(record(versioned_core))
        release_id = hashlib.sha256(
            json.dumps(assets, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        manifest = {
            "schemaVersion": 1,
            "releaseId": release_id,
            "runtimeVersion": version,
            "pythonVersion": metadata["python"],
            "runtimePath": runtime_dir.relative_to(PUBLIC).as_posix() + "/",
            "corePath": versioned_core.relative_to(PUBLIC).as_posix(),
            "assets": assets,
        }
        staged_manifest = stage / "manifest.json"
        staged_manifest.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        staged_manifest.replace(PUBLIC / "runtime" / "manifest.json")

    # Keep the generated tree scoped to this browser release.
    for old_core in core_dir.glob("python-*.zip"):
        if old_core != versioned_core:
            old_core.unlink(missing_ok=True)
    return manifest


if __name__ == "__main__":
    package()
