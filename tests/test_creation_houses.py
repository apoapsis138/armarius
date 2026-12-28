"""Joining a House in creation (DE pp. 45, 46 and 105)."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any

import pytest
from conftest import (
    INFO,
    assert_refused_unchanged,
    bare,
    made_up_pack,
    ref,
    taken_as,
    value_of,
    writer_on,
)
from creation_kit import (
    ANA,
    APART,
    LEAST,
    MAKING,
    SERVED,
    SUITED,
    UNSPENT,
    checks_of,
    chooser_fixture,  # noqa: F401
    drop,
    edit,
    everything,
    from_copy,
    held,
    houses_fixture,  # noqa: F401
    marks,
    path_fixture,  # noqa: F401
    picked,
    seed,
    send,
    strict_fixture,  # noqa: F401
)

from armarius.catalog import (
    DE_BOOK,
    LONG_TEXT,
    Catalog,
    CatalogError,
    EntryRef,
    House,
    load_catalog,
    load_definitive_edition,
)
from armarius.commands import (
    Applied,
    ChooseHouse,
    ChooseMythicKind,
    Command,
    Desk,
    FinishCreation,
    Put,
    Refused,
    SingleWriter,
    TakeVirtueOrFlaw,
)
from armarius.records import (
    AbilityXp,
    ArtXp,
    Character,
    Grant,
    TakenEntry,
)
from armarius.rules import (
    NO_AURA,
    Mark,
    RuleContext,
    check_house,
    join_house,
)
from armarius.store import SagaReader


def checklist(writer: SingleWriter, path: Path) -> list[Mark]:
    checks = checks_of(writer, path)
    return [check.mark for check in checks if check.step not in APART]


FOCUS = ("vf_minor_magical_focus", "certamen")


#: What each House gives (DE p. 46), copied here so a slip in the data shows:
#: what the player picks, what comes outright, an Ability at 1, and the mark.
HOUSES: dict[
    str,
    tuple[tuple[tuple[str, str, str], ...], tuple[tuple[str, str], ...], str, Mark],
] = {
    "bjornaer": ((), (("vf_heartbeast", ""),), "ab_heartbeast", "✔"),
    "bonisagus": ((("virtue", "vf_puissant_ability", "ab_intrigue"),), (), "", "✔"),
    "criamon": ((), (("vf_the_enigma", ""),), "ab_enigmatic_wisdom", "✔"),
    "ex_miscellanea": (
        (
            ("minor_virtue", "vf_quiet", ""),
            ("major_virtue", "vf_sight", ""),
            ("major_flaw", "vf_weak", ""),
        ),
        (),
        "",
        "✔",
    ),
    "flambeau": ((("virtue", "vf_puissant_art", "ignem"),), (), "", "✔"),
    "guernicus": ((), (("vf_hermetic_prestige", ""),), "", "✔"),
    # Whether it relates to scholarship and the rest is the troupe's to say.
    "jerbiton": ((("virtue", "vf_scholar", ""),), (), "", "☞"),
    "mercere": ((("virtue", "vf_puissant_art", "creo"),), (), "", "✔"),
    "merinita": ((), (("vf_faerie_magic", ""),), "ab_faerie_magic", "✔"),
    "tremere": ((), (FOCUS,), "", "✔"),
    "tytalus": ((), (("vf_self_confident", ""),), "", "✔"),
    "verditius": ((), (("vf_verditius_magic", ""),), "", "✔"),
}


#: The other of the two that some offer.
OTHER_OPTION = {"bonisagus": "ab_magic_theory", "flambeau": "perdo", "mercere": "muto"}
#: House Virtues whose own entry also grants the House's free Ability (DE pp. 78, 79, 85).
HOUSE_VIRTUE_ABILITY_GRANTS: dict[str, tuple[str, str, int]] = {
    "bjornaer": ("vf_heartbeast", "given by Heartbeast", 85),
    "criamon": ("vf_the_enigma", "given by The Enigma", 78),
    "merinita": ("vf_faerie_magic", "given by Faerie Magic", 79),
}


@pytest.mark.parametrize(
    ("name", "other"), [*((name, "") for name in HOUSES), *OTHER_OPTION.items()]
)
def test_each_house_gives_what_the_book_says_for_free(
    path: Path, chooser: SingleWriter, houses: Catalog, name: str, other: str
):
    picks, outright, ability, mark = HOUSES[name]
    if other:
        picks = tuple((key, entry, other) for key, entry, _ in picks)
    edit(chooser, path, type="magus")
    result = send(
        chooser, path, ChooseHouse, house=f"house_{name}", picks=picked(*picks)
    )

    assert isinstance(result, Applied) and marks(result) == [mark]
    now, _ = held(path)
    assert now.house == f"house_{name}"
    assert [
        (taken.grant.choice, taken.id, value_of(taken))
        for taken in now.virtues_and_flaws
        if taken.grant
    ] == [*(("", *entry) for entry in outright), *picks]
    grants = [taken.grant for taken in now.virtues_and_flaws]
    grants += [grant for held_one in now.abilities for grant in held_one.grants]
    expected = {
        (f"house_{name}", f"House {name.replace('_', ' ').title()}", DE_BOOK, 46)
    }
    if virtue_grant := HOUSE_VIRTUE_ABILITY_GRANTS.get(name):
        entry_id, reason, page = virtue_grant
        expected.add((entry_id, reason, DE_BOOK, page))
    assert {
        (grant.by, grant.reason, grant.book, grant.page) for grant in grants if grant
    } == expected
    assert [(held.id, held.xp, held.granted_xp) for held in now.abilities] == (
        [(ability, 5, 5)] if ability else []
    )
    (check,) = result.checks
    # What the catalog doesn't have yet is given all the same.
    assert check.mark != "✘"
    # Merinita's Warping Point is told of, and nothing is done about it.
    pending = [(line.amount, line.label, line.citation.page) for line in check.pending]
    unless = "Warping Point, unless they have a faerie-related Virtue or Flaw"
    assert pending == ([(1, unless, 46)] if name == "merinita" else [])


OURS = ("gift", "vf_quiet", "")


@pytest.mark.parametrize(
    ("house", "picks", "mark"),
    [
        (None, (), "✘"),
        ("house_flambeau", (), "✘"),
        ("house_flambeau", (("virtue", "vf_puissant_art", "creo"),), "✘"),
        ("house_ours", (OURS,), "✔"),
        ("house_ours", (), "✘"),
        ("house_ours", (("gift", "vf_major_magical_focus", "fire"),), "✘"),
        ("house_ours", (("gift", "vf_tough", ""),), "✘"),
        (
            "house_ex_miscellanea",
            (
                ("minor_virtue", "vf_quiet", ""),
                ("major_virtue", "vf_major_magical_focus", "fire"),
                ("major_flaw", "vf_weak", ""),
            ),
            "✘",
        ),
        (
            "house_ex_miscellanea",
            (
                ("minor_virtue", "vf_quiet", ""),
                ("major_virtue", "vf_sight", ""),
                ("major_flaw", "vf_major_magical_focus", "fire"),
            ),
            "✘",
        ),
    ],
    ids=[
        *("no House", "nothing picked", "not an option", "allowed", "slot empty"),
        *("wrong size", "wrong category", "category barred", "wrong kind"),
    ],
)
def test_a_house_choice_the_book_doesnt_allow_is_saved_and_marked(
    path: Path,
    chooser: SingleWriter,
    strict: bool,
    house: str | None,
    picks: tuple[tuple[str, str, str], ...],
    mark: Mark,
):
    edit(chooser, path, type="magus", year_of_birth=SERVED, stamina=3, presence=1)
    edit(chooser, path, abilities=LEAST, virtues_and_flaws=SUITED)
    chosen = send(chooser, path, ChooseHouse, house=house, picks=picked(*picks))
    assert isinstance(chosen, Applied) and marks(chosen) == [mark]
    given = [taken.id for taken in held(path)[0].virtues_and_flaws if taken.grant]
    assert set(given) >= {entry for _, entry, _ in picks}
    finished = send(chooser, path, FinishCreation)
    assert marks(finished) == [mark, "✔", *UNSPENT, "✔", "✔"]
    assert isinstance(finished, Refused if strict and mark in "✘○" else Applied)


def test_changing_house_takes_back_only_what_the_old_one_gave(
    path: Path, chooser: SingleWriter, houses: Catalog
):
    own = TakenEntry(id="vf_sight")
    learnt = AbilityXp(id="ab_awareness", xp=30, specialty="Alertness")
    edit(chooser, path, type="magus", virtues_and_flaws=(own,), abilities=(learnt,))
    before, _ = held(path)

    assert isinstance(
        send(chooser, path, ChooseHouse, house="house_ours", picks=picked(OURS)),
        Applied,
    )
    now, _ = held(path)
    assert [taken.id for taken in now.virtues_and_flaws] == [
        *("vf_sight", "vf_scholar", "vf_quiet")
    ]
    assert [(a.xp, a.granted_xp, a.specialty) for a in now.abilities] == [
        (35, 5, "Alertness")
    ]
    # Chosen again, each copy it gives is the one it was, though others came
    # after it, and what that copy gave stays.
    by_it = from_copy(now.virtues_and_flaws[1].copy_id, "vf_scholar")
    more = TakenEntry(id="vf_tough", grant=by_it)
    ride = AbilityXp(id="ab_ride", xp=5, granted_xp=5, grants=(by_it,))
    edit(
        chooser,
        path,
        virtues_and_flaws=(*now.virtues_and_flaws, more),
        abilities=(*now.abilities, ride),
    )
    then, _ = held(path)
    send(chooser, path, ChooseHouse, house="house_ours", picks=picked(OURS))
    assert held(path)[0] == then
    # What a copy it goes on giving gave leaves no room for a pick of the same.
    before_it = everything(path)
    again = send(
        chooser,
        path,
        ChooseHouse,
        house="house_ours",
        picks=picked(("gift", "vf_tough", "")),
    )
    assert isinstance(again, Refused) and "only once" in again.words
    assert everything(path) == before_it
    # One of their own beside it, which there is no room for, goes.
    scholar = TakenEntry(id="vf_scholar")
    edit(chooser, path, virtues_and_flaws=(*then.virtues_and_flaws, scholar))
    send(chooser, path, ChooseHouse, house="house_ours", picks=picked(OURS))
    assert held(path)[0] == then

    spell = TakenEntry(id="spell_pilum_of_fire", grant=now.virtues_and_flaws[1].grant)
    edit(chooser, path, virtues_and_flaws=then.virtues_and_flaws, spells=(spell,))
    send(chooser, path, ChooseHouse, house="house_bjornaer")
    assert held(path)[0].spells == ()
    ours = replace(held(path)[0].abilities[1], specialty="Bears")
    edit(chooser, path, abilities=(learnt, ours))
    # Chosen again, it gives nothing twice and keeps what they wrote.
    send(chooser, path, ChooseHouse, house="house_bjornaer")
    now, _ = held(path)
    assert now.abilities == (learnt, ours)
    assert [taken.id for taken in now.virtues_and_flaws] == [
        *("vf_sight", "vf_heartbeast")
    ]
    assert [(a.id, a.xp) for a in now.abilities] == [
        *(("ab_awareness", 30), ("ab_heartbeast", 5))
    ]

    # An entry the catalog no longer has can't be judged, and isn't named.
    send(chooser, path, ChooseHouse, house="house_ours", picks=picked(OURS))
    now, _ = held(path)
    chooser.close()
    left = {key: entry for key, entry in houses.entries.items() if key != "vf_quiet"}
    with writer_on(path, catalog=Catalog(left)) as without:
        without.admit("ana", "player")
        with SagaReader.open(path) as saga:
            asked = FinishCreation(actor=ANA, read=held(path)[1], character_id="ch")
            checks = without.creation_checklist(asked, saga)
        assert isinstance(checks, tuple) and checks[0].mark == "☞"
        assert "quiet" not in checks[0].words
        left_it = send(without, path, ChooseHouse, house=None)
    assert held(path)[0] == before
    assert marks(left_it) == ["✘"]


def virtues_left(writer: SingleWriter, path: Path) -> int:
    """The points of Virtues their Flaws pay for and they have yet to spend."""
    (check,) = (each for each in checks_of(writer, path) if each.step == "Virtues")
    assert check.budget is not None
    return check.budget.total


def test_what_a_house_gives_that_they_paid_for_becomes_the_free_one(
    path: Path, chooser: SingleWriter
):
    """What a House gives is outside the points (DE p. 63), so what they paid
    comes back, whether it is given outright or for a choice."""
    edit(chooser, path, type="magus")
    for own in ("vf_scholar", "vf_quiet"):
        send(chooser, path, TakeVirtueOrFlaw, entry=EntryRef(id=own))
    paid = held(path)[0].virtues_and_flaws
    more = TakenEntry(id="vf_tough", grant=from_copy(paid[0].copy_id, "vf_scholar"))
    edit(chooser, path, virtues_and_flaws=(*paid, more))
    before, left = held(path)[0].virtues_and_flaws, virtues_left(chooser, path)

    result = send(chooser, path, ChooseHouse, house="house_ours", picks=picked(OURS))
    assert marks(result) == ["✔"]
    now = held(path)[0].virtues_and_flaws
    assert [replace(taken, grant=None) for taken in now[:2]] == list(paid)
    assert [taken.grant and taken.grant.choice for taken in now[:2]] == ["", "gift"]
    assert all(taken.grant and taken.grant.by_house for taken in now[:2])
    assert now[2] == before[2]
    assert virtues_left(chooser, path) == left + 2
    unchanged = everything(path)
    assert isinstance(
        send(chooser, path, TakeVirtueOrFlaw, entry=EntryRef(id="vf_scholar")), Refused
    )
    send(chooser, path, ChooseHouse, house="house_ours", picks=picked(OURS))
    assert everything(path) == unchanged
    # They are the House's, so they go with it.
    send(chooser, path, ChooseHouse, house=None)
    assert held(path)[0].virtues_and_flaws == ()

    # One alike but for its letters' case is the same, and one with another
    # choice leaves room for the House's.
    own, alike = (taken_as("vf_fond", each) for each in ("Vim", "creo"))
    edit(chooser, path, virtues_and_flaws=(own, alike))
    assert marks(send(chooser, path, ChooseHouse, house="house_fond")) == ["✔"]
    vim, given = held(path)[0].virtues_and_flaws
    assert (value_of(vim), vim.grant, value_of(given)) == ("Vim", None, "Creo")
    assert given.grant and given.grant.by == "house_fond"
    # A second copy of what it gave takes nothing from the first.
    edit(chooser, path, virtues_and_flaws=(own, given, replace(given, copy_id="")))
    (check,) = (each for each in checks_of(chooser, path) if each.step == "House")
    assert check.mark == "✔"
    # One that can be taken only once in all, with a choice the House's hasn't,
    # is no copy of it, so what they chose stays and is marked.
    focus = taken_as("vf_minor_magical_focus", "ignem")
    edit(chooser, path, virtues_and_flaws=(focus,))
    result = send(chooser, path, ChooseHouse, house="house_tremere")
    assert bare(held(path)[0].virtues_and_flaws) == (focus,)
    assert isinstance(result, Applied) and marks(result) == ["✘"]
    assert "(certamen), which can be taken only once" in result.checks[0].words


@pytest.mark.parametrize("theirs_first", [True, False])
def test_a_paid_copy_an_edit_left_beside_the_houses_goes_when_it_is_chosen_again(
    path: Path, chooser: SingleWriter, theirs_first: bool
):
    edit(chooser, path, type="magus")
    send(chooser, path, ChooseHouse, house="house_ours", picks=picked(OURS))
    chosen, left = held(path)[0], virtues_left(chooser, path)
    given = chosen.virtues_and_flaws
    paid = tuple(TakenEntry(id=key) for key in ("vf_scholar", "vf_quiet", "vf_quiet"))
    both = (*paid, *given) if theirs_first else (*given, *paid)
    edit(chooser, path, virtues_and_flaws=both)

    result = send(chooser, path, ChooseHouse, house="house_ours", picks=picked(OURS))
    assert marks(result) == ["✔"]
    assert held(path)[0] == chosen
    assert virtues_left(chooser, path) == left


def test_an_entry_that_can_be_held_twice_is_kept_beside_the_houses(
    path: Path, chooser: SingleWriter
):
    double = picked(("gift", "vf_double", ""))
    """What a House gives is outside the points, and an entry may say it can be
    taken more than once (DE p. 63)."""
    edit(chooser, path, type="magus")
    send(chooser, path, TakeVirtueOrFlaw, entry=EntryRef(id="vf_double"))
    (own,) = held(path)[0].virtues_and_flaws
    chosen = send(chooser, path, ChooseHouse, house="house_ours", picks=double)
    assert marks(chosen) == ["✔"]
    kept = [t for t in held(path)[0].virtues_and_flaws if t.id == "vf_double"]
    assert (len(kept), kept[0]) == (2, own)
    # Chosen again, both stay as they were.
    now = held(path)[0]
    send(chooser, path, ChooseHouse, house="house_ours", picks=double)
    assert held(path)[0] == now
    # With both of them paid for, one becomes the House's.
    send(chooser, path, ChooseHouse, house=None)
    send(chooser, path, TakeVirtueOrFlaw, entry=EntryRef(id="vf_double"))
    left = virtues_left(chooser, path)
    send(chooser, path, ChooseHouse, house="house_ours", picks=double)
    kept = [t for t in held(path)[0].virtues_and_flaws if t.id == "vf_double"]
    assert sorted(taken.grant is None for taken in kept) == [False, True]
    assert virtues_left(chooser, path) == left + 1


@pytest.mark.parametrize("own", [("Creo",), ("Ignem",), ("Creo", "Creo")])
def test_a_paid_copy_makes_room_for_all_a_house_gives(
    path: Path, chooser: SingleWriter, own: tuple[str, ...]
):
    """What a House gives is outside the points (DE p. 63), however many of one
    entry it gives. One of theirs is kept as the House's, with its id."""
    edit(chooser, path, type="magus")
    left = virtues_left(chooser, path)
    for value in own:
        paid = ref("vf_paired", value)
        send(chooser, path, TakeVirtueOrFlaw, entry=paid)
    theirs = {taken.copy_id for taken in held(path)[0].virtues_and_flaws}

    chosen = send(chooser, path, ChooseHouse, house="house_paired")
    assert marks(chosen) == ["✔"]
    kept = held(path)[0].virtues_and_flaws
    assert sorted(value_of(t) for t in kept if t.grant) == ["Creo", "Ignem"]
    assert (len(kept), virtues_left(chooser, path)) == (2, left)
    assert len(theirs & {taken.copy_id for taken in kept}) == 1


