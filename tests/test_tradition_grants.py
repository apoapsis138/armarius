"""What a magical tradition of the troupe's own gives, requires and lets take
the place of what (Ars Magica Fifth Edition: Definitive Edition, pp. 46 and
243-245)."""

from __future__ import annotations

from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any

import pytest
from conftest import (
    INFO,
    assert_refused_unchanged,
    made_up_pack,
    new_saga,
    writer_on,
)
from creation_kit import MAKING, held
from creation_kit import send as ask

from armarius.catalog import (
    Catalog,
    EntryRef,
    Grants,
    MagicalTradition,
    OutOfPlay,
    load_definitive_edition,
)
from armarius.commands import (
    Applied,
    ChangeVirtuesAndFlaws,
    ChooseHouse,
    ChooseTradition,
    Desk,
    SpendCreationXp,
    Take,
)
from armarius.records import AbilityXp, Character, Grant, TakenEntry
from armarius.rules import (
    NO_AURA,
    Check,
    Pick,
    RuleContext,
    check_house,
    check_tradition,
    choose_tradition,
    similar_entries,
)
from armarius.rules.grants import CheckedPicks, Gift, check_picks
from armarius.rules.taking import release_grants

send = partial(ask, actor=Desk())
EX_MISC = "house_ex_miscellanea"
MAGUS = replace(MAKING, type="magus", apprenticed_at=10, year_of_birth=1195)
MEMBER = replace(MAGUS, house=EX_MISC, tradition_id="fen")
#: What a tradition marks each thing it had them take with.
BY_FEN = Grant(by="fen", by_tradition=True, reason="required by Fen", book="House")

HOUSE_GIFTS: tuple[dict[str, Any], ...] = (
    {
        "slot": "minor_virtue",
        "entry": {
            "id": "vf_inoffensive_to_beings",
            "choices": [{"blank": "beings", "value": "animals"}],
        },
        "or_similar": "a gentle Virtue",
    },
    {
        "slot": "major_virtue",
        "entry": {"id": "vf_whistle_up_the_wind"},
        "or_similar": "a weather Virtue",
    },
    {"slot": "major_flaw", "entry": {"id": "vf_study_requirement"}},
)
AWARENESS = {"abilities": [{"id": "ab_awareness"}]}


def _slot(key: str, **more: Any) -> dict[str, Any]:
    return {"key": key, "name": key, "kind": "virtue", "size": "minor", **more}


def _flaw(key: str, entry: str) -> dict[str, Any]:
    named = {"key": key, "name": key, "entry": {"id": entry}, "size": "minor"}
    return {**named, "substitute": True}


def _fen(folder: Path, *entries: dict[str, Any], **tradition: Any) -> Catalog:
    """The book's catalog with these entries, and the tradition "fen"."""
    fen = {"id": "fen", "kind": "magical_tradition", "name": "Fen", **tradition}
    return made_up_pack(folder / "pack", *entries, fen, base=load_definitive_edition())


def _context(catalog: Catalog, character: Character) -> RuleContext:
    return RuleContext(saga=INFO, character=character, place=NO_AURA, catalog=catalog)


def _stands(catalog: Catalog, character: Character) -> Check:
    found = check_tradition(_context(catalog, character))
    assert found is not None
    return found


def _holding(*entries: str) -> Character:
    taken = tuple(TakenEntry(id=entry) for entry in entries)
    return replace(MEMBER, virtues_and_flaws=taken)


