"""Biographical Detail as the saga keeps it: who may change it, what the
record refuses, and what a character's sheet says of it."""

from __future__ import annotations

import sqlite3
from dataclasses import fields, replace
from pathlib import Path

import pytest
from conftest import INFO, assert_refused_unchanged, new_saga, writer_on

from armarius.catalog import load_definitive_edition
from armarius.commands import Applied, Put, RecordsRead, Seat
from armarius.port import (
    Confidence,
    Entry,
    Fact,
    SeenContext,
    SheetView,
    character_sheet,
)
from armarius.port.biography import AgeForm, BiographyForm
from armarius.port.description import reputations
from armarius.records import (
    Character,
    Covenant,
    PersonalityTrait,
    Reputation,
    Secret,
    TakenEntry,
)
from armarius.seats import DESKTOP, as_seen
from armarius.store import SagaReader
from armarius.store.boundary import InvalidRecord, validate
from armarius.store.kinds import BY_NAME

CATALOG = load_definitive_edition()
DETAIL: dict[str, object] = {
    "player_name": "Sam",
    "birth_name": "Leandro Tintore",
    "race_nationality": "Lombard",
    "place_of_origin": "Cremona",
    "religion": "Christian",
    "title_profession": "Apothecary",
    "height": 68.5,
    "weight": 140.0,
    "hair": "Grey",
    "eyes": "Brown",
    "handedness": "left",
    "appearance": "Spare and stooped.",
    "biography": "Born above the river.",
    "wizard_sigil": "A whisper of unseen wings.",
}
ALYS = Character(id="alys", name="Alys", owner="ana", known=True)
TOLD = replace(ALYS, **DETAIL)


def _sheet(path: Path, character_id: str) -> SheetView:
    with SagaReader.open(path) as saga:
        sheet = character_sheet(saga, DESKTOP, character_id, CATALOG)
    assert sheet is not None
    return sheet


def _listed(sheet: SheetView, key: str) -> tuple[Entry, ...]:
    return next(each for each in sheet.sections if each.key == key).entries


def test_whoever_plays_a_character_saves_all_of_their_biographical_detail(
    tmp_path: Path,
) -> None:
    path = new_saga(tmp_path, ALYS)
    with writer_on(path) as writer:
        for player in ("ana", "ben"):
            writer.admit(player, "player")

        def ask(player: str, version: int) -> Put:
            return Put(
                actor=Seat(player),
                read=RecordsRead({"alys": version}),
                record=replace(TOLD, known=False),
                words="Changed.",
            )

        assert_refused_unchanged(writer, path, ask("ben", 1), reason="not permitted")
        assert isinstance(writer.submit(ask("ana", 1)).result(10), Applied)
    with SagaReader.open(path) as saga:
        assert saga.get(Character, "alys").record == TOLD


@pytest.mark.parametrize(
    ("name", "value"),
    [
        ("type", "creature"),
        ("type", "mythic companion"),
        ("type", None),
        ("year_of_birth", "1190"),
        ("year_of_birth", True),
    ],
)
def test_a_type_or_year_of_birth_the_saga_cant_hold_is_refused(
    tmp_path: Path, name: str, value: object
) -> None:
    """The book's four types and no other (DE pp. 25-26)."""
    path = new_saga(tmp_path, ALYS)
    with writer_on(path) as writer:
        writer.admit("ana", "player")
        asked = Put(
            actor=Seat("ana"),
            read=RecordsRead({"alys": 1}),
            record=replace(ALYS, **{name: value}),
            words="Changed.",
        )
        assert_refused_unchanged(writer, path, asked, reason="invalid")


