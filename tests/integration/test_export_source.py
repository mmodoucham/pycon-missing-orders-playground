import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]


def test_export_source_stages_exact_python_bytes_and_source_map(tmp_path):
    subprocess.run(
        [sys.executable, str(ROOT / "scripts/export_source.py"), "--output", str(tmp_path),
         "--release-id", "test-release"],
        check=True,
    )
    manifest = json.loads((tmp_path / "manifest.json").read_bytes())
    assert manifest["schema_version"] == 1
    assert manifest["release_id"] == "test-release"
    expected = {path.relative_to(ROOT).as_posix(): path.read_bytes()
                for path in (ROOT / "src/smallteams").rglob("*.py")}
    assert {item["path"] for item in manifest["files"]} == expected.keys()
    for item in manifest["files"]:
        content = expected[item["path"]]
        assert item["content"].encode() == content
        assert item["sha256"] == hashlib.sha256(content).hexdigest()
    assert (tmp_path / "source-map.json").read_bytes() == (ROOT / "scenarios/source-map.json").read_bytes()


def test_export_from_archive_ignores_enclosing_git_repository(tmp_path, monkeypatch):
    monkeypatch.delenv("LAB_RELEASE_ID", raising=False)
    subprocess.run(["git", "init", "--quiet", str(tmp_path)], check=True)
    subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com",
         "commit", "--quiet", "--allow-empty", "-m", "parent"],
        cwd=tmp_path,
        check=True,
    )
    archive = tmp_path / "extracted-release"
    (archive / "scripts").mkdir(parents=True)
    shutil.copyfile(ROOT / "scripts/export_source.py", archive / "scripts/export_source.py")
    shutil.copytree(ROOT / "src/smallteams", archive / "src/smallteams")
    shutil.copytree(ROOT / "scenarios", archive / "scenarios")
    archive_id = "a" * 40
    (archive / "RELEASE.json").write_text(
        json.dumps({"schema_version": 1, "release_id": archive_id}),
        encoding="utf-8",
    )
    subprocess.run([sys.executable, str(archive / "scripts/export_source.py")], check=True)
    manifest = json.loads((archive / "web/public/source/manifest.json").read_bytes())
    assert manifest["release_id"] == archive_id

    subprocess.run(
        [sys.executable, str(archive / "scripts/export_source.py")],
        env={"PATH": str(tmp_path)},
        check=True,
    )
