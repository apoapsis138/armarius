"""What whoever takes a Virtue or Flaw chooses: each blank filled with what may
fill it, saved with the copy held, and read by the rules that it aims.

Books cited, all in Ars Magica Fifth Edition: Definitive Edition:
- Hermetic Virtues for those with no Gift: pp. 64, 86
- Great (Characteristic): p. 83
- Magian Lineage: p. 92
- Puissant Ability and Puissant Art: p. 105
- Sufi: p. 111
- Flaws with a choice of beings: pp. 139, 148
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import INFO, made_up_pack, ref, taken_as, writer_on
from creation_kit import (  # noqa: F401 - pytest finds the fixtures by name
    checks_of,
    drop,
    edit,
    everything,
    held,
    path_fixture,
    picked,
    seed,
    send,
    step_of,
    strict_fixture,
)

from armarius.catalog import Ability, Catalog, EntryRef, load_definitive_edition
from armarius.commands import (
    Applied,
    BuyCharacteristics,
    ChooseHouse,
    Create,
    Desk,
    Put,
    RecordsRead,
    Refused,
    Result,
    SingleWriter,
    TakeVirtueOrFlaw,
)
from armarius.records import CHARACTERISTICS, AbilityXp, ArtXp, Chosen, TakenEntry
from armarius.rules import (
    NO_AURA,
    Breakdown,
    Check,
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


def lineage(*abilities: str) -> EntryRef:
    """Major Magian Lineage of these three Abilities (DE p. 92)."""
    blanks = ("first ability", "second ability", "third ability")
    chosen = (Chosen(blank=b, value=a) for b, a in zip(blanks, abilities, strict=True))
    return EntryRef(id="vf_major_magian_lineage", choices=tuple(chosen))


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
    "an Ability of another type": (
        lineage("ab_guile", "ab_folk_ken", "ab_second_sight"),
        "must be an Ability of type Arcane or Supernatural",
    ),
    "one Ability for two of its blanks": (
        lineage("ab_magic_lore", "ab_magic_lore", "ab_second_sight"),
        "must differ",
    ),
    "two things for one blank": (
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
    chosen = ref(GREAT, "stamina").choices
    with pytest.raises(ValueError, match="no choices"):
        replace(now, spells=(TakenEntry(id="spell_a", choices=chosen),))


def test_what_was_saved_before_choices_were_reads_as_it_did(path: Path):
    """A focus's subject was its `detail`, and is still what it is on. The name
    of what now has an id stands for that, and a name of nothing changes no
    total. Each may be kept in an edit of something else, and no more of it
    added."""
    focus = replace(taken_as("vf_minor_magical_focus", copy_id="a"), detail="candles")
    art = replace(taken_as("vf_puissant_art", copy_id="b"), detail="Perdo")
    lost = replace(taken_as("vf_puissant_art", copy_id="c"), detail="Luck")
    saved = replace(held(path)[0], virtues_and_flaws=(focus, art, lost), type="magus")
    seed(path, saved)
    now = now_of(path)
    assert [SHIPPED.label(one) for one in now.character.virtues_and_flaws] == [
        "Minor Magical Focus (candles)",
        "Puissant Perdo",
        "Puissant Luck",
    ]
    cited = characteristic_total(now, "stamina").lines[0].citation
    assert from_entries(art_total(now, "perdo", cited)) == [("Puissant Perdo", 3, 105)]
    assert from_entries(art_total(now, "creo", cited)) == []
    with writer_on(path) as writer:
        edit(writer, path, stamina=2)
        kept, read = held(path)
        assert kept == replace(saved, stamina=2)
        before = everything(path)
        again = replace(focus, copy_id="")
        # The second takes the saved copy's place and leaves it another answer.
        moved = (again, taken_as("vf_minor_magical_focus", "x", copy_id="a"))
        for more in ((*kept.virtues_and_flaws, again), (*moved, art, lost)):
            added = Put(
                actor=Desk(),
                read=read,
                record=replace(kept, virtues_and_flaws=more),
                words="Set.",
            )
            assert isinstance(writer.submit(added).result(10), Refused)
        assert everything(path) == before


def the_house(writer: SingleWriter, path: Path) -> Check:
    """The step of their creation that says how their House stands."""
    return next(step for step in checks_of(writer, path) if step.step == "House")


def _of_type(entry: EntryRef, category: str) -> EntryRef:
    return replace(
        entry, choices=(*entry.choices, Chosen(blank="type", value=category))
    )


def test_an_entry_printed_as_either_type_counts_as_the_one_chosen(path: Path):
    """DE p. 111: a Sufi is a Social Status or a Supernatural Virtue, and only a
    Supernatural one is of a realm (DE p. 64)."""
    sufi = EntryRef(id="vf_sufi")
    with writer_on(path) as writer:
        writer.admit("ana", "player")
        unsaid = send(writer, path, TakeVirtueOrFlaw, entry=sufi)
        assert isinstance(unsaid, Refused) and "needs its type" in unsaid.words
        for category, realm in (("social_status", None), ("supernatural", "divine")):
            asked = _of_type(sufi, category)
            other = send(writer, path, TakeVirtueOrFlaw, entry=asked, realm="divine")
            if realm is None:
                assert isinstance(other, Refused) and "of a realm" in other.words
                other = send(writer, path, TakeVirtueOrFlaw, entry=asked)
            assert isinstance(other, Applied)
            [taken] = held(path)[0].virtues_and_flaws
            assert (taken.realm, SHIPPED.label(taken)) == (realm, "Sufi")
            statuses = step_of(other, "Social Status")
            assert statuses and (statuses.mark == "✔") is (realm is None)
            assert isinstance(drop(writer, path, "vf_sufi", category), Applied)


def test_a_general_and_hermetic_flaw_is_open_to_those_with_no_gift(path: Path):
    """DE p. 64 keeps Hermetic Flaws from a companion and a grog, and p. 86 lets
    one with no Gift take what is General as well."""
    demons = ref("vf_unbearable_to_beings", "demons")
    asked = (
        (ref("vf_offensive_to_beings", "faeries"), "✔"),
        (_of_type(demons, "general"), "✔"),
        (_of_type(demons, "hermetic"), "✘"),
    )
    with writer_on(path) as writer:
        writer.admit("ana", "player")
        for who, name in (
            ("companion", "Hermetic Virtues and Flaws"),
            ("grog", "Virtues and Flaws for their type"),
        ):
            for entry, mark in asked:
                edit(writer, path, type=who, virtues_and_flaws=())
                took = send(writer, path, TakeVirtueOrFlaw, entry=entry)
                step = step_of(took, name)
                assert isinstance(took, Applied) and step
                assert (who, step.mark) == (who, mark)


#: What they have already, what they take, and what is said of it: that it must
#: or should be otherwise, or nothing.
ASKS = {
    "both sizes": (
        ("vf_minor_true_love_npc",),
        ref("vf_major_true_love_npc", "true_love"),
        "✘ No one may have both the Major and the Minor True Love.",
    ),
    "both sizes, if the troupe agrees": (
        ("vf_minor_beloved_rival",),
        EntryRef(id="vf_major_beloved_rival"),
        "☞ The troupe should agree before anyone has both the Major and the Minor "
        "Beloved Rival.",
    ),
    "a gift suppressed with none to suppress": (
        (),
        EntryRef(id="vf_suppressed_gift"),
        "✘ Suppressed Gift is only for a character who has The Gift.",
    ),
    "a gift suppressed": (
        ("vf_the_gift",),
        EntryRef(id="vf_suppressed_gift"),
        "✔ Nothing is amiss.",
    ),
    "The Gift, and offensive without the Gentle Gift": (
        ("vf_the_gift",),
        ref("vf_offensive_to_beings", "demons"),
        "✘ A character who has The Gift needs the Gentle Gift to take it.",
    ),
    "a beast's, for a person": (
        (),
        ref("vf_ferocity", "defending the den"),
        "☞ Ferocity is only for an animal.",
    ),
    "a companion who is an Outsider": (
        (),
        ref("vf_minor_outsider", "Jews"),
        "☞ A companion should take the Major Outsider.",
    ),
}


@pytest.mark.parametrize(("has", "takes", "says"), ASKS.values(), ids=ASKS)
def test_what_an_entry_asks_of_whoever_takes_it_is_said(
    path: Path, has: tuple[str, ...], takes: EntryRef, says: str
):
    """DE pp. 80, 120, 139, 140, 146, 147."""
    seed(path, replace(held(path)[0], virtues_and_flaws=tuple(map(taken_as, has))))
    with writer_on(path) as writer:
        writer.admit("ana", "player")
        took = send(writer, path, TakeVirtueOrFlaw, entry=takes)
        assert isinstance(took, Applied), took
        step = step_of(took, f"What {SHIPPED.label(takes)} requires")
        assert step and f"{step.mark} {step.words}" == says


@pytest.mark.parametrize(
    ("house", "entry", "detail", "value"),
    [
        ("tremere", "vf_minor_magical_focus", "certamen", "certamen"),
        ("flambeau", "vf_puissant_art", "Ignem", "ignem"),
        ("bonisagus", "vf_puissant_ability", "Magic Theory", "ab_magic_theory"),
    ],
)
def test_a_house_knows_what_it_gave_before_choices_were_saved(
    path: Path, house: str, entry: str, detail: str, value: str
):
    """What a House gives (DE p. 46), kept as the `detail` of an older save, is
    the same Virtue: one it gave stays, and one paid for becomes the House's."""
    old = replace(taken_as(entry, copy_id="a"), detail=detail)
    picks = () if house == "tremere" else picked(("virtue", entry, value))
    with writer_on(path) as writer:
        writer.admit("ana", "player")
        edit(writer, path, type="magus")
        joined = send(writer, path, ChooseHouse, house=f"house_{house}", picks=picks)
        assert isinstance(joined, Applied)
        now = held(path)[0]
    [given] = now.virtues_and_flaws
    for grant in (None, given.grant):
        seed(path, replace(now, virtues_and_flaws=(replace(old, grant=grant),)))
        with writer_on(path) as writer:
            writer.admit("ana", "player")
            assert (the_house(writer, path).mark in "✘○") is (grant is None)
            again = send(writer, path, ChooseHouse, house=f"house_{house}", picks=picks)
            assert isinstance(again, Applied)
            [kept] = held(path)[0].virtues_and_flaws
            assert (kept.copy_id, kept.grant) == ("a", given.grant)
            assert SHIPPED.label(kept) == SHIPPED.label(given)
            assert the_house(writer, path).mark != "✘"


