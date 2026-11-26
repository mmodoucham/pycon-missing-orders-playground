"""Resolve or recheck the specific remote tag used by the release workflow."""

import argparse
from pathlib import Path
import re

from check_release_sources import git


COMMIT_ID = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")


def resolve(tag: str) -> str:
    root = Path.cwd()
    ref = f"refs/tags/{tag}"
    try:
        git(root, "check-ref-format", ref)
    except ValueError as error:
        raise ValueError(f"Invalid Git tag name: {tag!r}") from error
    peeled = f"{ref}^{{}}"
    refs = {}
    try:
        output = git(root, "ls-remote", "--exit-code", "origin", ref, peeled)
    except ValueError as error:
        detail = f" ({error})" if str(error) else ""
        raise ValueError(f"Could not resolve remote tag {tag!r}{detail}") from error
    for line in output.decode().splitlines():
        object_id, name = line.split("\t", 1)
        if name in (ref, peeled) and COMMIT_ID.fullmatch(object_id):
            refs[name] = object_id
    if ref not in refs:
        raise ValueError(f"Could not resolve remote tag {tag!r}")
    return refs.get(peeled, refs[ref])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag")
    parser.add_argument("--expect", help="Require the tag to still point to this pinned object ID")
    args = parser.parse_args()
    try:
        commit = resolve(args.tag)
        if args.expect is not None and commit != args.expect:
            raise ValueError(f"Remote tag {args.tag!r} no longer points to {args.expect}; it points to {commit}")
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    print(commit)


if __name__ == "__main__":
    main()
