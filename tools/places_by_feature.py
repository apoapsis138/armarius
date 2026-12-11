"""Print the Index Locorum's Places under each changelog Feature.

Every Feature in the changelog's Features table gets a heading, in the
table's order, with its Places by Trail beneath it; a Feature no Place names
is listed as empty, and the Places no Feature fits come last. It reads
only, and prints Markdown:

    uv run python tools/places_by_feature.py
"""

from __future__ import annotations

import sys
from collections.abc import Iterable, Sequence
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ars_magica_manager import ROOT, changelog
from ars_magica_manager import index_locorum as il


def report(places: Iterable[il.Place], features: Sequence[str]) -> str:
    """`places` listed under each of `features`, then the ones none fits."""
    places = list(places)
    sections: list[str] = []
    for feature in (*features, il.NONE_FITS):
        lines = [
            f"- {' › '.join(place.trail)}: {place.name}"
            for place in places
            if place.feature == feature
        ] or ["- (no Places)"]
        sections.append(f"## {feature}\n\n" + "\n".join(lines) + "\n")
    return "\n".join(sections)


def main() -> None:
    log = changelog.parse((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
    print(report(il.PLACES, [feature.name for feature in log.features]), end="")


if __name__ == "__main__":
    main()
