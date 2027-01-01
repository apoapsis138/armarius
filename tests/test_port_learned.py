"""Learning Hermetic magic In Play, at the port: the spells and Arts a sheet
offers, and what it says beside the Casting Scores.

Books cited, all Ars Magica Fifth Edition: Definitive Edition:
- Lab Totals, and the highest level a spell may be to learn it: pp. 249, 251
- Deficient Form: p. 125
- Magnitude: p. 301
- Magical Foci: p. 94
- Being attuned to a second realm's auras: p. 236
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import (
    Falls,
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

from armarius.catalog import Catalog, Citation, OutOfPlay, Spell
from armarius.commands import (
    MOST_WORDS,
    Applied,
    CastSpell,
    Create,
    Desk,
    Put,
    RecordsRead,
    Seat,
)
from armarius.port import (
    Entry,
    FormRequest,
    SectionView,
    Ticked,
    character_sheet,
)
from armarius.port.filters import Narrowing
from armarius.port.learned import EditArtsForm, LearnSpellsForm
from armarius.port.spell_focus import EditSpellForm
from armarius.records import ArtXp, Character, TakenEntry
from armarius.rules import (
    NO_AURA,
    ActingAura,
    RuleContext,
    learning_limit,
    magnitude,
    switched,
)
from armarius.rules.auras import aura_on_magic
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader

PLAYED = replace(MARCUS, play_state="In Play")
LEARN = LearnSpellsForm(character_id=PLAYED.id)
STUDY = EditArtsForm(character_id=PLAYED.id)
FOCUS = taken_as("vf_major_magical_focus", "fire", copy_id="focus")
DEFICIENT = taken_as("vf_deficient_form", "ignem", copy_id="v2")


def with_held(*held: TakenEntry) -> Character:
    return replace(PLAYED, virtues_and_flaws=(*PLAYED.virtues_and_flaws, *held))


def _asked(
    path: Path,
    form: LearnSpellsForm | EditArtsForm | EditSpellForm,
    viewer: Viewer = DESKTOP,
) -> FormRequest | None:
    with SagaReader.open(path) as saga:
        return form.request(saga, viewer, CATALOG)


def _sections(
    path: Path, viewer: Viewer = DESKTOP, catalog: Catalog = CATALOG
) -> dict[str, SectionView]:
    with SagaReader.open(path) as saga:
        sheet = character_sheet(saga, viewer, PLAYED.id, catalog)
    assert sheet is not None
    return {each.key: each for each in sheet.sections}


def _saved(path: Path) -> Character:
    with SagaReader.open(path) as saga:
        return saga.get(Character, PLAYED.id).record


def _spell(id: str) -> Spell:
    found = CATALOG.get(id)
    assert isinstance(found, Spell)
    return found


PILUM_OF_FIRE = _spell(PILUM)
SG = Viewer("sg", "storyguide")
UNTAUGHT = replace(PLAYED, virtues_and_flaws=(TakenEntry(id="vf_the_gift"),))


@pytest.mark.parametrize(
    ("who", "viewer", "may"),
    [
        (PLAYED, DESKTOP, {"arts", "spells"}),
        # A player's Arts improve as a season ends.
        (PLAYED, ANA, {"spells"}),
        (PLAYED, SG, {"arts", "spells"}),
        (PLAYED, BEN, set()),
        # One still In Creation learns on the worksheet, and one who can't work
        # Hermetic magic learns none.
        (MARCUS, DESKTOP, set()),
        (MARCUS, ANA, set()),
        (UNTAUGHT, DESKTOP, set()),
    ],
)
def test_who_is_offered_spells_and_arts_in_play(
    tmp_path: Path, who: Character, viewer: Viewer, may: set[str]
) -> None:
    path = new_saga(tmp_path, who)
    sections = _sections(path, viewer)
    offered = {
        (key, act.label) for key in ("arts", "spells") for act in sections[key].acts
    }
    labels = {"arts": "Edit", "spells": "Add"}
    assert offered == {(key, labels[key]) for key in may}
    for key, form in (("spells", LEARN), ("arts", STUDY)):
        assert (_asked(path, form, viewer) is not None) == (key in may)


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
    assert not question.listing.headed

    ticks = (Ticked(value=PILUM), Ticked(value=LIGHTNING))
    both = request.asked({"entries": ticks})
    assert (both.confirm, both.problem) == ("Add 2", "")
    assert request.asked({"entries": (*ticks, *ticks)}).confirm == "Add 2"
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


def test_a_house_rule_spell_is_said_to_be_one(tmp_path: Path) -> None:
    cited = Citation(book="Covenants", page=50, verified=False)
    ours = replace(PILUM_OF_FIRE, id="cr:spell_ours", name="Ours", citation=cited)
    catalog = Catalog({**CATALOG.entries, ours.id: ours})
    with SagaReader.open(new_saga(tmp_path, PLAYED)) as saga:
        request = LEARN.request(saga, DESKTOP, catalog)
    assert request is not None
    (question,) = request.asked().questions
    assert question.listing is not None
    sources = {
        entry.key: entry.details.note
        for entry in question.listing.entries
        if entry.details
    }
    assert sources[ours.id] == "From Covenants, p. 50 (House rule)."
    assert sources[PILUM].endswith("(catalog spell, read-only).")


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
    who = _saved(path)
    more = replace(who, arts=(*who.arts, ArtXp(art="vim", xp=1)))
    known = replace(who, spells=(*who.spells, TakenEntry(id=PILUM)))
    with writer_on(path, catalog=catalog) as writer:
        read = RecordsRead({who.id: 1})
        edit = Put(actor=Desk(), read=read, record=more, words="Studied.")
        assert_refused_unchanged(writer, path, edit, reason="invalid")
        learnt = writer.submit(replace(edit, record=known)).result(10)
        assert isinstance(learnt, Applied)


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


def test_what_is_told_of_a_long_name_is_cut_to_what_a_seat_may_send(
    tmp_path: Path,
) -> None:
    path = new_saga(tmp_path, replace(PLAYED, name="M" * 400))
    request = _asked(path, STUDY)
    assert request is not None
    command = request.command({q.key: 5 for q in request.asked().questions})
    assert isinstance(command, Put)
    assert len(command.words) == MOST_WORDS and command.words.endswith("…")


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

    said = scores.notes
    for rule, left in (("magical_focus", said[::2]), ("realm_interaction", said[:1])):
        with writer_on(path) as writer:
            assert isinstance(switch_rule(writer, rule, on=False), Applied)
        assert _sections(path)["casting_scores"].notes == left


def _virtue(id: str, **more: object) -> dict[str, object]:
    kind = {"kind": "virtue", "size": "minor", "category": "general"}
    return {"id": id, "name": id.removeprefix("vf_").title(), **kind, **more}


def test_a_virtue_that_changes_casting_is_said_with_what_it_adds(
    tmp_path: Path,
) -> None:
    def adds(amount: int, **more: object) -> dict[str, object]:
        when = {"kind": "circumstance", "circumstance": "exact_casting_method"}
        always = {"total": "formulaic_casting", "amount": amount}
        return {**always, "when": when, **more} if more else always

    made = (
        _virtue("vf_steady", modifiers=[adds(5)]),
        _virtue("vf_outdone", modifiers=[adds(3, kind="unstacked")]),
        _virtue("vf_fickle", modifiers=[adds(-1, amount_to=-3)]),
        _virtue("vf_infernal", facts=[{"name": "attuned_to", "realm": "infernal"}]),
    )
    catalog = made_up_pack(tmp_path, *made, base=CATALOG)
    shipped = ("vf_method_caster", "vf_cyclic_magic_positive", "vf_short_ranged_magic")
    ids = (*(str(each["id"]) for each in made), *shipped)
    held = (TakenEntry(id=id, copy_id=f"c{at}") for at, id in enumerate(ids))
    path = new_saga(tmp_path, with_held(*held))
    with SagaReader.open(path) as saga:
        sheet = character_sheet(saga, DESKTOP, PLAYED.id, catalog)
    assert sheet is not None
    (notes,) = (s.notes for s in sheet.sections if s.key == "casting_scores")
    assert sorted(notes) == [
        "Cyclic Magic (positive): +3 to the Casting Score when it applies (DE p. 75).",
        "Fickle: −1 to −3 to the Casting Total when it applies (House Rules, p. 9).",
        "Infernal: an Infernal aura helps as much as a Magic one, and neither adds "
        "botch dice (House Rules, p. 9).",
        "Method Caster: +3 to the Casting Total when it applies (DE p. 98).",
        "Short-Ranged Magic: Casting Totals are halved when it applies (DE p. 144).",
        "Steady: +5 to the Casting Total (House Rules, p. 9).",
    ]


def test_a_deficient_form_halves_only_the_casts_that_add_it(tmp_path: Path) -> None:
    who = with_held(DEFICIENT)
    who = replace(who, spells=(*who.spells, TakenEntry(id=LIGHTNING)))
    path = new_saga(tmp_path, who)
    totals = list[int]()
    with writer_on(path, dice=Falls(4, 4)) as writer:
        for spell_id in (BALL, LIGHTNING):
            cast = CastSpell(
                actor=Desk(),
                read=RecordsRead({who.id: 1}),
                character_id=who.id,
                spell_id=spell_id,
                place=NO_AURA,
                mode="simple",
                botch_adjustment=0,
                within_focus=False,
            )
            done = writer.submit(cast).result(10)
            assert isinstance(done, Applied)
            totals += [roll.total for roll in done.rolls]
    # Creo 9 + Ignem 9 + the die's 4, halved; and Creo 9 + the die's 4.
    assert totals == [11, 13]


@pytest.fixture(name="context_of")
def context_of_fixture(tmp_path: Path) -> Callable[[Character], RuleContext]:
    with SagaReader.open(new_saga(tmp_path, PLAYED)) as saga:
        info = saga.info()
    return lambda who: RuleContext(
        saga=info,
        character=who,
        aura=ActingAura(realm="faerie", rating=5),
        catalog=CATALOG,
    )


def test_a_lab_total_limits_what_is_learned_and_a_deficient_form_halves_it(
    context_of: Callable[[Character], RuleContext],
) -> None:
    pilum = PILUM_OF_FIRE
    # Creo 9 + Ignem 9 + Intelligence 2 + Magic Theory 3, whatever the aura.
    assert learning_limit(context_of(PLAYED), pilum, within_focus=False).total == 23
    assert (
        learning_limit(
            context_of(with_held(DEFICIENT)), pilum, within_focus=False
        ).total
        == 11
    )
    lightning = _spell(LIGHTNING)
    assert (
        learning_limit(
            context_of(with_held(DEFICIENT)), lightning, within_focus=False
        ).total
        == 14
    )


def test_faerie_magic_is_helped_by_a_faerie_aura_as_by_a_magic_one(
    context_of: Callable[[Character], RuleContext],
) -> None:
    helped, foreign = aura_on_magic(context_of(PLAYED))
    assert ([line.amount for line in helped], len(foreign)) == ([2], 1)
    attuned = with_held(TakenEntry(id="vf_faerie_magic", copy_id="v4"))
    helped, foreign = aura_on_magic(context_of(attuned))
    ((aura,), none) = helped, foreign
    assert (aura.amount, aura.citation.page, none) == (5, 236, ())
    context = context_of(attuned)
    off = switched(context.saga, "realm_interaction", on=False)
    assert aura_on_magic(replace(context, saga=off)) == ((), ())


def test_a_spells_magnitude_rounds_up() -> None:
    assert [magnitude(level) for level in (1, 5, 6, 20)] == [1, 1, 2, 4]


ARC = "spell_arc_of_fiery_ribbons"
BENEATH = (
    "† Within Magical Focus: fire. Its lowest applicable Art, a requisite "
    "included, counts again (DE p. 94)."
)


def test_a_chosen_spell_is_learned_as_within_the_focus(tmp_path: Path) -> None:
    path = new_saga(tmp_path, with_held(FOCUS))
    request = _asked(path, LEARN)
    assert request is not None

    def arc(*ticks: Ticked) -> tuple[str, str, bool, str]:
        (question,) = request.asked({"entries": ticks}).questions
        assert question.listing is not None
        (row,) = (each for each in question.listing.entries if each.key == ARC)
        assert row.details is not None
        limit = {fact.label: fact.value for fact in row.details.facts}["Your limit"]
        return row.cells[0], row.cells[-1], row.is_beyond, limit

    # Creo and Ignem are 9 each, so the lowest again makes 23 into 32.
    over = "✘ level 25, limit 23; 32 within my Focus"
    assert arc() == ("✘ Arc of Fiery Ribbons", "DE", False, over)
    (question,) = request.asked().questions
    assert question.also is None and request.asked().says
    plain = Ticked(value=ARC)
    asked = request.asked({"entries": (plain, Ticked(value=PILUM))})
    also = asked.questions[0].also
    assert also is not None and asked.says == ""
    assert also.heading == "Within Magical Focus: fire"
    assert list(also.names.values()) == ["Arc of Fiery Ribbons", "Pilum of Fire"]
    within = plain.saying(also.key, yes=True)
    assert within.saying(also.key, yes=False) == plain
    assert arc(within) == (
        "Arc of Fiery Ribbons",
        "DE  · Focus",
        False,
        "32 within my Focus",
    )
    with writer_on(path) as writer:
        made = request.command({"entries": (within, Ticked(value=PILUM))})
        assert isinstance(writer.submit(made).result(10), Applied)
    kept = {each.id: each.within_focus for each in _saved(path).spells}
    assert kept == {PALM: False, BALL: False, ARC: True, PILUM: False}


def test_a_known_spells_focus_is_changed_and_its_casting_score_counts_it(
    tmp_path: Path,
) -> None:
    marcus = with_held(FOCUS)
    out = TakenEntry(id="ours:spell_palm", within_focus=True)
    path = new_saga(tmp_path, replace(marcus, spells=(*marcus.spells, out)))
    # A mark in a spell's own name says nothing of a Focus, and one out of play
    # has no Casting Score to mark.
    palm = replace(_spell(PALM), name="Palm †")
    ours = {out.id: replace(palm, id=out.id)}
    pack = OutOfPlay(source_id="s", prefix="ours", title="Ours", entries=ours)
    named = Catalog({**CATALOG.entries, PALM: palm}, out_of_play=(pack,))

    def shown(viewer: Viewer = DESKTOP) -> tuple[SectionView, Entry]:
        listed = _sections(path, viewer, named)["spells"]
        (ball,) = (each for each in listed.entries if each.key == BALL)
        return listed, ball

    listed, ball = shown()
    assert (listed.entry_acts, listed.notes) == (("Edit", "Delete"), ())
    assert [each.cells[0] for each in listed.entries].count("Palm †") == 2
    assert ball.cells[-1] == "18"
    assert shown(BEN)[1].acts == ()
    form = ball.acts[0].form
    assert isinstance(form, EditSpellForm)
    request = _asked(path, form, ANA)
    assert request is not None and request.title == "Edit Ball of Abysmal Flame"
    asked = request.asked()
    (question,) = asked.questions
    assert (question.label, question.now) == ("Within my Focus", False)
    assert question.note == (
        "Magical Focus: fire. The lowest applicable Art counts again (DE p. 94)."
    )
    assert asked.says == "Casting Score 27 within my Focus, 18 outside it."
    with writer_on(path) as writer:
        made = request.command({question.key: True})
        assert isinstance(made, Put)
        assert made.words == (
            "Marcus has Ball of Abysmal Flame within their Magical Focus."
        )
        assert isinstance(
            writer.submit(replace(made, actor=Desk())).result(10), Applied
        )
        listed, ball = shown()
        assert (ball.cells[-1], listed.notes) == ("27 †", (BENEATH,))
        assert ball.details is not None
        assert [fact.value for fact in ball.details.facts[-2:]] == ["27 †", "Yes"]
        # The page's Edit was for the spell as it stood before.
        assert _asked(path, form) is None
        # With the rule off the tick stays, and counts for nothing.
        assert isinstance(switch_rule(writer, "magical_focus", on=False), Applied)
    listed, ball = shown()
    assert (ball.cells[-1], listed.notes, listed.entry_acts) == ("18", (), ("Delete",))
    kept = _saved(path)
    assert {each.id: each.within_focus for each in kept.spells}[BALL]
    # So it does once the Focus itself is gone.
    (elsewhere := tmp_path / "gone").mkdir()
    path = new_saga(elsewhere, replace(with_held(), spells=kept.spells))
    listed, ball = shown()
    assert (ball.cells[-1], listed.notes, listed.entry_acts) == ("18", (), ("Delete",))
