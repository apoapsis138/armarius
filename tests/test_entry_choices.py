"""What whoever takes a Virtue or Flaw chooses: each blank filled with what may
fill it, saved with the copy held, and read by the rules that it aims.

Books cited, all in Ars Magica Fifth Edition: Definitive Edition:
- Great (Characteristic): p. 83
- Puissant Ability and Puissant Art: p. 105
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from conftest import INFO, ref, taken_as, writer_on
from creation_kit import (  # noqa: F401
    ANA,
    drop,
    edit,
    everything,
    held,
    path_fixture,
    seed,
    send,
    step_of,
    strict_fixture,
)

from armarius.catalog import Ability, EntryRef, load_definitive_edition
from armarius.commands import (
    Applied,
    BuyCharacteristics,
    Create,
    Desk,
    Put,
    RecordsRead,
    Refused,
    TakeVirtueOrFlaw,
)
from armarius.records import CHARACTERISTICS, AbilityXp, ArtXp, Chosen
from armarius.rules import (
    NO_AURA,
    Breakdown,
    RuleContext,
    ability_score_total,
    art_total,
    characteristic_total,
)

SHIPPED = load_definitive_edition()
GREAT = "vf_great_characteristic"


def now_of(path: Path) -> RuleContext:
    return RuleContext(
        saga=INFO, character=held(path)[0], place=NO_AURA, catalog=SHIPPED
    )


def from_entries(total: Breakdown) -> list[tuple[str, int, int]]:
    """Each line a Virtue or Flaw put in the total: its words, amount and page."""
    return [
        (line.label, line.amount, line.citation.page)
        for line in total.lines
        if line.source_id.startswith("vf_")
    ]


def test_a_chosen_characteristic_rises_to_the_most_it_may_and_no_other_does(
    path: Path,
):
    """DE p. 83: one step for each copy, twice at most for one Characteristic,
    from a score of at least +3 and never past +5."""
    with writer_on(path) as writer:
        writer.admit("ana", "player")
        edit(writer, path, strength=3, stamina=2)
        for score in (4, 5):
            took = send(writer, path, TakeVirtueOrFlaw, entry=ref(GREAT, "strength"))
            step = step_of(took, "What Great (Strength) requires")
            assert isinstance(took, Applied) and step is None
            # Each is read from the saga file, so the choice was saved.
            strength = characteristic_total(now_of(path), "strength")
            assert strength.total == score
        assert from_entries(strength) == [("Great (Strength)", 1, 83)] * 2
        before = everything(path)
        again = send(writer, path, TakeVirtueOrFlaw, entry=ref(GREAT, "strength"))
        assert isinstance(again, Refused) and "2 times" in again.words
        assert everything(path) == before
        for other in CHARACTERISTICS:
            if other != "strength":
                assert not from_entries(characteristic_total(now_of(path), other))

        # One it is not yet for is saved, and says so until the score allows it.
        took = send(writer, path, TakeVirtueOrFlaw, entry=ref(GREAT, "stamina"))
        step = step_of(took, "What Great (Stamina) requires")
        assert step and (step.mark, step.citation.page) == ("✘", 83)
        assert "+3" in step.words and "+2" in step.words
        bought = send(writer, path, BuyCharacteristics, scores={"stamina": 3})
        assert step_of(bought, "What Great (Stamina) requires") is None

        assert isinstance(drop(writer, path, GREAT, "strength"), Applied)
        assert characteristic_total(now_of(path), "strength").total == 4


def _ability(context: RuleContext, held: AbilityXp) -> Breakdown:
    entry = SHIPPED.get(held.id)
    assert isinstance(entry, Ability)
    return ability_score_total(context, entry, detail=held.detail)


def test_a_puissant_virtue_adds_to_the_one_chosen_alone(path: Path):
    """DE p. 105: +2 to one Ability and +3 to one Art. An Ability with a blank
    of its own is chosen with what fills it."""
    rhine = Chosen(blank="ability", value="ab_area_lore", detail="Rhine")
    with writer_on(path) as writer:
        writer.admit("ana", "player")
        lores = tuple(
            AbilityXp(id="ab_area_lore", detail=d, xp=5) for d in ("Rhine", "Bath")
        )
        plain = tuple(AbilityXp(id=key, xp=5) for key in ("ab_guile", "ab_swim"))
        arts = tuple(ArtXp(art=art, xp=1) for art in ("ignem", "creo"))
        edit(writer, path, type="magus", abilities=(*lores, *plain), arts=arts)
        for entry in (
            ref("vf_puissant_ability", "ab_guile"),
            EntryRef(id="vf_puissant_ability", choices=(rhine,)),
            ref("vf_puissant_art", "ignem"),
        ):
            took = send(writer, path, TakeVirtueOrFlaw, entry=entry)
            assert isinstance(took, Applied)
    now = now_of(path)
    added = [from_entries(_ability(now, one)) for one in (*lores, *plain)]
    assert added == [
        [("Puissant Area Lore: Rhine", 2, 105)],
        [],
        [("Puissant Guile", 2, 105)],
        [],
    ]
    cited = characteristic_total(now, "stamina").lines[0].citation
    assert from_entries(art_total(now, "ignem", cited)) == [("Puissant Ignem", 3, 105)]
    assert from_entries(art_total(now, "creo", cited)) == []


WRONG = {
    "nothing chosen": (ref(GREAT), "needs its characteristic chosen"),
    "no such answer": (ref(GREAT, "luck"), "can't be its characteristic"),
    "words for an id": (ref("vf_puissant_art", "Ignem"), "can't be its art"),
    "a technique's name for an Ability": (
        ref("vf_puissant_ability", "creo"),
        "can't be its ability",
    ),
    "an Ability with its own blank empty": (
        ref("vf_puissant_ability", "ab_area_lore"),
        "Say which",
    ),
    "no such blank": (ref("vf_tough", "hide"), "nothing to fill in"),
    "one blank twice": (
        EntryRef(
            id=GREAT,
            choices=(*ref(GREAT, "stamina").choices, *ref(GREAT, "strength").choices),
        ),
        "made once",
    ),
    "the old single answer": (EntryRef(id=GREAT, detail="stamina"), "no such choice"),
}


@pytest.mark.parametrize(("entry", "words"), WRONG.values(), ids=WRONG)
def test_a_choice_that_cant_fill_its_blank_is_refused_however_it_is_made(
    path: Path, entry: EntryRef, words: str
):
    """Taking it, and any edit that would add it, the storyguide's included. An
    edit may leave a blank empty, as one saved before it was asked for is."""
    copy = taken_as(entry.id)
    copy = replace(copy, detail=entry.detail, choices=entry.choices)
    with writer_on(path) as writer:
        writer.admit("ana", "player")
        before, (now, read) = everything(path), held(path)
        asked = [send(writer, path, TakeVirtueOrFlaw, entry=entry)]
        if entry.choices or entry.detail:
            edited = replace(now, virtues_and_flaws=(copy,))
            made = replace(edited, id="")
            for command in (
                Put(actor=Desk(), read=read, record=edited, words="Set."),
                Create(actor=Desk(), read=RecordsRead({}), record=made, words="Made."),
            ):
                asked.append(writer.submit(command).result(10))
        for result in asked:
            assert isinstance(result, Refused) and result.reason == "invalid"
            assert words in result.words and "_" not in result.words
        assert everything(path) == before


def test_what_was_saved_before_choices_were_reads_as_it_did(path: Path):
    """A focus's subject was its `detail`, and is still what it is on. A name
    where an id is now asked for changes no total. Either may be kept in an
    edit of something else, and no more of it added."""
    focus = replace(taken_as("vf_minor_magical_focus", copy_id="a"), detail="candles")
    art = replace(taken_as("vf_puissant_art", copy_id="b"), detail="Perdo")
    saved = replace(held(path)[0], virtues_and_flaws=(focus, art), type="magus")
    seed(path, saved)
    now = now_of(path)
    assert [SHIPPED.label(one) for one in now.character.virtues_and_flaws] == [
        "Minor Magical Focus (candles)",
        "Puissant Perdo",
    ]
    cited = characteristic_total(now, "stamina").lines[0].citation
    assert from_entries(art_total(now, "perdo", cited)) == []
    with writer_on(path) as writer:
        edit(writer, path, stamina=2)
        kept, read = held(path)
        assert kept == replace(saved, stamina=2)
        more = (*kept.virtues_and_flaws, replace(focus, copy_id=""))
        added = Put(
            actor=Desk(),
            read=read,
            record=replace(kept, virtues_and_flaws=more),
            words="Set.",
        )
        assert isinstance(writer.submit(added).result(10), Refused)
