"""Deleting a character (docs/threat-model-remote-seats.md, sections 4 and
6): who may, what it refuses and what is left, at the Command seam, and
the form that asks first (its message: tests/test_remote_storyguide.py)."""

from __future__ import annotations

from dataclasses import replace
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
from armarius.commands import Actor, Delete, Desk, RecordsRead, Seat, SingleWriter
from armarius.port import DeleteCharacterForm, character_sheet
from armarius.records import Character
from armarius.seats import DESKTOP, Viewer, seat_view
from armarius.store import SagaReader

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