def test_a_paid_copy_with_a_choice_its_entry_cant_have_isnt_made_the_houses(
    path: Path, request: pytest.FixtureRequest
):
    odd = taken_as("vf_quiet", "odd", copy_id="odd")
    seed(path, replace(held(path)[0], type="magus", virtues_and_flaws=(odd,)))
    chooser: SingleWriter = request.getfixturevalue("chooser")
    before = everything(path)
    picks = picked(("gift", "vf_quiet", "odd"))
    result = send(chooser, path, ChooseHouse, house="house_ours", picks=picks)
    assert isinstance(result, Refused)
    assert "nothing to fill in" in result.words
    assert everything(path) == before


@pytest.mark.parametrize(
    ("house", "picks", "own", "alone", "words"),
    [
        ("house_fond", (), ("vf_fond", "creo"), "✔", "Fond of Creo, which can be"),
        ("house_ours", (OURS,), ("vf_quiet", ""), "✔", "vf_quiet, which can be"),
        (
            "house_jerbiton",
            (("virtue", "vf_scholar", ""),),
            ("vf_scholar", ""),
            "☞",
            "vf_scholar, which can be",
        ),
        (
            "house_ours",
            (("gift", "vf_tough", ""),),
            ("vf_tough", ""),
            "✘",
            "Gift: Tough isn't one.",
        ),
    ],
    ids=["outright", "chosen", "for the troupe to judge", "wrong already"],
)
def test_a_houses_gift_with_no_room_left_for_it_is_marked(
    path: Path,
    chooser: SingleWriter,
    houses: Catalog,
    house: str,
    picks: tuple[tuple[str, str, str], ...],
    own: tuple[str, str],
    alone: Mark,
    words: str,
):
    """An edit puts what a House gave, outright or for a choice, after a copy
    of their own, so it doesn't count. A choice wrong already says why."""
    edit(chooser, path, type="magus")
    assert marks(
        send(chooser, path, ChooseHouse, house=house, picks=picked(*picks))
    ) == [alone]
    given = held(path)[0].virtues_and_flaws
    theirs = taken_as(*own)
    edit(chooser, path, virtues_and_flaws=(theirs, *given))
    (check,) = (each for each in checks_of(chooser, path) if each.step == "House")
    assert check.mark == "✘" and words in check.words
    assert ("no room" in check.words) == (alone != "✘")
    # So it is where a damaged save gives none of them an id.
    now, _ = held(path)
    without = replace(now, virtues_and_flaws=bare(now.virtues_and_flaws))
    context = RuleContext(saga=INFO, character=without, place=NO_AURA, catalog=houses)
    assert check_house(context) == check


