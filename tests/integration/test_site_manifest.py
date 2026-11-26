import hashlib
from io import BytesIO
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

import pytest


ROOT = Path(__file__).resolve().parents[2]
RELEASE = "4" * 40
RUNTIME_FILES = (
    "pyodide.mjs", "pyodide.asm.js", "pyodide.asm.wasm", "pyodide-lock.json", "python_stdlib.zip",
)


def asset(name, content):
    return {"path": name, "sha256": hashlib.sha256(content).hexdigest(), "bytes": len(content)}


def write(root, name, data):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data if isinstance(data, bytes) else json.dumps(data).encode())


@pytest.fixture
def site(tmp_path):
    contents = {
        "index.html": b"<html></html>",
        "recorded.html": b"<h1>Recorded walkthrough</h1>",
        "recorded-fr.html": b"<h1>Parcours</h1>",
        "assets/index-A1.js": b"import('./worker-B2.js')",
        "assets/index-C3.css": b"body{}",
        "assets/worker-B2.js": b"self.onmessage = () => {};",
        "source/source-map.json": b"{}",
    }
    write(tmp_path, ".vite/manifest.json", {
        "index.html": {"file": "assets/index-A1.js", "css": ["assets/index-C3.css"], "isEntry": True},
        "_worker-B2.js": {"file": "assets/worker-B2.js"},
    })
    python = "VALUE = 1\n"
    write(tmp_path, "source/manifest.json", {
        "schema_version": 1,
        "release_id": RELEASE,
        "files": [{**asset("src/smallteams/example.py", python.encode()), "content": python}],
    })
    runtime = {f"runtime/0.27.7/{name}": name.encode() for name in RUNTIME_FILES}
    buffer = BytesIO()
    with ZipFile(buffer, "w") as archive:
        archive.writestr("smallteams/example.py", python)
        archive.writestr("runtime_parity.py", (ROOT / "tests/fixtures/runtime_parity.py").read_bytes())
    core = buffer.getvalue()
    core_path = f"core/python-{hashlib.sha256(core).hexdigest()}.zip"
    runtime[core_path] = core
    records = [asset(name, content) for name, content in runtime.items()]
    write(tmp_path, "runtime/manifest.json", {
        "schemaVersion": 1,
        "runtimeVersion": "0.27.7",
        "pythonVersion": "3.12.7",
        "runtimePath": "runtime/0.27.7/",
        "corePath": core_path,
        "releaseId": hashlib.sha256(json.dumps(records, sort_keys=True, separators=(",", ":")).encode()).hexdigest(),
        "assets": records,
    })
    for name, content in {**contents, **runtime}.items():
        write(tmp_path, name, content)
    return tmp_path


def build(site, *, release=RELEASE):
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts/build_site_manifest.py"), "--site", str(site), "--release-id", release],
        capture_output=True, text=True, check=False,
    )


def test_inventory_covers_only_release_files_with_digest_and_size(site):
    result = build(site)
    assert result.returncode == 0, result.stderr
    inventory = json.loads((site / "site-manifest.json").read_bytes())
    assert inventory["schema_version"] == 1
    assert inventory["release_id"] == RELEASE
    assert "sw.js" in {item["path"] for item in inventory["assets"]}
    actual = [
        asset(path.relative_to(site).as_posix(), path.read_bytes())
        for path in sorted(site.rglob("*"))
        if path.is_file() and path.name != "site-manifest.json"
    ]
    assert sorted(inventory["assets"], key=lambda item: item["path"]) == actual


def test_unreferenced_stale_chunk_cannot_enter_inventory(site):
    write(site, "assets/stale.js", b"stale")
    result = build(site)
    assert result.returncode != 0
    assert "assets/stale.js" in result.stderr
    assert not (site / "site-manifest.json").exists()


def test_runtime_asset_must_match_its_manifest(site):
    write(site, "runtime/0.27.7/pyodide.asm.wasm", b"wrong bytes")
    result = build(site)
    assert result.returncode != 0
    assert "runtime/0.27.7/pyodide.asm.wasm" in result.stderr


def test_source_export_must_identify_same_release(site):
    result = build(site, release="5" * 40)
    assert result.returncode != 0
    assert "Source manifest" in result.stderr


def test_python_zip_and_displayed_source_must_match(site):
    path = site / "source/manifest.json"
    source = json.loads(path.read_bytes())
    content = "VALUE = 2\n"
    source["files"][0].update(content=content, sha256=hashlib.sha256(content.encode()).hexdigest())
    write(site, "source/manifest.json", source)
    result = build(site)
    assert result.returncode != 0
    assert "Python zip source differs" in result.stderr


def test_concurrent_runtime_packaging_publishes_a_complete_zip(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    import importlib.util
    import threading

    spec = importlib.util.spec_from_file_location("package_runtime", ROOT / "scripts/package_runtime.py")
    runtime = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runtime)
    monkeypatch.setattr(runtime, "ROOT", tmp_path)
    monkeypatch.setattr(runtime, "WEB", tmp_path / "web")
    monkeypatch.setattr(runtime, "PUBLIC", tmp_path / "web/public")
    monkeypatch.setattr(runtime, "PYODIDE", tmp_path / "web/node_modules/pyodide")
    for filename in RUNTIME_FILES:
        write(runtime.PYODIDE, filename, b"local runtime asset")
    write(runtime.PYODIDE, "pyodide-lock.json", {"info": {"version": "0.27.7", "python": "3.12.7"}})
    write(tmp_path, "src/smallteams/example.py", b"VALUE = 1\n")
    write(tmp_path, "tests/fixtures/runtime_parity.py", b"VALUE = 2\n")
    ready = threading.Barrier(8)

    def package_at_once(_):
        ready.wait(timeout=5)
        return runtime.package()

    with ThreadPoolExecutor(max_workers=8) as pool:
        manifests = list(pool.map(package_at_once, range(8)))
    assert all(manifest == manifests[0] for manifest in manifests)
    published = json.loads((runtime.PUBLIC / "runtime/manifest.json").read_bytes())
    assert published == manifests[0]
    for entry in published["assets"]:
        path = runtime.PUBLIC / entry["path"]
        assert asset(entry["path"], path.read_bytes()) == entry
    with ZipFile(runtime.PUBLIC / published["corePath"]) as archive:
        assert archive.read("smallteams/example.py") == b"VALUE = 1\n"
    assert len(list((runtime.PUBLIC / "core").iterdir())) == 1
