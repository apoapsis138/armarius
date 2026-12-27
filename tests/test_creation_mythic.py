"""The kinds of Mythic Companion (DE pp. 55-58)."""

from __future__ import annotations

from contextlib import closing
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import INFO, bare, new_saga, value_of
from creation_kit import (
    LATER,
    MAKING,
    RANKED,
    checks_of,
    chooser_fixture,  # noqa: F401
    drop,
    edit,
    everything,
    from_copy,
    held,
    houses_fixture,  # noqa: F401
    path_fixture,  # noqa: F401
    picked,
    send,
    strict_fixture,  # noqa: F401
    xp_of,
)

from armarius.catalog import (
    DE_BOOK,
    Catalog,
    EntryRef,
    KindPoints,
    MythicCompanionKind,
    VirtueOrFlaw,
)
from armarius.commands import (
    Applied,
    ChooseMythicKind,
    FinishCreation,
    Refused,
    SingleWriter,
    SpendCreationXp,
    TakeVirtueOrFlaw,
)
from armarius.port.houses import StatusVirtueForm
from armarius.records import (
    AbilityXp,
    Chosen,
    Grant,
    TakenEntry,
)
from armarius.rules import (
    NO_AURA,
    Check,
    Mark,
    Pick,
    RuleContext,
    check_mythic_kind,
    grant_ability,
    remove_grants,
)
from armarius.rules.dice import SeededDice
from armarius.seats import DESKTOP
from armarius.store import SagaReader

MIGHT = ("free_virtue", "vf_demonic_might", "")
WISE = ("social_status", "vf_wise_one", "arcane")


POWERS = ("free_virtue", "vf_demonic_powers", "")


SIGHT = ("supernatural_virtue", "vf_sight", "")


#: Three Minor ones in place of the Major one.
THREE = tuple(
    ("supernatural_virtue", key, "") for key in ("vf_glow", "vf_boon", "vf_omen")
)


IMMUNE = ("", "vf_greater_immunity", "Disease")


#: What each kind gives and asks for (DE pp. 56-58): its page, what the player picks, what comes free, what it
#: requires, its Abilities at 1, the least of each it asks for, and its points.
KINDS: dict[
    str,
    tuple[
        int,
        tuple[tuple[str, str, str], ...],
        set[tuple[str, str, str]],
        set[tuple[str, str, str]],
        set[str],
        set[tuple[str, str, int]],
        KindPoints | None,
    ],
] = {
    "devil_child": (
        56,
        (MIGHT,),
        {("", "vf_devil_child", ""), MIGHT},
        {
            ("", "vf_demonic_blood", ""),
            ("", "vf_puissant_ability", "ab_guile"),
            ("flaw", "vf_tragic_life", ""),
        },
        set(),
        set(),
        KindPoints(
            free_virtue_points=3, further_flaws=7, virtue_points_per_flaw_point=2
        ),
    ),
    "faerie_doctor": (
        57,
        (WISE,),
        {("", "vf_faerie_doctor", ""), ("", "vf_dowsing", "")},
        {
            WISE,
            ("", "vf_curse_throwing", ""),
            ("story_flaw", "vf_faerie_friend", ""),
            ("personality_flaw", "vf_dutybound", ""),
        },
        {"ab_dowsing", "ab_curse_throwing"},
        {
            ("ab_curse_throwing", "", 4),
            ("ab_dowsing", "", 1),
            ("ab_faerie_lore", "", 3),
            ("ab_profession", "Storyteller", 1),
        },
        None,
    ),
    "nephilim": (
        58,
        (),
        {("", "vf_nephilim", ""), ("", "vf_strong_angelic_heritage", "")},
        {
            ("", "vf_blood_of_the_nephilim", ""),
            IMMUNE,
            ("", "vf_great_characteristic", "stamina"),
            ("", "vf_great_characteristic", "strength"),
            ("", "vf_improved_characteristics", ""),
            ("", "vf_sense_holiness_and_unholiness", ""),
        },
        {"ab_sense_holiness_and_unholiness"},
        {
            ("ab_dominion_lore", "", 4),
            ("ab_dead_language", "Hebrew", 1),
            ("ab_penetration", "", 1),
            ("ab_sense_holiness_and_unholiness", "", 3),
        },
        KindPoints(flaws_owed=5, further_flaws=5, virtue_points_per_flaw_point=2),
    ),
    "spirit_votary": (
        58,
        (SIGHT,),
        {("", "vf_spirit_votary", ""), ("", "vf_second_sight", "")},
        {("", "vf_spiritual_pact", ""), ("flaw", "vf_major_pagan", "magic"), SIGHT},
        {"ab_second_sight"},
        {
            ("ab_area_lore", "", 1),
            ("ab_magic_lore", "", 4),
            ("ab_penetration", "", 1),
            ("ab_second_sight", "", 3),
        },
        None,
    ),
}