def test_a_choice_the_catalog_has_as_something_else_stands(houses: Catalog):
    """An option may be chosen before a pack has it, and the pack may then add
    it as an Ability."""
    gave = Grant(reason="House Odd", book="House Rules", page=9)
    gave = replace(gave, by="house_odd", by_house=True, choice="virtue")
    odd = TakenEntry(id="ab_awareness", grant=gave)
    magus = replace(MAKING, type="magus", house="house_odd", virtues_and_flaws=(odd,))
    check = check_house(
        RuleContext(saga=INFO, character=magus, place=NO_AURA, catalog=houses)
    )
    assert check and (check.mark, check.words) == ("✔", "")


def test_a_companion_joins_a_house_only_through_what_opens_it(
    path: Path, chooser: SingleWriter
):
    """An unGifted Redcap is a companion of House Mercere, with none of what
    its magi get (DE pp. 15, 45, 46, 105)."""

    def refused(house: str, *picks: tuple[str, str, str]) -> None:
        before = everything(path)
        result = send(chooser, path, ChooseHouse, house=house, picks=picked(*picks))
        assert isinstance(result, Refused) and result.reason == "invalid"
        assert "elsewhere" not in result.words
        assert everything(path) == before

    refused("house_mercere")
    redcap = (TakenEntry(id="vf_redcap"),)
    edit(chooser, path, year_of_birth=SERVED, virtues_and_flaws=redcap)
    refused("house_flambeau")
    refused("house_elsewhere")
    refused("vf_redcap")
    refused("house_mercere", ("virtue", "vf_puissant_art", "creo"))

    assert checklist(chooser, path) == ["☞", "○", "○", *UNSPENT, "✔", "✔"]
    assert marks(send(chooser, path, ChooseHouse, house="house_mercere")) == ["✔"]
    now, _ = held(path)
    assert now.house == "house_mercere"
    assert bare(now.virtues_and_flaws) == (TakenEntry(id="vf_redcap"),)

    assert isinstance(drop(chooser, path, "vf_redcap"), Applied)
    assert checklist(chooser, path) == ["✘", "○", *UNSPENT, "✔", "✔"]
    # They can leave a House they may no longer join.
    assert isinstance(send(chooser, path, ChooseHouse, house=None), Applied)
    assert checklist(chooser, path) == ["○", *UNSPENT, "✔", "✔"]

    edit(chooser, path, type="magus")
    refused("house_flambeau", ("elsewhere", "vf_quiet", ""))
    refused("house_ours", OURS, OURS)
    refused("house_ours", ("gift", "vf_elsewhere", ""))
    refused("house_ours", ("gift", "house_ours", ""))
    refused("house_odd", ("virtue", "ab_awareness", ""))
    # What a House gave goes with it, so it can't let them join the next.
    send(
        chooser,
        path,
        ChooseHouse,
        house="house_ex_miscellanea",
        picks=picked(("major_virtue", "vf_redcap", "")),
    )
    edit(chooser, path, type="companion")
    refused("house_mercere")
    edit(chooser, path, type="magus")
    send(
        chooser,
        path,
        ChooseHouse,
        house="house_flambeau",
        picks=picked(("virtue", "vf_puissant_art", "ignem")),
    )
    now, _ = held(path)
    suited = (*now.virtues_and_flaws, *SUITED)
    edit(chooser, path, stamina=1, abilities=LEAST, virtues_and_flaws=suited)
    assert isinstance(send(chooser, path, FinishCreation), Applied)
    refused("house_flambeau")


