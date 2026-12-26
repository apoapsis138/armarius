"""The experience a Virtue gives as a character is made, which is a budget of
its own beside those of the stages of their life.

Books cited, all in Ars Magica Fifth Edition: Definitive Edition:
- Baccalaureus: p. 71
- Falconer: p. 80
- Magister in Artibus: p. 93
- Mentored by Demons, whose experience is for any Ability: p. 98
- Shadchan: p. 107
- What Later Life gives, 15 points a year from the age of 5: p. 49
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from conftest import made_up_pack, ref, writer_on
from creation_kit import (
    AFTER,
    LATER,
    drop,
    edit,
    everything,
    held,
    path_fixture,  # noqa: F401
    send,
    stands,
    step_of,
    strict_fixture,  # noqa: F401
    writer_fixture,  # noqa: F401
)

from armarius.catalog import Catalog, CatalogError, EntryRef, load_definitive_edition
from armarius.commands import (
    AbilitySpend,
    Applied,
    Command,
    FinishCreation,
    RefundCreationXp,
    Refused,
    Result,
    SetCreationXp,
    SingleWriter,
    SpendCreationXp,
    TakeVirtueOrFlaw,
)
from armarius.records import (
    AbilityXp,
    Chosen,
    CreationSpend,
    LabSeasons,
    TakenEntry,
)

HOLDS: dict[str, Any] = {"kind": "virtue", "size": "minor", "category": "general"}
SIGHT = "ab_second_sight"
LATIN = ("ab_dead_language", "Latin")
BRAWL = ("ab_brawl", "")

Ask = Callable[..., Result]


@pytest.fixture(name="ask")
def ask_fixture(path: Path, writer: SingleWriter) -> Ask:
    def ask(command: Callable[..., Command], **asked: Any) -> Result:
        return send(writer, path, command, **asked)

    return ask


def spend(ask: Ask, budget: str, ability: tuple[str, str], amount: int) -> Result:
    target, detail = ability
    return ask(
        SpendCreationXp, budget=budget, target=target, detail=detail, amount=amount
    )


def finish(ask: Ask, writer: SingleWriter, path: Path, strict: bool) -> Result:
    """Ask to finish what stands amiss, which only a strict saga refuses, and
    leave the character In Creation."""
    ended = ask(FinishCreation)
    assert isinstance(ended, Refused if strict else Applied)
    edit(writer, path, play_state="In Creation")
    return ended


@pytest.mark.parametrize(
    ("status", "name", "gives", "page", "buys", "never"),
    [
        ("vf_magister_in_artibus", "Magister in Artibus", 240, 93)
        + (("ab_teaching", ""), BRAWL),
        ("vf_baccalaureus", "Baccalaureus", 90, 71)
        + (LATIN, ("ab_dead_language", "Ancient Greek")),
        ("vf_falconer", "Falconer", 50, 80)
        + (("ab_profession", "falconer"), ("ab_profession", "Marshal")),
    ],
)
def test_a_virtues_experience_is_a_budget_of_its_own(
    ask: Ask,
    writer: SingleWriter,
    path: Path,
    strict: bool,
    status: str,
    name: str,
    gives: int,
    page: int,
    buys: tuple[str, str],
    never: tuple[str, str],
):
    """What it buys takes nothing from a stage. What it may not buy is saved and
    marked, and so is all it bought once the Virtue is dropped."""
    unheld = everything(path)
    refused = spend(ask, status, buys, 5)
    assert isinstance(refused, Refused) and name in refused.words
    none, unknown = (spend(ask, i, buys, 5) for i in ("vf_tough", "vf_nothing"))
    assert isinstance(none, Refused) and isinstance(unknown, Refused)
    assert none.words == unknown.words and "vf_" not in none.words
    assert everything(path) == unheld

    assert isinstance(ask(TakeVirtueOrFlaw, entry=ref(status)), Applied)
    result = spend(ask, status, buys, gives)
    step, later = step_of(result, name), step_of(result, "Later Life")
    assert step and step.mark == "✔" and step.citation.page == page
    assert step.budget and step.budget.total == 0
    # He is 20 as the saga starts.
    assert later and later.budget and later.budget.total == 15 * (20 - 5)

    over = step_of(spend(ask, status, buys, 1), name)
    assert over and over.mark == "✘" and "1 experience point too many" in over.words
    assert isinstance(ask(RefundCreationXp, line=1), Applied)
    assert isinstance(ask(RefundCreationXp, line=0), Applied)

    result = spend(ask, status, never, gives)
    step = step_of(result, name)
    assert step and step.mark == "✘" and "can't be spent on" in step.words
    finish(ask, writer, path, strict)

    row = AbilitySpend(target=never[0], detail=never[1], amount=0)
    cleared = ask(SetCreationXp, budget=status, spends=(row,))
    assert (step := step_of(cleared, name)) and step.mark == "✔"
    spend(ask, status, buys, 10)
    assert isinstance(drop(writer, path, status), Applied)
    before = held(path)[0]
    dropped = step_of(finish(ask, writer, path, strict), name)
    assert dropped and dropped.mark == "✘" and dropped.budget
    assert dropped.budget.total == -10
    assert held(path)[0].creation_ledger == before.creation_ledger

    def left(amount: int, bought: tuple[str, str] = buys) -> Result:
        """Have the dropped Virtue pay for just this much."""
        row = AbilitySpend(target=bought[0], detail=bought[1], amount=amount)
        return ask(SetCreationXp, budget=status, spends=(row,))

    before = everything(path)
    assert isinstance(left(11), Refused) and isinstance(left(0, never), Refused)
    assert everything(path) == before
    lower = step_of(left(4), name)
    assert lower and lower.budget and lower.budget.total == -4
    returned = left(0)
    assert step_of(returned, name) is None
    now, _ = held(path)
    assert not now.creation_ledger and not now.abilities


def test_a_pack_gives_experience_by_the_year_and_for_supernatural_abilities(
    tmp_path: Path,
):
    """An answer says how many years it is, wherever it is listed, and what the
    experience is for needs no other Virtue to open it."""
    counts = [{"id": str(years), "name": f"{years} years"} for years in (2, 0, 1)]
    gives: dict[str, Any] = {"yearly_xp": 30, "years": 2, "years_chosen": "years"}
    seer: dict[str, Any] = {"id": "vf_seer", "name": "Seer", **HOLDS}
    seer["blanks"] = [{"name": "years", "kind": "list", "options": counts}]
    seer["creation_xp"] = {**gives, "abilities": [{"id": SIGHT}]}
    shipped = load_definitive_edition()
    catalog = made_up_pack(tmp_path / "good", seer, base=shipped)
    for years in range(3):
        checks = stands(
            catalog,
            virtues_and_flaws=(
                TakenEntry(
                    id="vf_seer", choices=(Chosen(blank="years", value=str(years)),)
                ),
            ),
            abilities=(AbilityXp(id=SIGHT, xp=30),),
            creation_ledger=(CreationSpend(budget="vf_seer", target=SIGHT, amount=30),),
        )
        step = checks["Seer"]
        assert step.budget and step.budget.total == 30 * years - 30
        assert "Supernatural Abilities" not in checks
    mentored = "vf_mentored_by_demons"
    checks = stands(
        shipped,
        virtues_and_flaws=(TakenEntry(id=mentored),),
        abilities=(AbilityXp(id=SIGHT, xp=50),),
        creation_ledger=(CreationSpend(budget=mentored, target=SIGHT, amount=50),),
    )
    assert checks["Mentored by Demons"].mark == "✔"
    assert "Supernatural Abilities" not in checks

    latin = {"id": "ab_dead_language", "detail": "Latin"}
    chosen = {"id": SIGHT, "choices": [{"blank": "x", "value": "y"}]}
    for number, (changed, words) in enumerate(
        (
            ({"abilities": [chosen]}, "an Ability has a detail and no choices"),
            ({"abilities": [latin, {**latin, "detail": "latin"}]}, "named once"),
            ({"abilities": [latin], "years": 3}, "from 0 to all"),
        )
    ):
        bad = {**seer, "creation_xp": {**gives, **changed}}
        with pytest.raises(CatalogError, match=words):
            made_up_pack(tmp_path / f"bad{number}", bad, base=shipped)


@pytest.mark.parametrize("apprenticed_at", [1, None])
def test_a_stage_that_is_replaced_gives_none_of_its_years(
    tmp_path: Path, apprenticed_at: int | None
):
    """What was spent and worked in them stays, and each is marked."""
    wild = {"id": "vf_wild", "name": "Wild", **HOLDS, "replaces_stages": [AFTER]}
    wild["creation_xp"] = {"xp": 30, "abilities": [{"id": "ab_swim"}]}
    checks = stands(
        made_up_pack(tmp_path / "wild", wild, base=load_definitive_edition()),
        type="magus",
        apprenticed_at=apprenticed_at,
        virtues_and_flaws=(TakenEntry(id="vf_wild"),),
        abilities=(AbilityXp(id="ab_swim", xp=5),),
        creation_ledger=(
            CreationSpend(budget=AFTER, target="ab_swim", amount=5, age=18),
            LabSeasons(budget=AFTER, age=19, seasons=2),
        ),
    )
    marks = {
        name.removeprefix("After Apprenticeship"): check.mark
        for name, check in checks.items()
        if name.startswith("After Apprenticeship")
    }
    assert marks == {"": "✘", ": age 18": "✘", ": age 19": "✘"}


def test_two_blanks_filled_alike_give_an_ability_once(tmp_path: Path, path: Path):
    """Each blank says which kind of it one gift is, and two that say the same
    kind, whatever their case, are one gift."""
    lore = "ab_area_lore"
    roamer: dict[str, Any] = {"id": "vf_roamer", "name": "Roamer", **HOLDS}
    roamer["blanks"] = [{"name": name, "kind": "words"} for name in ("home", "road")]
    roamer["grants"] = {
        "abilities": [{"id": lore, "chosen": name} for name in ("home", "road")]
    }
    catalog = made_up_pack(tmp_path / "pack", roamer, base=load_definitive_edition())

    def given(**filled: str) -> tuple[list[tuple[str, int]], str]:
        choices = tuple(Chosen(blank=b, value=v) for b, v in filled.items())
        with writer_on(path, catalog=catalog) as writer:
            writer.admit("ana", "player")
            edit(writer, path, abilities=(), virtues_and_flaws=())
            taken = EntryRef(id="vf_roamer", choices=choices)
            result = send(writer, path, TakeVirtueOrFlaw, entry=taken)
        assert isinstance(result, Applied)
        (step,) = (c for c in result.checks if c.step.startswith("What Roamer"))
        return [(a.detail, a.granted_xp) for a in held(path)[0].abilities], step.mark

    assert given(home="Rhine", road="Alps") == ([("Rhine", 5), ("Alps", 5)], "✔")
    assert given(home="Rhine", road="rhine") == ([("Rhine", 5)], "✔")


def test_a_pack_adds_to_the_social_abilities_a_shadchan_buys(tmp_path: Path):
    """DE p. 107 names social Abilities and doesn't list them, so a pack may
    say that one of its own, or one the book has, is among them."""
    shipped = load_definitive_edition()
    social = {"kind": "ability_group", "adds_to": "abgroup_social"}
    wit = {"id": "ab_wit", "kind": "ability", "name": "Wit", "type": "general"}
    more = {**social, "id": "abgroup_more", "name": "More social Abilities"}
    more["abilities"] = ["ab_wit"]
    # What adds to a group that adds to another adds to both.
    most = {**social, "id": "abgroup_most", "name": "Most", "adds_to": "abgroup_more"}
    most["abilities"] = ["ab_music"]
    added = made_up_pack(
        tmp_path / "good", {**wit, "needs_experience": False}, more, most, base=shipped
    )

    def bought(catalog: Catalog, ability: str) -> str:
        spent = CreationSpend(budget="vf_shadchan", target=ability, amount=5)
        checks = stands(
            catalog,
            virtues_and_flaws=(TakenEntry(id="vf_shadchan"),),
            abilities=(AbilityXp(id=ability, xp=5),),
            creation_ledger=(spent,),
        )
        step = checks["Shadchan"]
        assert step.budget and step.budget.total == 45
        return step.mark

    # An Ability Block of logic closes what a pack adds to logic (DE p. 119).
    law = {"kind": "ability_group", "id": "abgroup_law", "name": "More law"}
    law |= {"adds_to": "abgroup_logic", "abilities": ["ab_music"]}
    logical = made_up_pack(tmp_path / "logic", law, base=shipped)
    logic = (Chosen(blank="abilities", value="logic"),)
    for catalog, closed in ((shipped, False), (logical, True)):
        checks = stands(
            catalog,
            virtues_and_flaws=(TakenEntry(id="vf_ability_block", choices=logic),),
            abilities=(AbilityXp(id="ab_music", xp=5),),
            creation_ledger=(CreationSpend(budget=LATER, target="ab_music", amount=5),),
        )
        assert ("Music" in checks) == closed

    listed = "bargain carouse charm etiquette folk_ken guile intrigue leadership"
    for ability in listed.split():
        assert bought(shipped, f"ab_{ability}") == "✔"
    assert bought(shipped, "ab_music") == "✘"
    assert bought(added, "ab_music") == bought(added, "ab_wit") == "✔"

    seer = {"id": "vf_seer", "name": "Seer", **HOLDS}
    for number, (bad, words) in enumerate(
        (
            ({**more, "abilities": ["vf_knight"]}, "abilities.0 names unknown Ability"),
            ({**most, "adds_to": "ab_charm"}, "adds_to names unknown AbilityGroup"),
            ({**more, "abilities": []}, "it needs an Ability"),
            (
                {**seer, "creation_xp": {"xp": 5, "ability_groups": ["ab_charm"]}},
                "creation_xp.ability_groups.0 names unknown AbilityGroup",
            ),
            (
                {
                    **seer,
                    "facts": [
                        {"name": "zero_always_botches", "target": "abgroup_social"}
                    ],
                },
                "facts.0.target names unknown Ability",
            ),
        )
    ):
        with pytest.raises(CatalogError, match=words):
            made_up_pack(tmp_path / f"bad{number}", bad, base=shipped)