@pytest.mark.parametrize(
    ("name", "instead"),
    [
        *((name, ()) for name in KINDS),
        ("devil_child", (POWERS,)),
        ("spirit_votary", THREE),
    ],
)
def test_each_kind_gives_and_asks_for_what_the_book_says(
    path: Path,
    chooser: SingleWriter,
    houses: Catalog,
    name: str,
    instead: tuple[tuple[str, str, str], ...],
):
    page, picks, free, required, abilities, least, points = KINDS[name]
    if instead:
        free, required = (
            (part - {*picks}) | ({*instead} if part & {*picks} else set())
            for part in (free, required)
        )
    edit(chooser, path, type="Mythic Companion")
    result = send(
        chooser,
        path,
        ChooseMythicKind,
        kind=f"kind_{name}",
        picks=picked(*(instead or picks)),
    )
    assert isinstance(result, Applied)
    now, _ = held(path)
    assert now.mythic_kind == f"kind_{name}"

    label = name.replace("_", " ").title()
    entries = [(taken, taken.grant) for taken in now.virtues_and_flaws]
    for reason, expected in (("granted", free), ("required", required)):
        assert {
            (grant.choice, taken.id, value_of(taken))
            for taken, grant in entries
            if grant and grant.reason == f"{reason} by {label}"
        } == expected
    assert len(entries) == len(free) + len(required)
    grants = [grant for _, grant in entries]
    grants += [grant for held_one in now.abilities for grant in held_one.grants]
    # What a Virtue it gives gives in turn is that Virtue's.
    assert {
        (grant.by, grant.by_kind, grant.book, grant.page)
        for grant in grants
        if grant and not grant.by_copy
    } == {(f"kind_{name}", True, DE_BOOK, page)}
    assert {held.id for held in now.abilities} == abilities
    # A first point costs no experience, so no line in the ledger pays for it.
    assert {(a.xp, a.granted_xp) for a in now.abilities} <= {(5, 5)}
    assert now.creation_ledger == ()

    chosen, *asked = result.checks
    assert (chosen.mark, chosen.citation.page) == ("✔", page)
    # What the catalog has of what it requires is counted, and no more.
    flaws, virtues = (
        next(c.budget for c in checks_of(chooser, path) if c.step == step)
        for step in ("Flaws", "Virtues")
    )
    assert flaws and virtues
    assert (flaws.lines[0].amount, flaws.lines[0].citation.page) == (
        (10, page) if points else (10, 63)
    )
    for budget, sort in ((virtues, "virtue"), (flaws, "flaw")):
        counted = {line.source_id for line in budget.lines if line.amount < 0}
        assert counted == {
            key
            for _, key, _ in required
            if isinstance(entry := houses.get(key), VirtueOrFlaw) and entry.kind == sort
        }
    kind = houses.get(f"kind_{name}")
    assert isinstance(kind, MythicCompanionKind)
    assert kind.points == points
    assert kind.type_virtue == f"vf_{name}"
    assert {(need.id, need.detail, need.score) for need in kind.minimums} == least
    # None has been reached yet, and a kind that asks for none has no check.
    begun: Mark = "✘" if abilities else "○"
    assert [(check.mark, check.citation.page) for check in asked] == (
        [(begun, page)] if least else []
    )
    # What it gives and what it asks for can all be learnt.
    for target, detail, score in least:
        spent = xp_of(score, 5) - (5 if target in abilities else 0)
        if spent:
            of = detail or ("Provence" if target == "ab_area_lore" else "")
            spend = {"target": target, "detail": of, "amount": spent}
            learnt = send(chooser, path, SpendCreationXp, budget=LATER, **spend)
            assert isinstance(learnt, Applied), learnt
    reached = [c.mark for c in checks_of(chooser, path) if "least" in c.step]
    assert reached == (["✔"] if least else [])


