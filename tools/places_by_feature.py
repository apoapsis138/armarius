"""Print the Index Locorum's Places under each changelog Feature.

Every Feature in the changelog's Features table gets a heading, in the
table's order, with its Places beneath it in Trail order; a Feature no
Place names is listed as empty, and the Places no Feature fits come last.
A Place's condition and its other Trails follow its name. It reads only,
and prints Markdown:

    uv run python tools/places_by_feature.py
"""

from __future__ import annotations

import io
import sys
from collections.abc import Iterable, Sequence
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ars_magica_manager import ROOT, changelog
from ars_magica_manager import index_locorum as il

#: The line under a Feature that no Place names.
NO_PLACES = "- (no Places)"
#: The heading for Places whose Feature isn't one of those given.
UNKNOWN = "Not in the changelog"


def _crumbs(trail: tuple[str, ...]) -> str:
    return " › ".join(trail)


def line(place: il.Place, *, feature: bool = False) -> str:
    """`place` as one line of the report; `feature` adds its Feature."""
    notes = [place.condition] if place.condition else []
    notes += [f"also {_crumbs(trail)}" for trail in place.also]
    if feature:
        notes.insert(0, place.feature)
    extra = f" ({'; '.join(notes)})" if notes else ""
    return f"- {_crumbs(place.trail)}: {place.name}{extra}"


def _section(heading: str, lines: list[str]) -> str:
    return f"## {heading}\n\n" + "\n".join(lines or [NO_PLACES]) + "\n"


def report(places: Iterable[il.Place], features: Sequence[str]) -> str:
    """`places` listed under each of `features`, then the ones none fits."""
    places = sorted(places, key=lambda place: place.trail)
    headings = (*features, il.NONE_FITS)
    sections = [
        _section(f, [line(p) for p in places if p.feature == f]) for f in headings
    ]
    unknown = [line(p, feature=True) for p in places if p.feature not in headings]
    if unknown:
        sections.append(_section(UNKNOWN, unknown))
    return "\n".join(sections)


def main() -> None:
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(encoding="utf-8")
    log = changelog.parse((ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
    print(report(il.PLACES, [feature.name for feature in log.features]), end="")


if __name__ == "__main__":
    main()
