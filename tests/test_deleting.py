"""Deleting a character (docs/threat-model-remote-seats.md, sections 4 and
6): who may, what it refuses and what is left, at the Command seam, and
the form that asks first (its message: tests/test_remote_storyguide.py)."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from dataclasses import fields, replace
from pathlib import Path

import pytest
from conftest import assert_refused_unchanged, diary_read, new_saga, writer_on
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
    Delete,
    Desk,
    RecordsRead,
    Seat,
    SingleWriter,
)
from armarius.port import DeleteCharacterForm, character_sheet
from armarius.records import (
    Activity,
    Book,
    Character,
    PlanSubject,
    SeasonPlan,
    VisLot,
)
from armarius.seats import DESKTOP, Viewer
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
            assert diary_read(saga, viewer) == ()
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


@pytest.mark.parametrize(
    ("held", "said"),
    [(0, ""), (1, "Their book is deleted too."), (2, "Their 2 books are deleted too.")],
)
def test_the_books_that_go_with_a_character_are_said(
    tmp_path: Path, held: int, said: str
):
    books = [
        Book(
            id=f"b{at}",
            title="On Owls",
            kind="tractatus",
            subject=PlanSubject(art="creo"),
            quality=6,
            language="Latin",
            character_id="leandro",
        )
        for at in range(held)
    ]
    path = new_saga(tmp_path, LEANDRO, *books)
    with SagaReader.open(path) as saga:
        form = DeleteCharacterForm(character_id="leandro")
        request = form.request(saga, DESKTOP, load_definitive_edition())
    assert request is not None
    says = request.asked({}).says
    assert said in says and ("book" in says) is bool(held)
    assert "vis" not in says


@pytest.mark.parametrize(
    ("pawns", "said"),
    [
        ((1,), "1 pawn of raw vis goes too."),
        ((8, 4), "12 pawns of raw vis go too."),
    ],
)
def test_the_vis_that_goes_with_a_character_is_said(
    tmp_path: Path, pawns: tuple[int, ...], said: str
):
    """However much of it is tainted, it says only how much there is."""
    lots = tuple(
        VisLot(id=f"v{at}", art="vim", pawns=held, taint="taint_infernal")
        for at, held in enumerate(pawns)
    )
    with SagaReader.open(new_saga(tmp_path, replace(LEANDRO, raw_vis=lots))) as saga:
        form = DeleteCharacterForm(character_id="leandro")
        request = form.request(saga, DESKTOP, load_definitive_edition())
    assert request is not None
    says = request.asked({}).says
    assert f"notes, Goals and portrait.\n{said}\n" in says and "Infernal" not in says


def test_the_past_seasons_that_go_with_a_character_are_said(tmp_path: Path):
    """Only those played: a plan for one to come goes unsaid, as it shows nowhere
    but on their own sheet."""
    ahead = SeasonPlan(
        id="ahead",
        character_id="leandro",
        year=1221,
        season="Winter",
        activity=Activity(name="exposure", subjects=(PlanSubject(art="ignem"),)),
    )
    done = replace(ahead, id="done", year=1219, applied=True)
    more = replace(done, id="more", year=1218)
    for plans, said in (
        ((ahead,), ""),
        ((ahead, done), "\nTheir past season goes from the Seasons page too.\n"),
        ((ahead, done, more), "\nTheir past seasons go from the Seasons page too.\n"),
    ):
        folder = tmp_path / str(len(plans))
        folder.mkdir()
        with SagaReader.open(new_saga(folder, LEANDRO, *plans)) as saga:
            form = DeleteCharacterForm(character_id="leandro")
            request = form.request(saga, DESKTOP, load_definitive_edition())
        assert request is not None
        says = request.asked({}).says
        assert said in says and ("Seasons page" in says) is bool(said)


#: Every stored link to a record or a character, and what `Delete` does about it.
LINKS = {
    "calendar_entry.id": "an entry's own row, which no character's delete touches",
    "character.id": "their own row, which goes",
    "character.parens_id": "their name and House are written in its place",
    "character.sigil_holder_id": "refused until they give the sigil back",
    "covenant.id": "a covenant's own row, which no character's delete touches",
    "overflow.record_id": "what no table places yet, which goes with them",
    "place.id": "a Place's own row, which no character's delete touches",
    "book.author_id": "set to nobody, and a book another holds stays as it was",
    "book.maker_id": "set to nobody, so that one another holds is never finished",
    "book.character_id": "the books they hold, which go with them",
    "book.id": "a book's own row, which goes if they hold it",
    "season_plan.character_id": "their own plans, which go with them",
    "season_plan.id": "a plan's own row, which goes if it is theirs",
    "season_plan.teacher_id": "set to nobody, and the other's plan stays",
    "teaching_request.id": "a request's own row, which goes if it is theirs",
    "teaching_request.student_id": "what they asked to be taught, which goes with them",
    "teaching_request.teacher_id": "set to nobody, and the other's request closes",
}
#: Every kind of record, and how it may name a character.
KINDS_NAME_THEM = {
    "book": "character_id, author_id and maker_id, in LINKS",
    "calendar_entry": "never",
    "character": "parens_id and sigil_holder_id, in LINKS; as the medic of another, whose wounds "
    "they then tend no more",
    "covenant": "never",
    "place": "never",
    "season_plan": "character_id and teacher_id, in LINKS",
    "teaching_request": "student_id and teacher_id, in LINKS",
}
#: Every field of a character, by what the delete message calls it.
SAID = {
    "Their sheet": "id default_plan name covenant_id owner type play_state states conditions known "
    "storyguide_id creation_ledger intelligence perception presence "
    "communication strength stamina dexterity quickness "
    "confidence_gained confidence_spent confidence_raises "
    "personality_traits reputations gear raw_vis tainted_vis_used vis_hungers "
    "sigil_holder_id wizard_sigil "
    "short_term_fatigue long_term_fatigue not_resting travelling_hard "
    "travelling_on_foot baneful_circumstances fatigue_counts_from "
    "tonights_sleep night_terrors_sleeping_until reserves_on reserves_used_on "
    "lingering_injury_aggravated "
    "last_bound_check "
    "wounds days_hurt chirurgeon physician magical_aid incapacitated_penalty dead_on death_cause death_past_soak epitaph death_prophecy_met",
    "description": "concept house tradition_id tradition_name mythic_kind "
    "parens_id parens_name parens_house year_of_birth apprenticed_at abandoned_at seasons_start_age player_name birth_name "
    "race_nationality place_of_origin religion title_profession height weight "
    "hair eyes handedness appearance biography",
    "Abilities": "abilities",
    "Virtues and Flaws": "virtues_and_flaws",
    "Arts": "arts scores_then",
    "spells": "spells",
    "Secrets": "secrets",
    "notes": "private_notes",
    "Goals": "goals",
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
            for _, _, target, column, named, *_ in raw.execute(
                f"PRAGMA foreign_key_list({table})"
            )
            if target in ("record", "character") and named != "kind"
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
