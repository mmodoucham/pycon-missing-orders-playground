"""The downloadable takeaway must never include local state or unsafe paths."""

import hashlib
import importlib.util
import json
import shutil
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

import pytest

ROOT = Path(__file__).resolve().parents[2]


def load_packager(monkeypatch):
    monkeypatch.syspath_prepend(str(ROOT / "scripts"))
    path = ROOT / "scripts" / "build_release.py"
    assert path.exists(), "Release packager has not been implemented"
    spec = importlib.util.spec_from_file_location("build_release", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_source_archive_only_includes_audience_documentation(monkeypatch):
    packager = load_packager(monkeypatch)
    audience_docs = [
        "docs/architecture.md", "docs/process-lab.md", "docs/quickstart.md",
        "docs/runtime-compatibility.md", "docs/troubleshooting.md",
    ]
    internal_docs = [
        "docs/facilitator.md", "docs/talk-integration.md", "docs/presentation-sync.md",
        "docs/release-checklist.md", "docs/superpowers/plans/internal.md",
        "docs/new-internal-notes.md", "scripts/presenter/notes.md",
        "tests/presentation/notes.md",
    ]
    assert packager.source_paths(audience_docs + internal_docs) == sorted(audience_docs)


def test_archive_excludes_private_state(tmp_path, monkeypatch):
    packager = load_packager(monkeypatch)
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "example.py").write_text("value = 25\n")
    (tmp_path / ".env").write_text("DO_NOT_PACKAGE=test\n")
    target = tmp_path / "source.zip"
    with pytest.raises(ValueError, match="not public"):
        packager.archive_files(tmp_path, ["src/example.py", ".env"], target)
    assert not target.exists()
    packager.archive_files(tmp_path, ["src/example.py"], target)
    with ZipFile(target) as archive:
        assert archive.namelist() == ["src/example.py"]
        assert archive.read("src/example.py") == b"value = 25\n"


def test_archive_rejects_escape_and_symlink(tmp_path, monkeypatch):
    packager = load_packager(monkeypatch)
    outside = tmp_path.parent / "outside.txt"
    outside.write_text("private")
    (tmp_path / "README.md").symlink_to(outside)
    for paths in [["../outside.txt"], ["README.md"]]:
        with pytest.raises(ValueError):
            packager.archive_files(tmp_path, paths, tmp_path / "bad.zip")
    assert not (tmp_path / "bad.zip").exists()


SOURCE_PATH = "src/smallteams/reporting.py"
SOURCE = b"def total():\n    return 25\n"
INDEX = b"<title>Lab</title>"


def write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value), encoding="utf-8")


def asset(path: str, data: bytes) -> dict:
    return {"path": path, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}


def write_site_inventory(dist: Path, release_id: str) -> None:
    manifest = dist / "site-manifest.json"
    assets = [
        asset(path.relative_to(dist).as_posix(), path.read_bytes())
        for path in sorted(dist.rglob("*"))
        if path.is_file() and path != manifest
    ]
    write_json(manifest, {"schema_version": 1, "release_id": release_id, "assets": assets})


def write_site(dist: Path, release_id: str) -> None:
    files = {
        "index.html": INDEX,
        "recorded.html": b"<h1>Recorded walkthrough</h1>",
        "recorded-fr.html": b"<h1>Parcours</h1>",
        "assets/app.js": b"export {};",
        "runtime/0.27.7/pyodide.mjs": b"export {};",
        "core/python-test.zip": b"core test fixture",
    }
    for name, content in files.items():
        path = dist / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
    write_json(dist / "runtime/manifest.json", {
        "schemaVersion": 1,
        "releaseId": "runtime-fixture",
        "runtimeVersion": "0.27.7",
        "pythonVersion": "3.12",
        "runtimePath": "runtime/0.27.7/",
        "corePath": "core/python-test.zip",
        "assets": [asset(path, files[path]) for path in files if path.startswith(("core/", "runtime/"))],
    })
    write_json(dist / "source/manifest.json", {
        "schema_version": 1,
        "release_id": release_id,
        "files": [{
            "path": SOURCE_PATH,
            "content": SOURCE.decode(),
            "sha256": hashlib.sha256(SOURCE).hexdigest(),
        }],
    })
    write_site_inventory(dist, release_id)


def git(root: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-c", "core.autocrlf=false", *args],
        cwd=root, capture_output=True, text=True, check=True,
    )
    return result.stdout.strip()


