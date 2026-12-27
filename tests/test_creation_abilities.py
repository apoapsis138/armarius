"""Which Abilities and Arts each step of creation may buy, the least a magus
must have, and what a score costs."""

from __future__ import annotations

from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any

import pytest
from conftest import assert_refused_unchanged
from creation_kit import (
    AFTER,
    APPRENTICE,
    CHILDHOOD,
    LATER,
    LEAST,
    NATIVE,
    SERVED,
    SUITED,
    drawn,
    edit,
    everything,
    held,
    path_fixture,  # noqa: F401
    seed,
    send,
    stages_fixture,  # noqa: F401
    stands,
    step_of,
    strict_fixture,  # noqa: F401
    writer_fixture,  # noqa: F401
)

from armarius.catalog import (
    ABILITY_TYPES,
    Ability,
    AbilityType,
    Catalog,
    Citation,
    Fact,
    VirtueOrFlaw,
)
from armarius.commands import (
    Applied,
    DeclareLabSeasons,
    FinishCreation,
    RefundCreationXp,
    Refused,
    RenameAbility,
    Result,
    SingleWriter,
    SpendCreationXp,
)
from armarius.records import (
    AbilityXp,
    ArtXp,
    CreationSpend,
    Grant,
    LabSeasons,
    TakenEntry,
)
from armarius.rules import (
    Check,
    Mark,
)
from armarius.rules.dice import SeededDice
from armarius.store import SagaReader

#: The types of Ability each step's experience may buy with no Virtue that
#: opens another (DE pp. 43, 48-49). Childhood and the native language have a
#: list of their own.
TYPES = {
    NATIVE: set[str](),
    CHILDHOOD: set[str](),
    LATER: {"general"},
    APPRENTICE: set(ABILITY_TYPES) - {"supernatural"},
}


@pytest.mark.parametrize("opened", [False, True], ids=["unopened", "opened"])
@pytest.mark.parametrize("kind", ABILITY_TYPES)
@pytest.mark.parametrize("stage", TYPES)
def test_each_step_buys_only_the_types_of_ability_the_book_allows(
    path: Path, strict: bool, stage: str, kind: AbilityType, opened: bool
):
    ours = Citation(book="House Rules", page=9, verified=False)
    ability = Ability(
        id="ab_ours", name="Ours", citation=ours, type=kind, needs_experience=False
    )
    opener = VirtueOrFlaw(
        id="vf_opener",
        name="Opener",
        citation=ours,
        kind="virtue",
        size="free",
        category="general",
        facts=(Fact(name="opens", target="ab_ours"),),
    )
    catalog = Catalog({**drawn().entries, "ab_ours": ability, "vf_opener": opener})
    writer = SingleWriter(path, dice=SeededDice(1220), catalog=catalog)
    writer.admit("ana", "player")
    held_now = (*SUITED, *((TakenEntry(id="vf_opener"),) if opened else ()))
    edit(
        writer, path, type="magus", house="house_plain", year_of_birth=SERVED, stamina=1
    )
    edit(writer, path, abilities=LEAST, virtues_and_flaws=held_now)
    try:
        spent = send(
            writer, path, SpendCreationXp, budget=stage, amount=5, target="ab_ours"
        )
        assert isinstance(spent, Applied)
        finished = send(writer, path, FinishCreation)
    finally:
        writer.close()
    allowed = kind in TYPES[stage] or (opened and bool(TYPES[stage]))
    broken = {check.step for check in finished.checks if check.mark == "✘"}
    names = {NATIVE: "Native Language", CHILDHOOD: "Early Childhood"}
    names |= {LATER: "Later Life", APPRENTICE: "Apprenticeship"}
    wrong = set() if allowed else {names[stage]}
    if kind == "supernatural" and not opened:
        # What they may have needs no saying twice, and a step's list does.
        wrong = {names[stage]} if not TYPES[stage] else set[str]()
        wrong.add("Supernatural Abilities")
    assert broken == wrong
    assert isinstance(finished, Refused if strict and not allowed else Applied)


