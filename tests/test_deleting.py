"""Deleting a character (docs/threat-model-remote-seats.md, sections 4 and
6): who may, what it refuses and what is left, at the Command seam, and
the form that asks first (its message: tests/test_remote_storyguide.py)."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from dataclasses import fields, replace
from pathlib import Path

import pytest
from conftest import assert_refused_unchanged, new_saga, writer_on
from seat_permissions_kit import (
    ANA,
    BEN,
    BENS,
    OTHER_SG,
    SEEDED,
    SG,
    outcome,
    path_fixture,  # noqa: F401
    put,
    writer_fixture,  # noqa: F401
)

from armarius.catalog import load_definitive_edition
from armarius.commands import (
    Actor,
    AdvanceSeason,
    Applied,
    Command,
    Create,
    Delete,
    Desk,
    RecordsRead,
    Seat,
    SingleWriter,
    UndoSeason,
    WholeSaga,
)
from armarius.port import DeleteCharacterForm, character_sheet
from armarius.records import Character
from armarius.seats import DESKTOP, Viewer, seat_view
from armarius.store import SagaReader
from armarius.store.kinds import KINDS

LEANDRO = Character(id="leandro", name="Leandro", type="magus")
SEVERINUS = Character(
    id="severinus", name="Severinus", type="magus", sigil_holder_id="leandro"
)


def delete(actor: Actor, character_id: str, version: int = SEEDED) -> Delete:
    read = RecordsRead({character_id: version})
    return Delete(actor=actor, read=read, character_id=character_id)


@pytest.mark.parametrize(
    ("actor", "character_id"),
    [
        (ANA, "anas"),
        (ANA, "pooled"),
        (BEN, "anas"),
        # A storyguide who reads them, or plays them, but doesn't run them.
        (OTHER_SG, "bens"),
        (OTHER_SG, "theirs"),
        # Hidden, absent and no character.
        (OTHER_SG, "unseen"),
        (OTHER_SG, "nobody"),
        (SG, "nobody"),
        (Desk(), "nobody"),
        (SG, "known"),
    ],
)
def test_only_a_characters_storyguide_deletes_them_and_all_others_hear_the_same(
    path: Path, writer: SingleWriter, actor: Actor, character_id: str
):
    role = "player" if actor in (ANA, BEN) else "storyguide"
    refused = assert_refused_unchanged(
        writer, path, delete(actor, character_id), reason="not permitted"
    )
    assert refused.words == f"A {role} may not make that change."


def test_deleting_removes_the_record_for_good_and_keeps_a_line_nobody_reads(
    path: Path, writer: SingleWriter
):
    stale = delete(SG, "bens", SEEDED + 1)
    assert_refused_unchanged(writer, path, stale, reason="stale")
    unread = Delete(actor=SG, read=RecordsRead({}), character_id="bens")
    assert_refused_unchanged(writer, path, unread, reason="invalid", match="read")

    assert outcome(writer.submit(delete(SG, "bens")).result(10)) == "applied"

    with SagaReader.open(path) as saga:
        assert saga.look_up("bens") is None
        assert [entry.words for entry in saga.diary()] == ["Bonisagus was deleted."]
        for viewer in (DESKTOP, Viewer("sg", "storyguide"), Viewer("ben", "player")):
            assert seat_view(saga, viewer).diary == ()
    # An edit already on its way finds nobody, whoever sent it.
    gone = [put(writer, actor, replace(BENS, name="Back")) for actor in (BEN, SG)]
    assert [outcome(each) for each in gone] == ["not permitted"] * 2
    again = assert_refused_unchanged(writer, path, delete(SG, "bens"))
    assert again.words == "A storyguide may not make that change."


@pytest.mark.parametrize(
    ("others", "words"),
    [
        (
            (SEVERINUS,),
            "Leandro holds Severinus's sigil. Give the sigil back, then delete "
            "Leandro.",
        ),
        (
            (SEVERINUS, replace(SEVERINUS, id="marcus", name="Marcus")),
            "Leandro holds Marcus's sigil and Severinus's sigil. Give the sigils "
            "back, then delete Leandro.",
        ),
        (
            (replace(SEVERINUS, storyguide_id="other"),),
            "Leandro holds the sigil of a character another storyguide runs. "
            "Give the sigil back, then delete Leandro.",
        ),
    ],
)
def test_one_who_holds_a_sigil_stays_and_no_hidden_magus_is_named(
    tmp_path: Path, others: tuple[Character, ...], words: str
):
    path = new_saga(tmp_path, LEANDRO, *others)
    with writer_on(path) as writer:
        writer.admit("sg", "storyguide")
        for actor in (Desk(), Seat("sg")):
            refused = assert_refused_unchanged(
                writer, path, delete(actor, "leandro"), reason="invalid"
            )
            assert refused.words == words
        # Theirs, held by someone else, keeps nobody.
        free = delete(Desk(), others[0].id)
        if not others[0].storyguide_id:
            assert outcome(writer.submit(free).result(10)) == "applied"


def test_only_whoever_runs_a_character_is_offered_their_delete(path: Path):
    offered = {
        SG: ("bens", True),
        BEN: ("bens", False),
        OTHER_SG: ("theirs", False),
    }
    catalog = load_definitive_edition()
    with SagaReader.open(path) as saga:
        for actor, (who, may) in offered.items():
            role = "player" if actor == BEN else "storyguide"
            viewer = Viewer(actor.id, role)
            sheet = character_sheet(saga, viewer, who, catalog)
            assert sheet is not None and (sheet.delete is not None) is may
            form = DeleteCharacterForm(character_id=who).request(saga, viewer, catalog)
            assert (form is not None) is may


def test_the_question_says_whether_undoing_the_season_brings_them_back(
    path: Path, writer: SingleWriter
):
    def last_line(who: str) -> str:
        with SagaReader.open(path) as saga:
            form = DeleteCharacterForm(character_id=who).request(
                saga, Viewer("sg", "storyguide"), load_definitive_edition()
            )
            assert form is not None
            return form.asks({}).says.splitlines()[-1]

    def change(asked: Command | UndoSeason) -> None:
        assert outcome(writer.submit(asked).result(10)) == "applied"

    def counter() -> int:
        with SagaReader.open(path) as saga:
            return saga.change_counter

    never = "This cannot be undone."
    assert last_line("bens") == never
    change(AdvanceSeason(actor=Desk(), read=WholeSaga(counter())))
    undo = "Only undoing the whole season brings them back (see Help)."
    assert last_line("bens") == undo
    # One made since then isn't in what undoing goes back to.
    made = Create(
        actor=SG,
        words="Leandro joined.",
        record=replace(LEANDRO, id="", storyguide_id="sg"),
    )
    applied = writer.submit(made).result(10)
    assert isinstance(applied, Applied) and applied.created_id
    assert last_line(applied.created_id) == never

    change(delete(SG, "bens"))
    change(UndoSeason(actor=Desk(), confirm_at=counter()))
    with SagaReader.open(path) as saga:
        assert saga.look_up("bens") is not None
        assert saga.look_up(applied.created_id) is None
    # Undone, it can't be undone again.
    assert last_line("bens") == never


#: Every stored link to a record or a character, and what `Delete` does about it.
LINKS = {
    "character.id": "their own row, which goes",
    "character.sigil_holder_id": "refused until they give the sigil back",
    "covenant.id": "a covenant's own row, which no character's delete touches",
    "overflow.record_id": "what no table places yet, which goes with them",
}
#: Every kind of record, and how it may name a character.
KINDS_NAME_THEM = {
    "character": "sigil_holder_id, in LINKS",
    "covenant": "never",
}
#: Every field of a character, by what the delete message calls it.
SAID = {
    "Their sheet": "id name covenant_id owner type play_state states known "
    "storyguide_id creation_ledger intelligence perception presence "
    "communication strength stamina dexterity quickness armor_protection "
    "encumbrance confidence_gained confidence_spent confidence_raises "
    "personality_traits reputations sigil_holder_id wizard_sigil",
    "description": "concept house tradition_id tradition_name mythic_kind "
    "year_of_birth apprenticed_at abandoned_at player_name birth_name "
    "race_nationality place_of_origin religion title_profession height weight "
    "hair eyes handedness appearance biography",
    "Abilities": "abilities",
    "Virtues and Flaws": "virtues_and_flaws",
    "Arts": "arts",
    "spells": "spells",
    "Secrets": "secrets",
    "notes": "private_notes",
    "portrait": "portrait",
}


def test_what_a_character_holds_is_not_deleted_unsaid(path: Path):
    """It can't see a character's id kept in the JSON body of a kind already
    listed, a column that names one without REFERENCES, or something new inside
    a field already listed: whoever adds one of those must ask this too."""
    with closing(sqlite3.connect(path)) as raw:
        tables = raw.execute("SELECT name FROM sqlite_schema WHERE type = 'table'")
        links = {
            f"{table}.{column}"
            for (table,) in tables.fetchall()
            for _, _, target, column, *_ in raw.execute(
                f"PRAGMA foreign_key_list({table})"
            )
            if target in ("record", "character") and column != "kind"
        }
    with SagaReader.open(path) as saga:
        form = DeleteCharacterForm(character_id="bens").request(
            saga, Viewer("sg", "storyguide"), load_definitive_edition()
        )
        assert form is not None
        says = form.asks({}).says
    listed = {name for names in SAID.values() for name in names.split()}
    decide = (
        "Decide what deleting a character does to {}, say it in the delete message "
        "(DeleteCharacterForm in armarius/port/deleting.py), and list it here."
    )
    for found, known in (
        (links, set(LINKS)),
        ({kind.name for kind in KINDS}, set(KINDS_NAME_THEM)),
        ({field.name for field in fields(Character)}, listed),
    ):
        assert not found - known, decide.format(sorted(found - known))
        assert not known - found, f"No longer stored: {sorted(known - found)}."
    for words in SAID:
        assert words in says, f"The delete message no longer says {words!r}."