def test_what_a_house_gave_a_magus_is_marked_once_it_isnt_theirs(
    path: Path, chooser: SingleWriter, strict: bool
):
    """A player may change their character's type, and can't edit away what
    was given: only choosing again takes it back."""
    redcap = TakenEntry(id="vf_redcap")
    edit(chooser, path, type="magus", year_of_birth=SERVED, stamina=1)
    edit(chooser, path, virtues_and_flaws=(redcap,))
    send(
        chooser,
        path,
        ChooseHouse,
        house="house_mercere",
        picks=picked(("virtue", "vf_puissant_art", "creo")),
    )
    now, read = held(path)
    turned = replace(now, type="companion")
    asked = Put(actor=ANA, read=read, record=turned, words="Set.")
    assert isinstance(chooser.submit(asked).result(10), Applied)
    assert checklist(chooser, path) == ["✘", "☞", "○", *UNSPENT, "✔", "✔"]
    edit(chooser, path, house=None)
    assert checklist(chooser, path) == ["✘", "☞", "○", *UNSPENT, "✔", "✔"]
    if strict:
        assert isinstance(send(chooser, path, FinishCreation), Refused)

    assert marks(send(chooser, path, ChooseHouse, house="house_mercere")) == ["✔"]
    assert bare(held(path)[0].virtues_and_flaws) == (redcap,)