def test_a_magus_must_have_the_least_and_is_advised_of_the_rest(stages: Catalog):
    """DE p. 49's musts and p. 50's advice."""
    latin = ("ab_dead_language", "Latin")

    def of(scores: dict[tuple[str, str], int], **changed: Any) -> tuple[Check, Check]:
        abilities = tuple(
            AbilityXp(id=key, detail=detail, xp=xp)
            for (key, detail), xp in scores.items()
        )
        checks = stands(stages, type="magus", abilities=abilities, **changed)
        return (
            checks["Apprenticeship: least Abilities"],
            checks["Apprenticeship: advice"],
        )

    parma, theory = ("ab_parma_magica", ""), ("ab_magic_theory", "")
    least = {parma: 5, theory: 5, latin: 5}
    must, advice = of({})
    assert (must.mark, must.citation.page) == ("○", 49)
    assert must.words == (
        "They must have at least Dead Language: Latin 1, Magic Theory 1, "
        "Parma Magica 1."
    )
    assert (advice.mark, advice.citation.page) == ("☞", 50)
    assert advice.words.startswith("Recommended, for 90 experience points in all: ")
    assert of(least)[0].mark == "✔"
    # Whatever of apprenticeship's points is spent begins it, and what another
    # step paid for one of them doesn't.
    begun, early = (
        CreationSpend(budget=budget, target=target, detail=detail, amount=5)
        for budget, (target, detail) in ((APPRENTICE, ("creo", "")), (LATER, latin))
    )
    for each in least:
        for xp, ledger, mark in ((0, early, "○"), (4, early, "○"), (0, begun, "✘")):
            short = {**least, each: xp}
            assert of(short, creation_ledger=(ledger,))[0].mark == mark
    # What adds to an Ability in use doesn't count towards either.
    able = {"virtues_and_flaws": (TakenEntry(id="vf_able"),)}
    assert of({**least, theory: 4}, **able)[0].mark == "○"
    assert of({**least, theory: 5, latin: 50}, **able)[1].words.endswith(
        "Not reached: Artes Liberales 1, Magic Theory 3."
    )
    # Greek is no Latin, whose case says nothing.
    greek = {**least, latin: 0, (latin[0], "Greek"): 50}
    assert of(greek)[0].mark == "○"
    assert of({parma: 5, theory: 5, (latin[0], "latin"): 5})[0].mark == "✔"

    whole = {parma: 5, theory: 30, latin: 50, ("ab_artes_liberales", ""): 5}
    assert sum(whole.values()) == 90
    assert of(whole)[1].mark == "✔"
    # Only what apprenticeship paid for makes too much Parma Magica.
    more = {**whole, parma: 15}
    assert of(more)[1].mark == "✔"
    for amount, mark in ((14, "✔"), (15, "☞")):
        paid = CreationSpend(budget=APPRENTICE, target=parma[0], amount=amount)
        must, advice = of(more, creation_ledger=(paid,))
        assert (must.mark, advice.mark) == ("✔", mark)
    assert advice.words == "Very few begin with more than Parma Magica 1."
    # What a later year paid for came too late for either, its year said or not.
    for age in (28, None):
        late = replace(paid, budget=AFTER, target=theory[0], amount=26, age=age)
        must, advice = of(whole, creation_ledger=(begun, late))
        assert (must.mark, advice.mark) == ("✘", "☞")
        assert must.words == (
            "They must have at least Magic Theory 1 before any later years."
        )
        assert advice.words.endswith(
            "Not reached: Magic Theory 3 before any later years."
        )
    early = replace(late, amount=25)
    assert of(whole, creation_ledger=(early,))[0].mark == "✔"
    assert not any("Apprenticeship" in step for step in stands(stages, type="grog"))


