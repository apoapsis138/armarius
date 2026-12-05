"""The image tags a release pushes: X.Y.Z always, and each floating tag
(X.Y, X, latest) only when the release is the newest of that line, so a
patch on an older line never moves a host backwards (ADR 0042).

The image workflow pipes the repository's tags in and gets one image
reference per line out:

    git tag --merged origin/main -l 'v*' | python3 tools/image_tags.py 5.4.0 IMAGE

Standard library only: the workflow runs it before any install.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Iterable

_RELEASE = re.compile(r"v?(\d+)\.(\d+)\.(\d+)")

Version = tuple[int, int, int]


def _parse(tag: str) -> Version | None:
    found = _RELEASE.fullmatch(tag.strip())
    if found is None:
        return None
    major, minor, patch = (int(part) for part in found.groups())
    return major, minor, patch


def image_tags(version: str, released: Iterable[str]) -> list[str]:
    """Every tag the image for `version` should carry, given the release
    tags that exist (`v5.3.0` and the like; anything else is ignored). A
    version that isn't plain X.Y.Z (a pre-release) carries only itself."""
    release = _parse(version)
    if release is None:
        return [version]
    versions = {parsed for tag in released if (parsed := _parse(tag)) is not None}
    versions.add(release)
    major, minor, patch = release
    tags = [f"{major}.{minor}.{patch}"]
    if release == max(v for v in versions if v[:2] == (major, minor)):
        tags.append(f"{major}.{minor}")
    if release == max(v for v in versions if v[0] == major):
        tags.append(f"{major}")
    if release == max(versions):
        tags.append("latest")
    return tags


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: git tag -l 'v*' | image_tags.py VERSION IMAGE", file=sys.stderr)
        return 2
    version, image = argv
    for tag in image_tags(version, sys.stdin.read().split()):
        print(f"{image}:{tag}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
