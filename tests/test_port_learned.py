"""Learning Hermetic magic In Play, at the port: the spells and Arts a sheet
offers, and what it says beside the Casting Scores.

Books cited, all Ars Magica Fifth Edition: Definitive Edition:
- Lab Totals, and the highest level a spell may be to learn it: pp. 250-251
- Deficient Form: p. 125
- Magical Foci: p. 94
- Being attuned to a second realm's auras: p. 236
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import (
    assert_refused_unchanged,
    made_up_pack,
    new_saga,
    taken_as,
    writer_on,
)
from rules_kit import put_record, switch_rule
from test_port_apprenticeship import (
    ANA,
    BALL,
    BEN,
    CATALOG,
    LIGHTNING,
    MARCUS,
    PALM,
    PILUM,
)

from armarius.catalog import Spell
from armarius.commands import Applied, Create, Desk, Put, RecordsRead, Seat
from armarius.port import (
    FormRequest,
    SectionView,
    Ticked,
    character_sheet,
)
from armarius.port.filters import Narrowing
from armarius.port.learned import EditArtsForm, LearnSpellsForm
from armarius.records import ArtXp, Character, TakenEntry
from armarius.rules import Place, RuleContext, learning_limit
from armarius.rules.auras import aura_on_magic
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader

PLAYED = replace(MARCUS, play_state="In Play")
LEARN = LearnSpellsForm(character_id=PLAYED.id)
STUDY = EditArtsForm(character_id=PLAYED.id)
DEFICIENT = taken_as("vf_deficient_form", "ignem", copy_id="v2")


def with_held(*held: TakenEntry) -> Character:
    return replace(PLAYED, virtues_and_flaws=(*PLAYED.virtues_and_flaws, *held))


def _asked(
    path: Path, form: LearnSpellsForm | EditArtsForm, viewer: Viewer = DESKTOP
) -> FormRequest | None:
    with SagaReader.open(path) as saga:
        return form.request(saga, viewer, CATALOG)


def _sections(path: Path, viewer: Viewer = DESKTOP) -> dict[str, SectionView]:
    with SagaReader.open(path) as saga:
        sheet = character_sheet(saga, viewer, PLAYED.id, CATALOG)
    assert sheet is not None
    return {each.key: each for each in sheet.sections}


def _saved(path: Path) -> Character:
    with SagaReader.open(path) as saga:
        return saga.get(Character, PLAYED.id).record


def _spell(id: str) -> Spell:
    found = CATALOG.get(id)
    assert isinstance(found, Spell)
    return found


SG = Viewer("sg", "storyguide")
UNTAUGHT = replace(PLAYED, virtues_and_flaws=(TakenEntry(id="vf_the_gift"),))


@pytest.mark.parametrize(
    ("who", "viewer", "may"),
    [
        (PLAYED, DESKTOP, True),
        (PLAYED, ANA, True),
        (PLAYED, SG, True),
        (PLAYED, BEN, False),
        # One still In Creation learns on the worksheet, and one who can't work
        # Hermetic magic learns none.
        (MARCUS, DESKTOP, False),
        (MARCUS, ANA, False),
        (UNTAUGHT, DESKTOP, False),
    ],
)
def test_who_is_offered_spells_and_arts_in_play(
    tmp_path: Path, who: Character, viewer: Viewer, may: bool
) -> None:
    path = new_saga(tmp_path, who)
    sections = _sections(path, viewer)
    offered = {
        (key, act.label) for key in ("arts", "spells") for act in sections[key].acts
    }
    assert offered == ({("arts", "Edit"), ("spells", "Add")} if may else set())
    for form in (LEARN, STUDY):
        assert (_asked(path, form, viewer) is not None) == may


def test_spells_are_learned_in_play_and_one_over_the_lab_total_is_marked(
    tmp_path: Path,
) -> None:
    path = new_saga(tmp_path, PLAYED)
    request = _asked(path, LEARN)
    assert request is not None and request.title == "Add Spells: Marcus"
    asked = request.asked()
    (question,) = asked.questions
    assert question.listing is not None and asked.problem
    offered = {entry.key: entry for entry in question.listing.entries}
    assert not {BALL, PALM} & set(offered)
    pilum, lightning = offered[PILUM], offered[LIGHTNING]
    assert (pilum.cells[0], lightning.cells[0]) == (
        "Pilum of Fire",
        "✘ The Incantation of Lightning",
    )
    assert Narrowing().lets_through(pilum)
    assert not Narrowing().lets_through(lightning)
    assert Narrowing(show_all=True).lets_through(lightning)
    assert [group.key for group in question.listing.groups][:2] == ["animal", "aquam"]

    ticks = (Ticked(value=PILUM), Ticked(value=LIGHTNING))
    both = request.asked({"entries": ticks})
    assert (both.confirm, both.problem) == ("Add 2", "")
    assert request.asked({"entries": (*ticks, *ticks)}).confirm == "Add 2"
    # A Remote seat sends no more than 500 letters of what was done.
    every = tuple(Ticked(value=id) for id in offered)
    assert _words(request, ticks) == (
        "Marcus learned Pilum of Fire, The Incantation of Lightning."
    )
    assert _words(request, every) == f"Marcus learned {len(every)} spells."
    with writer_on(path) as writer:
        # Overtaken by another's change, it is refused and nothing is lost.
        put_record(writer, replace(PLAYED, stamina=1), 1, "Marcus trained.")
        assert_refused_unchanged(
            writer, path, request.command({"entries": ticks}), reason="stale"
        )
        again = _asked(path, LEARN)
        assert again is not None
        learnt = writer.submit(again.command({"entries": ticks})).result(10)
        assert isinstance(learnt, Applied)
    kept = _saved(path)
    assert kept.stamina == 1
    assert [each.id for each in kept.spells] == [PALM, BALL, PILUM, LIGHTNING]


def _words(request: FormRequest, ticks: tuple[Ticked, ...]) -> str:
    command = request.command({"entries": ticks})
    assert isinstance(command, Put)
    return command.words


def test_no_edit_teaches_hermetic_magic_to_one_who_cant_work_it(
    tmp_path: Path,
) -> None:
    path = new_saga(tmp_path, UNTAUGHT)
    more = replace(UNTAUGHT, arts=(*UNTAUGHT.arts, ArtXp(art="vim", xp=1)))
    known = replace(UNTAUGHT, spells=(*UNTAUGHT.spells, TakenEntry(id=PILUM)))
    read = RecordsRead({UNTAUGHT.id: 1})
    with writer_on(path) as writer:
        writer.admit("ana", "player")
        for then in (more, known):
            for actor in (Seat("ana"), Desk()):
                edit = Put(actor=actor, read=read, record=then, words="Learned.")
                assert_refused_unchanged(writer, path, edit, reason="invalid")
            made = Create(actor=Desk(), record=replace(then, id=""), words="Made.")
            assert_refused_unchanged(writer, path, made, reason="invalid")


def test_one_barred_from_improving_arts_still_learns_spells(tmp_path: Path) -> None:
    """DE p. 146 names each apart: working Hermetic magic, and improving Arts."""
    idle = {"id": "vf_idle", "kind": "flaw", "name": "Idle", "size": "minor"}
    idle |= {"category": "general"}
    idle |= {"facts": [{"name": "barred_from", "target": "improving_arts"}]}
    catalog = made_up_pack(tmp_path, idle, base=CATALOG)
    path = new_saga(tmp_path, with_held(TakenEntry(id="vf_idle", copy_id="v2")))
    with SagaReader.open(path) as saga:
        sheet = character_sheet(saga, DESKTOP, PLAYED.id, catalog)
        assert STUDY.request(saga, DESKTOP, catalog) is None
        assert LEARN.request(saga, DESKTOP, catalog) is not None
    assert sheet is not None
    acts = {each.key: each.acts for each in sheet.sections}
    assert (acts["arts"], len(acts["spells"])) == ((), 1)


def test_arts_are_edited_in_play_and_say_what_each_buys(tmp_path: Path) -> None:
    path = new_saga(tmp_path, PLAYED)
    request = _asked(path, STUDY)
    assert request is not None and request.title == "Edit Arts"
    asked = request.asked()
    assert len(asked.questions) == 15
    assert (asked.questions[0].label, asked.questions[0].now) == ("Creo (Cr) XP", 45)
    techniques, forms = asked.says.split("\n")
    assert techniques.startswith("Cr 9 (next at 55) In 0 (next at 1) ")
    # Affinity makes 36 count as 54, so 37 is the first to count as 55.
    assert "Ig 9 (next at 37)" in forms
    assert request.asked({"creo": -1}).problem == "XP can't be negative."

    with writer_on(path) as writer:
        kept = {each.key: each.now for each in asked.questions}
        command = request.command({**kept, "creo": 55, "ignem": 0, "vim": 1})
        assert isinstance(writer.submit(command).result(10), Applied)
    assert _saved(path).arts == (ArtXp(art="creo", xp=55), ArtXp(art="vim", xp=1))


def test_what_changes_a_casting_total_is_said_beside_the_scores(
    tmp_path: Path,
) -> None:
    focus = taken_as("vf_major_magical_focus", "fire", copy_id="v3")
    faerie = TakenEntry(id="vf_faerie_magic", copy_id="v4")
    path = new_saga(tmp_path, with_held(DEFICIENT, focus, faerie))
    scores = _sections(path)["casting_scores"]
    assert scores.notes == (
        "Ignem: Casting Totals are halved after the die, marked ½ "
        "(Deficient Form, DE p. 125).",
        "Magical Focus: fire. Where a spell is within it, the lowest applicable "
        "Art counts again (DE p. 94).",
        "Faerie Magic: a Faerie aura helps as much as a Magic one, and neither "
        "adds botch dice (DE p. 236).",
    )
    cells = {entry.key: entry.cells[2] for entry in scores.entries}
    assert (cells["creo ignem"], cells["creo aquam"]) == ("18 ½", "9")

    # The focus is said only while the saga plays by it.
    with writer_on(path) as writer:
        assert isinstance(switch_rule(writer, "magical_focus", on=False), Applied)
    notes = _sections(path)["casting_scores"].notes
    assert not any("Focus" in note for note in notes) and len(notes) == 2


@pytest.fixture(name="context_of")
def context_of_fixture(tmp_path: Path) -> Callable[[Character], RuleContext]:
    with SagaReader.open(new_saga(tmp_path, PLAYED)) as saga:
        info = saga.info()
    return lambda who: RuleContext(
        saga=info,
        character=who,
        place=Place(realm="faerie", aura=5),
        catalog=CATALOG,
    )


def test_a_lab_total_limits_what_is_learned_and_a_deficient_form_halves_it(
    context_of: Callable[[Character], RuleContext],
) -> None:
    pilum = _spell(PILUM)
    # Creo 9 + Ignem 9 + Intelligence 2 + Magic Theory 3, whatever the aura.
    assert learning_limit(context_of(PLAYED), pilum).total == 23
    assert learning_limit(context_of(with_held(DEFICIENT)), pilum).total == 11
    lightning = _spell(LIGHTNING)
    assert learning_limit(context_of(with_held(DEFICIENT)), lightning).total == 14


def test_faerie_magic_is_helped_by_a_faerie_aura_as_by_a_magic_one(
    context_of: Callable[[Character], RuleContext],
) -> None:
    helped, foreign = aura_on_magic(context_of(PLAYED))
    assert ([line.amount for line in helped], len(foreign)) == ([2], 1)
    attuned = with_held(TakenEntry(id="vf_faerie_magic", copy_id="v4"))
    helped, foreign = aura_on_magic(context_of(attuned))
    assert ([line.amount for line in helped], foreign) == ([5], ())