def test_only_a_least_ability_missed_holds_a_magus_back_and_only_in_a_strict_saga(
    path: Path, strict: bool
):
    parma, *others = LEAST
    writer = SingleWriter(path, dice=SeededDice(1220), catalog=drawn())
    writer.admit("ana", "player")

    def finished(mark: Mark, step: str, *abilities: AbilityXp) -> Result:
        edit(writer, path, play_state="In Creation", abilities=(*abilities, *others))
        result = send(writer, path, FinishCreation)
        check = step_of(result, step)
        assert check and check.mark == mark
        return result

    try:
        edit(
            writer,
            path,
            type="magus",
            house="house_plain",
            year_of_birth=SERVED,
            stamina=1,
        )
        edit(writer, path, virtues_and_flaws=SUITED)
        least = "Apprenticeship: least Abilities"
        spend = {"budget": APPRENTICE, "amount": 5, "target": "creo"}
        for mark in ("○", "✘"):
            result = finished(mark, least)
            assert isinstance(result, Refused if strict else Applied)
            edit(writer, path, play_state="In Creation")
            assert isinstance(send(writer, path, SpendCreationXp, **spend), Applied)
        for _ in range(2):
            send(writer, path, RefundCreationXp, line=0)
        # Too much Parma Magica, and less than is recommended.
        edit(writer, path, play_state="In Creation", abilities=LEAST)
        more = replace(parma, xp=20)
        assert isinstance(
            send(
                writer,
                path,
                SpendCreationXp,
                budget=APPRENTICE,
                amount=15,
                target=parma.id,
            ),
            Applied,
        )
        assert held(path)[0].abilities[0] == more
        result = finished("☞", "Apprenticeship: advice", more)
        assert isinstance(result, Applied)
        # Lab work in a year he hasn't had holds him back too, though it takes
        # no points, until it is taken back.
        edit(writer, path, play_state="In Creation")
        for seasons, held_back in ((1, strict), (0, False)):
            send(writer, path, DeclareLabSeasons, age=40, seasons=seasons, budget=AFTER)
            result = send(writer, path, FinishCreation)
            assert isinstance(result, Refused if held_back else Applied)
            edit(writer, path, play_state="In Creation")
        # Nor do points left after the last year, which he is reminded of.
        edit(writer, path, year_of_birth=1190, apprenticed_at=10)
        result = send(writer, path, FinishCreation)
        check = step_of(result, "After Apprenticeship")
        assert isinstance(result, Applied) and check
        assert (check.mark, check.words[:15]) == ("○", "150 points left")
    finally:
        writer.close()


def test_an_art_is_bought_and_taken_back_like_an_ability(
    path: Path, writer: SingleWriter
):
    def refused(result: Result) -> None:
        assert isinstance(result, Refused) and result.reason == "invalid"
        assert everything(path) == before

    before = everything(path)
    refused(
        send(writer, path, SpendCreationXp, budget=APPRENTICE, amount=5, target="creo")
    )  # No magus.
    edit(writer, path, type="magus", arts=(ArtXp(art="creo", xp=3),))
    before = everything(path)
    refused(send(writer, path, SpendCreationXp, budget=LATER, amount=5, target="creo"))
    refused(
        send(
            writer,
            path,
            SpendCreationXp,
            budget=APPRENTICE,
            amount=5,
            target="creo",
            detail="Bears",
        )
    )
    refused(
        send(writer, path, SpendCreationXp, budget=APPRENTICE, amount=5, target="Creo")
    )
    refused(
        send(
            writer,
            path,
            SpendCreationXp,
            budget=APPRENTICE,
            amount=5,
            target="creo",
            specialty="x",
        )
    )
    spent = send(
        writer, path, SpendCreationXp, budget=APPRENTICE, amount=7, target="creo"
    )
    check = step_of(spent, "Apprenticeship")
    assert check and check.budget
    assert [(line.label, line.amount) for line in check.budget.lines] == [
        ("Experience points to spend", 240),
        ("Creo", -7),
    ]
    assert held(path)[0].arts == (ArtXp(art="creo", xp=10),)
    by_hand = step_of(spent, "Experience by hand")
    assert by_hand and by_hand.words == "Creo: 3 experience points from no step."
    assert isinstance(send(writer, path, RefundCreationXp, line=0), Applied)
    assert held(path)[0].arts == (ArtXp(art="creo", xp=3),)
    with SagaReader.open(path) as saga:
        assert [entry.words for entry in saga.diary()][-2:] == [
            "7 experience points were spent on Creo from Apprenticeship for Darius.",
            "7 experience points spent on Creo went back to Apprenticeship for Darius.",
        ]