def write_package_scripts(repo: Path) -> None:
    scripts = repo / "scripts"
    scripts.mkdir(parents=True)
    for name in ("build_release.py", "check_release_sources.py"):
        shutil.copyfile(ROOT / "scripts" / name, scripts / name)


def commit_files(repo: Path) -> str:
    git(repo, "init")
    git(repo, "add", ".")
    git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.test", "commit", "-m", "fixture")
    return git(repo, "rev-parse", "HEAD")


@pytest.fixture
def release_repo(tmp_path: Path) -> tuple[Path, str]:
    repo = tmp_path / "repo"
    write_package_scripts(repo)
    files = {
        "README.md": b"Synthetic lab\n",
        SOURCE_PATH: SOURCE,
        "web/src/main.ts": b"export {};",
        "web/dist/stale.js": b"previous built site",
        "web/public/runtime/stale.js": b"previous runtime",
        "web/public/core/stale.zip": b"previous core",
        "web/public/source/stale.json": b"previous source manifest",
        "web/notes.md": b"authoring notes",
        ".env": b"fake fixture value",
    }
    for name, content in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)

    # The generated files are deliberately tracked to test the source allowlist.
    release_id = commit_files(repo)
    write_site(repo / "web/dist", release_id)
    return repo, release_id


def package(repo: Path, output: Path | None = None) -> subprocess.CompletedProcess[str]:
    args = [] if output is None else ["--output", str(output)]
    return subprocess.run(
        [sys.executable, str(repo / "scripts/build_release.py"), *args],
        cwd=repo, capture_output=True, text=True,
    )


def test_release_cli_packages_untagged_head(release_repo):
    repo, release_id = release_repo
    assert git(repo, "tag", "--list") == ""
    result = package(repo)
    assert result.returncode == 0, result.stderr
    output = repo / "artifacts/release" / release_id
    manifest_path = output / "release.json"
    assert str(manifest_path) in result.stdout
    manifest = json.loads(manifest_path.read_bytes())
    assert manifest["release_id"] == release_id
    assert {item["file"] for item in manifest["archives"]} == {
        "missing-orders-source.zip", "missing-orders-site.zip",
    }
    for item in manifest["archives"]:
        data = (output / item["file"]).read_bytes()
        assert item["sha256"] == hashlib.sha256(data).hexdigest()
        assert item["bytes"] == len(data)
    with ZipFile(output / "missing-orders-source.zip") as archive:
        assert set(archive.namelist()) == {
            "README.md", "RELEASE.json", SOURCE_PATH, "web/src/main.ts",
            "scripts/build_release.py", "scripts/check_release_sources.py",
        }
        assert archive.read(SOURCE_PATH) == SOURCE
        assert json.loads(archive.read("RELEASE.json")) == {
            "schema_version": 1, "release_id": release_id,
        }
    with ZipFile(output / "missing-orders-site.zip") as archive:
        assert archive.read("index.html") == INDEX
        inventory = json.loads(archive.read("site-manifest.json"))
        assert set(archive.namelist()) == {"site-manifest.json", *(entry["path"] for entry in inventory["assets"])}
        for entry in inventory["assets"]:
            assert asset(entry["path"], archive.read(entry["path"])) == entry


@pytest.mark.parametrize("commit_name", ["HEAD", "short", "missing", "tree", "tag-object", "tag-name", "suffix"])
def test_source_checker_commit_mode_requires_a_full_commit_id(release_repo, commit_name):
    repo, release_id = release_repo
    git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.test", "tag", "-a", "fixture", "-m", "fixture")
    commits = {
        "HEAD": "HEAD",
        "short": release_id[:8],
        "missing": "f" * len(release_id),
        "tree": git(repo, "rev-parse", "HEAD^{tree}"),
        "tag-object": git(repo, "rev-parse", "refs/tags/fixture"),
        "tag-name": "fixture",
        "suffix": f"{release_id}^0",
    }
    result = subprocess.run(
        [sys.executable, str(repo / "scripts/check_release_sources.py"),
         "--commit", commits[commit_name], "--manifest", str(repo / "web/dist/source/manifest.json")],
        cwd=repo, capture_output=True, text=True,
    )
    assert result.returncode == 1
    assert "commit" in result.stderr