@pytest.mark.parametrize("form", [AgeForm, BiographyForm])
@pytest.mark.parametrize(
    ("born", "typed", "starts", "beside", "saved"),
    [
        # Left as it is, it moves no year: not one unset, nor one to come.
        (1190, None, "30", "born 1190", 1190),
        (None, None, "", "", None),
        (1300, None, "", "born 1300", 1300),
        (None, "0", "", "born 1220", 1220),
        (1190, "25", "30", "born 1195", 1195),
        (1190, "", "30", "", None),
        *((1190, wrong, "30", "", "wrong") for wrong in ("-1", "MCC", "２５")),
    ],
)
def test_an_age_is_saved_as_the_year_of_birth_it_gives(
    tmp_path: Path,
    form: type[AgeForm | BiographyForm],
    born: int | None,
    typed: str | None,
    starts: str,
    beside: str,
    saved: int | str | None,
) -> None:
    alys = replace(ALYS, play_state="In Creation", year_of_birth=born)
    path = new_saga(tmp_path, alys)
    with SagaReader.open(path) as saga:
        request = form(character_id=ALYS.id).request(saga, DESKTOP, CATALOG)
    assert request is not None
    age = {each.key: each for each in request.asked().questions}["age"]
    assert age.shown == starts
    asked = request.asked({} if typed is None else {"age": age.reads(typed)})
    questions = {each.key: each for each in asked.questions}
    assert questions["age"].beside == beside
    if saved == "wrong":
        assert asked.problem == "Age is a whole number, or nothing."
        return
    made = request.command({key: each.now for key, each in questions.items()})
    assert isinstance(made, Put)
    assert made.record == replace(alys, year_of_birth=saved)


def test_a_character_saved_before_the_detail_was_kept_opens_without_any(
    tmp_path: Path,
) -> None:
    path = new_saga(tmp_path, TOLD)
    raw = sqlite3.connect(path)
    with raw:
        gone = ", ".join(f"'$.{name}'" for name in DETAIL)
        raw.execute(f"UPDATE character SET body = json_remove(body, {gone})")
    raw.close()
    with SagaReader.open(path) as saga:
        assert saga.get(Character, "alys").record == ALYS


def test_a_record_refuses_a_measure_or_a_line_it_could_not_show() -> None:
    assert set(DETAIL) <= {field.name for field in fields(Character)}
    for name in ("height", "weight"):
        assert getattr(replace(ALYS, **{name: 0}), name) == 0
        for value in (-1, float("nan"), float("inf"), True, "68"):
            with pytest.raises(ValueError, match=name):
                replace(ALYS, **{name: value})
            # As a seat's message or a saga file has it.
            with pytest.raises(InvalidRecord, match=name):
                sent = {"id": "alys", "name": "Alys", name: value}
                validate(BY_NAME["character"], sent, found_in="message")
    with pytest.raises(ValueError, match="hair"):
        replace(ALYS, hair=" Grey")
    # A sheet lists each Secret by its id.
    oath = Secret(id="s-1", title="Oath", text="")
    with pytest.raises(ValueError, match="Secret id"):
        replace(oath, id="")
    covenant = Covenant(id="cov", name="Durenmar")
    for keeper in (ALYS, covenant):
        with pytest.raises(ValueError, match="secrets"):
            replace(keeper, secrets=(oath, replace(oath, title="Debt")))