@pytest.mark.parametrize(
    ("kind", "picks", "mark", "words"),
    [
        (None, (), "○", "None chosen yet"),
        ("kind_devil_child", (), "○", "none chosen yet"),
        ("kind_devil_child", (("free_virtue", "vf_glow", ""),), "✘", "the options"),
        ("kind_devil_child", (MIGHT, ("flaw", "vf_fault", "")), "☞", "is suitable"),
        ("kind_devil_child", (MIGHT, ("flaw", "vf_slip", "")), "✘", "a Major Flaw"),
        ("kind_devil_child", (MIGHT, ("flaw", "vf_sight", "")), "✘", "a Major Flaw"),
        ("kind_devil_child", (MIGHT,), "✔", ""),
        (
            "kind_devil_child",
            (MIGHT, ("flaw", "vf_tragic_life", "")),
            "✔",
            "",
        ),
        ("kind_ours", (("flaw", "vf_slip", ""),), "✔", ""),
        ("kind_ours", (("flaw", "vf_weak", ""),), "✘", "isn't one of the options"),
        ("kind_spirit_votary", (), "○", "none chosen yet"),
        ("kind_spirit_votary", THREE[:2], "○", "2 of 3 Minor ones chosen"),
        ("kind_spirit_votary", (SIGHT, THREE[0]), "✘", "more than one"),
        (
            "kind_spirit_votary",
            (*THREE[:2], ("supernatural_virtue", "vf_quiet", "")),
            "✘",
            "vf_quiet isn't one",
        ),
    ],
)
def test_a_choice_a_kind_doesnt_allow_is_saved_and_marked(
    path: Path,
    chooser: SingleWriter,
    strict: bool,
    kind: str | None,
    picks: tuple[tuple[str, str, str], ...],
    mark: Mark,
    words: str,
):
    """DE pp. 56 and 58."""
    aware = AbilityXp(id="ab_awareness", xp=10)
    edit(
        chooser,
        path,
        type="Mythic Companion",
        stamina=3,
        presence=1,
        abilities=(aware,),
        virtues_and_flaws=RANKED,
    )
    chosen = send(chooser, path, ChooseMythicKind, kind=kind, picks=picked(*picks))
    assert isinstance(chosen, Applied)
    check = chosen.checks[0]
    assert check.mark == mark and words in check.words
    given = {taken.id for taken in held(path)[0].virtues_and_flaws if taken.grant}
    assert given >= {entry for _, entry, _ in picks}
    before = everything(path)
    finished = send(chooser, path, FinishCreation)
    held_back = strict and mark in "✘○"
    assert isinstance(finished, Refused if held_back else Applied)
    assert (everything(path) == before) is held_back