def test_a_similar_entry_fits_the_houses_slot_as_well(tmp_path: Path) -> None:
    """The House gives a Minor Hermetic and a Major non-Hermetic Virtue (DE
    p. 46), so what is similar to one that is of two types is still that."""
    both = {
        "id": "vf_storm_blood",
        "kind": "virtue",
        "name": "Storm Blood",
        "size": "major",
        "category": "supernatural",
        "and_categories": ["hermetic"],
    }
    catalog = _fen(tmp_path, both, house_gifts=HOUSE_GIFTS)
    fen = catalog.get("fen")
    assert isinstance(fen, MagicalTradition)
    offered = {
        gift.slot: {entry.id for entry in similar_entries(catalog, gift)}
        for gift in fen.house_gifts
    }
    assert "vf_quiet_magic" in offered["minor_virtue"]
    assert "vf_tough" not in offered["minor_virtue"]
    assert "vf_embitterment" in offered["major_virtue"]
    assert "vf_storm_blood" not in offered["major_virtue"]

    path = new_saga(tmp_path, MAGUS)
    with writer_on(path, catalog=catalog) as writer:

        def join(slot: str, entry: str) -> Any:
            pick = Pick(choice=slot, entry=EntryRef(id=entry))
            return send(
                writer,
                path,
                ChooseHouse,
                house=EX_MISC,
                tradition_id="fen",
                picks=(pick,),
            )

        for slot, entry, said in (
            ("minor_virtue", "vf_tough", "Only a Minor Hermetic Virtue"),
            ("major_virtue", "vf_storm_blood", "Virtue that isn't Hermetic can"),
        ):
            asked = partial(join, slot, entry)
            assert_refused_unchanged(writer, path, asked, match=said)
        assert isinstance(join("minor_virtue", "vf_quiet_magic"), Applied)
    now = _context(catalog, held(path)[0])
    of_house, of_tradition = check_house(now), check_tradition(now)
    assert of_house is not None and of_house.mark == "✔"
    assert of_tradition is not None and of_tradition.mark == "☞"


#: One that may be taken any number of times.
REED = {
    "id": "vf_reed",
    "kind": "virtue",
    "name": "Reed",
    "size": "minor",
    "category": "general",
    "most_copies": None,
    "most_alike": None,
}
ANY_MINOR = {"slots": [_slot("first"), _slot("second")]}
MAJOR_FLAW = _slot("first", kind="flaw", size="major", or_minors=2)
FOUR_FLAWS = [
    "vf_dark_secret",
    "vf_visions",
    "vf_primogeniture_lineage",
    "vf_small_frame",
]


@pytest.mark.parametrize(
    ("required", "too_few", "enough"),
    [
        (ANY_MINOR, ["vf_tough"], ["vf_tough", "vf_quiet_magic"]),
        (
            {
                "entries": [{"id": "vf_tough"}],
                "picks": [
                    {
                        "key": "pick",
                        "name": "pick",
                        "options": [{"id": "vf_tough"}, {"id": "vf_quiet_magic"}],
                    }
                ],
            },
            ["vf_tough"],
            ["vf_tough", "vf_quiet_magic"],
        ),
        (
            {
                "flaws": [
                    _flaw("first", "vf_weak_characteristics"),
                    _flaw("second", "vf_small_frame"),
                ]
            },
            ["vf_fear"],
            ["vf_fear", "vf_weak_characteristics"],
        ),
        # The first slot takes either, and must leave the second the only one
        # that fits it.
        (
            {"slots": [_slot("any"), _slot("hermetic", category="hermetic")]},
            ["vf_quiet_magic"],
            ["vf_quiet_magic", "vf_tough"],
        ),
        # The Major one fits either slot, and only two Minor ones free it.
        (
            {
                "slots": [
                    _slot("any", size="major", or_minors=2),
                    _slot("hermetic", size="major", category="hermetic", or_minors=2),
                ]
            },
            ["vf_flawless_magic", "vf_tough"],
            ["vf_flawless_magic", "vf_tough", "vf_great_characteristic"],
        ),
        # Minor ones could meet the first, but only its Major one leaves enough
        # for the other two.
        (
            {
                "slots": [
                    {**MAJOR_FLAW, "category": "story"},
                    {**MAJOR_FLAW, "key": "other", "outside_category": "hermetic"},
                    {**MAJOR_FLAW, "key": "hermetic", "category": "hermetic"},
                ]
            },
            FOUR_FLAWS,
            [*FOUR_FLAWS, "vf_clumsy_magic"],
        ),
    ],
    ids=[
        "slots",
        "entry and pick",
        "flaws",
        "narrow slot",
        "minors for a major",
        "minors for two of three",
    ],
)
def test_each_requirement_is_met_by_a_copy_of_its_own(
    tmp_path: Path, required: dict[str, Any], too_few: list[str], enough: list[str]
) -> None:
    catalog = _fen(tmp_path, required=required)
    assert _stands(catalog, _holding(*too_few)).mark == "✘"
    assert _stands(catalog, _holding(*enough)).mark in ("✔", "☞")
    assert _stands(catalog, _holding(*reversed(enough))).mark in ("✔", "☞")