def test_a_sheet_says_who_a_character_is_and_leaves_what_nobody_recorded_empty(
    tmp_path: Path,
) -> None:
    known_for = Reputation(
        content="Wise", type="table_reputation_hermetic", bad=False, xp=17
    )
    magus = replace(
        TOLD,
        id="leandro",
        type="magus",
        house="house_criamon",
        apprenticed_at=10,
        year_of_birth=1170,
        portrait=None,
        confidence_spent=1,
        personality_traits=(
            PersonalityTrait(name="Brave", score=2),
            PersonalityTrait(name="Patient", score=-1),
        ),
        reputations=(known_for, replace(known_for, content="Poisoner", bad=True, xp=7)),
        secrets=(
            Secret(id="s-1", title="", text="Two\nwords.", revealed=INFO.date),
            Secret(id="s-2", title="", text=" "),
        ),
    )
    grog = Character(id="hugo", name="Hugo", type="grog", known=True)
    path = new_saga(tmp_path, TOLD, magus, grog)

    sheet = _sheet(path, "leandro")
    assert sheet.glance == (
        Fact(label="Age", value="50"),
        Fact(label="Covenant", value=""),
        Fact(label="Type", value="Magus"),
        Fact(label="Size", value="0"),
    )
    assert (sheet.house, sheet.portrait) == ("house_criamon", "")
    assert sheet.confidence == Confidence(score=1, points=2)
    assert [each.cells for each in _listed(sheet, "hermetic_background")] == [
        ("House", "Criamon"),
        ("Prima", "Muscaria"),
        ("Domus Magna", "Cave of Twisting Shadows"),
        ("Parens", ""),
        ("Age of Apprenticeship", "10"),
        ("Voting Sigil held by", "Self"),
        ("Wizard's Sigil", "A whisper of unseen wings."),
    ]
    assert [
        (each.cells, each.score) for each in _listed(sheet, "personality_traits")
    ] == [(("Brave", "+2"), 2), (("Patient", "-1"), -1)]
    # A Reputation is advanced as an Ability is (DE p. 386): 15 experience
    # points buy a score of 2, and 30 the next.
    assert [each.cells for each in _listed(sheet, "reputations")] == [
        ("Wise", "+2", "17/30"),
        ("Poisoner (bad)", "+1", "7/15"),
    ]
    # One a Virtue gives is known by the Virtue, whatever else they are known for,
    # unless one of their own just like it stands in its place.
    gives = TakenEntry(id="vf_hermetic_prestige", copy_id="c1")
    own = replace(known_for, content="Hermetic Prestige")
    alike = replace(own, type="table_reputation_local")
    known, bare, instead = (
        reputations(
            SeenContext(
                seen=as_seen(each, "storyguide", lambda _: True),
                saga=INFO,
                catalog=CATALOG,
            )
        )
        for each in (
            replace(magus, virtues_and_flaws=(gives,), reputations=(alike,)),
            replace(magus, virtues_and_flaws=(gives,), reputations=()),
            replace(magus, virtues_and_flaws=(gives,), reputations=(own,)),
        )
    )
    assert [each.cells for each in instead] == [("Hermetic Prestige", "+2", "17/30")]
    assert known[1:] == bare
    assert [each.cells for each in _listed(sheet, "biographical_detail")] == [
        ("Player", "Sam"),
        ("Birth Name", "Leandro Tintore"),
        ("Year Born", "1170"),
        ("Race/Nationality", "Lombard"),
        ("Place of Origin", "Cremona"),
        ("Religion", "Christian"),
        ("Title/Profession", "Apothecary"),
        ("Height", "68.5"),
        ("Weight", "140"),
        ("Hair", "Grey"),
        ("Eyes", "Brown"),
        ("Handedness", "Left"),
        ("Appearance", "Spare and stooped."),
        ("Biography", "Born above the river."),
    ]
    # An untitled Secret goes by its first words.
    assert [each.cells for each in _listed(sheet, "secrets")] == [
        ("Two words.", "Revealed Spring 1220"),
        ("(untitled)", "Not revealed"),
    ]
    # A magus's profession is their House's to say, and anyone else's is in
    # their brief.
    assert [fact.label for fact in sheet.summary.facts] == ["Age"]
    assert _sheet(path, "alys").summary.facts == (
        Fact(label="Age", value="—"),
        Fact(label="Profession", value="Apothecary"),
    )

    # A grog has no Confidence (DE p. 52).
    bare = _sheet(path, "hugo")
    assert (bare.confidence, bare.house) == (None, "")
    for key in ("personality_traits", "reputations", "notes", "secrets"):
        assert _listed(bare, key) == ()
    said = dict(each.cells for each in _listed(bare, "biographical_detail"))
    assert {value for label, value in said.items() if label != "Handedness"} == {""}