def test_what_a_house_gave_is_known_once_its_pack_is_gone(houses: Catalog):
    ours = houses.get("house_ours")
    assert isinstance(ours, House)
    magus = replace(MAKING, type="magus")

    def of(character: Character, catalog: Catalog = houses) -> RuleContext:
        return RuleContext(
            saga=INFO, character=character, place=NO_AURA, catalog=catalog
        )

    def check(context: RuleContext) -> Mark:
        found = check_house(context)
        assert found
        return found.mark

    shipped = load_definitive_edition()
    joined = join_house(of(magus), ours, ())
    left = replace(joined, house=None)
    assert check(of(left, shipped)) == "✘"
    assert join_house(of(left, shipped), None, ()) == magus
    # An Ability fills none of a House's choices, whatever its mark says.
    (awareness,) = joined.abilities
    (grant,) = awareness.grants
    odd = replace(awareness, grants=(grant, replace(grant, choice="gift")))
    assert check(of(joined)) == "✘"
    assert check(of(replace(joined, abilities=(odd,)))) == "✘"
    new = replace(magus, year_of_birth=None, apprenticed_at=None)
    assert (check(of(new)), check(of(magus))) == ("○", "✘")
    # Nor is it the House's, and so taken back with it, unless it says so.
    unsaid = replace(awareness, grants=(replace(grant, by_house=False),))
    assert check(of(replace(joined, abilities=(unsaid,)))) == "✘"


