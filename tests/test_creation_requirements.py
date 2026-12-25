"""What a Virtue or Flaw gives for free, what each type of character must and
should hold, and what each costs (DE pp. 55-64)."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from itertools import combinations, permutations
from pathlib import Path
from typing import Any

import pytest
from conftest import INFO, made_up_pack, writer_on
from creation_kit import (  # noqa: F401
    LATER,
    RANKED,
    checks_of,
    chooser_fixture,
    drop,
    edit,
    everything,
    from_copy,
    held,
    houses_fixture,
    path_fixture,
    picked,
    send,
    stands,
    step_of,
    strict_fixture,
)

from armarius.catalog import (
    DE_BOOK,
    Ability,
    Catalog,
    CatalogError,
    CreationStage,
    EntryRef,
    load_definitive_edition,
)
from armarius.commands import (
    Applied,
    ChooseHouse,
    ChooseMythicKind,
    Desk,
    FinishCreation,
    FinishSteps,
    Refused,
    Result,
    SingleWriter,
    SpendCreationXp,
    TakeVirtueOrFlaw,
)
from armarius.records import AbilityXp, Character, CharacterType, Grant, TakenEntry
from armarius.rules import (
    NO_AURA,
    VIRTUE_AND_FLAW_CHECKS,
    Check,
    Mark,
    RuleContext,
    ability_access,
    check_requirements,
    check_supernatural_abilities,
    confidence_score,
    fact_targets,
    has_the_gift,
    is_from_creation,
)

TWO = [{"id": "vf_luck"}, {"id": "vf_omen"}]
#: One that gives a Virtue, a Minor Flaw and an Ability, and offers two choices.
GIVING = {
    "id": "vf_giving",
    "name": "Giving",
    "kind": "virtue",
    "size": "minor",
    "category": "general",
    "grants": {
        "entries": [{"id": "vf_scholar"}, {"id": "vf_slip"}],
        "abilities": [{"id": "ab_awareness"}],
        "picks": [{"key": "pick", "name": "Pick", "options": TWO}],
        "slots": [
            {"key": "slot", "name": "Slot", "kind": "virtue", "size": "minor"}
            | {"category": "hermetic"}
        ],
    },
}
LUCK, QUIET = ("pick", "vf_luck", ""), ("slot", "vf_quiet", "")
GIVES = "What Giving gives"
ALONE = "Supernatural Abilities"


def _entry(key: str, kind: str, size: str) -> dict[str, object]:
    return {"id": key, "name": key, "kind": kind, "size": size, "category": "general"}


@pytest.fixture(name="pack")
def pack_fixture(tmp_path: Path, houses: Catalog) -> Catalog:
    slips = (_entry(f"vf_slip_{n}", "flaw", "minor") for n in range(5))
    return made_up_pack(tmp_path / "giving", GIVING, *slips, base=houses)


@pytest.fixture(name="taker")
def taker_fixture(path: Path, pack: Catalog):
    with writer_on(path, catalog=pack) as single:
        single.admit("ana", "player")
        yield single


def take(writer: SingleWriter, path: Path, entry: str, *picks: tuple[str, str, str]):
    ref = EntryRef(id=entry)
    return send(writer, path, TakeVirtueOrFlaw, entry=ref, picks=picked(*picks))


def the(checks: tuple[Check, ...], step: str) -> Check:
    return next(check for check in checks if check.step == step)


def worst_of(checks: tuple[Check, ...], step: str) -> Check:
    """The worst of the lines on `step`: an entry has one for each thing it
    requires."""
    return max(
        (check for check in checks if check.step == step),
        key=lambda check: "✔☞○✘".index(check.mark),
    )


def test_a_pick_the_entry_doesnt_offer_is_refused(path: Path, taker: SingleWriter):
    before = everything(path)
    for entry, *picks in (
        ("vf_giving", ("elsewhere", "vf_luck", "")),
        ("vf_giving", LUCK, ("pick", "vf_omen", "")),
        ("vf_giving", ("pick", "vf_elsewhere", "")),
        ("vf_giving", ("slot", "ab_awareness", "")),
        ("vf_giving", LUCK, ("slot", "vf_luck", "")),
        # What it gives outright leaves no room for another.
        ("vf_giving", LUCK, ("slot", "vf_scholar", "")),
        # Nothing could answer the choices of what is picked.
        ("vf_giving", LUCK, ("slot", "vf_giving", "")),
        ("vf_tough", LUCK),
    ):
        refused = take(taker, path, entry, *picks)
        assert isinstance(refused, Refused) and refused.reason == "invalid"
        assert "_" not in refused.words and "elsewhere" not in refused.words
        assert everything(path) == before


def test_an_entry_gives_what_it_says_in_the_same_write(
    path: Path, taker: SingleWriter, strict: bool
):
    """DE pp. 63 and 105: what comes with one costs nothing and is outside the
    limit on Minor Flaws."""
    slips = tuple(TakenEntry(id=f"vf_slip_{n}") for n in range(5))
    edit(taker, path, type="companion", virtues_and_flaws=slips)
    plain = the(checks_of(taker, path), "Flaws").budget
    result = take(taker, path, "vf_giving", LUCK, QUIET)
    assert isinstance(result, Applied)
    now, _ = held(path)
    giver, *given = now.virtues_and_flaws[5:]
    assert giver.grant is None
    assert [(t.id, t.grant and (t.grant.by_copy, t.grant.choice)) for t in given] == [
        ("vf_scholar", (giver.copy_id, "")),
        ("vf_slip", (giver.copy_id, "")),
        ("vf_luck", (giver.copy_id, "pick")),
        ("vf_quiet", (giver.copy_id, "slot")),
    ]
    assert [(a.id, a.granted_xp) for a in now.abilities] == [("ab_awareness", 5)]
    flaws, virtues = (the(result.checks, step).budget for step in ("Flaws", "Virtues"))
    assert plain and flaws and virtues and flaws.total == plain.total
    assert [(li.source_id, li.amount) for li in virtues.lines if li.amount < 0] == [
        ("vf_giving", -1)
    ]
    assert the(result.checks, GIVES).mark == "✔"

    # Dropped, it takes all of that with it.
    assert isinstance(drop(taker, path, "vf_giving"), Applied)
    now, _ = held(path)
    assert ([t.id for t in now.virtues_and_flaws], now.abilities) == (
        [slip.id for slip in slips],
        (),
    )
    # A copy of their own leaves no room for the one it gives, nor does it come
    # back by itself once theirs has gone.
    assert isinstance(take(taker, path, "vf_scholar"), Applied)
    begun = the(take_checks(taker, path), GIVES)
    assert begun.mark == "✘" and "vf_scholar, which can be taken only" in begun.words
    assert "Dropping both and taking the Virtue again" in begun.words
    result = drop(taker, path, "vf_scholar")
    assert isinstance(result, Applied)
    assert "is missing" in the(result.checks, GIVES).words

    # One gained in play still leaves no room, back in creation.
    drop(taker, path, "vf_giving")
    later = Grant(gained="In Play", reason="Later", book="House Rules", page=9)
    gained = TakenEntry(id="vf_scholar", grant=later)
    edit(taker, path, virtues_and_flaws=(*slips, gained))
    assert "can be taken only" in the(take_checks(taker, path), GIVES).words
    edit(taker, path, virtues_and_flaws=slips)

    # What an edit says it gave, and it doesn't give, is marked.
    take(taker, path, "vf_tough")
    now, _ = held(path)
    stray = from_copy(now.virtues_and_flaws[-1].copy_id)
    odd = TakenEntry(id="vf_scholar", grant=stray)
    edit(taker, path, virtues_and_flaws=(*now.virtues_and_flaws, odd))
    found = the(checks_of(taker, path), "What Tough gives")
    assert found.mark == "✘" and "doesn't give them" in found.words
    drop(taker, path, "vf_tough")

    # A fit the book doesn't allow is saved and marked, and alone holds them
    # back.
    ranked = (*slips, *RANKED)
    edit(taker, path, virtues_and_flaws=ranked)
    assert isinstance(finish(taker, path), Applied)
    edit(taker, path, play_state="In Creation")
    result = take(taker, path, "vf_giving", LUCK, ("slot", "vf_sight", ""))
    assert isinstance(result, Applied) and the(result.checks, GIVES).mark == "✘"
    assert isinstance(finish(taker, path), Refused if strict else Applied)


def test_an_ability_a_virtue_gives_is_theirs_while_they_hold_it(
    path: Path, tmp_path: Path, pack: Catalog, strict: bool
):
    """DE p. 64: with The Gift or without it, taking a Virtue is how anyone may
    have the Supernatural Ability it gives."""
    keen = _entry("vf_keen", "virtue", "minor") | {"name": "Keen on {thing}"}
    keen["grants"] = {"abilities": [{"id": "ab_area_lore"}]}
    seer = _entry("vf_seer", "virtue", "minor")
    seer["grants"] = {"abilities": [{"id": "ab_second_sight"}]}
    catalog = made_up_pack(tmp_path / "keen", keen, seer, base=pack)
    own = AbilityXp(id="ab_area_lore", detail="rhine", xp=5)
    slips = tuple(TakenEntry(id=f"vf_slip_{n}") for n in range(5))

    def abilities() -> list[tuple[str, str, int, int]]:
        now, _ = held(path)
        return [(a.id, a.detail, a.xp, a.granted_xp) for a in now.abilities]

    with writer_on(path, catalog=catalog) as writer:
        writer.admit("ana", "player")
        edit(writer, path, type="companion", virtues_and_flaws=slips, abilities=(own,))
        # Its blank is the Virtue's own, and what they have in another case is it.
        ref = EntryRef(id="vf_keen", detail="Rhine")
        result = send(writer, path, TakeVirtueOrFlaw, entry=ref)
        assert isinstance(result, Applied)
        assert abilities() == [("ab_area_lore", "rhine", 10, 5)]
        assert the(result.checks, "What Keen on Rhine gives").mark == "✔"
        assert isinstance(drop(writer, path, "vf_keen", "Rhine"), Applied)
        assert abilities() == [("ab_area_lore", "rhine", 5, 0)]
        # With its blank unfilled nothing says which it gives, so it gives none.
        checks = finished_checks(take(writer, path, "vf_keen"))
        assert abilities() == [("ab_area_lore", "rhine", 5, 0)]
        unsaid = next(check for check in checks if check.step.startswith("What Keen"))
        assert unsaid.mark == "○" and "blank" in unsaid.words
        assert isinstance(drop(writer, path, "vf_keen"), Applied)

        # What they add stays when the Virtue goes, and is marked then.
        # Two that give it give it once, for as long as either is held. No
        # budget pays for it.
        for change, key in (
            *((take, "vf_seer"), (take, "vf_second_sight")),
            (drop, "vf_seer"),
        ):
            result = change(writer, path, key)
            assert abilities()[1:] == [("ab_second_sight", "", 5, 5)]
            assert step_of(result, ALONE) is None
        assert held(path)[0].creation_ledger == ()
        now, _ = held(path)
        more = replace(now.abilities[1], xp=15)
        edit(writer, path, abilities=(now.abilities[0], more))
        result = drop(writer, path, "vf_second_sight")
        assert isinstance(result, Applied) and the(result.checks, ALONE).mark == "✘"
        assert abilities()[1:] == [("ab_second_sight", "", 10, 0)]
        steps = FinishSteps(checks=(check_supernatural_abilities,))
        finished = send(writer, path, FinishCreation, steps=steps)
        assert isinstance(finished, Refused if strict else Applied)


@pytest.mark.parametrize(
    ("type", "gifted", "second", "mark"),
    [
        ("companion", False, False, "✘"),
        ("companion", True, False, "✔"),
        ("companion", True, True, "✘"),
        # Casting spells is the one that a magus has.
        ("magus", True, False, "✘"),
    ],
)
def test_the_gift_alone_lets_only_one_supernatural_ability_be_learned(
    path: Path,
    tmp_path: Path,
    pack: Catalog,
    type: CharacterType,
    gifted: bool,
    second: bool,
    mark: Mark,
):
    """DE p. 64."""
    ability = {"id": "ab_ours", "name": "Ours of {thing}", "kind": "ability"}
    ability |= {"type": "supernatural", "needs_experience": True}
    catalog = made_up_pack(tmp_path / "ours", ability, base=pack)
    gift = (TakenEntry(id="vf_the_gift"),) if gifted else ()
    with writer_on(path, catalog=catalog) as writer:
        writer.admit("ana", "player")
        edit(writer, path, type=type, virtues_and_flaws=gift, abilities=())
        for key in ("ab_second_sight", *(["ab_ours"] if second else [])):
            detail = "bees" if key == "ab_ours" else ""
            what = {"budget": LATER, "amount": 5, "target": key, "detail": detail}
            spent = send(writer, path, SpendCreationXp, **what)
            assert isinstance(spent, Applied)
        found = the(spent.checks, ALONE)
        assert (found.mark, found.citation.page) == (mark, 64)
        assert "Second Sight" in found.words
        # It is said once.
        assert "Second Sight" not in the(spent.checks, "Later Life").words
        # What is offered is what they could then have.
        ours, stage = catalog.get("ab_ours"), catalog.get(LATER)
        assert isinstance(ours, Ability) and isinstance(stage, CreationStage)
        for kinds in ((), ("bees",), ("bees", "wax")):
            two = tuple(AbilityXp(id="ab_ours", detail=kind, xp=5) for kind in kinds)
            now = replace(held(path)[0], abilities=two)
            context = RuleContext(
                saga=INFO, character=now, place=NO_AURA, catalog=catalog
            )
            room = gifted and type != "magus" and len(kinds) < 2
            assert ability_access(context, ours, stage).allowed is room
    # One the catalog lacks counts for nothing.
    with writer_on(path, catalog=pack) as writer:
        writer.admit("ana", "player")
        alone = the(checks_of(writer, path), ALONE).mark
        assert alone == ("✔" if second else mark)


def take_checks(writer: SingleWriter, path: Path) -> tuple[Check, ...]:
    return finished_checks(take(writer, path, "vf_giving"))


def finished_checks(result: Result) -> tuple[Check, ...]:
    assert isinstance(result, Applied)
    return result.checks


def _offering(entry: str) -> dict[str, object]:
    options = [{"id": entry}, {"id": "vf_luck"}]
    return {"key": "pick", "name": "Pick", "options": options}


@pytest.mark.parametrize(
    ("grants", "words"),
    [
        ({"entries": [{"id": "vf_giving"}]}, "has a choice to make"),
        ({"entries": [{"id": "vf_plain"}]}, "gives more in turn"),
        ({"picks": [_offering("vf_giving")]}, "has a choice to make"),
        ({"picks": [_offering("vf_plain")]}, "gives more in turn"),
    ],
)
def test_a_gift_is_refused_that_no_take_could_finish(
    tmp_path: Path, pack: Catalog, grants: dict[str, Any], words: str
):
    gives_one = {"entries": [{"id": "vf_scholar"}]}
    plain = {**GIVING, "id": "vf_plain", "grants": gives_one}
    outer = {**GIVING, "id": "vf_outer", "grants": grants}
    with pytest.raises(CatalogError, match=words):
        made_up_pack(tmp_path / "loops", plain, outer, base=pack)


#: What the two kinds with points of their own require, at the sizes DE gives.
REQUIRED = (
    _entry("vf_devil_child", "virtue", "free"),
    _entry("vf_demonic_blood", "virtue", "major"),
    _entry("vf_demonic_might", "virtue", "minor"),
    _entry("vf_puissant_ability", "virtue", "minor") | {"name": "Puissant {ability}"},
    _entry("vf_tragic_life", "flaw", "major"),
    _entry("vf_nephilim", "virtue", "free"),
    _entry("vf_strong_angelic_heritage", "virtue", "minor"),
    _entry("vf_blood_of_the_nephilim", "virtue", "major"),
    _entry("vf_greater_immunity", "virtue", "major") | {"name": "Immune to {hazard}"},
    _entry("vf_great_characteristic", "virtue", "minor")
    | {"name": "Great {characteristic}", "most_copies": 2, "most_alike": 2},
    _entry("vf_improved_characteristics", "virtue", "minor"),
    _entry("vf_sense_holiness_and_unholiness", "virtue", "minor"),
    *(_entry(f"vf_bane_{n}", "flaw", "major") for n in range(5)),
    *(_entry(f"vf_boon_{n}", "virtue", "major") for n in range(8)),
)


def required_beside(base: Catalog) -> list[dict[str, object]]:
    """Those of `REQUIRED` that `base` has yet to have."""
    return [entry for entry in REQUIRED if entry["id"] not in base]


@pytest.mark.parametrize(
    ("name", "picks", "page", "banes", "steps"),
    [
        # (Flaws they may still take, Virtues left) with none of the Major
        # Flaws they choose for themselves, and with each more. The last is one
        # too many, and pays only up to the limit.
        (
            "devil_child",
            (("free_virtue", "vf_demonic_might", ""),),
            56,
            3,
            [(7, 3), (4, 9), (1, 15), (-2, 17)],
        ),
        ("nephilim", (), 58, 4, [(10, -10), (7, -4), (4, 2), (1, 8), (-2, 10)]),
    ],
)
def test_a_kinds_own_points_stand_in_place_of_its_types(
    path: Path,
    tmp_path: Path,
    houses: Catalog,
    name: str,
    picks: tuple[tuple[str, str, str], ...],
    page: int,
    banes: int,
    steps: list[tuple[int, int]],
):
    """DE pp. 56 and 58: what it gives is free, what it requires counts, and
    the Flaws of its own pay as its own text says."""
    catalog = made_up_pack(
        tmp_path / "kinds",
        *required_beside(houses),
        base=houses,
    )
    with writer_on(path, catalog=catalog) as writer:
        writer.admit("ana", "player")
        edit(writer, path, type="Mythic Companion")
        result = send(
            writer, path, ChooseMythicKind, kind=f"kind_{name}", picks=picked(*picks)
        )
        found: list[tuple[int, int]] = []
        for n in range(banes + 1):
            assert isinstance(result, Applied)
            now = checks_of(writer, path)
            flaws, virtues = (the(now, step) for step in ("Flaws", "Virtues"))
            assert flaws.budget and virtues.budget
            assert {c.citation.page for c in (flaws, virtues)} == {page}
            assert flaws.citation.book == DE_BOOK
            lines = virtues.budget.lines
            found.append((flaws.budget.total, virtues.budget.total))
            assert virtues.mark == ("✘" if found[-1][1] < 0 else "✔")
            result = take(writer, path, f"vf_bane_{n}")
        assert found == steps
        free_lines = [li for li in lines if "(free, " in li.label]
        assert {(li.amount, li.citation.page) for li in free_lines} == {(0, page)}
        kind_name = name.replace("_", " ").title()
        assert all(kind_name in li.label.partition("(free, ")[2] for li in free_lines)
        free = {li.source_id for li in free_lines}
        assert free >= {f"vf_{name}", *(pick[1] for pick in picks)}
        assert flaws.mark == "✘"
        for n in range(8):
            result = take(writer, path, f"vf_boon_{n}")
        assert isinstance(result, Applied)
        assert (
            "more than any Flaws could pay for" in the(result.checks, "Virtues").words
        )


def test_a_kinds_points_are_for_whoever_is_of_it_and_holds_what_it_requires(
    path: Path, tmp_path: Path, houses: Catalog
):
    """DE p. 56: the Flaw a Devil Child must take pays for what they must."""
    catalog = made_up_pack(tmp_path / "kinds", *required_beside(houses), base=houses)

    def points() -> list[tuple[int, int]]:
        now = checks_of(writer, path)
        budgets = [the(now, step).budget for step in ("Flaws", "Virtues")]
        return [(b.lines[0].amount, b.total) for b in budgets if b]

    with writer_on(path, catalog=catalog) as writer:
        writer.admit("ana", "player")
        edit(writer, path, type="Mythic Companion")
        might = picked(("free_virtue", "vf_demonic_might", ""))
        of_it: dict[str, Any] = {"kind": "kind_devil_child", "picks": might}
        send(writer, path, ChooseMythicKind, **of_it)
        assert points() == [(10, 7), (3, 3)]
        # The three at no cost are there to balance that Flaw, so without it
        # nothing pays for the four that the kind requires.
        drop(writer, path, "vf_tragic_life")
        assert points() == [(10, 10), (0, -4)]
        # Their own copy pays as any other Flaw does, two for each point.
        take(writer, path, "vf_tragic_life")
        assert points() == [(10, 7), (6, 2)]
        # Nor does one that may not stand in its place balance anything: a
        # Minor Flaw, a Virtue, and one gained since creation.
        for instead, expected in (
            ("vf_slip", [(10, 9), (2, -2)]),
            ("vf_boon_0", [(10, 10), (0, -7)]),
            ("vf_bane_0", [(10, 7), (3, 3)]),
        ):
            edit(writer, path, virtues_and_flaws=())
            pick = picked(
                ("free_virtue", "vf_demonic_might", ""), ("flaw", instead, "")
            )
            send(writer, path, ChooseMythicKind, kind="kind_devil_child", picks=pick)
            assert points() == expected
        now, _ = held(path)
        later = tuple(
            replace(t, grant=replace(t.grant, gained="gained In Play"))
            if t.grant and t.grant.choice == "flaw"
            else t
            for t in now.virtues_and_flaws
        )
        edit(writer, path, virtues_and_flaws=later)
        assert points() == [(10, 10), (0, -4)]
        # Flaws could still pay for 21 points of Virtues and no more, whatever
        # they hold: with what the kind requires, and with none of it.
        boons = tuple(TakenEntry(id=f"vf_boon_{n}") for n in range(7))
        minor = tuple(TakenEntry(id=key) for key in ("vf_hex", "vf_luck", "vf_omen"))
        for most in ((*later, *boons[:5], *minor[:2]), boons):
            edit(writer, path, virtues_and_flaws=most)
            assert "than any Flaws" not in the(checks_of(writer, path), "Virtues").words
            edit(writer, path, virtues_and_flaws=(*most, minor[2]))
            assert (
                "more than any Flaws" in the(checks_of(writer, path), "Virtues").words
            )
        edit(writer, path, virtues_and_flaws=())
        send(writer, path, ChooseMythicKind, **of_it)
        # What it gave is free only while it is their kind, and open to them.
        now, _ = held(path)
        # Before the catalog says what it is, the Flaw itself pays, and another
        # it knows nothing of doesn't.
        required = required_beside(houses)
        known = [entry for entry in required if entry["id"] != "vf_tragic_life"]
        without = made_up_pack(tmp_path / "without", *known, base=houses)
        of_kind = {"type": now.type, "mythic_kind": now.mythic_kind}
        for key, left in (("vf_tragic_life", 3), ("vf_unheard_of", -4)):
            listed = tuple(
                replace(t, id=key) if t.id == "vf_tragic_life" else t
                for t in now.virtues_and_flaws
            )
            found = stands(without, **of_kind, virtues_and_flaws=listed)
            budget = found["Virtues"].budget
            assert budget and budget.total == left
        edit(writer, path, mythic_kind=None)
        assert points() == [(10, 7), (6, 1)]
        edit(writer, path, mythic_kind=now.mythic_kind, type="grog")
        assert points() == [(3, 0), (3, -2)]


GREEDY = {"kind": "holds", "entry": "vf_greedy", "least": 1}
HERMETIC = {"kind": "holds", "category": "hermetic", "least": 1}
MAGI_ONLY = {"kind": "character_type", "type": "magus"}
#: A Virtue that must have a Flaw which counts, as Blood of the Nephilim does
#: (DE p. 72), one only for the trained, and Flaws to have too many of.
HELD_TO: tuple[dict[str, object], ...] = (
    _entry("vf_blood", "virtue", "minor")
    | {"requires": [{"condition": GREEDY, "words": "They must be Greedy."}]},
    _entry("vf_trained", "virtue", "minor")
    | {"category": "hermetic", "requires": [{"condition": MAGI_ONLY}]},
    _entry("vf_flexible", "virtue", "major") | {"category": "hermetic"},
    _entry("vf_untrained", "virtue", "minor")
    | {
        "modifiers": [{"total": "ability", "amount": 1, "affects": "botch_dice"}],
        "requires": [
            {
                "condition": {"kind": "holds", "changes": "ability", "most": 0},
                "words": "Nothing that changes an Ability.",
            }
        ],
    },
    _entry("vf_skilled", "virtue", "minor")
    | {"modifiers": [{"total": "ability", "amount": 1}]},
    _entry("vf_stretched", "virtue", "minor")
    | {"modifiers": [{"total": "size", "amount": 1}]},
    *(
        _entry(key, "flaw", size) | {"category": category}
        for key, size, category in (
            *(
                ("vf_greedy", "minor", "personality"),
                ("vf_meek", "minor", "personality"),
            ),
            *(
                ("vf_proud", "major", "personality"),
                ("vf_vain", "major", "personality"),
                ("vf_cruel", "major", "personality"),
            ),
            ("vf_feud", "minor", "story"),
        )
    ),
    # One with a bad Reputation goes with what bars a good one.
    _entry("vf_plague", "flaw", "major")
    | {
        "category": "story",
        "grants": {
            "reputations": [
                {"type": "table_reputation_local", "score": 2, "content": "Unclean"}
                | {"bad": True}
            ]
        },
    },
    *(
        _entry(key, kind, size)
        | {"tainted": True, "most_copies": None, "most_alike": None}
        for key, kind, size in (
            ("vf_dusk", "virtue", "minor"),
            ("vf_night", "virtue", "major"),
            ("vf_smirch", "flaw", "minor"),
            ("vf_blight", "flaw", "major"),
        )
    ),
)
#: What finishing asks of their Virtues and Flaws alone.
HOLDING = FinishSteps(checks=VIRTUE_AND_FLAW_CHECKS)
MAGUS = ("vf_the_gift", "vf_hermetic_magus")
#: What each type must hold.
ENOUGH: dict[CharacterType, tuple[str, ...]] = {
    "grog": ("vf_rank",),
    "companion": ("vf_rank",),
    "Mythic Companion": ("vf_rank", "vf_scholar"),
    "magus": MAGUS,
}
#: One that was given counts, and one gained in play doesn't.
TWO_PROUD = ("free vf_proud", "later vf_vain")
NOT_THEIRS = "Virtues and Flaws for their type"


@pytest.fixture(name="asked")
def asked_fixture(path: Path, tmp_path: Path, houses: Catalog):
    catalog = made_up_pack(tmp_path / "asked", *HELD_TO, base=houses)
    with writer_on(path, catalog=catalog) as single:
        single.admit("ana", "player")
        yield single


def holding(writer: SingleWriter, path: Path, kind: CharacterType, *ids: str) -> None:
    """Make them of that type, with those. One written `free x` was given, and
    `later x` was gained In Play."""
    free = Grant(reason="Ours", book="House Rules", page=9)
    how = {"": None, "free": free, "later": replace(free, gained="gained In Play")}
    split = (key.rpartition(" ") for key in ids)
    taken = tuple(TakenEntry(id=key, grant=how[given]) for given, _, key in split)
    edit(writer, path, play_state="In Creation", type=kind, virtues_and_flaws=taken)
    ours = "kind_ours" if kind == "Mythic Companion" else None
    edit(writer, path, mythic_kind=ours)


def finish(writer: SingleWriter, path: Path) -> Applied | Refused:
    result = send(writer, path, FinishCreation, steps=HOLDING)
    assert isinstance(result, Applied | Refused)
    return result


@pytest.mark.parametrize(
    ("kind", "step", "page", "missing"),
    [
        ("grog", "Social Status", 62, "vf_rank"),
        ("companion", "Social Status", 62, "vf_rank"),
        ("Mythic Companion", "Social Status", 62, "vf_rank"),
        ("Mythic Companion", "The Virtue of their kind", 63, "vf_scholar"),
        ("magus", "The Gift", 63, "vf_the_gift"),
        ("magus", "Hermetic Magus", 63, "vf_hermetic_magus"),
        # The one is the other for a magus (DE p. 85).
        ("magus", "Social Status", 62, "vf_hermetic_magus"),
        # What an entry requires is asked of whoever holds it.
        ("companion", "What vf_blood requires", 9, "vf_greedy"),
    ],
)
def test_what_they_must_hold_is_begun_until_they_do(
    path: Path,
    asked: SingleWriter,
    strict: bool,
    kind: CharacterType,
    step: str,
    page: int,
    missing: str,
):
    """DE pp. 62, 63, 72 and 85."""
    more = {"Mythic Companion": ("vf_slip",), "companion": ("vf_blood", "vf_greedy")}
    entrys_own = step.startswith("What ")
    all_of_it = (*ENOUGH[kind], *more.get(kind, ()))
    holding(asked, path, kind, *(key for key in all_of_it if key != missing))
    before = worst_of(checks_of(asked, path), step)
    # What something they hold can't be held without isn't merely left to do.
    assert (before.mark, before.citation.page) == ("✘" if entrys_own else "○", page)
    assert isinstance(finish(asked, path), Refused if strict else Applied)
    edit(asked, path, play_state="In Creation")
    result = take(asked, path, missing)
    assert isinstance(result, Applied)
    assert worst_of(result.checks, step).mark == "✔"
    # It counts as any other does, for all that they had to take it.
    flaws, virtues = (the(result.checks, name).budget for name in ("Flaws", "Virtues"))
    assert flaws and virtues
    counted = {li.source_id for li in (*flaws.lines, *virtues.lines) if li.amount < 0}
    assert (missing in counted) == (missing in ("vf_scholar", "vf_greedy"))
    assert isinstance(finish(asked, path), Applied)


@pytest.mark.parametrize(
    ("kind", "there", "last", "step", "page"),
    [
        ("companion", (), "vf_hermetic_magus", NOT_THEIRS, 63),
        ("companion", ("vf_the_gift",), "vf_trained", NOT_THEIRS, 63),
        ("grog", (), "vf_nephilim", NOT_THEIRS, 63),
        ("companion", (), "vf_devil_child", NOT_THEIRS, 63),
        ("companion", (), "vf_quiet", "Hermetic Virtues and Flaws", 64),
        ("Mythic Companion", (), "vf_weak", "Hermetic Virtues and Flaws", 64),
        ("magus", ("free vf_flexible",), "vf_major_magical_focus")
        + ("Major Hermetic Virtues", 63),
        *(
            (kind, TWO_PROUD, "vf_cruel", "Major Personality Flaws", 63)
            for kind in ("grog", "companion", "Mythic Companion", "magus")
        ),
    ],
)
def test_what_they_may_not_hold_together_is_saved_and_marked(
    path: Path,
    asked: SingleWriter,
    strict: bool,
    kind: CharacterType,
    there: tuple[str, ...],
    last: str,
    step: str,
    page: int,
):
    """DE pp. 63, 64 and 85."""
    # Nothing else holds them back, but that no grog may have a Major Flaw.
    paying = () if kind == "grog" else ("vf_fault",)
    holding(asked, path, kind, *ENOUGH[kind], *paying, *there)
    now = next((c for c in checks_of(asked, path) if c.step == step), None)
    assert now is None or now.mark == "✔"
    ready = not (kind == "grog" and there and strict)
    assert isinstance(finish(asked, path), Applied if ready else Refused)
    edit(asked, path, play_state="In Creation")
    detail = "candles" if last == "vf_major_magical_focus" else ""
    entry = EntryRef(id=last, detail=detail)
    result = send(asked, path, TakeVirtueOrFlaw, entry=entry)
    assert isinstance(result, Applied)
    found = the(result.checks, step)
    assert (found.mark, found.citation.page) == ("✘", page)
    before = everything(path)
    assert isinstance(finish(asked, path), Refused if strict else Applied)
    assert (everything(path) == before) is strict


#: What may not be held with another of its own sort, and the page that says so.
SIZES = {"vf_large": 89, "vf_giant_blood": 83, "vf_small_frame": 145, "vf_dwarf": 126}
KINDS = ("vf_devil_child", "vf_faerie_doctor", "vf_nephilim", "vf_spirit_votary")
FOCI = ("vf_major_magical_focus", "vf_minor_magical_focus")
CASTING = ("vf_withstand_casting", "vf_vulnerable_casting")
#: What lets no one have a good Reputation.
SHUNNED = {"vf_judged_unfairly": 134, "vf_leprosy": 135, "vf_tainted_with_evil": 146}
FAULT = TakenEntry(id="vf_fault")
#: Flaws that pay for any two of them.
PAYING = ("vf_fault", "vf_plague")


def _pairs_apart() -> Iterator[tuple[CharacterType, str, str, set[int]]]:
    """Each two that may not be held together, with the pages of all that say
    so. One of a pair saying it is enough, whichever they took first."""
    for one, other in permutations(SIZES, 2):
        yield "companion", one, other, {SIZES[one], SIZES[other]}
    # A made-up one that says nothing of any other is still one of the sort.
    yield "companion", "vf_large", "vf_stretched", {89}
    yield "companion", "vf_untrained", "vf_skilled", {9}
    for one, other in (*permutations(FOCI), *permutations(CASTING)):
        yield "magus", one, other, {94 if one in FOCI else 116}
    for one, other in combinations((*KINDS, "vf_the_gift"), 2):
        yield "Mythic Companion", one, other, {55}
    for flaw, page in SHUNNED.items():
        yield "magus", flaw, "vf_hermetic_prestige", {page}
        yield "magus", "vf_hermetic_prestige", flaw, {page}


@pytest.mark.parametrize(("kind", "first", "second", "pages"), [*_pairs_apart()])
def test_two_that_may_not_be_held_together_are_marked_whichever_came_first(
    path: Path,
    asked: SingleWriter,
    strict: bool,
    kind: CharacterType,
    first: str,
    second: str,
    pages: set[int],
):
    """DE pp. 55, 83, 89, 94, 98, 116, 126, 134, 135, 145, 146 and 150."""

    def entry(key: str) -> EntryRef:
        return EntryRef(id=key, detail="candles" if key in FOCI else "")

    holding(asked, path, kind, *ENOUGH[kind], *PAYING)
    result = send(asked, path, TakeVirtueOrFlaw, entry=entry(first))
    assert isinstance(result, Applied) and not amiss(result.checks)
    result = send(asked, path, TakeVirtueOrFlaw, entry=entry(second))
    assert isinstance(result, Applied)
    assert {check.citation.page for check in amiss(result.checks)} == pages
    before = everything(path)
    assert isinstance(finish(asked, path), Refused if strict else Applied)
    assert (everything(path) == before) is strict
    edit(asked, path, play_state="In Creation")
    result = drop(asked, path, first, entry(first).detail)
    assert isinstance(result, Applied) and not amiss(result.checks)
    # In Play nothing is checked, and what is gained then isn't counted later.
    assert isinstance(finish(asked, path), Applied)
    result = send(asked, path, TakeVirtueOrFlaw, entry=entry(first), actor=Desk())
    assert isinstance(result, Applied) and not result.checks
    edit(asked, path, play_state="In Creation")
    amiss_now = {check.citation.page for check in amiss(checks_of(asked, path))}
    assert amiss_now.isdisjoint(pages)


def amiss(checks: tuple[Check, ...]) -> list[Check]:
    return [check for check in checks if check.mark == "✘"]


def test_an_entry_is_marked_while_what_it_needs_is_gone(
    path: Path, asked: SingleWriter, strict: bool
):
    """DE p. 90. Potent Magic goes with a Magical Focus and with more of its
    own, each in a field of its own (DE p. 104)."""
    step = "What Leper Magus requires"
    holding(asked, path, "magus", *MAGUS, "vf_leprosy")
    take(asked, path, "vf_leper_magus")

    def stands_after(result: Result, mark: Mark) -> None:
        assert isinstance(result, Applied)
        checks = checks_of(asked, path)
        assert worst_of(checks, step).mark == mark
        assert {check.citation.page for check in amiss(checks)} <= {90}
        refused = strict and mark == "✘"
        assert isinstance(finish(asked, path), Refused if refused else Applied)
        edit(asked, path, play_state="In Creation")

    assert worst_of(checks_of(asked, path), step).mark == "✘"  # Of no House yet.
    for name, mark in (("tytalus", "✔"), ("flambeau", "✘"), ("tytalus", "✔")):
        chosen = send(asked, path, ChooseHouse, house=f"house_{name}")
        stands_after(chosen, mark)
    edit(asked, path, virtues_and_flaws=(*held(path)[0].virtues_and_flaws, FAULT))
    stands_after(drop(asked, path, "vf_leprosy"), "✘")
    stands_after(take(asked, path, "vf_leprosy"), "✔")

    holding(asked, path, "magus", *MAGUS, "vf_fault", "vf_plague")
    for key, detail in (
        ("vf_minor_magical_focus", "candles"),
        ("vf_minor_potent_magic", "candles"),
        ("vf_minor_potent_magic", "bees"),
    ):
        entry = EntryRef(id=key, detail=detail)
        result = send(asked, path, TakeVirtueOrFlaw, entry=entry)
        assert isinstance(result, Applied) and not amiss(result.checks)


@pytest.mark.parametrize(
    ("ids", "apart"),
    [
        (("vf_knight", "vf_landed_noble"), ""),
        (("vf_paid_rights", "vf_knight"), ""),
        # Her own fief is what p. 100 says a woman may pay to hold.
        (("vf_paid_rights", "vf_landed_noble"), ""),
        (("vf_landed_noble", "vf_knight", "vf_paid_rights"), ""),
        (("vf_rank", "vf_knight"), "Rank and Knight"),
        (
            ("vf_paid_rights", "vf_templar_administrator"),
            "Paid Rights and Templar Administrator",
        ),
        (
            ("vf_knight", "vf_landed_noble", "vf_rank"),
            "Knight and Rank, Landed Noble and Rank",
        ),
    ],
)
def test_more_than_one_social_status_only_where_the_book_says_so(
    path: Path, asked: SingleWriter, strict: bool, ids: tuple[str, ...], apart: str
):
    """DE pp. 63, 88, 100 and 111."""
    holding(asked, path, "companion", ids[0], *PAYING)
    step = "Social Statuses together"
    assert all(check.step != step for check in checks_of(asked, path))
    for key in ids[1:]:
        result = take(asked, path, key)
        assert isinstance(result, Applied)
    found = the(checks_of(asked, path), step)
    assert (found.mark, found.citation.page) == ("✘" if apart else "✔", 63)
    assert found.words.endswith(f": {apart.replace('Rank', 'vf_rank')}.") or not apart
    refused = strict and apart
    assert isinstance(finish(asked, path), Refused if refused else Applied)


def test_the_gift_is_what_their_virtues_say_and_is_missed_once_dropped(
    path: Path, asked: SingleWriter, strict: bool
):
    """DE pp. 64 and 83."""
    hermetic = "Hermetic Virtues and Flaws"

    def gifted() -> bool:
        catalog = load_definitive_edition()
        return has_the_gift(
            RuleContext(
                saga=INFO, character=held(path)[0], place=NO_AURA, catalog=catalog
            )
        )

    paid = ("vf_fault", "vf_slip")
    holding(asked, path, "magus", *MAGUS, "vf_quiet", *paid)
    assert isinstance(finish(asked, path), Applied)
    edit(asked, path, play_state="In Creation")
    assert gifted() and the(checks_of(asked, path), hermetic).mark == "✔"
    result = drop(asked, path, "vf_the_gift")
    assert isinstance(result, Applied) and not gifted()
    marks = {step: the(result.checks, step).mark for step in ("The Gift", hermetic)}
    assert marks == {"The Gift": "○", hermetic: "✘"}
    before = everything(path)
    assert isinstance(finish(asked, path), Refused if strict else Applied)
    assert (everything(path) == before) is strict


BERSERK = {"kind": "character_state", "state": "berserk"}


@pytest.mark.parametrize(
    ("when", "before", "after"),
    [
        (
            {"kind": "holds", "entry": "vf_tough", "least": 1},
            {},
            {"virtues_and_flaws": ("vf_tough",)},
        ),
        (
            {"kind": "house", "house": "house_tytalus"},
            {"house": "house_flambeau"},
            {"house": "house_tytalus"},
        ),
        (
            {"kind": "not", "condition": {"kind": "character_type", "type": "magus"}},
            {"type": "magus"},
            {"type": "companion"},
        ),
        (
            BERSERK,
            {"virtues_and_flaws": ("vf_berserk",)},
            {"virtues_and_flaws": ("vf_berserk",), "states": ("berserk",)},
        ),
        (
            {"kind": "not", "condition": BERSERK},
            {"virtues_and_flaws": ("vf_berserk",), "states": ("berserk",)},
            {"virtues_and_flaws": ("vf_berserk",)},
        ),
        (
            {"kind": "any_of", "conditions": [BERSERK, {**GREEDY, "least": 1}]},
            {"virtues_and_flaws": ("vf_berserk",)},
            {"virtues_and_flaws": ("vf_berserk",), "states": ("berserk",)},
        ),
    ],
    ids=["holds", "house", "not a type", "state", "not a state", "any of a state"],
)
def test_a_fact_counts_only_while_its_condition_holds(
    tmp_path: Path,
    houses: Catalog,
    when: dict[str, Any],
    before: dict[str, Any],
    after: dict[str, Any],
):
    named: list[dict[str, Any]] = [
        {"name": "removes_confidence"},
        {"name": "opens", "target": "house_mercere"},
        {"name": "has_the_gift"},
    ]
    if "character_state" not in str(when):  # A state can't hang on another.
        named.append({"name": "may_enter", "target": "wild"})
    moody = _entry("vf_moody", "virtue", "minor")
    moody["facts"] = [fact | {"when": when} for fact in named]
    gifted = {"kind": "fact", "fact": {"name": "has_the_gift"}}
    moody["requires"] = [{"condition": gifted, "words": "The Gift."}]
    catalog = made_up_pack(tmp_path / "moody", moody, base=houses)

    for fields, so in ((before, False), (after, True)):
        ids = ("vf_moody", *fields.get("virtues_and_flaws", ()))
        entries = tuple(TakenEntry(id=key) for key in ids)
        fields = {"type": "companion", **fields, "virtues_and_flaws": entries}
        character = Character(id="c", name="Ada", **fields)
        context = RuleContext(
            saga=INFO, character=character, place=NO_AURA, catalog=catalog
        )
        assert (confidence_score(context).total == 0) is so
        assert ("house_mercere" in fact_targets(context, "opens")) is so
        assert has_the_gift(context) is so
        assert ("wild" in fact_targets(context, "may_enter")) is (
            so and len(named) == 4
        )
        checks = {check.step: check.mark for check in check_requirements(context)}
        assert checks["What vf_moody requires"] == ("✔" if so else "✘")


def test_one_the_catalog_lacks_may_be_what_is_asked_for(
    tmp_path: Path, houses: Catalog
):
    """It can't be judged, so it is advice where something is asked for. It
    makes nothing so, and counts for nothing in what may not be held."""
    wary = {"kind": "not", "condition": HERMETIC}
    asks = {"requires": [{"condition": wary, "words": "Nothing Hermetic."}]}
    shy = _entry("vf_shy", "virtue", "minor") | asks
    lone = {"kind": "not", "condition": {**GREEDY, "entry": "vf_lost"}}
    asks = {"requires": [{"condition": lone, "words": "Never with that."}]}
    alone = _entry("vf_alone", "virtue", "minor") | asks
    catalog = made_up_pack(tmp_path / "shy", shy, alone, base=houses)
    lost, step = TakenEntry(id="vf_lost"), "What vf_shy requires"

    def found(*ids: str, type: CharacterType = "magus") -> dict[str, str]:
        entries = (*(TakenEntry(id=key) for key in ids), lost)
        checks = stands(catalog, type=type, virtues_and_flaws=entries)
        return {name: check.mark for name, check in checks.items()}

    assert found("vf_shy")[step] == "✔"
    assert found("vf_shy", "vf_quiet")[step] == "✘"
    assert found("vf_alone")["What vf_alone requires"] == "✔"
    assert found("vf_large")["What Large requires"] == "✔"
    assert "Social Statuses together" not in found("vf_rank")
    assert (found()["Social Status"], found()["The Gift"]) == ("☞", "○")


@pytest.mark.parametrize(
    ("kind", "ids", "step", "page"),
    [
        ("grog", ("vf_feud",), "Story Flaws", 63),
        ("grog", ("vf_greedy", "free vf_meek"), "Personality Flaws", 63),
        *(
            (kind, held_now, step, 63)
            for kind in ("companion", "Mythic Companion", "magus")
            for step, held_now in (
                ("Story Flaws", ("vf_feud", "vf_plague")),
                ("Personality Flaws", ("vf_greedy", "vf_meek", "vf_proud")),
            )
        ),
        ("magus", ("vf_quiet",), "Hermetic Flaws", 63),
        ("companion", ("vf_the_gift",), "The Gift", 64),
        # Half of what each type may have. What is gained in play is outside it.
        *(
            (kind, ("vf_dusk", *ids, *PAYING, "later vf_night"), "Tainted Virtues", 66)
            for kind, ids in (
                ("companion", ("vf_night", "vf_dusk", "vf_dusk")),
                ("Mythic Companion", ("vf_night", "vf_night", "vf_night", "vf_dusk")),
            )
        ),
        ("grog", ("vf_dusk", "vf_dusk", "vf_meek"), "Tainted Virtues", 66),
        ("grog", ("vf_smirch", "vf_smirch"), "Tainted Flaws", 66),
        ("magus", ("vf_dusk", "vf_night", "vf_dusk", "vf_dusk", *PAYING))
        + ("Tainted Virtues", 66),
        *(
            (kind, ("vf_smirch", "vf_blight", "vf_smirch", "vf_smirch"))
            + ("Tainted Flaws", 66)
            for kind in ("companion", "Mythic Companion", "magus")
        ),
    ],
)
def test_what_the_book_only_advises_holds_no_one_back(
    path: Path,
    asked: SingleWriter,
    kind: CharacterType,
    ids: tuple[str, ...],
    step: str,
    page: int,
):
    """DE pp. 63, 64 and 66."""
    within = ("vf_weak",) if step == "Hermetic Flaws" else ids[1:]
    for held_now, advised in ((ids, True), (within, False)):
        holding(asked, path, kind, *ENOUGH[kind], *held_now, "vf_slip")
        result = finish(asked, path)
        assert isinstance(result, Applied)
        found = {c.step: (c.mark, c.citation.page) for c in result.checks}
        assert found.get(step) == (("☞", page) if advised else None)


def test_a_held_entry_says_whether_they_began_play_with_it(
    path: Path, taker: SingleWriter
):
    """DE p. 211: only what they began with is in their Essential Nature."""
    chosen = (TakenEntry(id="vf_chosen"),)
    edit(taker, path, type="magus", virtues_and_flaws=chosen)
    send(taker, path, ChooseMythicKind, kind="kind_ours")
    ours = picked(("gift", "vf_hex", ""))
    send(taker, path, ChooseHouse, house="house_ours", picks=ours)
    take(taker, path, "vf_giving", LUCK, QUIET)
    unchecked = FinishSteps[RuleContext](checks=())
    send(taker, path, FinishCreation, steps=unchecked)
    entry = EntryRef(id="vf_sight")
    result = send(taker, path, TakeVirtueOrFlaw, entry=entry, actor=Desk())
    assert isinstance(result, Applied)
    now = held(path)[0].virtues_and_flaws
    begun_with = {taken.id for taken in now if is_from_creation(taken)}
    assert {taken.id for taken in now} - begun_with == {"vf_sight"}
    # From the kind, the House, their own choice and what that gave.
    marks = [taken.grant for taken in now if is_from_creation(taken)]
    assert any(mark and mark.by_kind for mark in marks)
    assert begun_with >= {"vf_scholar", "vf_hex", "vf_giving", "vf_luck", "vf_quiet"}
