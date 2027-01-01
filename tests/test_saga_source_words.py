"""How a saga's source questions count and name what a source holds."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from conftest import new_saga, writer_on
from sources_kit import (
    CITED,
    FEN_LORE,
    MARSH_BORN,
    bring_in,
    damage,
    pack,
    played,
)

from armarius import port
from armarius.catalog import Catalog, read_pack, source_entries
from armarius.port import PackForm, RemoveSourceForm
from armarius.seats import DESKTOP
from armarius.store import SagaReader


def said(form: port.ActForm, saga: SagaReader, catalog: Catalog) -> str:
    asked = form.request(saga, DESKTOP, catalog)
    assert asked is not None
    return asked.asked().says


FAIR = {
    "id": "practice:fair",
    "kind": "event",
    "name": "Fair",
    "day_kind": "neither",
    "recurs": "yearly",
    "month": 6,
    "day": 24,
    **CITED,
}
WAKE = {**FAIR, "id": "practice:wake", "name": "Wake", "day": 25}
FEAST = {**FAIR, "id": "practice:feast", "name": "Feast", "day": 26}


@pytest.mark.parametrize(
    ("held", "leaving", "adds", "untouched"),
    [
        ((FAIR, WAKE), "its 2 events leave", "Adds 2 events", "events"),
        ((FAIR,), "its one event leaves", "Adds 1 event", "events"),
        (
            (MARSH_BORN, FAIR, WAKE, FEN_LORE),
            "its 2 events, 1 Virtue and 1 Ability leave",
            "Adds 2 events, 1 Virtue and 1 Ability",
            "events and House rules",
        ),
        (
            (MARSH_BORN, FEN_LORE),
            "its 2 House rules leave",
            "Adds 2 House rules",
            "House rules",
        ),
    ],
    ids=["events", "one event", "events and others", "no events"],
)
def test_events_are_counted_as_events_and_never_as_house_rules(
    tmp_path: Path,
    held: tuple[dict[str, Any], ...],
    leaving: str,
    adds: str,
    untouched: str,
):
    path = new_saga(tmp_path)
    folder = pack(tmp_path, *held)
    form = PackForm(name="practice", entries=source_entries(read_pack(folder)))
    with writer_on(path) as writer, SagaReader.open(path) as saga:
        catalog = played(writer, path)
        assert f"\n\n{adds}\n" in said(form, saga, catalog)
        source = bring_in(writer, folder)
        removal = RemoveSourceForm(source_id=source)
        assert f"Practice Pack and {leaving} this saga." in (
            said(removal, saga, catalog)
        )
        extra = FEAST if FAIR in held else {**MARSH_BORN, "id": "practice:other"}
        theirs = {**held[0], "name": "Theirs"}

        def again(*coming: dict[str, Any]) -> str:
            pack(tmp_path, *coming)
            read = source_entries(read_pack(folder))
            return said(PackForm(name="practice", entries=read), saga, catalog)

        assert f"Untouched {untouched} take" in again(*held, extra)
        damage(path, held[0]["id"], {**held[0], "name": "Mine"})
        conflicted = "rules" if untouched == "House rules" else untouched
        assert f"untouched {conflicted} take" in again(theirs, *held[1:])