#: Each House's head, domus magna, Tribunal and starting page (DE pp. 13-17).
HOUSE_BOOK_DETAILS: dict[str, tuple[str, str, str, str, int]] = {
    "house_bjornaer": ("Prima", "Falke", "Crintera", "Rhine Tribunal", 13),
    "house_bonisagus": ("Prima", "Murion", "Durenmar", "Rhine Tribunal", 13),
    "house_criamon": (
        "Prima",
        "Muscaria",
        "Cave of Twisting Shadows",
        "Greater Alps Tribunal",
        13,
    ),
    "house_ex_miscellanea": (
        "Primus",
        "Ebroin",
        "Cad Gadu",
        "Stonehenge Tribunal",
        14,
    ),
    "house_flambeau": ("Primus", "Garus", "Castra Solis", "Provençal Tribunal", 14),
    "house_guernicus": ("Prima", "Bilera", "Magvillus", "Roman Tribunal", 14),
    "house_jerbiton": (
        "Primus",
        "Andru",
        "Valnastium",
        "Greater Alps Tribunal",
        15,
    ),
    "house_mercere": ("Prima", "Insatella", "Harco", "Roman Tribunal", 15),
    "house_merinita": ("Primus", "Handri", "Irencillia", "Rhine Tribunal", 16),
    "house_tremere": ("Prima", "Poena", "Coeris", "Transylvanian Tribunal", 16),
    "house_tytalus": (
        "Prima / Primus",
        "disputed: Buliste or Harpax",
        "Fudarus",
        "Normandy Tribunal",
        17,
    ),
    "house_verditius": ("Primus", "Stouritus", "Verdi", "Roman Tribunal", 17),
}


def test_each_house_carries_its_book_metadata_and_refuses_bad_fields(
    tmp_path: Path,
) -> None:
    """Every shipped DE House carries its head, domus magna and starting page
    from DE pp. 13-17, and broken House metadata or short-text summaries fail
    catalog loading."""
    shipped = load_definitive_edition()
    de_houses = {e.id: e for e in shipped.entries.values() if isinstance(e, House)}
    assert set(de_houses) == set(HOUSE_BOOK_DETAILS)
    for house_id, expected in HOUSE_BOOK_DETAILS.items():
        house = de_houses[house_id]
        actual = (
            house.leader_title,
            house.leader,
            house.domus_magna,
            house.tribunal,
            house.text_page,
        )
        assert actual == expected, house_id
        assert len(house.text) > LONG_TEXT and 0 < len(house.summary) <= LONG_TEXT

    base = {
        "id": "house_ok",
        "kind": "house",
        "name": "Sample",
        "book": DE_BOOK,
        "page": 46,
        "verified": True,
        "grants": {},
    }
    ok_dir = tmp_path / "ok"
    ok_dir.mkdir()
    (ok_dir / "houses.json").write_text(
        json.dumps({"entries": [base]}), encoding="utf-8"
    )
    assert "house_ok" in load_catalog(
        ok_dir, require_verified=True, allowed_books=(DE_BOOK,)
    )

    bad_fields = (
        ({"leader": "Muscaria"}, "leader_title"),
        ({"leader_title": "Prima"}, "leader"),
        ({"tribunal": "Rhine Tribunal"}, "tribunal"),
        ({"text_page": 0}, "text_page"),
        ({"text": "x" * (LONG_TEXT + 1)}, "summary"),
        ({"text": "x" * (LONG_TEXT + 1), "summary": "y" * (LONG_TEXT + 1)}, "summary"),
        ({"text": "Short.", "summary": "Should not have one."}, "summary"),
    )
    for index, (patch, field_name) in enumerate(bad_fields):
        sub = tmp_path / f"bad_{index}"
        sub.mkdir()
        (sub / "houses.json").write_text(
            json.dumps({"entries": [{**base, **patch}]}), encoding="utf-8"
        )
        with pytest.raises(CatalogError, match=field_name):
            load_catalog(sub, require_verified=True, allowed_books=(DE_BOOK,))


GUEST = "vf_guest_of_house_criamon"


def of_house(path: Path) -> tuple[str | None, set[str], str]:
    """Their House, the ids of what a House gave them and their House of Origin."""
    now, _ = held(path)
    given = {t.id for t in now.virtues_and_flaws if t.grant and t.grant.by_house}
    origins = [value_of(t) for t in now.virtues_and_flaws if t.id == GUEST]
    return now.house, given, "".join(origins)


def house_check(writer: SingleWriter, path: Path) -> tuple[Mark, str]:
    (check,) = (c for c in checks_of(writer, path) if c.step == "House")
    return check.mark, check.words


def refused(
    writer: SingleWriter, path: Path, command: Callable[..., Command], **asked: Any
) -> str:
    """Why asking it is refused, with nothing written."""
    return assert_refused_unchanged(
        writer, path, lambda: send(writer, path, command, **asked)
    ).words


