"""Verify browser-displayed Python against an exact Git release tag or commit."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import quote


ROOT = Path(__file__).resolve().parents[1]


def git(repo_root: Path, *args: str) -> bytes:
    result = subprocess.run(
        ["git", "--no-replace-objects", *args], cwd=repo_root, capture_output=True, check=False,
    )
    if result.returncode:
        raise ValueError(result.stderr.decode(errors="replace").strip())
    return result.stdout


def check_release_sources(
    repo_root: Path, manifest_path: Path, tag: str, repository_url: str | None = None,
) -> int:
    commit = git(
        repo_root, "rev-parse", "--verify", "--end-of-options", f"refs/tags/{tag}^{{commit}}",
    ).decode().strip()
    return check_manifest(repo_root, manifest_path.read_bytes(), tag, commit, "tagged source", repository_url)


def check_commit_sources(
    repo_root: Path, manifest: bytes, commit: str, repository_url: str | None = None,
) -> int:
    if re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", commit) is None:
        raise ValueError("Expected a full Git commit ID")
    try:
        resolved = git(
            repo_root, "rev-parse", "--verify", "--end-of-options", f"{commit}^{{commit}}",
        ).decode().strip()
    except ValueError as error:
        raise ValueError(f"Invalid Git commit ID {commit}") from error
    if resolved != commit:
        raise ValueError(f"Expected a Git commit object for {commit}")
    return check_manifest(repo_root, manifest, commit, commit, "committed source", repository_url)


def check_manifest(
    repo_root: Path, data: bytes, release: str, commit: str, source: str,
    repository_url: str | None,
) -> int:
    manifest = json.loads(data)
    if type(manifest) is not dict or type(manifest.get("schema_version")) is not int:
        raise ValueError("Invalid source manifest")
    if manifest["schema_version"] != 1 or manifest.get("release_id") not in (release, commit):
        raise ValueError(f"Source manifest must identify release {release!r} or commit {commit}")

    expected = {
        path
        for path in git(
            repo_root, "ls-tree", "-rz", "--name-only", commit, "--", "src/smallteams/",
        ).decode().split("\0")
        if path.endswith(".py")
    }
    files = manifest.get("files")
    if not expected or not isinstance(files, list) or not files:
        raise ValueError("Git release and source manifest each need Python source files")

    seen: set[str] = set()
    for item in files:
        if not isinstance(item, dict):
            raise ValueError("Invalid source manifest entry")
        path, content = item.get("path"), item.get("content")
        if not isinstance(path, str) or path not in expected or path in seen:
            raise ValueError(f"Unexpected or duplicate source path {path!r}")
        if not isinstance(content, str):
            raise ValueError(f"Missing source content for {path}")
        actual = content.encode("utf-8")
        if actual != git(repo_root, "show", f"{commit}:{path}"):
            raise ValueError(f"{path} does not match {source}")
        if item.get("sha256") != hashlib.sha256(actual).hexdigest():
            raise ValueError(f"SHA-256 does not match {path}")
        if repository_url is not None:
            expected_url = f"{repository_url.rstrip('/')}/blob/{quote(release, safe='')}/{quote(path)}"
            if item.get("url") != expected_url:
                raise ValueError(f"Source URL does not resolve to {release!r} for {path}")
        seen.add(path)

    if seen != expected:
        raise ValueError(f"Missing {source} files: " + ", ".join(sorted(expected - seen)))
    return len(seen)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo-root", type=Path, default=ROOT)
    parser.add_argument("--manifest", type=Path, default=ROOT / "web/public/source/manifest.json")
    revision = parser.add_mutually_exclusive_group(required=True)
    revision.add_argument("--tag")
    revision.add_argument("--commit", help="Verify an exact full Git commit ID")
    parser.add_argument("--repository-url", help="Verify configured GitHub source links too")
    args = parser.parse_args()
    try:
        if args.tag is not None:
            count = check_release_sources(args.repo_root, args.manifest, args.tag, args.repository_url)
            reference = f"tag {args.tag}"
        else:
            count = check_commit_sources(
                args.repo_root, args.manifest.read_bytes(), args.commit, args.repository_url,
            )
            reference = f"commit {args.commit}"
    except (OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 1
    print(f"Checked {count} Python source files against Git {reference}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