def test_joining_uses_each_copy_they_held_once(tmp_path: Path) -> None:
    """One bought before joining stands for one of two alike, and the other is
    added, as the tradition's. Joining again changes neither."""
    catalog = _fen(tmp_path, REED, required=ANY_MINOR)
    path = new_saga(tmp_path, MAGUS)
    with writer_on(path, catalog=catalog) as writer:

        def join(entry: str) -> Any:
            picks = tuple(
                Pick(choice=key, entry=EntryRef(id=entry))
                for key in ("first", "second")
            )
            return send(
                writer,
                path,
                ChooseHouse,
                house=EX_MISC,
                tradition_id="fen",
                tradition_picks=picks,
            )

        for entry in ("vf_reed", "vf_tough"):
            took = send(
                writer,
                path,
                ChangeVirtuesAndFlaws,
                takes=(Take(entry=EntryRef(id=entry)),),
            )
            assert isinstance(took, Applied)
        # Tough can be taken only once, so it can't answer both.
        assert_refused_unchanged(
            writer, path, lambda: join("vf_tough"), match="can't take that again"
        )
        for _ in range(2):
            assert isinstance(join("vf_reed"), Applied)
            marked = [
                taken.grant is not None and taken.grant.by_tradition
                for taken in held(path)[0].virtues_and_flaws
                if taken.id == "vf_reed"
            ]
            assert marked == [False, True]


def test_choosing_again_keeps_the_copies_it_still_counts(tmp_path: Path) -> None:
    """One the tradition gave stays for its own choice, and what that gave in
    turn stays with it to answer another."""
    entry = {"kind": "virtue", "size": "minor", "category": "general"}
    reed = {"id": "vf_reed", "name": "Reed", **entry}
    lute = {
        "id": "vf_lute",
        "name": "Lute",
        **entry,
        "most_copies": None,
        "most_alike": None,
        "grants": {"entries": [{"id": "vf_reed"}]},
    }
    catalog = _fen(tmp_path, reed, lute, required=ANY_MINOR)
    fen = catalog.get("fen")
    assert isinstance(fen, MagicalTradition)
    theirs = replace(BY_FEN, choice="first", reason="required by Fen")
    lute_gave = Grant(by="vf_lute", by_copy="a" * 32, reason="Lute", book="House")
    holds = replace(
        MEMBER,
        virtues_and_flaws=(
            TakenEntry(id="vf_lute", copy_id="a" * 32, grant=theirs),
            TakenEntry(id="vf_reed", copy_id="b" * 32, grant=lute_gave),
            TakenEntry(id="vf_lute", copy_id="c" * 32),
        ),
    )
    for second in ("vf_reed", "vf_lute"):
        picks = (
            Pick(choice="first", entry=EntryRef(id="vf_lute")),
            Pick(choice="second", entry=EntryRef(id=second)),
        )
        after = choose_tradition(_context(catalog, holds), fen, picks=picks)
        assert after.virtues_and_flaws == holds.virtues_and_flaws


def test_a_marked_copy_that_does_not_fit_leaves_the_rest_alone(tmp_path: Path) -> None:
    """A Minor one kept for a Major Hermetic slot it can't fill doesn't have
    that slot take a Virtue that another needs."""
    slots = [
        _slot(key, size="major", category="hermetic", or_minors=2)
        for key in ("first", "second")
    ]
    catalog = _fen(tmp_path, required={"slots": slots})
    holds = _holding("vf_tough", "vf_quiet_magic", "vf_subtle_magic")
    tough, *rest = holds.virtues_and_flaws
    marked = replace(tough, grant=replace(BY_FEN, choice="first"))
    found = _stands(catalog, replace(holds, virtues_and_flaws=(marked, *rest)))
    assert (found.mark, found.words) == ("✘", "first: Tough isn't one.")


@pytest.mark.parametrize(
    ("gone", "mark", "words"),
    [
        ("vf_lost", "☞", "first: what they hold isn't in the catalog."),
        ("old:vf_lost", "☞", "first: what they hold isn't in the catalog."),
        (
            "vf_tough",
            "✘",
            "The tradition requires Tough, which can be taken only once, and what "
            "they have leaves no room for it.",
        ),
    ],
    ids=["not in the catalog", "out of play", "one too many"],
)
def test_what_a_choice_took_that_no_longer_counts_is_told(
    tmp_path: Path, gone: str, mark: str, words: str
) -> None:
    """Unless something else they hold meets the choice."""
    lost = gone != "vf_tough"
    slot = _slot("first", kind="flaw" if lost else "virtue")
    required = {"entries": [{"id": "vf_tough"}], "slots": [slot]}
    catalog = _fen(tmp_path, required=required)
    known = catalog.get("vf_visions")
    assert known is not None
    old = OutOfPlay(
        source_id="old",
        prefix="old",
        title="Old",
        entries={"old:vf_lost": replace(known, id="old:vf_lost")},
    )
    catalog = replace(catalog, out_of_play=(old,))
    tough = _holding("vf_tough").virtues_and_flaws
    chosen = TakenEntry(id=gone, grant=replace(BY_FEN, choice="first"))
    holds = replace(MEMBER, virtues_and_flaws=(*tough, chosen))
    found = _stands(catalog, holds)
    assert (found.mark, found.words) == (mark, words)

    other = TakenEntry(id="vf_visions" if lost else "vf_quiet_magic")
    met = replace(holds, virtues_and_flaws=(*tough, other, chosen))
    assert _stands(catalog, met).mark == "✔"


