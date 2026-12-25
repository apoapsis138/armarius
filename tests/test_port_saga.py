"""A saga's own page at the port: whom and what it lists for a viewer, and the
new character it asks about."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from conftest import new_saga, writer_on

from armarius.artwork import HOUSE_SYMBOLS
from armarius.catalog import House, load_definitive_edition
from armarius.commands import Applied, Refused
from armarius.port import (
    Act,
    Answer,
    Choice,
    Fact,
    NamedView,
    NewCharacterForm,
    PersonView,
    Summary,
    saga_view,
)
from armarius.records import Character, Covenant, SagaInfo
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader, SagaStore, export_saga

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
        asked = NewCharacterForm().request(reader, viewer, CATALOG)

    assert (view.name, view.subtitle) == ("Matrix", "Storyguide Alex  ·  Spring 1220")
    assert view.description == "A young covenant in the Black Forest."
    # Nothing says that another storyguide's were left out: they aren't
    # counted, and one who lives in a hidden covenant is in none.
    assert view.covenants == (NamedView(id="cov-keep", name="Keep"),)
    assert view.people == (*unassigned, LEANDROS_CARD)
    assert view.unassigned == unassigned
    # One a player makes can't be In Creation, so they aren't asked for one.
    offered = Act(label="New Character", form=NewCharacterForm())
    assert view.new_character == (offered if viewer == DESKTOP else None)
    assert (asked is not None) == (viewer == DESKTOP)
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


#: Every question of New Character's, as the box opens.
UNANSWERED: dict[str, Answer] = {
    "name": "",
    "type": "companion",
    "covenant": "none",
    "year_of_birth": "",
}


@pytest.mark.parametrize(
    ("answers", "made"),
    [
        (
            {"name": " Gunnar ", "type": "grog", "year_of_birth": "1220"},
            Character(id="", name="Gunnar", type="grog", year_of_birth=1220),
        ),
        (
            {"name": "Alys", "covenant": "in:cov-keep"},
            Character(id="", name="Alys", covenant_id="cov-keep"),
        ),
    ],
    ids=["a grog in no covenant", "another Alys, of unknown age"],
)
def test_a_new_character_is_made_in_creation(
    tmp_path: Path, answers: dict[str, Answer], made: Character
) -> None:
    path = new_saga(tmp_path, KEEP, LAIR, ALYS, info=MATRIX)
    with SagaReader.open(path) as reader, writer_on(path) as writer:
        form = NewCharacterForm().request(reader, DESKTOP, CATALOG)
        assert form is not None
        asked = {each.key: each for each in form.asked().questions}
        assert {key: each.now for key, each in asked.items()} == UNANSWERED
        assert [each.label for each in asked["type"].choices] == ["Companion", "Grog"]
        # The host isn't told of the covenant another storyguide hides.
        assert asked["covenant"].choices == (
            Choice(value="none", label="(no covenant)"),
            Choice(value="in:cov-keep", label="Keep"),
        )

        result = writer.submit(form.command({**UNANSWERED, **answers})).result(10)
        assert isinstance(result, Applied) and result.created_id
        saved = reader.get(Character, result.created_id).record
    assert saved == replace(made, id=result.created_id, play_state="In Creation")


@pytest.mark.parametrize(
    ("answers", "problem"),
    [
        ({}, ""),
        ({"name": "  "}, "Name: give them one."),
        ({"year_of_birth": "1220"}, ""),
        ({"year_of_birth": "about 1190"}, "Year of Birth: a year such as 1200."),
        ({"year_of_birth": "１１９０"}, "Year of Birth: a year such as 1200."),
        ({"year_of_birth": "1221"}, "Year of Birth: the saga has only reached 1220."),
    ],
)
def test_new_character_says_what_is_wrong_with_what_was_answered(
    tmp_path: Path, answers: dict[str, Answer], problem: str
) -> None:
    with SagaReader.open(new_saga(tmp_path, info=MATRIX)) as reader:
        form = NewCharacterForm().request(reader, DESKTOP, CATALOG)
    assert form is not None
    assert form.asked(answers).problem == problem


def test_a_covenant_gone_since_it_was_offered_makes_no_one(tmp_path: Path) -> None:
    path = new_saga(tmp_path, KEEP, info=MATRIX)
    with SagaReader.open(path) as reader:
        form = NewCharacterForm().request(reader, DESKTOP, CATALOG)
    assert form is not None
    command = form.command({**UNANSWERED, "name": "Alys", "covenant": "in:cov-keep"})
    with SagaStore.open(path) as store, store.write() as tx:
        tx.delete(Covenant, "cov-keep")
    with writer_on(path) as writer, SagaReader.open(path) as reader:
        before = reader.change_counter, export_saga(reader)
        assert isinstance(writer.submit(command).result(10), Refused)
        assert (reader.change_counter, export_saga(reader)) == before
        # Where they live is asked again, never taken to be nowhere.
        form = NewCharacterForm().request(reader, DESKTOP, CATALOG)
        assert form is not None
        again = form.asked({"name": "Alys", "covenant": "in:cov-keep"})
        assert again.problem == "Covenant: choose one."


def test_every_house_has_its_symbol() -> None:
    assert HOUSE_SYMBOLS.keys() == {
        key for key, entry in CATALOG.entries.items() if isinstance(entry, House)
    }
