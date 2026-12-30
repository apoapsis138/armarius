"""A saga's own page at the port: whom and what it lists for a viewer, and the
new character it asks about."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from conftest import new_saga, writer_on

from armarius.artwork import HOUSE_SYMBOLS
from armarius.catalog import House, load_definitive_edition
from armarius.commands import Applied, Create, Refused, Seat
from armarius.port import (
    Act,
    Answer,
    Choice,
    Fact,
    FormRequest,
    NamedView,
    NewCharacterForm,
    PersonView,
    Summary,
    saga_view,
)
from armarius.records import (
    AbilityXp,
    ArtXp,
    Character,
    Covenant,
    CreationSpend,
    Reputation,
    SagaDate,
    SagaInfo,
    TakenEntry,
)
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader, SagaStore
from armarius.store.transfer import export_saga

CATALOG = load_definitive_edition()
MATRIX = SagaInfo(
    name="Matrix",
    date=SagaDate(year=1220, month=3, day=1),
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

    assert (view.saga_name, view.subtitle) == (
        "Matrix",
        "Storyguide Alex  ·  Spring 1220",
    )
    assert view.description == "A young covenant in the Black Forest."
    # Nothing says that another storyguide's were left out: they aren't
    # counted, and one who lives in a hidden covenant is in none.
    assert view.covenants == (NamedView(id="cov-keep", name="Keep"),)
    assert view.people == (*unassigned, LEANDROS_CARD)
    assert view.unassigned == unassigned
    assert view.new_character == Act(label="New Character", form=NewCharacterForm())
    # Nor does the form say so: a covenant they can't read is no choice.
    [covenant] = [each for each in asked.asked().questions if each.key == "covenant"]
    assert [each.label for each in covenant.choices] == ["(no covenant)", "Keep"]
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
    "type": "magus",
    "template:magus": "none",
    "covenant": "none",
    "age": "",
}


def filled(form: FormRequest, **answers: Answer) -> dict[str, Answer]:
    """Those answers, and what each other question starts from."""
    return {each.key: each.now for each in form.asked(answers).questions}


@pytest.mark.parametrize(
    ("answers", "made"),
    [
        (
            {"name": " Gunnar ", "type": "grog", "age": "1220"},
            Character(id="", name="Gunnar", type="grog", year_of_birth=1220),
        ),
        (
            {"name": "Alys", "type": "companion", "covenant": "in:cov-keep"},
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
        asked = {each.key: each for each in form.asked().questions}
        assert {key: each.now for key, each in asked.items()} == UNANSWERED
        assert [each.label for each in asked["type"].choices] == [
            "Magus",
            "Companion",
            "Mythic Companion",
            "Grog",
        ]
        # The host isn't told of the covenant another storyguide hides.
        assert asked["covenant"].choices == (
            Choice(value="none", label="(no covenant)"),
            Choice(value="in:cov-keep", label="Keep"),
        )

        result = writer.submit(form.command(filled(form, **answers))).result(10)
        assert isinstance(result, Applied) and result.created_id
        saved = reader.get(Character, result.created_id).record
    assert saved == replace(made, id=result.created_id, play_state="In Creation")


@pytest.mark.parametrize(
    ("answers", "problem"),
    [
        ({}, ""),
        ({"name": "  "}, "Name: give them one."),
        ({"age": "0000025"}, ""),
        ({"age": "about 30"}, "Age is a whole number, or nothing."),
        ({"age": "-1"}, "Age is a whole number, or nothing."),
    ],
)
def test_new_character_says_what_is_wrong_with_what_was_answered(
    tmp_path: Path, answers: dict[str, Answer], problem: str
) -> None:
    with SagaReader.open(new_saga(tmp_path, info=MATRIX)) as reader:
        form = NewCharacterForm().request(reader, DESKTOP, CATALOG)
    age = form.asked().questions[-1]
    if "age" in answers:
        answers = {"age": age.reads(str(answers["age"]))}
    assert form.asked(answers).problem == problem


@pytest.mark.parametrize(
    ("kind", "names"),
    [
        (
            "magus",
            "Bjornaer, Bonisagus, Ex Miscellanea, Flambeau, Guernicus, Jerbiton, "
            "Magus (DE quick), Mercere, Merinita, Tremere, Tytalus",
        ),
        (
            "companion",
            "Female Scholar, Knight, Learned companion (DE quick), "
            "Magical companion (DE quick), Martial companion (DE quick), Priest, "
            "Rogue, Social companion (DE quick), Witch",
        ),
        (
            "grog",
            "Berserker, Grizzled Veteran, Grog (DE quick), Hunter, Specialist, "
            "Standard Soldier, Tough Guy",
        ),
        ("Mythic Companion", "Devil Child, Faerie Doctor, Nephilim, Spirit Votary"),
    ],
)
def test_new_character_offers_the_books_templates_of_the_type(
    tmp_path: Path, kind: str, names: str
) -> None:
    with SagaReader.open(new_saga(tmp_path, info=MATRIX)) as reader:
        form = NewCharacterForm().request(reader, DESKTOP, CATALOG)
    # One picked for another type is no answer for this one.
    asked = form.asked({"type": kind, "template:magus": "template_flambeau"})
    listed = [
        [entry.cells[0] for entry in each.listing.entries]
        for each in asked.questions
        if each.key == f"template:{kind}" and each.listing
    ]
    assert listed == [["None", *names.split(", ")]]
    assert ("template:magus" in form.asked().questions[2].key) and not asked.problem


def test_a_template_with_no_house_or_arts_is_summed_up_without_them(
    tmp_path: Path,
) -> None:
    """The Standard Soldier (DE p. 32), whose Weakness is left open."""
    with SagaReader.open(new_saga(tmp_path, info=MATRIX)) as reader:
        form = NewCharacterForm().request(reader, DESKTOP, CATALOG)
    soldier: dict[str, Answer] = {
        "type": "grog",
        "template:grog": "template_standard_soldier",
    }
    asked = form.asked({**soldier, "blank:area": "Rhine", "blank:weakness": " "})
    assert [each.label for each in asked.questions] == [
        *("Name", "Type", "Template", "Area", "Language", "Weakness"),
        *("Covenant", "Start in play?"),
    ]
    assert asked.problem == "Say which weakness."
    assert asked.says.splitlines()[:2] == [
        "Standard Soldier (age 25)",
        "Virtues and Flaws: Covenfolk, Warrior, Weakness (Minor)",
    ]


def test_a_covenant_gone_since_it_was_offered_makes_no_one(tmp_path: Path) -> None:
    path = new_saga(tmp_path, KEEP, info=MATRIX)
    with SagaReader.open(path) as reader:
        form = NewCharacterForm().request(reader, DESKTOP, CATALOG)
    command = form.command(filled(form, name="Alys", covenant="in:cov-keep"))
    with SagaStore.open(path) as store, store.write() as tx:
        tx.delete(Covenant, "cov-keep")
    with writer_on(path) as writer, SagaReader.open(path) as reader:
        before = reader.change_counter, export_saga(reader)
        assert isinstance(writer.submit(command).result(10), Refused)
        assert (reader.change_counter, export_saga(reader)) == before
        # Where they live is asked again, never taken to be nowhere.
        form = NewCharacterForm().request(reader, DESKTOP, CATALOG)
        again = form.asked({"name": "Alys", "covenant": "in:cov-keep"})
        assert again.problem == "Covenant: choose one."


def test_a_player_makes_their_own_character_and_brings_nothing_unbought(
    tmp_path: Path,
) -> None:
    path = new_saga(tmp_path, KEEP, info=MATRIX)
    with SagaReader.open(path) as reader, writer_on(path) as writer:
        writer.admit("ana", "player")
        form = NewCharacterForm().request(reader, Viewer("ana", "player"), CATALOG)
        command = form.command(
            filled(
                form,
                name="Gunnar",
                type="Mythic Companion",
                covenant="in:cov-keep",
                age="1195",
            )
        )
        assert isinstance(command, Create) and command.actor == Seat("ana")
        # A ledger sent along is dropped, so it can't say what was paid for.
        line = CreationSpend(budget="stage_childhood", target="ability_brawl", amount=5)
        sent = replace(command.record, creation_ledger=(line,))
        result = writer.submit(replace(command, record=sent)).result(10)
        assert isinstance(result, Applied) and result.created_id
        assert reader.get(Character, result.created_id).record == Character(
            id=result.created_id,
            name="Gunnar",
            type="Mythic Companion",
            owner="ana",
            play_state="In Creation",
            covenant_id="cov-keep",
            year_of_birth=1195,
        )

        before = (reader.change_counter, reader.diary(), reader.find(Character))
        for name, value in (
            ("stamina", 1),
            ("house", "house_criamon"),
            ("mythic_kind", "kind_a"),
            ("virtues_and_flaws", (TakenEntry(id="virtue_puissant_ability"),)),
            ("arts", (ArtXp(art="creo", xp=5),)),
            ("abilities", (AbilityXp(id="ability_brawl", xp=5),)),
            ("spells", (TakenEntry(id="spell_pilum_of_fire"),)),
            (
                "reputations",
                (Reputation(content="Brave", type="local", bad=False, xp=5),),
            ),
        ):
            unbought = replace(command.record, **{name: value})
            assert writer.submit(replace(command, record=unbought)).result(
                10
            ) == Refused("invalid", f"{name!r} can't be changed by editing the record.")
        assert before == (
            reader.change_counter,
            reader.diary(),
            reader.find(Character),
        )


def test_every_house_has_its_symbol() -> None:
    assert HOUSE_SYMBOLS.keys() == {
        key for key, entry in CATALOG.entries.items() if isinstance(entry, House)
    }


def test_a_template_summary_says_a_repeated_virtue_once(tmp_path: Path) -> None:
    with SagaReader.open(new_saga(tmp_path, info=MATRIX)) as reader:
        form = NewCharacterForm().request(reader, DESKTOP, CATALOG)
    asked = form.asked({"type": "magus", "template:magus": "template_bonisagus"})
    assert asked.says.count("Great (Intelligence)") == 1
    assert "Great (Intelligence) \u00d7 2" in asked.says