NO_ROOM = (
    "The tradition requires {}, which can be taken only once, and what they have "
    "leaves no room for it."
)


@pytest.mark.parametrize(
    ("free", "chosen", "told"),
    [
        (["vf_small_frame"], ["vf_lost"], ""),
        (["vf_small_frame"], ["vf_study_requirement"], "Study Requirement"),
        ([], ["vf_small_frame", "vf_lost"], ""),
        (["vf_visions"], ["vf_small_frame", "vf_visions"], "Visions"),
        (["vf_visions"], ["vf_small_frame", "vf_lost"], "met"),
    ],
    ids=["lost", "too many", "one of two lost", "one of two too many", "met"],
)
def test_too_few_minor_ones_do_not_hide_what_no_longer_counts(
    tmp_path: Path, free: list[str], chosen: list[str], told: str
) -> None:
    """A Minor one they hold, which can't meet a Major slot by itself, doesn't
    have the check overlook what was chosen for it."""
    required: dict[str, Any] = {"entries": [{"id": "vf_study_requirement"}]}
    required["slots"] = [MAJOR_FLAW]
    if told == "Visions":
        required["entries"].append({"id": "vf_visions"})
    catalog = _fen(tmp_path, required=required)
    mark = replace(BY_FEN, choice="first")
    kept = tuple(TakenEntry(id=entry, grant=mark) for entry in chosen)
    holds = _holding("vf_study_requirement", *free)
    holds = replace(holds, virtues_and_flaws=(*holds.virtues_and_flaws, *kept))
    found = _stands(catalog, holds)
    if told == "met":
        assert found.mark == "✔"
    elif told:
        assert (found.mark, found.words) == ("✘", NO_ROOM.format(told))
    else:
        lost = "first: what they hold isn't in the catalog."
        assert (found.mark, found.words) == ("☞", lost)


SLANDER_AND_EVIL = ["vf_curse_of_slander", "vf_tainted_with_evil"]
VISIONS_DWARF_OR_TOUGH = {
    "key": "pick",
    "name": "pick",
    "options": [{"id": "vf_visions"}, {"id": "vf_dwarf"}, {"id": "vf_tough"}],
}
TWO_BY_NAME = [
    _flaw("weak", "vf_weak_characteristics"),
    _flaw("clumsy", "vf_clumsy_magic"),
]


