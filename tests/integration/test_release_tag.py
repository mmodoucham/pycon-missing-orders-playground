import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[2]


def git(root, *arguments):
    result = subprocess.run(
        ["git", "-c", "user.name=Release test", "-c", "user.email=release@example.com", *arguments],
        cwd=root, check=True, capture_output=True, text=True,
    )
    return result.stdout.strip()


def resolve(root, *arguments):
    return subprocess.run(
        [sys.executable, str(ROOT / "scripts/resolve_release_tag.py"), *arguments],
        cwd=root, capture_output=True, text=True, check=False,
    )


@pytest.mark.parametrize("annotated", [False, True])
def test_release_tag_is_pinned_then_remote_move_blocks_publishing(tmp_path, annotated):
    origin = tmp_path / "origin"
    origin.mkdir()
    git(origin, "init", "--quiet")
    git(origin, "commit", "--allow-empty", "-m", "reviewed")
    reviewed = git(origin, "rev-parse", "HEAD")
    flags = ["-a", "-m", "release notes"] if annotated else []
    git(origin, "tag", *flags, "lab-v1")
    clone = tmp_path / "clone"
    git(tmp_path, "clone", "--quiet", str(origin), str(clone))

    first = resolve(clone, "lab-v1")
    assert first.returncode == 0, first.stderr
    assert first.stdout.strip() == reviewed
    assert resolve(clone, "--expect", reviewed, "lab-v1").returncode == 0

    git(origin, "commit", "--allow-empty", "-m", "unreviewed")
    git(origin, "tag", "--force", *flags, "lab-v1")
    assert git(clone, "rev-parse", "lab-v1^{commit}") == reviewed
    check = resolve(clone, "--expect", reviewed, "lab-v1")
    assert check.returncode != 0
    assert "no longer points to" in check.stderr
    assert check.stdout == ""


def test_release_tag_input_must_be_an_exact_tag_name(tmp_path):
    git(tmp_path, "init", "--quiet")
    invalid = resolve(tmp_path, "lab-*")
    assert invalid.returncode != 0
    assert "Invalid Git tag name" in invalid.stderr
