"""A saga's own page at the port: whom and what it lists for a viewer, and the
new character it asks about."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from conftest import new_saga

from armarius.catalog import load_definitive_edition
from armarius.port import Fact, NamedView, PersonView, Summary, saga_view
from armarius.records import Character, Covenant, SagaInfo
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader

CATALOG = load_definitive_edition()
MATRIX = SagaInfo(
    name="Matrix",
    year=1220,
    season="Spring",
    storyguide="Alex",
    description="A young covenant in the Black Forest.",
)
KEEP = Covenant(id="cov-keep", name="Keep", known=True)
#: Known only to the storyguide in seat beta.
LAIR = Covenant(id="cov-lair", name="Umbra's lair", storyguide_id="seat-beta")
UMBRA = Character(id="ch-umbra", name="Umbra", storyguide_id="seat-beta")
LEANDRO = Character(
    id="ch-leandro",
    name="Leandro",
    known=True,
    type="magus",
    house="house_criamon",
    covenant_id="cov-keep",
    year_of_birth=1170,
)
#: Two of one name, one of them in a covenant hardly anyone knows of.
ALYS = Character(id="ch-alys", name="Alys", owner="ana", covenant_id="cov-lair")
OTHER_ALYS = replace(ALYS, id="ch-alys-2", type="grog", covenant_id=None)
#: The host's own, whom no player knows of; born after the saga's year.
SECRET = Character(id="ch-secret", name="", year_of_birth=1300)

LEANDROS_CARD = PersonView(
    id="ch-leandro",
    name="Leandro",
    subtitle="Magus of House Criamon",
    detail="Age 50",
    house="house_criamon",
)
ALYS_CARDS = (
    PersonView(id="ch-alys", name="Alys", subtitle="Companion"),
    PersonView(id="ch-alys-2", name="Alys", subtitle="Grog"),
)
SECRETS_CARD = PersonView(id="ch-secret", name="(unnamed)", subtitle="Companion")


@pytest.mark.parametrize(
    ("viewer", "unassigned"),
    [
        (DESKTOP, (SECRETS_CARD, *ALYS_CARDS)),
        (Viewer("ana", "player"), ALYS_CARDS),
    ],
    ids=["desk", "seat"],
)
def test_a_saga_lists_whom_its_viewer_may_know_of(
    tmp_path: Path, viewer: Viewer, unassigned: tuple[PersonView, ...]
) -> None:
    path = new_saga(
        tmp_path, KEEP, LAIR, LEANDRO, UMBRA, OTHER_ALYS, ALYS, SECRET, info=MATRIX
    )
    with SagaReader.open(path) as reader:
        view = saga_view(reader, viewer, CATALOG)

    assert (view.name, view.subtitle) == ("Matrix", "Storyguide Alex  ·  Spring 1220")
    assert view.description == "A young covenant in the Black Forest."
    # Nothing says that another storyguide's were left out: they aren't
    # counted, and one who lives in a hidden covenant is in none.
    assert view.covenants == (NamedView(id="cov-keep", name="Keep"),)
    assert view.people == (*unassigned, LEANDROS_CARD)
    assert view.unassigned == unassigned
    assert view.summary == Summary(
        title="Matrix",
        subtitle=view.subtitle,
        facts=(
            Fact(label="Covenants", value="1"),
            Fact(label="Characters", value=str(len(view.people))),
        ),
    )


def test_a_saga_with_no_storyguide_named_says_only_when_it_is(tmp_path: Path) -> None:
    with SagaReader.open(new_saga(tmp_path)) as reader:
        view = saga_view(reader, DESKTOP, CATALOG)
    assert (view.subtitle, view.description, view.people) == ("Spring 1220", "", ())