@pytest.mark.parametrize(
    ("required", "marked", "free", "named"),
    [
        # Two more for the slot that was begun, or one for each Flaw.
        (
            {"slots": [{**MAJOR_FLAW, "or_minors": 3}], "flaws": TWO_BY_NAME},
            {"first": "vf_small_frame"},
            SLANDER_AND_EVIL,
            ["first"],
        ),
        # Two more for the first slot, or one for each of the others.
        (
            {
                "slots": [
                    {**MAJOR_FLAW, "or_minors": 3},
                    {**MAJOR_FLAW, "key": "second", "name": "second"},
                    {**MAJOR_FLAW, "key": "third", "name": "third"},
                ]
            },
            {
                "first": "vf_small_frame",
                "second": "vf_judged_unfairly",
                "third": "vf_visions",
            },
            SLANDER_AND_EVIL,
            ["first"],
        ),
        # Dwarf fits the slot too, which two Minor ones can meet.
        (
            {
                "slots": [{**MAJOR_FLAW, "category": "general"}],
                "flaws": [{**_flaw("dwarf", "vf_dwarf"), "size": "major"}],
            },
            {},
            ["vf_dwarf", "vf_major_ambitious", "vf_small_frame", "vf_judged_unfairly"],
            [],
        ),
        # More slots than every way of meeting is tried for.
        (
            {
                "slots": [
                    _slot(f"slot_{at}", size="major", or_minors=2) for at in range(11)
                ]
            },
            {},
            ["vf_reed"] * 22,
            [],
        ),
        # Only the second Flaw needs a substitute, whatever the pick takes.
        (
            {
                "picks": [VISIONS_DWARF_OR_TOUGH],
                "slots": [_slot("virtue")],
                "flaws": [
                    {**_flaw("first", "vf_dwarf"), "size": "major"},
                    _flaw("second", "vf_weak_characteristics"),
                ],
            },
            {},
            [
                "vf_dwarf",
                "vf_major_ambitious",
                "vf_visions",
                "vf_tough",
                "vf_quiet_magic",
            ],
            ["second"],
        ),
        # The slot needs the second Flaw's own, and the first keeps its own.
        (
            {
                "picks": [VISIONS_DWARF_OR_TOUGH],
                "slots": [
                    _slot("general", kind="flaw", category="general"),
                    _slot("virtue"),
                ],
                "flaws": [
                    _flaw("second", "vf_small_frame"),
                    {**_flaw("first", "vf_dwarf"), "size": "major"},
                ],
            },
            {},
            [
                "vf_small_frame",
                "vf_dwarf",
                "vf_major_ambitious",
                "vf_visions",
                "vf_tough",
                "vf_quiet_magic",
            ],
            ["second"],
        ),
    ],
    ids=[
        "begun or two Flaws",
        "begun or two others",
        "by itself",
        "many",
        "pick",
        "pick and a slot",
    ],
)
def test_slots_that_take_minor_ones_leave_most_requirements_met(
    tmp_path: Path,
    required: dict[str, Any],
    marked: dict[str, str],
    free: list[str],
    named: list[str],
) -> None:
    catalog = _fen(tmp_path, REED, required=required)
    kept = tuple(
        TakenEntry(id=entry, grant=replace(BY_FEN, choice=key))
        for key, entry in marked.items()
    )
    holds = _holding(*free)
    holds = replace(holds, virtues_and_flaws=(*kept, *holds.virtues_and_flaws))
    found = _stands(catalog, holds)
    assert [key for key in ("first", "second", "third") if key in found.words] == named
    assert found.mark == ("✔" if not named else "✘" if marked else "☞")


def test_a_required_ability_is_a_paid_minimum(tmp_path: Path) -> None:
    """Joining gives no experience in it, and a score of 1 meets it."""
    catalog = _fen(tmp_path, required=AWARENESS)
    path = new_saga(tmp_path, MAGUS)
    with writer_on(path, catalog=catalog) as writer:
        joined = send(writer, path, ChooseHouse, house=EX_MISC, tradition_id="fen")
        assert isinstance(joined, Applied)
        assert held(path)[0].abilities == ()
        # A score of 1 costs 5 experience (DE p. 47).
        for amount, mark in ((4, "✘"), (1, "✔")):
            paid = send(
                writer,
                path,
                SpendCreationXp,
                budget="stage_apprenticeship",
                target="ab_awareness",
                amount=amount,
            )
            assert isinstance(paid, Applied)
            assert _stands(catalog, held(path)[0]).mark == mark
        left = send(writer, path, ChooseTradition, tradition_id=None)
        assert isinstance(left, Applied)
    (awareness,) = held(path)[0].abilities
    assert (awareness.xp, awareness.granted_xp) == (5, 0)


def _given_free(paid: int) -> AbilityXp:
    return AbilityXp(id="ab_awareness", xp=5 + paid, granted_xp=5, grants=(BY_FEN,))


@pytest.mark.parametrize("paid", [0, 10])
def test_free_experience_a_saga_already_has_goes_with_the_tradition(
    tmp_path: Path, paid: int
) -> None:
    """The check marks it, and choosing again or leaving, In Creation or In
    Play, takes back what nobody paid for."""
    catalog = _fen(tmp_path, required=AWARENESS)
    member = replace(MEMBER, abilities=(_given_free(paid),))
    found = _stands(catalog, member)
    assert found.mark == "✘" and "Choosing a tradition again" in found.words
    for index, (state, chosen) in enumerate(
        (("In Creation", "fen"), ("In Creation", None), ("In Play", None))
    ):
        folder = tmp_path / str(index)
        folder.mkdir()
        path = new_saga(folder, replace(member, play_state=state))
        with writer_on(path, catalog=catalog) as writer:
            made = send(writer, path, ChooseTradition, tradition_id=chosen)
            assert isinstance(made, Applied)
        abilities = held(path)[0].abilities
        assert [each.xp for each in abilities] == ([paid] if paid else [])
        assert not any(each.granted_xp or each.grants for each in abilities)