def test_a_guest_of_criamon_keeps_the_house_they_were_made_in(
    path: Path, chooser: SingleWriter
):
    """DE p. 84: politically of House Criamon, made by another House's rules."""
    edit(chooser, path, type="magus")
    picks = picked(("virtue", "vf_puissant_ability", "ab_intrigue"))
    send(chooser, path, ChooseHouse, house="house_bonisagus", picks=picks)
    before, _ = held(path)

    refused(chooser, path, TakeVirtueOrFlaw, entry=ref(GUEST, "house_flambeau"))

    assert isinstance(send(chooser, path, TakeVirtueOrFlaw, entry=ref(GUEST)), Applied)
    now, _ = held(path)
    assert of_house(path) == (
        "house_criamon",
        {"vf_puissant_ability"},
        "house_bonisagus",
    )
    assert now.virtues_and_flaws[:-1] == before.virtues_and_flaws
    assert house_check(chooser, path) == ("✔", "")

    assert isinstance(drop(chooser, path, GUEST, of_house(path)[2]), Applied)
    assert held(path)[0] == before


def test_a_criamon_magus_names_the_house_they_were_made_in(
    path: Path, chooser: SingleWriter
):
    edit(chooser, path, type="magus")
    send(chooser, path, ChooseHouse, house="house_criamon")
    criamon = held(path)[0]
    ignem = picked(("virtue", "vf_puissant_art", "ignem"))

    # Only a guest has one, and it is a House other than Criamon.
    house, origin = "house_criamon", "house_bjornaer"
    refused(chooser, path, ChooseHouse, house=house, origin=origin)
    for entry, picks in (
        (ref(GUEST, "house_criamon"), ()),
        (ref(GUEST, "ab_brawl"), ()),
        (ref(GUEST), ignem),
    ):
        refused(chooser, path, TakeVirtueOrFlaw, entry=entry, picks=picks)

    # Until one is named, they have what Criamon gives.
    assert isinstance(send(chooser, path, TakeVirtueOrFlaw, entry=ref(GUEST)), Applied)
    assert of_house(path) == ("house_criamon", {"vf_the_enigma"}, "")
    assert house_check(chooser, path) == ("○", "Choose their House of Origin.")
    assert isinstance(drop(chooser, path, GUEST, of_house(path)[2]), Applied)
    assert held(path)[0] == criamon

    entry = ref(GUEST, "house_flambeau")
    send(chooser, path, TakeVirtueOrFlaw, entry=entry, picks=ignem)
    assert of_house(path) == ("house_criamon", {"vf_puissant_art"}, "house_flambeau")
    assert held(path)[0].abilities == ()
    for house, origin in (
        ("house_criamon", "house_criamon"),
        ("house_criamon", "ab_brawl"),
        ("house_tytalus", "house_bjornaer"),
    ):
        words = refused(chooser, path, ChooseHouse, house=house, origin=origin)
        assert origin not in words

    # The House they were made in may be changed, and is theirs again after.
    send(chooser, path, ChooseHouse, house="house_criamon", origin="house_bjornaer")
    assert of_house(path) == ("house_criamon", {"vf_heartbeast"}, "house_bjornaer")
    assert house_check(chooser, path) == ("✔", "")
    drop(chooser, path, GUEST, of_house(path)[2])
    assert of_house(path) == ("house_bjornaer", {"vf_heartbeast"}, "")


@pytest.fixture(name="guests")
def guests_fixture(tmp_path: Path) -> Catalog:
    """The shipped catalog, with a House and a kind of Mythic Companion that
    give the Virtue outright, and another Virtue like it."""
    origin = {"name": "thing", "kind": "house"}
    given = {"entries": [{"id": GUEST}]}
    made_in = {"name": "created_as_another_house"}
    slot = {"kind": "virtue", "size": "minor", "category": "hermetic"}
    entries: tuple[dict[str, Any], ...] = (
        {"id": "house_hosts", "kind": "house", "name": "Hosts", "grants": given},
        {"id": "vf_scholar", "kind": "virtue", "name": "Scholar"}
        | {"size": "minor", "category": "general"},
        {"id": "kind_guest", "kind": "mythic_companion_kind", "name": "Guest"}
        | {"type_virtue": "vf_scholar"}
        | {"free": {"entries": [{"id": "vf_scholar"}, {"id": GUEST}]}},
        {"id": "house_own", "kind": "house", "name": "Own"}
        | {"grants": {"slots": [slot | {"key": "gift", "name": "Gift"}]}},
        {"id": "vf_of_own", "name": "Of Own", **slot}
        | {"blanks": [origin | {"leaves_out": ["house_own"], "or_none": "None."}]}
        | {"facts": [made_in | {"house": "house_own", "chosen": "thing"}]},
    )
    return made_up_pack(tmp_path / "guests", *entries, base=load_definitive_edition())


@pytest.mark.parametrize(
    ("house", "slot"), [("house_ex_miscellanea", "minor_virtue"), ("house_hosts", "")]
)
def test_a_house_may_give_what_makes_them_a_guest(
    path: Path, guests: Catalog, house: str, slot: str
):
    """As the Minor Hermetic Virtue of House Ex Miscellanea (DE p. 46), or
    outright, in place of one they took themselves."""
    guest = picked((slot, GUEST, "")) if slot else ()
    with writer_on(path, catalog=guests) as writer:
        send_it = partial(send, writer, path, ChooseHouse, actor=Desk())
        edit(writer, path, type="magus")
        if slot:
            named = picked((slot, GUEST, "house_flambeau"))
            other = partial(send_it, house=house, picks=named)
            assert_refused_unchanged(writer, path, other)
        else:
            send_it(house="house_criamon")
            paid = ref(GUEST, "house_flambeau")
            fill = picked(("virtue", "vf_puissant_art", "ignem"))
            take = partial(send, writer, path, TakeVirtueOrFlaw, actor=Desk())
            assert isinstance(take(entry=paid, picks=fill), Applied)

        assert isinstance(send_it(house=house, picks=guest), Applied)
        assert of_house(path) == ("house_criamon", {GUEST}, house)
        before, _ = held(path)
        again = send_it(house="house_criamon", origin=house, picks=guest)
        assert isinstance(again, Applied)
        assert held(path)[0] == before

        # It goes with the House that gave it, so it can't name another.
        if slot:
            away = partial(send_it, house="house_criamon", origin="house_bjornaer")
            assert_refused_unchanged(writer, path, away)
            send_it(house="house_bjornaer")
            assert of_house(path) == ("house_bjornaer", {"vf_heartbeast"}, "")