def test_changing_kind_takes_back_only_what_the_old_one_gave(
    path: Path, chooser: SingleWriter, houses: Catalog
):
    own = TakenEntry(id="vf_quiet")
    learnt = AbilityXp(id="ab_awareness", xp=30, specialty="Alertness")
    edit(
        chooser,
        path,
        type="Mythic Companion",
        virtues_and_flaws=(own,),
        abilities=(learnt,),
    )
    before, _ = held(path)
    assert isinstance(send(chooser, path, ChooseMythicKind, kind="kind_ours"), Applied)
    now, _ = held(path)
    assert [t.id for t in now.virtues_and_flaws] == [
        "vf_quiet",
        "vf_scholar",
        "vf_slip",
    ]
    assert [(a.xp, a.granted_xp, a.specialty) for a in now.abilities] == [
        (35, 5, "Alertness")
    ]
    # Chosen again, each copy stays with what it gave, and another kind takes both.
    by_it = from_copy(now.virtues_and_flaws[1].copy_id, "vf_scholar")
    more = TakenEntry(id="vf_tough", grant=by_it)
    edit(chooser, path, virtues_and_flaws=(*now.virtues_and_flaws, more))
    then, _ = held(path)
    send(chooser, path, ChooseMythicKind, kind="kind_ours")
    assert held(path)[0] == then
    send(chooser, path, ChooseMythicKind, kind="kind_devil_child", picks=picked(MIGHT))
    now, _ = held(path)
    assert {t.grant.by for t in now.virtues_and_flaws if t.grant} == {
        "kind_devil_child"
    }
    assert bare(now.virtues_and_flaws[:1]) == (own,)
    assert now.abilities == (learnt,)

    # A kind given up by hand leaves what it gave, marked till it is chosen again.
    send(chooser, path, ChooseMythicKind, kind="kind_ours")
    edit(chooser, path, mythic_kind="kind_devil_child")
    assert checks_of(chooser, path)[0].mark == "✘"
    without_it = Catalog({k: e for k, e in houses.entries.items() if k != "kind_ours"})
    now, _ = held(path)
    of_a_lost_kind = replace(now, mythic_kind="kind_lost")
    lost = check_mythic_kind(
        RuleContext(
            saga=INFO, character=of_a_lost_kind, place=NO_AURA, catalog=without_it
        )
    )
    assert lost and lost[0].mark == "✘"
    edit(chooser, path, mythic_kind=None)
    assert "still have" in checks_of(chooser, path)[0].words

    # What it gave is still known, and can go, once its pack is gone.
    send(chooser, path, ChooseMythicKind, kind="kind_ours")
    chooser.close()
    left = {key: entry for key, entry in houses.entries.items() if key != "kind_ours"}
    with closing(
        SingleWriter(path, dice=SeededDice(1220), catalog=Catalog(left))
    ) as without:
        without.admit("ana", "player")
        check = checks_of(without, path)[0]
        assert (check.mark, "ours" in check.words) == ("☞", False)
        # Known still once another, or one gone too, is put in its place by hand.
        for other in ("kind_devil_child", None):
            edit(without, path, mythic_kind=other)
            assert "still have" in checks_of(without, path)[0].words
        assert isinstance(send(without, path, ChooseMythicKind, kind=None), Applied)
    assert held(path)[0] == before


def _reopens_as_chosen(path: Path, houses: Catalog, chosen: tuple[Pick, ...]) -> None:
    now, _ = held(path)
    # Reopening its form keeps their answer to the required Flaw, even one saved
    # before its blank had a name.
    older = tuple(
        replace(taken, choices=(), detail="Faerie Lore")
        if taken.id == "vf_major_pagan"
        else taken
        for taken in now.virtues_and_flaws
    )
    folder = path.parent / "older"
    folder.mkdir()
    older_saga = new_saga(folder, replace(now, virtues_and_flaws=older))
    # The required Flaw is listed first though its book is gone, and no other is.
    left = {
        key: each
        for key, each in houses.entries.items()
        if key not in ("vf_major_pagan", "vf_fault")
    }
    asks = StatusVirtueForm(character_id=now.id)
    with SagaReader.open(older_saga) as reader:
        form = asks.request(reader, DESKTOP, houses)
        without = asks.request(reader, DESKTOP, Catalog(left))
    assert form is not None and without is not None
    again = form.build({})
    assert isinstance(again, ChooseMythicKind)
    assert [pick.entry for pick in again.picks] == [pick.entry for pick in chosen]
    for request, gone in ((form, False), (without, True)):
        (flaw,) = (q for q in request.asks({}).questions if q.label == "Flaw")
        assert flaw.listing is not None
        first, *others = (each.key for each in flaw.listing.entries)
        assert first == "vf_major_pagan" and ("vf_fault" in others) != gone