def test_source_checker_commit_mode_accepts_a_commit_link(release_repo):
    repo, release_id = release_repo
    manifest = repo / "web/dist/source/manifest.json"
    data = json.loads(manifest.read_bytes())
    url = "https://example.test/repo"
    data["files"][0]["url"] = f"{url}/blob/{release_id}/{SOURCE_PATH}"
    write_json(manifest, data)
    result = subprocess.run(
        [sys.executable, str(repo / "scripts/check_release_sources.py"), "--commit",
         release_id, "--manifest", str(manifest), "--repository-url", url],
        cwd=repo, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.parametrize("directory", ["web", "web/dist"])
def test_release_cli_rejects_symlinked_site_root(tmp_path, directory):
    repo = tmp_path / "repo"
    write_package_scripts(repo)
    source = repo / SOURCE_PATH
    source.parent.mkdir(parents=True)
    source.write_bytes(SOURCE)
    release_id = commit_files(repo)

    outside = tmp_path / "outside"
    link = repo / directory
    link.parent.mkdir(parents=True, exist_ok=True)
    site = outside / "dist" if directory == "web" else outside
    write_site(site, release_id)
    link.symlink_to(outside, target_is_directory=True)

    output = tmp_path / "release"
    result = package(repo, output)
    assert result.returncode == 1
    assert "Symlinks" in result.stderr
    assert not output.exists()


@pytest.mark.parametrize(
    ("damage", "expected_error"),
    [
        ("extra", "not listed"),
        ("missing", "missing"),
        ("missing-recording", "missing required files: recorded.html"),
        ("missing-french-recording", "missing required files: recorded-fr.html"),
        ("hash", "SHA-256"),
        ("size", "byte count"),
        ("wrong-release", "release ID"),
        ("runtime-hash", "Runtime asset"),
        ("source-bytes", "does not match"),
        ("symlink", "Symlinks"),
    ],
)
def test_release_cli_rejects_an_invalid_site(release_repo, tmp_path, damage, expected_error):
    repo, release_id = release_repo
    dist = repo / "web/dist"
    if damage == "extra":
        (dist / "unexpected.txt").write_bytes(b"unlisted")
    elif damage == "missing":
        (dist / "assets/app.js").unlink()
    elif damage == "missing-recording":
        (dist / "recorded.html").unlink()
        write_site_inventory(dist, release_id)
    elif damage == "missing-french-recording":
        (dist / "recorded-fr.html").unlink()
        write_site_inventory(dist, release_id)
    elif damage == "hash":
        (dist / "assets/app.js").write_bytes(b"export [];")
    elif damage == "size":
        (dist / "index.html").write_bytes(b"changed size")
    elif damage == "wrong-release":
        write_site_inventory(dist, "b" * 40)
    elif damage == "runtime-hash":
        (dist / "runtime/0.27.7/pyodide.mjs").write_bytes(b"different runtime")
        write_site_inventory(dist, release_id)
    elif damage == "source-bytes":
        source_manifest = dist / "source/manifest.json"
        data = json.loads(source_manifest.read_bytes())
        content = SOURCE.replace(b"25", b"50")
        data["files"][0].update(content=content.decode(), sha256=hashlib.sha256(content).hexdigest())
        write_json(source_manifest, data)
        write_site_inventory(dist, release_id)
    elif damage == "symlink":
        (dist / "unsafe").symlink_to(tmp_path / "missing-directory", target_is_directory=True)

    output = tmp_path / "release"
    result = package(repo, output)
    assert result.returncode == 1
    assert expected_error in result.stderr
    assert not output.exists()
    assert not list(tmp_path.glob(".release-*"))


def test_failed_release_rerun_preserves_existing_archives(release_repo, tmp_path):
    repo, _ = release_repo
    output = tmp_path / "release"
    result = package(repo, output)
    assert result.returncode == 0, result.stderr
    previous = {path.name: path.read_bytes() for path in output.iterdir()}

    (repo / "README.md").write_bytes(b"Different source archive\n")
    git(repo, "add", "README.md")
    git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.test", "commit", "-m", "new release")
    write_site(repo / "web/dist", git(repo, "rev-parse", "HEAD"))
    retry = package(repo, output)
    assert retry.returncode == 1
    assert "already exists" in retry.stderr
    assert {path.name: path.read_bytes() for path in output.iterdir()} == previous

    (repo / "web/dist/extra.txt").write_bytes(b"break packaging a new release")
    retry = package(repo, tmp_path / "new-release")
    assert retry.returncode == 1
    assert not (tmp_path / "new-release").exists()
    assert not list(tmp_path.glob(".release-*"))
    assert {path.name: path.read_bytes() for path in output.iterdir()} == previous