def test_releasing_what_a_giver_marked_keeps_what_they_have() -> None:
    """Virtues and Flaws stay as their own. Free experience goes with the last
    mark that gave it, and stays while another giver's mark is left."""
    other = replace(BY_FEN, by="vf_other", by_tradition=False, by_copy="1" * 32)
    shared = replace(_given_free(10), id="ab_swim", grants=(BY_FEN, other))
    tough = TakenEntry(id="vf_tough", copy_id="a" * 32, grant=BY_FEN)
    reed = TakenEntry(id="vf_reed", copy_id="b" * 32, grant=other)
    before = replace(
        MEMBER,
        virtues_and_flaws=(tough, reed),
        abilities=(_given_free(10), shared),
        spells=(TakenEntry(id="sp_lamp", grant=BY_FEN),),
    )
    after = release_grants(before, lambda grant: grant.by_tradition)
    assert after.virtues_and_flaws == (replace(tough, grant=None), reed)
    assert after.spells == (TakenEntry(id="sp_lamp"),)
    assert after.abilities == (
        AbilityXp(id="ab_awareness", xp=10),
        replace(shared, grants=(other,)),
    )


@pytest.mark.parametrize(
    "holds",
    [{"vf_small_frame": ""}, {}, {"vf_small_frame": "any", "vf_visions": "small"}],
    ids=["held", "new", "again without the substitute"],
)
def test_a_flaw_required_by_name_is_not_picked_for_another_choice(
    tmp_path: Path, holds: dict[str, str]
) -> None:
    """It can be taken once, for the Flaw required by name, whether they hold it
    already or the tradition gave it for the other choice."""
    required = {
        "slots": [_slot("any", kind="flaw")],
        "flaws": [_flaw("small", "vf_small_frame")],
    }
    catalog = _fen(tmp_path, required=required)
    fen = catalog.get("fen")
    assert isinstance(fen, MagicalTradition)
    picks = (Pick(choice="any", entry=EntryRef(id="vf_small_frame")),)
    taken = tuple(
        TakenEntry(id=entry, grant=replace(BY_FEN, choice=key) if key else None)
        for entry, key in holds.items()
    )
    context = _context(catalog, replace(MEMBER, virtues_and_flaws=taken))
    with pytest.raises(ValueError, match="can't take that again"):
        choose_tradition(context, fen, picks=picks)


def test_choosing_again_with_the_same_picks_changes_nothing(tmp_path: Path) -> None:
    """What the House gives leaves no room for the one required outright, and the
    pick, which is for another Form, isn't what stands in its way."""

    def extractor(form: str) -> dict[str, Any]:
        chosen = [{"blank": "form", "value": form}]
        return {"id": "vf_extractor_of_form_vis", "choices": chosen}

    required = {"entries": [extractor("ignem")], "slots": [_slot("any")]}
    catalog = _fen(tmp_path, required=required)
    fen = catalog.get("fen")
    assert isinstance(fen, MagicalTradition)
    ignem = fen.required.entries[0]
    aquam = replace(ignem, choices=(replace(ignem.choices[0], value="aquam"),))
    from_house = Grant(by=EX_MISC, by_house=True, reason="House", book="House")
    houses = TakenEntry(id=ignem.id, choices=ignem.choices, grant=from_house)
    holds = replace(MEMBER, virtues_and_flaws=(houses,))
    picks = (Pick(choice="any", entry=aquam),)
    once = choose_tradition(_context(catalog, holds), fen, picks=picks)
    assert [taken.choices for taken in once.virtues_and_flaws] == [
        ignem.choices,
        aquam.choices,
    ]
    assert choose_tradition(_context(catalog, once), fen, picks=picks) == once


def test_picks_nothing_has_checked_cannot_be_given() -> None:
    gift = Gift(grants=Grants(), mark=BY_FEN)
    with pytest.raises(TypeError, match="marked"):
        check_picks(Catalog({}), "House", (gift,), ())
    with pytest.raises(TypeError, match="check_picks"):
        CheckedPicks(giver="House", gifts=(), picks=())
