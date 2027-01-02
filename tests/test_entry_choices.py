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

import json
import sqlite3
from collections.abc import Callable
from contextlib import closing
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any, cast

import pytest
from conftest import INFO, made_up_pack, ref, taken_as, writer_on
from creation_kit import (
    checks_of,
    drop,
    edit,
    everything,
    held,
    path_fixture,  # noqa: F401
    picked,
    seed,
    send,
    step_of,
    strict_fixture,  # noqa: F401
    take_one,
)

from armarius.catalog import (
    Ability,
    Catalog,
    CatalogError,
    EntryRef,
    VirtueOrFlaw,
    load_definitive_edition,
)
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
)
from armarius.port.entry_choices import listing
from armarius.records import (
    CHARACTERISTICS,
    AbilityXp,
    ArtXp,
    Chosen,
    SupernaturalRealm,
    TakenEntry,
)
from armarius.rules import (
    NO_AURA,
    Breakdown,
    Check,
    RuleContext,
    ability_score_total,
    art_total,
    characteristic_total,
    check_raised_scores,
)

SHIPPED = load_definitive_edition()
GREAT = "vf_great_characteristic"


def now_of(path: Path) -> RuleContext:
    return RuleContext(
        saga=INFO, character=held(path)[0], aura=NO_AURA, catalog=SHIPPED
    )


def take(
    writer: SingleWriter, path: Path, entry: EntryRef, **more: SupernaturalRealm
) -> Result:
    return send(writer, path, take_one, entry=entry, **more)


def from_entries(total: Breakdown) -> list[tuple[str, int, int]]:
    """Each line a Virtue or Flaw put in the total: its words, amount and page."""
    return [
        (line.label, line.amount, line.citation.page)
        for line in total.lines
        if line.source_id.startswith("vf_")
    ]


def refusal(path: Path, ask: Callable[[], Result]) -> str:
    """The words `ask` is refused as invalid in, with nothing written."""
    before = everything(path)
    result = ask()
    assert isinstance(result, Refused) and result.reason == "invalid"
    assert everything(path) == before
    return result.words


def test_a_chosen_characteristic_rises_to_the_most_it_may_and_no_other_does(
    path: Path,
):
    """DE p. 83: one step for each copy, twice at most for one Characteristic,
    from a score of at least +3 and never past +5."""
    with writer_on(path) as writer:
        writer.admit("ana", "player")
        edit(writer, path, strength=3, stamina=2)
        strongest = ref(GREAT, "strength")
        for score in (4, 5):
            took = take(writer, path, strongest)
            step = step_of(took, "What Great (Strength) requires")
            assert isinstance(took, Applied) and step is None
            # Each is read from the saga file, so the choice was saved.
            strength = characteristic_total(now_of(path), "strength")
            assert strength.total == score
        assert from_entries(strength) == [("Great (Strength)", 1, 83)] * 2
        assert "2 times" in refusal(path, lambda: take(writer, path, strongest))
        for other in CHARACTERISTICS:
            if other != "strength":
                assert not from_entries(characteristic_total(now_of(path), other))

        # One it is not yet for is saved, and says so until the score allows it.
        took = take(writer, path, ref(GREAT, "stamina"))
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
            took = take(writer, path, entry)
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