def test_renaming_an_ability_keeps_what_every_step_paid_for_in_it(
    path: Path, request: pytest.FixtureRequest
):
    """The Ability and each line of the ledger that paid for it agree on the
    new name, and nothing else of either changes."""
    lore, tongue = "ab_area_lore", "ab_living_language"
    taught = Grant(reason="Taught by a friend", book="House Rules", page=9)
    rhine = AbilityXp(id=lore, detail="Rhine", xp=15, specialty="towns")
    twin = AbilityXp(id=lore, detail="rhine", xp=5)
    german = AbilityXp(id=tongue, detail="German", xp=80)
    given = AbilityXp(
        id="ab_dead_language", detail="Latin", xp=5, granted_xp=5, grants=(taught,)
    )

    def line(budget: str, target: str, amount: int, detail: str) -> CreationSpend:
        return CreationSpend(budget=budget, target=target, amount=amount, detail=detail)

    noted = replace(line(LATER, lore, 5, "RHINE"), note="By boat")
    ledger = (
        line(NATIVE, tongue, 75, "German"),
        line(CHILDHOOD, lore, 10, "Rhine"),
        LabSeasons(budget=AFTER, age=26, seasons=1),
        line(LATER, tongue, 5, "German"),
        noted,
        line(LATER, lore, 5, "rhine"),
        # What it paid for has since been taken away by hand.
        line(LATER, lore, 5, "Alps"),
    )
    now, _ = held(path)
    abilities = (rhine, AbilityXp(id="ab_awareness", xp=5), twin, german, given)
    seed(path, replace(now, abilities=abilities, creation_ledger=ledger))
    writer: SingleWriter = request.getfixturevalue("writer")

    def rename(target: str, detail: str, to: str) -> Result:
        asked = {"target": target, "detail": detail, "to": to}
        return send(writer, path, RenameAbility, **asked)

    for target, detail, to, words in (
        (lore, "Rhine", "", "Which one has to be said"),
        (lore, "Rhine", "alps", "They have Area Lore: alps already."),
        (lore, "rhine", "RHINE", "They have Area Lore: RHINE already."),
        (lore, "Provence", "Elbe", "They have no Area Lore: Provence."),
        (lore, "RHINE", "Elbe", "They have no Area Lore: RHINE."),
        (lore, "Rhine", " Elbe", "can't start or end with a space."),
        ("ab_awareness", "", "Elbe", "is a single Ability, with no kinds."),
        ("ab_awareness", "", "", "can't be given another name."),
        ("ab_dead_language", "Latin", "Greek", "can't be given another name."),
        (tongue, "German", "Latin", "Native Language can't be spent on that."),
        ("ab_elsewhere", "Rhine", "Elbe", "no such Art or Ability"),
    ):
        asked = partial(rename, target, detail, to)
        assert_refused_unchanged(writer, path, asked, reason="invalid", match=words)

    assert isinstance(rename(lore, "Rhine", "Elbe"), Applied)
    # Nothing else is that language, so it may differ only in case.
    assert isinstance(rename(tongue, "German", "GERMAN"), Applied)
    now, _ = held(path)
    assert now.abilities == (
        replace(rhine, detail="Elbe"),
        abilities[1],
        twin,
        replace(german, detail="GERMAN"),
        given,
    )
    assert now.creation_ledger == (
        line(NATIVE, tongue, 75, "GERMAN"),
        line(CHILDHOOD, lore, 10, "Elbe"),
        ledger[2],
        line(LATER, tongue, 5, "GERMAN"),
        replace(noted, detail="Elbe"),
        *ledger[5:],
    )
    with SagaReader.open(path) as saga:
        assert f"{now.name}'s Area Lore: Rhine is Area Lore: Elbe now." in {
            entry.words for entry in saga.diary()
        }
