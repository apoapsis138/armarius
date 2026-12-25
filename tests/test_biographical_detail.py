"""Biographical Detail as the saga keeps it: who may change it, what the
record refuses, and what a character's sheet says of it."""

from __future__ import annotations

import sqlite3
from dataclasses import fields, replace
from pathlib import Path

import pytest
from conftest import INFO, new_saga, writer_on

from armarius.catalog import load_definitive_edition
from armarius.commands import Applied, Put, RecordsRead, Refused, Seat
from armarius.port import Confidence, Entry, Fact, SheetView, character_sheet
from armarius.records import Character, PersonalityTrait, Reputation
from armarius.seats import DESKTOP
from armarius.store import SagaReader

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

        def put(player: str, version: int) -> object:
            asked = Put(
                actor=Seat(player),
                read=RecordsRead({"alys": version}),
                record=replace(TOLD, known=False),
                words="Changed.",
            )
            return writer.submit(asked).result(10)

        assert isinstance(put("ben", 1), Refused)
        with SagaReader.open(path) as saga:
            assert saga.get(Character, "alys").record == ALYS
        assert isinstance(put("ana", 1), Applied)
    with SagaReader.open(path) as saga:
        assert saga.get(Character, "alys").record == TOLD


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
        for value in (-1, float("nan"), float("inf")):
            with pytest.raises(ValueError, match=name):
                replace(ALYS, **{name: value})
    with pytest.raises(ValueError, match="hair"):
        replace(ALYS, hair=" Grey")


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
    )
    grog = Character(id="hugo", name="Hugo", type="grog", known=True)
    path = new_saga(tmp_path, TOLD, magus, grog, info=replace(INFO, year=1220))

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
        ("Age of Apprenticeship", "10"),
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