def test_what_a_kind_gives_that_they_took_already_is_marked(
    path: Path, chooser: SingleWriter, houses: Catalog
):
    edit(chooser, path, type="Mythic Companion")
    for own in ("vf_scholar", "vf_slip"):
        send(chooser, path, TakeVirtueOrFlaw, entry=EntryRef(id=own))
    result = send(chooser, path, ChooseMythicKind, kind="kind_ours")
    assert isinstance(result, Applied) and result.checks[0].mark == "✘"
    # Naming the Flaw it requires asks for no more than leaving it to the kind.
    named = send(
        chooser,
        path,
        ChooseMythicKind,
        kind="kind_ours",
        picks=picked(("flaw", "vf_slip", "")),
    )
    assert isinstance(named, Applied) and named.checks == result.checks
    for own in ("vf_scholar", "vf_slip"):
        assert f"{own}, which can be taken only once" in result.checks[0].words
    assert "missing" not in result.checks[0].words
    assert bare(held(path)[0].virtues_and_flaws) == (
        TakenEntry(id="vf_scholar"),
        TakenEntry(id="vf_slip"),
    )
    for own in ("vf_scholar", "vf_slip"):
        drop(chooser, path, own)
    result = send(chooser, path, ChooseMythicKind, kind="kind_ours")
    assert isinstance(result, Applied) and result.checks[0].mark == "✔"
    drop(chooser, path, "vf_slip")
    check = checks_of(chooser, path)[0]
    assert (check.mark, "missing" in check.words) == ("✘", True)
    # Three copies of one that counts once aren't the three Minor asked for.
    faerie = Chosen(blank="lore", value="faerie")
    pagan = EntryRef(id="vf_major_pagan", choices=(faerie,))
    chosen = (*picked(*THREE), Pick(choice="flaw", entry=pagan))
    result = send(
        chooser, path, ChooseMythicKind, kind="kind_spirit_votary", picks=chosen
    )
    assert isinstance(result, Applied), result
    now, _ = held(path)
    _reopens_as_chosen(path, houses, chosen)
    kept = tuple(
        replace(taken, id="vf_glow", copy_id="")
        if taken.id in ("vf_boon", "vf_omen")
        else taken
        for taken in now.virtues_and_flaws
    )
    edit(chooser, path, virtues_and_flaws=kept)
    check = checks_of(chooser, path)[0]
    assert (check.mark, "vf_glow, which can be" in check.words) == ("✘", True)
    # Three alike in all but which copy each is count once too.
    glowing = next(taken for taken in kept if taken.id == "vf_glow")
    rest = tuple(taken for taken in kept if taken.id != "vf_glow")
    awry = replace(glowing, id="ab_awareness")
    now, _ = held(path)
    for copies, mark, words in (
        ((glowing,) * 3, "✘", "vf_glow, which can be taken only once"),
        ((awry,), "✘", "Awareness isn't one"),
        (
            tuple(replace(glowing, id=key) for _, key, _ in (*THREE, SIGHT)),
            "✘",
            "more than 3 are held",
        ),
    ):
        apart = (replace(each, copy_id=f"copy_{n}") for n, each in enumerate(copies))
        character = replace(now, virtues_and_flaws=(*rest, *apart))
        found = check_mythic_kind(
            RuleContext(saga=INFO, character=character, place=NO_AURA, catalog=houses)
        )
        assert found and found[0].mark == mark and words in found[0].words
    # Two can't fill it, whatever the one whose pack is gone was.
    send(
        chooser,
        path,
        ChooseMythicKind,
        kind="kind_spirit_votary",
        picks=picked(*THREE[:2]),
    )
    left = Catalog({k: e for k, e in houses.entries.items() if k != "vf_boon"})
    context = RuleContext(
        saga=INFO, character=held(path)[0], place=NO_AURA, catalog=left
    )
    found = check_mythic_kind(context)
    assert found and found[0].mark == "○"


def test_a_kinds_least_abilities_read_what_they_have_learnt(
    path: Path, chooser: SingleWriter, strict: bool
):
    """DE p. 55: they restrict how experience is spent and give none."""
    edit(chooser, path, type="Mythic Companion", stamina=3, presence=1)
    edit(chooser, path, virtues_and_flaws=RANKED)
    send(chooser, path, ChooseMythicKind, kind="kind_ours")

    def least() -> Check:
        (check,) = (c for c in checks_of(chooser, path) if "least" in c.step)
        return check

    assert least().words == "They must have at least Awareness 2."
    # The first point is a start, though nothing was spent on it.
    assert (least().mark, least().budget) == ("✘", None)
    before = everything(path)
    assert isinstance(
        send(chooser, path, FinishCreation), Refused if strict else Applied
    )
    assert (everything(path) == before) is strict
    if not strict:
        edit(chooser, path, play_state="In Creation")
    # The 5 it gave count, so 10 more make a score of 2.
    for amount, mark in ((9, "✘"), (1, "✔")):
        send(
            chooser,
            path,
            SpendCreationXp,
            budget="stage_childhood",
            amount=amount,
            target="ab_awareness",
        )
        assert least().mark == mark
    # An Area Lore of any place will do, and the better of two is read.
    lore = AbilityXp(id="ab_area_lore", detail="Provence", xp=5)
    send(
        chooser, path, ChooseMythicKind, kind="kind_spirit_votary", picks=picked(SIGHT)
    )
    assert "Area Lore" in least().words
    now, _ = held(path)
    edit(
        chooser,
        path,
        abilities=(*now.abilities, replace(lore, detail="Iberia", xp=0), lore),
    )
    assert "Area Lore" not in least().words
    send(chooser, path, ChooseMythicKind, kind="kind_ours")
    assert isinstance(send(chooser, path, FinishCreation), Applied)