#: An entry a pack has changed since it was taken, with one blank fewer and the
#: Ability that filled another gone.
CHANGED: dict[str, Any] = {
    "id": "vf_marked",
    "name": "Marked by {foe}",
    "kind": "flaw",
    "size": "minor",
    "category": "general",
    "or_categories": ["supernatural"],
    "blanks": [
        {"name": "foe", "kind": "words"},
        {"name": "ability", "kind": "ability"},
    ],
    "modifiers": [{"total": "ability", "chosen": "ability", "amount": 1}],
    "most_copies": None,
    "most_alike": 1,
}


def put_in(writer: SingleWriter, path: Path, taken: TakenEntry) -> Result:
    """An edit that leaves them that one Virtue or Flaw."""
    now, read = held(path)
    edited = replace(now, virtues_and_flaws=(taken,))
    asked = Put(actor=Desk(), read=read, record=edited, words="Set.")
    return writer.submit(asked).result(10)


def test_a_copy_a_pack_has_changed_under_is_still_edited_and_counted(
    path: Path, tmp_path: Path
):
    """What it chose for a blank that is gone fills nothing, and what was saved
    may stay while another of its choices changes."""
    pack = made_up_pack(tmp_path / "changed", CHANGED, base=SHIPPED)

    def marked(**said: str) -> tuple[Chosen, ...]:
        return tuple(Chosen(blank=blank, value=value) for blank, value in said.items())

    #: Both filled a blank that once took two things.
    gone = (*marked(gone="x"), *marked(gone="z"))
    lost = marked(ability="pack:ab_lost", foe="wolves", type="supernatural")
    lost = (*lost, *gone)
    copy = TakenEntry(id="vf_marked", copy_id="a", choices=lost, realm="faerie")
    seed(path, replace(held(path)[0], virtues_and_flaws=(copy,)))
    assert "x" not in pack.label(copy)

    def guile_of(catalog: Catalog) -> int:
        now = replace(now_of(path), catalog=catalog)
        return len(from_entries(_ability(now, AbilityXp(id="ab_guile", xp=5))))

    with writer_on(path, catalog=pack) as writer:
        writer.admit("ana", "player")

        def put(taken: TakenEntry) -> Result:
            return put_in(writer, path, taken)

        bears = (*marked(ability="pack:ab_lost", foe="bears"), *gone)
        # No longer Supernatural, it can keep no realm.
        plain = (*bears, *marked(type="general"))
        refused = put(replace(copy, choices=plain))
        assert isinstance(refused, Refused) and "of a realm" in refused.words
        assert isinstance(put(replace(copy, choices=plain, realm=None)), Applied)
        # One copy for each foe and Ability, whichever type it is taken as.
        guile = marked(ability="ab_guile", foe="bears")
        assert isinstance(
            put(replace(copy, choices=(*guile, *marked(gone="y")), realm=None)), Refused
        )
        assert isinstance(put(replace(copy, choices=guile, realm=None)), Applied)
        assert guile_of(pack) == 1
        for kind in ("general", "supernatural"):
            entry = EntryRef(id="vf_marked", choices=(*guile, *marked(type=kind)))
            again = send(writer, path, TakeVirtueOrFlaw, entry=entry)
            assert isinstance(again, Refused) and "only once for each" in again.words

    # What no longer fits its blank is kept, and adds nothing.
    [blank] = [each for each in CHANGED["blanks"] if each["name"] == "ability"]
    stricter = {
        **CHANGED,
        "blanks": [CHANGED["blanks"][0], {**blank, "types": ["arcane"]}],
    }
    assert guile_of(made_up_pack(tmp_path / "strict", stricter, base=SHIPPED)) == 0
    # Once the pack itself is gone nothing new can be chosen, as nothing can say
    # whether it fits, and all that was saved may stay.
    with writer_on(path) as writer:
        before, now = everything(path), held(path)[0]
        [saved] = now.virtues_and_flaws
        for wrong in (marked(foe="cats"), (*saved.choices, *marked(more="z"))):
            refused = put_in(writer, path, replace(saved, choices=wrong))
            assert isinstance(refused, Refused) and refused.reason == "invalid"
        assert everything(path) == before
        fewer = replace(saved, choices=saved.choices[:1])
        assert isinstance(put_in(writer, path, fewer), Applied)