def test_only_who_may_join_a_house_is_moved_to_one(path: Path, guests: Catalog):
    """However they come by the Virtue, and by one such Virtue alone."""
    with writer_on(path, catalog=guests) as writer:
        ask = partial(send, writer, path, actor=Desk())
        edit(writer, path, type="companion")
        named = ref(GUEST, "house_tytalus")
        assert_refused_unchanged(
            writer, path, lambda: ask(TakeVirtueOrFlaw, entry=named)
        )
        assert isinstance(ask(TakeVirtueOrFlaw, entry=ref(GUEST)), Applied)
        assert of_house(path) == (None, set(), "")

        edit(writer, path, type="Mythic Companion", virtues_and_flaws=())
        assert isinstance(ask(ChooseMythicKind, kind="kind_guest"), Applied)
        assert GUEST in {t.id for t in held(path)[0].virtues_and_flaws}
        assert of_house(path) == (None, set(), "")

        edit(writer, path, type="magus", mythic_kind=None, virtues_and_flaws=())
        ask(ChooseHouse, house="house_bjornaer")
        assert isinstance(ask(TakeVirtueOrFlaw, entry=ref(GUEST)), Applied)
        second = partial(ask, TakeVirtueOrFlaw, entry=ref("vf_of_own"))
        assert_refused_unchanged(writer, path, second)

        # A House that makes them its own by one can't have another named.
        drop(writer, path, GUEST, "house_bjornaer", actor=Desk())
        own = partial(ask, ChooseHouse, house="house_own")
        named = picked(("gift", "vf_of_own", "house_tytalus"))
        assert_refused_unchanged(writer, path, partial(own, picks=named))
        assert isinstance(own(picks=picked(("gift", "vf_of_own", ""))), Applied)


def test_an_older_sagas_guest_stays_as_it_was_saved(path: Path, houses: Catalog):
    """Nothing is moved or worked in until their House is chosen again."""
    saved = replace(
        MAKING,
        type="magus",
        house="house_flambeau",
        virtues_and_flaws=(
            TakenEntry(id=GUEST, detail="Flambeau", copy_id="g"),
            TakenEntry(id="vf_elemental_magic", copy_id="e"),
        ),
        arts=(ArtXp(art="ignem", xp=10),),
    )
    seed(path, saved)
    with writer_on(path, catalog=houses) as writer:
        assert held(path)[0] == saved
        take = partial(send, writer, path, TakeVirtueOrFlaw, actor=Desk())
        assert isinstance(take(entry=ref("vf_quiet")), Applied)
        now, _ = held(path)
        assert (now.house, now.arts) == (saved.house, saved.arts)
        assert now.virtues_and_flaws[:2] == saved.virtues_and_flaws


def test_a_guest_in_play_changes_house_and_nothing_a_house_gave(
    path: Path, houses: Catalog
):
    """What they were created with stays as it was."""
    for house, origin in (("house_criamon", ""), ("house_bjornaer", "house_bjornaer")):
        seed(path, replace(MAKING, type="magus"))
        with writer_on(path, catalog=houses) as writer:
            send(writer, path, ChooseHouse, actor=Desk(), house=house)
        seed(path, replace(held(path)[0], play_state="In Play"))
        gifts = of_house(path)[1]
        assert gifts
        with writer_on(path, catalog=houses) as writer:
            take = partial(send, writer, path, TakeVirtueOrFlaw, actor=Desk())
            for origin_named in ("house_tytalus", origin or "house_tytalus"):
                named = partial(take, entry=ref(GUEST, origin_named))
                assert_refused_unchanged(writer, path, named)
            assert isinstance(take(entry=ref(GUEST)), Applied)
            assert of_house(path) == ("house_criamon", gifts, origin)
            assert isinstance(drop(writer, path, GUEST, origin, actor=Desk()), Applied)
            assert of_house(path) == (house, gifts, "")


def test_a_guest_is_checked_as_of_the_house_they_were_made_in(
    path: Path, chooser: SingleWriter
):
    """What only a House's own may take or learn asks the House of Origin."""
    edit(chooser, path, type="magus")
    send(chooser, path, ChooseHouse, house="house_verditius")
    tools = EntryRef(id="vf_consumed_casting_tools")
    send(chooser, path, TakeVirtueOrFlaw, entry=tools)

    def amiss() -> list[str]:
        checks = checks_of(chooser, path)
        return [c.words for c in checks if "Consumed Casting Tools is" in c.words]

    assert not amiss()
    send(chooser, path, TakeVirtueOrFlaw, entry=ref(GUEST))
    assert held(path)[0].house == "house_criamon" and not amiss()
    send(chooser, path, ChooseHouse, house="house_criamon", origin="house_tytalus")
    assert amiss()