def block(group: str, *abilities: str) -> EntryRef:
    """Ability Block of that group, and these Abilities in it (DE p. 119)."""
    chosen = [Chosen(blank="abilities", value=group)]
    chosen += (Chosen(blank="abilities in it", value=each) for each in abilities)
    return EntryRef(id="vf_ability_block", choices=tuple(chosen))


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
    "an Ability its blank leaves out": (
        lineage("ab_magic_lore", "ab_true_names", "ab_second_sight"),
        "can't be its second ability",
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
    "one Ability twice where several may be": (
        block("named", "ab_guile", "ab_guile"),
        "made once",
    ),
    "no Ability among several": (block("named", "ab_guile", "ab_nothing"), "can't be"),
    "an answer the first doesn't ask for": (
        block("martial", "ab_guile"),
        "no such choice",
    ),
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
        asked = [take(writer, path, entry)]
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
    # One whose entry asks for a level besides the words it has.
    outside = TakenEntry(id="vf_minor_outsider", detail="Jews", copy_id="d")
    all_of_them = (focus, art, lost, outside)
    saved = replace(held(path)[0], virtues_and_flaws=all_of_them, type="magus")
    seed(path, saved)
    # As it was written before a copy had any choices.
    with closing(sqlite3.connect(path)) as raw, raw:
        [body] = raw.execute("SELECT body FROM character WHERE id = 'ch'").fetchone()
        older = json.loads(body)
        for taken in older["virtues_and_flaws"]:
            assert taken.pop("choices") == []
        asked = "UPDATE character SET body = ? WHERE id = 'ch'"
        raw.execute(asked, (json.dumps(older),))
    now = now_of(path)
    assert [SHIPPED.label(one) for one in now.character.virtues_and_flaws] == [
        "Minor Magical Focus (candles)",
        "Puissant Perdo",
        "Puissant Luck",
        "Outsider (Jews) (Minor)",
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
        for more in ((*kept.virtues_and_flaws, again), (*moved, *all_of_them[1:])):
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
        assert "its type" in refusal(path, lambda: take(writer, path, sufi))
        for category, realm in (("social_status", None), ("supernatural", "divine")):
            asked = _of_type(sufi, category)
            divine = partial(take, writer, path, asked, realm="divine")
            if realm is None:
                assert "of a realm" in refusal(path, divine)
            other = divine() if realm else take(writer, path, asked)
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
                took = take(writer, path, entry)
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
        "",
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
        EntryRef(
            id="vf_minor_outsider",
            choices=(
                Chosen(blank="group", value="Jews"),
                Chosen(blank="level", value="2"),
            ),
        ),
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
        took = take(writer, path, takes)
        assert isinstance(took, Applied), took
        step = step_of(took, f"What {SHIPPED.label(takes)} requires")
        assert (f"{step.mark} {step.words}" if step else "") == says


def test_a_name_two_tiers_share_says_its_tier_where_it_stands_alone():
    wrathful = EntryRef(id="vf_major_wrathful")
    assert SHIPPED.label(wrathful) == "Wrathful (Major)"
    assert SHIPPED.label(wrathful, tiered=False) == "Wrathful"
    enchantments = EntryRef(id="vf_minor_enchantments")
    assert SHIPPED.label(enchantments) == "Minor Enchantments"
    flaws = [SHIPPED.entries[f"vf_{size}_wrathful"] for size in ("major", "minor")]
    assert all(isinstance(each, VirtueOrFlaw) for each in flaws)
    listed = listing(cast("list[VirtueOrFlaw]", flaws), "Flaws", SHIPPED).entries
    assert [each.cells for each in listed] == [
        ("Wrathful", "Minor Flaw, Personality"),
        ("Wrathful", "Major Flaw, Personality"),
    ]
    assert [each.alone for each in listed] == ["Wrathful (Minor)", "Wrathful (Major)"]
    prefixed = {
        each.name.removesuffix(" ({focus})")
        for each in SHIPPED.entries.values()
        if isinstance(each, VirtueOrFlaw) and each.name.startswith(("Major ", "Minor "))
    }
    printed = {"Major Magical Focus", "Minor Magical Focus", "Minor Enchantments"}
    assert prefixed == printed


@pytest.mark.parametrize(
    ("house", "entry", "detail", "value"),
    [
        ("tremere", "vf_minor_magical_focus", "certamen", "certamen"),
        ("flambeau", "vf_puissant_art", "Ignem", "ignem"),
        ("bonisagus", "vf_puissant_ability", "Magic Theory", "ab_magic_theory"),
    ],
)
def test_a_house_knows_what_it_gave_before_choices_were_saved(
    path: Path, tmp_path: Path, house: str, entry: str, detail: str, value: str
):
    """What a House gives (DE p. 46), kept as the `detail` of an older save, is
    the same Virtue: one it gave stays, and one paid for becomes the House's. A
    pack's own Ability of the same name is not the one meant."""
    old = replace(taken_as(entry, copy_id="a"), detail=detail)
    twin: dict[str, object] = {"id": "ab_twin", "name": "Magic Theory"}
    twin |= {"kind": "ability", "type": "general", "needs_experience": False}
    pack = made_up_pack(tmp_path / "twin", twin, base=SHIPPED)
    picks = () if house == "tremere" else picked(("virtue", entry, value))
    with writer_on(path, catalog=pack) as writer:
        writer.admit("ana", "player")
        edit(writer, path, type="magus")
        joined = send(writer, path, ChooseHouse, house=f"house_{house}", picks=picks)
        assert isinstance(joined, Applied)
        now = held(path)[0]
    [given] = now.virtues_and_flaws
    for grant in (None, given.grant):
        seed(path, replace(now, virtues_and_flaws=(replace(old, grant=grant),)))
        with writer_on(path, catalog=pack) as writer:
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
        faerie = replace(copy, choices=plain)
        assert "of a realm" in refusal(path, lambda: put(faerie))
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
            again = refusal(path, partial(take, writer, path, entry))
            assert "only once for each" in again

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
        [saved] = held(path)[0].virtues_and_flaws
        for wrong in (marked(foe="cats"), (*saved.choices, *marked(more="z"))):
            asked = partial(put_in, writer, path, replace(saved, choices=wrong))
            assert "can't say yet" in refusal(path, asked)
        fewer = replace(saved, choices=saved.choices[:1])
        assert isinstance(put_in(writer, path, fewer), Applied)


def _marked(**more: object) -> dict[str, object]:
    """A made-up Virtue anyone may take as often as they like."""
    sort = {"kind": "virtue", "size": "minor", "category": "general"}
    return {"name": "Marked", **sort, "most_copies": None, **more}


def test_a_score_rises_no_further_than_an_entry_says(path: Path, tmp_path: Path):
    """As Great (Characteristic) stops at +5 (DE p. 83), so may a pack's own,
    whether the Characteristic is chosen or the entry names it. What each adds
    doesn't hang on which was taken first, and one that isn't in force adds
    nothing."""
    raises: dict[str, object] = {"total": "characteristic", "amount": 1}
    raises |= {"least_score": 2, "most_score": 4}
    blank = {"name": "one", "kind": "characteristic"}
    lifting = {"when": {"kind": "circumstance", "circumstance": "lifting"}}
    pack = made_up_pack(
        tmp_path / "raising",
        _marked(
            id="vf_chosen",
            blanks=[blank],
            modifiers=[raises | {"chosen": "one"}],
            most_alike=None,
        ),
        _marked(
            id="vf_named",
            modifiers=[raises | {"target": "strength"}],
            most_alike=None,
        ),
        _marked(
            id="vf_higher",
            modifiers=[raises | {"target": "strength", "amount": 2, "most_score": 5}],
            most_alike=None,
        ),
        _marked(
            id="vf_lifting",
            modifiers=[raises | {"target": "strength"} | lifting],
            most_alike=None,
        ),
        base=SHIPPED,
    )
    chosen = EntryRef(id="vf_chosen", choices=(Chosen(blank="one", value="strength"),))
    named = EntryRef(id="vf_named")
    with writer_on(path, catalog=pack) as writer:
        writer.admit("ana", "player")
        edit(writer, path, strength=1)
        low = step_of(take(writer, path, named), "What Marked requires")
        assert low and low.mark == "✘" and "at least +2" in low.words
        edit(writer, path, strength=3, virtues_and_flaws=())
        for entry, name in ((chosen, "Marked (Strength)"), (named, "Marked")):
            took = take(writer, path, entry)
            step = step_of(took, f"What {name} requires")
            now = replace(now_of(path), catalog=pack)
            assert characteristic_total(now, "strength").total == 4
            if entry is chosen:
                assert step is None
            else:
                assert step and "no more than +4" in step.words
    for ids, total, over in (
        (("vf_named", "vf_higher"), 5, 0),
        (("vf_higher", "vf_named"), 5, 0),
        (("vf_lifting", "vf_named", "vf_higher"), 5, 0),
        (("vf_higher", "vf_higher"), 5, 1),
    ):
        holds = tuple(TakenEntry(id=entry) for entry in ids)
        strong = replace(now_of(path).character, virtues_and_flaws=holds)
        now = replace(now_of(path), catalog=pack, character=strong)
        assert characteristic_total(now, "strength").total == total
        assert len(check_raised_scores(now)) == over
    on_strength = raises | {"target": "strength"}
    ceiling = {"total": "characteristic", "amount": 0, "most_score": 4}
    for at, (wrong, words) in enumerate(
        (
            (on_strength | {"amount": 0}, "one Characteristic"),
            (on_strength | {"most_score": 1}, "less than the least"),
            (on_strength | {"affects": "botch_dice"}, "botch dice"),
            (ceiling | {"chosen": "one"}, "one Characteristic"),
            ({"total": "soak", "amount": 0}, "one Characteristic"),
            (
                {"total": "characteristic", "target": "strength", "amount": 0},
                "one Characteristic",
            ),
            (
                {
                    "total": "ability",
                    "target": "ab_swim",
                    "affects": "botch_dice",
                    "amount": 0,
                },
                "one Characteristic",
            ),
            (
                ceiling | {"target": "strength"} | lifting,
                "one Characteristic",
            ),
        )
    ):
        with pytest.raises(CatalogError, match=words):
            made_up_pack(
                tmp_path / f"held{at}",
                _marked(id="vf_held", blanks=[blank], modifiers=[wrong]),
            )


def test_two_blanks_may_be_filled_alike_unless_the_entry_says(
    path: Path, tmp_path: Path
):
    """DE p. 92 asks for three different Abilities, and p. 138 has a realm and
    an Ability, of which the Ability alone tells one copy from another."""
    blanks = [{"name": name, "kind": "words"} for name in ("one", "other")]
    pack = made_up_pack(
        tmp_path / "pairs",
        _marked(id="vf_pair", blanks=blanks),
        _marked(
            id="vf_two",
            blanks=blanks,
            choices_differ=True,
            or_categories=["supernatural"],
        ),
        base=SHIPPED,
    )
    alike = (Chosen(blank="one", value="Wolves"), Chosen(blank="other", value="wolves"))

    def aura(realm: str, ability: str) -> EntryRef:
        chosen = (("ability", ability), ("realm", realm))
        return EntryRef(
            id="vf_necessary_aura",
            choices=tuple(Chosen(blank=blank, value=value) for blank, value in chosen),
        )

    with writer_on(path, catalog=pack) as writer:
        writer.admit("ana", "player")
        for entry, words in (
            (EntryRef(id="vf_pair", choices=alike), ""),
            (EntryRef(id="vf_two", choices=alike), "must differ"),
            (aura("divine", "ab_guile"), ""),
            (aura("infernal", "ab_guile"), "only once for each choice"),
            (aura("divine", "ab_swim"), ""),
        ):
            asked = partial(take, writer, path, entry)
            if words:
                assert words in refusal(path, asked)
            else:
                assert isinstance(asked(), Applied)
    assert [pack.label(each) for each in held(path)[0].virtues_and_flaws] == [
        "Marked (Wolves, wolves)",
        "Necessary Divine Aura for Guile",
        "Necessary Divine Aura for Swim",
    ]
    # Only what fills the blanks it has now must differ: neither the type it is
    # taken as nor the answer to a blank it had once.
    filled = replace(EntryRef(id="vf_two"), choices=alike)
    typed = Chosen(blank="type", value="supernatural")
    was = tuple(replace(each, value="supernatural") for each in alike)
    pack.check_choices(replace(filled, choices=(*was, typed)), kept=was)
    gone = Chosen(blank="gone", value="wolves")
    now = (replace(alike[0], value="bears"), alike[1], gone)
    pack.check_choices(replace(filled, choices=now), every=False, kept=(gone,))


def _giving(**gift: object) -> dict[str, object]:
    grants = {"entries": [{"id": "vf_puissant_art", **gift}]}
    return {"id": "house_own", "kind": "house", "name": "Own", "grants": grants}


@pytest.mark.parametrize(
    ("choices", "words"),
    [
        ([], "needs its art chosen"),
        ([{"blank": "art", "value": "Ignem"}], "can't be its art"),
        ([{"blank": "art", "value": a} for a in ("ignem", "creo")], "made once"),
    ],
)
def test_a_pack_gives_nothing_without_what_fills_its_blanks(
    tmp_path: Path, choices: list[object], words: str
):
    where = "pack.json: entry 'house_own' grants.entries gives 'vf_puissant_art'. "
    with pytest.raises(CatalogError) as raised:
        made_up_pack(tmp_path / "gift", _giving(choices=choices), base=SHIPPED)
    assert str(raised.value).startswith(where) and words in str(raised.value)


def test_a_copy_a_house_gives_as_another_type_leaves_its_realm(
    path: Path, tmp_path: Path
):
    """Only a Supernatural one is of a realm (DE p. 64)."""
    status = {"blank": "type", "value": "social_status"}
    seer = _marked(id="vf_seer") | {"category": "social_status"}
    seer |= {"or_categories": ["supernatural"], "most_copies": 1}
    gives = _giving(id="vf_seer", choices=[status])
    pack = made_up_pack(tmp_path / "gift", seer, gives, base=SHIPPED)
    paid = _of_type(EntryRef(id="vf_seer"), "supernatural")
    with writer_on(path, catalog=pack) as writer:
        writer.admit("ana", "player")
        edit(writer, path, type="magus")
        for command, asked in (
            (take_one, {"entry": paid, "realm": "divine"}),
            (ChooseHouse, {"house": "house_own"}),
        ):
            assert isinstance(send(writer, path, command, **asked), Applied)
    [kept] = held(path)[0].virtues_and_flaws
    assert kept.grant and (kept.choices, kept.realm) == (
        (Chosen(blank="type", value="social_status"),),
        None,
    )