def test_a_kind_is_only_for_a_mythic_companion_or_whoever_it_is_opened_to(
    path: Path, chooser: SingleWriter
):
    def refused(kind: str | None, *picks: tuple[str, str, str]) -> None:
        before = everything(path)
        result = send(chooser, path, ChooseMythicKind, kind=kind, picks=picked(*picks))
        assert isinstance(result, Refused) and result.reason == "invalid"
        assert "elsewhere" not in result.words
        assert everything(path) == before

    refused("kind_ours")
    assert not any("kind" in check.step for check in checks_of(chooser, path))
    edit(chooser, path, virtues_and_flaws=(TakenEntry(id="vf_chosen"),))
    refused("kind_devil_child", MIGHT)
    chosen = send(chooser, path, ChooseMythicKind, kind="kind_ours")
    assert isinstance(chosen, Applied) and chosen.checks[0].mark == "✔"
    drop(chooser, path, "vf_chosen")
    assert checks_of(chooser, path)[0].mark == "✘"
    assert isinstance(send(chooser, path, ChooseMythicKind, kind=None), Applied)
    assert held(path)[0].virtues_and_flaws == ()

    edit(chooser, path, type="Mythic Companion", stamina=3, presence=1)
    refused("kind_elsewhere")
    refused("house_ours")
    refused("kind_devil_child", ("elsewhere", "vf_glow", ""))
    refused("kind_devil_child", MIGHT, POWERS)
    refused("kind_devil_child", MIGHT, ("flaw", "vf_elsewhere", ""))
    refused("kind_devil_child", MIGHT, ("flaw", "ab_awareness", ""))
    refused("kind_spirit_votary", *THREE, SIGHT)
    refused("kind_spirit_votary", *[THREE[0]] * 3)
    # What a kind gave goes with it, so it can't open the next to them.
    send(
        chooser,
        path,
        ChooseMythicKind,
        kind="kind_devil_child",
        picks=picked(MIGHT, ("flaw", "vf_chosen", "")),
    )
    edit(chooser, path, type="companion")
    refused("kind_ours")
    edit(chooser, path, mythic_kind="kind_ours")
    assert "Only a Mythic Companion" in checks_of(chooser, path)[0].words
    edit(chooser, path, type="Mythic Companion")
    assert isinstance(
        send(
            chooser,
            path,
            ChooseMythicKind,
            kind="kind_devil_child",
            picks=picked(MIGHT),
        ),
        Applied,
    )
    given = held(path)[0].virtues_and_flaws
    edit(chooser, path, virtues_and_flaws=(*given, TakenEntry(id="vf_wanderer")))
    assert isinstance(send(chooser, path, FinishCreation), Applied)
    refused("kind_devil_child", MIGHT)
    refused(None)


def test_an_ability_two_things_give_is_given_once_and_kept_till_both_go():
    awareness = EntryRef(id="ab_awareness")
    mine = replace(MAKING, abilities=(AbilityXp(id="ab_awareness", xp=3),))
    both = mine
    for giver in ("house_a", "house_b"):
        grant = Grant(by=giver, reason="Given", book="House Rules", page=9)
        both = grant_ability(both, awareness, grant)
    assert [(a.xp, a.granted_xp) for a in both.abilities] == [(8, 5)]
    one = remove_grants(both, lambda grant: grant.by == "house_a")
    assert [(a.xp, a.granted_xp) for a in one.abilities] == [(8, 5)]
    assert remove_grants(one, lambda grant: grant.by == "house_b") == mine
