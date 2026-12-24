"""A character's creation at the Command seam (ADR 0052): what is bought is
priced by the book, going over is marked and never refused, and only a saga
that enforces the rules holds a character back.

Books cited:
- Buying Characteristics: Ars Magica Fifth Edition: Definitive Edition, p. 48
- Joining a House, and what it gives: the same, pp. 45, 46 and 105
- The experience a character starts with: the same, pp. 48 and 49
- The aging rolls made before play: the same, p. 43
- The spells a magus starts with, and the highest level of one: the same,
  pp. 44, 49 and 50
- The years a magus has had since apprenticeship: the same, pp. 49-51
- What Virtues and Flaws a character may start with: the same, pp. 61-63
- The kinds of Mythic Companion: the same, pp. 55-58
"""

from __future__ import annotations

import functools
import re
import tempfile
from collections.abc import Callable, Iterator
from contextlib import closing
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import pytest
from conftest import bare, made_up_pack
from hypothesis import example, given
from hypothesis import strategies as st

import armarius
from armarius.catalog import (
    ABILITY_TYPES,
    DE_BOOK,
    Ability,
    AbilityType,
    Catalog,
    Citation,
    CreationStage,
    EntryRef,
    Fact,
    House,
    Modifier,
    MythicCompanionKind,
    Spell,
    VirtueOrFlaw,
    load_definitive_edition,
)
from armarius.commands import (
    Actor,
    Applied,
    BuyCharacteristic,
    Change,
    ChooseHouse,
    ChooseMythicKind,
    Command,
    Create,
    DeclareLabSeasons,
    Desk,
    DropVirtueOrFlaw,
    FinishCreation,
    FinishEffect,
    FinishSteps,
    Put,
    RecordsRead,
    RefundCreationXp,
    Refusal,
    Refused,
    Result,
    Seat,
    SingleWriter,
    SpendCreationXp,
    SwitchRule,
    TakeStartingSpell,
    TakeVirtueOrFlaw,
)
from armarius.port import character_sheet, refund_creation_xp, spend_creation_xp
from armarius.records import (
    CHARACTERISTICS,
    AbilityXp,
    ArtXp,
    Character,
    Characteristic,
    CharacterType,
    Covenant,
    CreationSpend,
    Grant,
    LabSeasons,
    PersonalityTrait,
    Reputation,
    SagaInfo,
    Secret,
    TakenEntry,
)
from armarius.rules import (
    CHARACTER_CHECKS,
    NO_AURA,
    Breakdown,
    Check,
    Mark,
    Pick,
    RuleContext,
    ability_score,
    art_total,
    characteristic_points,
    check_house,
    check_mythic_kind,
    flaw_points,
    grant_ability,
    join_house,
    refund_xp,
    remove_grants,
    soak_total,
    spend_xp,
    spends_of,
    starting_spell_limit,
    switched,
    take_entry,
    virtue_points,
    year_left,
    yearly_vis,
)
from armarius.rules.dice import SeededDice
from armarius.seats import DESKTOP
from armarius.store import SagaReader, SagaStore

ANA = Seat("ana")
AFTER = "stage_after_apprenticeship"
SPELLS = "stage_starting_spells"
INFO = SagaInfo(name="Durenmar", year=1220, season="Spring")
MAKING = Character(
    id="ch",
    name="Darius",
    owner="ana",
    play_state="In Creation",
    year_of_birth=1200,
    # Which counts only where apprenticeship is open to him.
    apprenticed_at=20,
)
P48 = Citation(book=DE_BOOK, page=48, verified=True)
#: The table of DE p. 48, copied here so a slip in the app's shows.
PRICE = {-3: -6, -2: -3, -1: -1, 0: 0, 1: 1, 2: 3, 3: 6}
#: How the three steps that give experience, and the highest Ability, stand
#: before any is spent.
UNSPENT: list[Mark] = ["✔"] * 4


@pytest.fixture
def pack(tmp_path: Path) -> Catalog:
    entries = [
        {
            "id": key,
            "name": name,
            "kind": kind,
            "size": "minor",
            "category": "general",
            "most_copies": None,
            "most_alike": None,
            "modifiers": [{"total": "characteristic_points", "amount": amount}],
        }
        for key, name, kind, amount in (
            ("vf_more", "More Points", "virtue", 3),
            ("vf_fewer", "Fewer Points", "flaw", -3),
        )
    ]
    folder = tmp_path / "pack"
    return made_up_pack(folder, *entries)


def saga_at(folder: Path, *, strict: bool) -> Path:
    path = folder / "Durenmar.armarius"
    with SagaStore.create(path, INFO) as saga, saga.write() as tx:
        tx.put(MAKING)
    if strict:  # A new saga doesn't enforce the rules until told to.
        writer = SingleWriter(path, dice=SeededDice(1220))
        switch = SwitchRule(actor=Desk(), key="strict_creation", on=True)
        assert isinstance(writer.submit(switch).result(10), Applied)
        writer.close()
    return path


@pytest.fixture(params=[False, True], ids=["plain", "strict"])
def strict(request: pytest.FixtureRequest) -> bool:
    return request.param


@pytest.fixture
def path(tmp_path: Path, strict: bool) -> Path:
    return saga_at(tmp_path, strict=strict)


@pytest.fixture
def writer(path: Path) -> Iterator[SingleWriter]:
    single = SingleWriter(path, dice=SeededDice(1220))
    single.admit("ana", "player")
    yield single
    single.close()


def seed(path: Path, record: Character) -> None:
    """Keep what no edit could add, before a writer opens the saga."""
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(record)


def held(path: Path) -> tuple[Character, RecordsRead]:
    with SagaReader.open(path) as saga:
        stored = saga.get(Character, "ch")
    return stored.record, RecordsRead({"ch": stored.version})


def everything(path: Path) -> object:
    """All a refused Command must leave as it was."""
    with SagaReader.open(path) as saga:
        return (
            saga.change_counter,
            saga.info(),
            saga.diary(),
            saga.find(Character),
            saga.find(Covenant),
        )


#: The steps on Virtues and Flaws, and those only a magus has, which have
#: tests of their own.
ON_POINTS = ("Flaws", "Virtues", "Virtues and Flaws for their type")
APART = (
    *ON_POINTS,
    "Apprenticeship",
    "Apprenticeship: least Abilities",
    "Apprenticeship: advice",
    "Starting Spells",
    "After Apprenticeship",
)
#: What every magus must know (DE p. 49), given to them for free here so that
#: it comes from no budget.
TAUGHT = Grant(reason="Ours", book="House Rules", page=9)
LEAST = tuple(
    AbilityXp(id=key, detail=detail, xp=5, granted_xp=5, grants=(TAUGHT,))
    for key, detail in (
        ("ab_parma_magica", ""),
        ("ab_magic_theory", ""),
        ("ab_dead_language", "Latin"),
    )
)


def marks(result: Result) -> list[Mark]:
    assert isinstance(result, Applied | Refused)
    return [check.mark for check in result.checks if check.step not in APART]


def bought(result: Result) -> tuple[Mark, int]:
    """The mark for the Characteristics and the points left for them. Nothing
    else is amiss."""
    assert isinstance(result, Applied | Refused)
    (check,) = (each for each in result.checks if each.step == "Characteristics")
    assert check.budget is not None and check.citation == P48
    assert all(o.mark == "✔" for o in result.checks if o is not check)
    return check.mark, check.budget.total


def send(
    writer: SingleWriter,
    path: Path,
    command: Callable[..., Command],
    *,
    actor: Actor = ANA,
    **asked: Any,
) -> Result:
    """Ask `command` of Darius, as the saga now keeps them."""
    made = command(actor=actor, read=held(path)[1], character_id="ch", **asked)
    return writer.submit(made).result(10)


def picked(*picks: tuple[str, str, str]) -> tuple[Pick, ...]:
    """Each pick as (choice, entry, detail)."""
    return tuple(
        Pick(choice=key, entry=EntryRef(id=entry, detail=detail))
        for key, entry, detail in picks
    )


def standing(scores: dict[str, int]) -> tuple[Mark, int]:
    """The mark for `scores` with 7 points to spend, and the points left."""
    spent = sum(PRICE.get(score, 0) for score in scores.values())
    if spent > 7:
        return "✘", 7 - spent
    if not any(scores.values()):
        return "○", 7
    off_the_table = any(score not in PRICE for score in scores.values())
    return "☞" if off_the_table else "✔", 7 - spent


#: What each budget gives Darius, who is 20 (DE pp. 48-49), and an Ability it
#: may buy, copied here so a slip in the data shows.
XP = {
    "stage_native_language": (75, ("ab_living_language", "Occitan")),
    "stage_childhood": (45, ("ab_awareness", "")),
    "stage_later_life": (225, ("ab_swim", "")),
    "stage_apprenticeship": (240, ("ignem", "")),
}
#: Spells of Creo Ignem to draw from, by level, and the levels a magus is given.
LEVELS = {"spell_5": 5, "spell_15": 15, "spell_50": 50, "spell_60": 60}
SPELL_LEVELS = 120
_WHO = st.sampled_from(("buys", "edits", "rules"))
_SCORE = st.tuples(_WHO, st.sampled_from(CHARACTERISTICS), st.integers(-5, 5))
_XP = st.tuples(_WHO, st.sampled_from(sorted(XP)), st.integers(0, 160))
_REFUND = st.tuples(st.just("refunds"), st.just(""), st.integers(0, 3))
_SPELL = st.tuples(_WHO, st.sampled_from(sorted(LEVELS)), st.integers(0, 1))


@functools.cache
def drawn() -> Catalog:
    """The shipped catalog, with those spells and a House that gives nothing."""
    ours = Citation(book="House Rules", page=9, verified=False)
    spells = {
        key: Spell(
            id=key,
            name=key,
            citation=ours,
            technique="creo",
            form="ignem",
            level=level,
        )
        for key, level in LEVELS.items()
    }
    plain = House(id="house_plain", name="Plain", citation=ours)
    shipped = load_definitive_edition().entries
    return Catalog({**shipped, **spells, plain.id: plain})


@dataclass
class Worksheet:
    """What a creation should have come to, worked out apart from the app."""

    scores: dict[str, int] = field(
        default_factory=lambda: dict.fromkeys(CHARACTERISTICS, 0)
    )
    #: The experience in each budget's own Ability or Art, the spells they know,
    #: and what each line paid for: a budget's own, or a spell.
    xp: dict[str, int] = field(default_factory=lambda: dict.fromkeys(XP, 0))
    spells: list[str] = field(default_factory=list[str])
    spends: list[tuple[str, int]] = field(default_factory=list[tuple[str, int]])

    def paid(self, name: str) -> int:
        return sum(amount for each, amount in self.spends if each == name)

    def take(self, who: str, name: str, value: int) -> bool:
        """Do it, or say that it must be refused."""
        if who == "refunds":
            if value >= len(self.spends):
                return False
            paid_for, amount = self.spends.pop(value)
            if paid_for in LEVELS:
                self.spells = [each for each in self.spells if each != paid_for]
            else:
                self.xp[paid_for] = max(0, self.xp[paid_for] - amount)
        elif name in LEVELS:
            return self._learn(who, name, value)
        elif name in XP and who == "buys":
            if not value:
                return False
            self.xp[name] += value
            self.spends.append((name, value))
        else:
            now = self.xp if name in XP else self.scores
            if who == "edits" and value != now[name]:
                return False
            if who == "buys" and value not in PRICE:
                return False
            now[name] = value
        return True

    def _learn(self, who: str, spell: str, known: int) -> bool:
        has = spell in self.spells
        if who == "buys":
            if has or self.paid(spell):
                return False
            self.spends.append((spell, LEVELS[spell]))
        elif has == bool(known):
            return True
        elif who == "edits":
            return False
        elif has:
            self.spells.remove(spell)
            return True
        self.spells.append(spell)
        return True

    def marks(self) -> list[tuple[Mark, int | None]]:
        """Each step's mark, and what is left of its budget if it has one."""
        found: list[tuple[Mark, int | None]] = [("✔", None), standing(self.scores)]
        for budget, (gives, _) in XP.items():
            left = gives - self.paid(budget)
            found.append(("✘" if left < 0 else "✔", left))
        # They have the least a magus must, and not all that is recommended.
        found += [("✔", None), ("☞", None)]
        paid_for = [name for name, _ in self.spends if name in LEVELS]
        left = SPELL_LEVELS - sum(LEVELS[spell] for spell in paid_for)
        found.append(("✘" if left < 0 else "✔", left))
        # No Creo, 1 in Magic Theory, and 3 (DE p. 44).
        ignem = max(n for n in range(200) if xp_of(n, 1) <= self.xp[APPRENTICE])
        limit = ignem + self.scores["intelligence"] + 1 + 3
        found += [
            ("✘", None)
            for spell in paid_for
            if spell in self.spells and LEVELS[spell] > limit
        ]
        found.append(("✔", 0))  # No year since apprenticeship.
        # 105 experience points make a score of 6, and at 20 none is above 5.
        most = max(xp for budget, xp in self.xp.items() if budget != APPRENTICE)
        found.append(("✘" if most >= 105 else "✔", None))
        if any(self.xp[budget] != self.paid(budget) for budget in XP):
            found.append(("☞", None))
        if set(self.spells) != set(paid_for):
            found.append(("☞", None))
        return [*found, ("✔", None), ("✔", None)]


def ask(writer: SingleWriter, path: Path, who: str, name: str, value: int) -> Result:
    """One move of the property below."""
    if who == "refunds":
        return send(writer, path, RefundCreationXp, line=value)
    if who == "buys" and name in LEVELS:
        return send(writer, path, TakeStartingSpell, spell=name, budget=SPELLS)
    if who == "buys" and name in XP:
        target, detail = XP[name][1]
        return send(
            writer,
            path,
            SpendCreationXp,
            budget=name,
            amount=value,
            target=target,
            detail=detail,
        )
    if who == "buys":
        return send(
            writer,
            path,
            BuyCharacteristic,
            characteristic=_characteristic(name),
            score=value,
        )
    now, read = held(path)
    if name in LEVELS:
        others = tuple(each for each in now.spells if each.id != name)
        known = (*others, TakenEntry(id=name)) if value else others
        edited = replace(now, spells=known)
    elif name == APPRENTICE:
        arts = (ArtXp(art="ignem", xp=value),) if value else ()
        edited = replace(now, arts=arts)
    elif name in XP:
        edited = _with_xp(now, *XP[name][1], value)
    else:
        edited = replace(now, **{name: value})
    actor = ANA if who == "edits" else Desk()
    asked = Put(actor=actor, read=read, record=edited, words="Set.")
    return writer.submit(asked).result(10)


@given(
    steps=st.lists(_SCORE | _XP | _SPELL | _REFUND, max_size=12), strict=st.booleans()
)
@example(steps=[("rules", "stamina", 4), ("buys", "stamina", 4)], strict=False)
# 125 levels of spells, and one over its limit once the Art is taken back.
@example(steps=[("buys", spell, 0) for spell in LEVELS], strict=True)
@example(
    steps=[
        *(("buys", "stage_apprenticeship", 160), ("buys", "spell_15", 0)),
        *(("refunds", "", 0), ("buys", "stamina", 1)),
    ],
    strict=True,
)
def test_every_overspend_is_marked_and_a_strict_saga_holds_it_back(
    steps: list[tuple[str, str, int]], strict: bool
):
    """Buying and taking back by a magus's player, a player's plain edit, and
    a storyguide's edit by hand, which may set a score the table has no price
    for, or give experience or a spell no budget paid for: that is advice."""
    with tempfile.TemporaryDirectory() as folder:
        path = saga_at(Path(folder), strict=strict)
        writer = SingleWriter(path, dice=SeededDice(1220), catalog=drawn())
        writer.admit("ana", "player")
        edit(writer, path, type="magus", house="house_plain", abilities=LEAST)
        expected = Worksheet()

        try:
            for who, name, value in steps:
                before = everything(path)
                result = ask(writer, path, who, name, value)
                lands = expected.take(who, name, value)
                assert isinstance(result, Applied if lands else Refused)
                if not lands:
                    assert everything(path) == before
                now, _ = held(path)
                assert {n: getattr(now, n) for n in CHARACTERISTICS} == expected.scores
                has = {(a.id, a.detail): a.xp for a in now.abilities if not a.grants}
                has |= {(held_one.art, ""): held_one.xp for held_one in now.arts}
                assert has == {
                    XP[budget][1]: xp for budget, xp in expected.xp.items() if xp
                }
                assert {each.id for each in now.spells} == set(expected.spells)
                assert [
                    (line.target if line.budget == SPELLS else line.budget, line.amount)
                    for line in spends_of(now)
                ] == expected.spends

            before, (now, _) = everything(path), held(path)
            result = send(writer, path, FinishCreation)
            assert isinstance(result, Applied | Refused)
            stands = [
                (check.mark, check.budget and check.budget.total)
                for check in result.checks
                if check.step not in ON_POINTS
            ]
            assert stands == expected.marks()
            if strict and any(mark in "✘○" for mark, _ in stands):
                assert isinstance(result, Refused)
                assert everything(path) == before
            else:
                assert isinstance(result, Applied)
                assert held(path)[0] == replace(now, play_state="In Play")
        finally:
            writer.close()


def _characteristic(name: str) -> Characteristic:
    return next(known for known in CHARACTERISTICS if known == name)


def _with_xp(character: Character, ability: str, detail: str, xp: int) -> Character:
    """The character as an edit by hand leaves them."""
    key = (ability, detail)
    if key not in {(a.id, a.detail) for a in character.abilities}:
        put = AbilityXp(id=ability, detail=detail, xp=0)
        character = replace(character, abilities=(*character.abilities, put))
    return replace(
        character,
        abilities=tuple(
            replace(a, xp=xp) if (a.id, a.detail) == key else a
            for a in character.abilities
            if xp or (a.id, a.detail) != key
        ),
    )


@given(
    start=st.integers(1, 60),
    amounts=st.lists(st.integers(1, 200), min_size=1, max_size=5),
    art=st.booleans(),
)
def test_more_experience_never_lowers_a_score(
    start: int, amounts: list[int], art: bool
):
    """In an Art or in an Ability."""

    def standing_now() -> tuple[int, int]:
        now, _ = held(path)
        if art:
            context = RuleContext(
                saga=INFO, character=now, place=NO_AURA, catalog=drawn()
            )
            return now.arts[0].xp, art_total(context, "creo", P48).total
        return now.abilities[0].xp, ability_score(now.abilities[0])

    target = "creo" if art else "ab_awareness"
    with tempfile.TemporaryDirectory() as folder:
        path = saga_at(Path(folder), strict=False)
        writer = SingleWriter(path, dice=SeededDice(1220))
        writer.admit("ana", "player")
        try:
            edit(
                writer,
                path,
                type="magus",
                arts=(ArtXp(art="creo", xp=start),),
                abilities=(AbilityXp(id="ab_awareness", xp=start),),
            )
            for amount in amounts:
                xp, score = standing_now()
                result = send(
                    writer,
                    path,
                    SpendCreationXp,
                    budget=APPRENTICE,
                    amount=amount,
                    target=target,
                )
                assert isinstance(result, Applied)
                now_xp, now_score = standing_now()
                assert now_xp == xp + amount and now_score >= score
        finally:
            writer.close()


def test_what_a_spend_must_name_and_what_a_refund_leaves(
    path: Path, writer: SingleWriter
):
    """Refused whatever the saga's switch says; what was given for free is no
    spend, so nothing takes it back or calls it amiss."""
    grant = Grant(reason="House Ours", book="House Rules", page=9)
    given = AbilityXp(id="ab_awareness", xp=5, granted_xp=5, grants=(grant,))
    edit(writer, path, abilities=(given,), type="companion")
    language = {"target": "ab_living_language"}
    before = everything(path)
    for result in (
        send(
            writer,
            path,
            SpendCreationXp,
            budget="stage_childhood",
            amount=0,
            target="ab_awareness",
        ),
        send(
            writer,
            path,
            SpendCreationXp,
            budget="stage_childhood",
            amount=-5,
            target="ab_awareness",
        ),
        send(
            writer,
            path,
            SpendCreationXp,
            budget="stage_elsewhere",
            amount=5,
            target="ab_awareness",
        ),
        send(
            writer,
            path,
            SpendCreationXp,
            budget="ab_awareness",
            amount=5,
            target="ab_awareness",
        ),
        send(
            writer,
            path,
            SpendCreationXp,
            budget="stage_childhood",
            amount=5,
            target="ab_elsewhere",
        ),
        send(
            writer,
            path,
            SpendCreationXp,
            budget="stage_childhood",
            amount=5,
            target="stage_childhood",
        ),
        send(
            writer,
            path,
            SpendCreationXp,
            budget="stage_childhood",
            amount=5,
            detail="Bears",
            target="ab_awareness",
        ),
        # Which language it is says whether it is the native one.
        send(
            writer,
            path,
            SpendCreationXp,
            budget="stage_native_language",
            amount=75,
            **language,
        ),
        send(
            writer,
            path,
            SpendCreationXp,
            budget="stage_childhood",
            amount=5,
            **language,
        ),
        send(
            writer,
            path,
            SpendCreationXp,
            budget="stage_childhood",
            amount=5,
            note=" loose ",
            target="ab_awareness",
        ),
        send(
            writer,
            path,
            SpendCreationXp,
            budget="stage_childhood",
            amount=5,
            specialty=" loose ",
            target="ab_awareness",
        ),
        send(
            writer,
            path,
            SpendCreationXp,
            budget="stage_native_language",
            amount=75,
            detail=" latin",
            **language,
        ),
        send(
            writer,
            path,
            SpendCreationXp,
            budget="stage_native_language",
            amount=75,
            detail="LATIN",
            **language,
        ),
        send(writer, path, RefundCreationXp, line=0),
        send(writer, path, RefundCreationXp, line=-1),
    ):
        assert isinstance(result, Refused) and result.reason == "invalid"
        assert "elsewhere" not in result.words
        assert everything(path) == before

    bought = send(
        writer,
        path,
        SpendCreationXp,
        budget="stage_childhood",
        amount=30,
        note="Watching the road",
        target="ab_awareness",
    )
    assert isinstance(bought, Applied) and marks(bought) == UNSPENT
    now, _ = held(path)
    assert now.abilities == (replace(given, xp=35),)
    assert now.creation_ledger == (
        CreationSpend(
            budget="stage_childhood",
            target="ab_awareness",
            amount=30,
            note="Watching the road",
        ),
    )
    assert isinstance(send(writer, path, RefundCreationXp, line=0), Applied)
    now, _ = held(path)
    assert (now.abilities, now.creation_ledger) == ((given,), ())
    with SagaReader.open(path) as saga:
        assert [entry.words for entry in saga.diary()][-2:] == [
            "30 experience points were spent on Awareness from Early Childhood "
            "for Darius.",
            "30 experience points spent on Awareness went back to Early Childhood "
            "for Darius.",
        ]

    # What a storyguide has taken away since isn't taken twice, and a
    # specialty stays with no experience left.
    lowered = replace(given, xp=20, specialty="Alertness")
    trained = AbilityXp(id="ab_swim", xp=5, specialty="Rivers")
    send(
        writer,
        path,
        SpendCreationXp,
        budget="stage_childhood",
        amount=30,
        target="ab_awareness",
    )
    send(
        writer,
        path,
        SpendCreationXp,
        budget="stage_childhood",
        amount=5,
        target="ab_swim",
    )
    edit(writer, path, abilities=(lowered, trained))
    for _ in range(2):
        assert isinstance(send(writer, path, RefundCreationXp, line=0), Applied)
    assert held(path)[0].abilities == (replace(lowered, xp=5), replace(trained, xp=0))

    edit(writer, path, stamina=1)
    assert isinstance(send(writer, path, FinishCreation), Applied)
    before = everything(path)
    for result in (
        send(
            writer,
            path,
            SpendCreationXp,
            budget="stage_childhood",
            amount=5,
            target="ab_awareness",
        ),
        send(writer, path, RefundCreationXp, line=0),
    ):
        assert isinstance(result, Refused) and result.reason == "invalid"
        assert everything(path) == before


NATIVE, CHILDHOOD, LATER, APPRENTICE = XP


@pytest.mark.parametrize(
    ("spent", "marked", "words"),
    [
        ((CHILDHOOD, "ab_living_language", "Greek"), None, ""),
        ((CHILDHOOD, "ab_area_lore", "Provence"), None, ""),
        # Living in the country they were born in, they go on learning it.
        ((LATER, "ab_living_language", "Occitan"), None, ""),
        ((CHILDHOOD, "ab_magic_theory", ""), 1, "can't be spent on Magic Theory."),
        ((LATER, "ab_magic_theory", ""), 2, "needs a Virtue to be spent on Magic"),
        ((NATIVE, "ab_awareness", ""), 0, "can't be spent on Awareness."),
        ((NATIVE, "ab_living_language", "Greek"), 0, "goes into one Ability"),
        ((CHILDHOOD, "ab_living_language", "Occitan"), 1, "is for Living Language"),
        ((CHILDHOOD, "ab_living_language", "occitan"), 1, "is for Living Language"),
        ((NATIVE, "ab_living_language", "occitan"), None, ""),
        # They were given Latin, which opens no other dead language.
        ((LATER, "ab_dead_language", "latin"), None, ""),
        ((LATER, "ab_dead_language", "Greek"), 2, "needs a Virtue to be spent on"),
    ],
    ids=[
        *("another language", "listed", "native language later", "not listed"),
        *("not opened", "not a language", "two native ones", "native in childhood"),
        *("native in another case", "one language in two cases"),
        *("the kind they were given", "a kind they weren't given"),
    ],
)
def test_experience_spent_where_the_book_doesnt_allow_is_saved_and_marked(
    path: Path,
    writer: SingleWriter,
    strict: bool,
    spent: tuple[str, str, str],
    marked: int | None,
    words: str,
):
    send(writer, path, BuyCharacteristic, characteristic="stamina", score=1)
    edit(writer, path, abilities=LEAST[2:])
    native = {"target": "ab_living_language", "detail": "Occitan"}
    assert isinstance(
        send(writer, path, SpendCreationXp, budget=NATIVE, amount=60, **native), Applied
    )
    budget, target, detail = spent
    result = send(
        writer,
        path,
        SpendCreationXp,
        budget=budget,
        amount=15,
        target=target,
        detail=detail,
    )
    assert isinstance(result, Applied)
    assert marks(result) == ["✘" if at == marked else "✔" for at in range(4)]
    if marked is not None:
        assert result.checks[marked].words.count(words) == 1
        assert result.checks[marked].citation.page == (49 if marked == 2 else 48)
    now, _ = held(path)
    assert len(now.creation_ledger) == 2
    # One language is one Ability, however each spend spells it.
    kinds = [(a.id, a.detail.casefold()) for a in now.abilities]
    assert len(kinds) == len(set(kinds))
    finished = send(writer, path, FinishCreation)
    assert isinstance(finished, Refused if strict and marked is not None else Applied)


@pytest.fixture
def stages(tmp_path: Path) -> Catalog:
    """The shipped catalog, with a homebrew budget and entries that change
    what creation gives."""
    changes: dict[str, list[dict[str, object]]] = {
        "vf_rich": [{"total": "creation_yearly_xp", "target": LATER, "amount": 5}],
        "vf_taught": [{"total": "creation_xp", "target": LATER, "amount": 60}],
        "vf_gifted": [{"total": "creation_ability_cap", "amount": 2}],
        "vf_able": [{"total": "ability", "amount": 1}],
    }
    entries = [
        {"id": "stage_ours", "kind": "creation_stage", "name": "Ours"} | {"xp": 20},
        {"id": "ab_ours", "kind": "ability", "name": "Our Craft"}
        | {"type": "general", "needs_experience": False},
        *(
            {"id": key, "name": key, "kind": "virtue", "size": "minor"}
            | {"category": "general", "modifiers": modifiers}
            for key, modifiers in changes.items()
        ),
    ]
    folder = tmp_path / "stages"
    return made_up_pack(folder, *entries, base=load_definitive_edition())


def stands(catalog: Catalog, saga: SagaInfo = INFO, **changed: Any) -> dict[str, Check]:
    """How each step stands for Darius with these changes, by its name."""
    context = RuleContext(
        saga=saga, character=replace(MAKING, **changed), place=NO_AURA, catalog=catalog
    )
    checks = FinishSteps(checks=CHARACTER_CHECKS).check(context)
    return {check.step: check for check in checks}


def test_each_later_year_gives_experience_that_entries_change(stages: Catalog):
    """DE p. 49: 15 for each year after the fifth, worked out from their age,
    so what was spent is over once they are younger."""

    def later(born: int | None, *held_ids: str, spent: int = 0) -> Check:
        ledger = CreationSpend(budget=LATER, target="ab_swim", amount=spent or 1)
        return stands(
            stages,
            year_of_birth=born,
            virtues_and_flaws=tuple(TakenEntry(id=key) for key in held_ids),
            creation_ledger=(ledger,) if spent else (),
            abilities=(AbilityXp(id="ab_swim", xp=spent),) if spent else (),
        )["Later Life"]

    def left(check: Check) -> int:
        assert check.budget is not None
        return check.budget.total

    assert [left(later(1220 - age)) for age in (0, 5, 6, 25)] == [0, 0, 15, 300]
    changed = later(1195, "vf_rich", "vf_taught")
    assert changed.budget is not None
    assert [(line.source_id, line.amount) for line in changed.budget.lines] == [
        *((LATER, 300), ("vf_rich", 100), ("vf_taught", 60))
    ]
    assert (later(1195, spent=300).mark, later(1196, spent=300).mark) == ("✔", "✘")
    assert later(1195, "vf_taught", spent=360).mark == "✔"
    unknown = later(None)
    assert (unknown.mark, left(unknown)) == ("☞", 0)
    assert unknown.words.endswith(
        "Their year of birth gives it. No experience points to spend."
    )
    assert later(1220).words == "No experience points to spend."
    # With no age there is no such budget for an entry to add to.
    assert later(None, "vf_taught").words == unknown.words
    assert later(None, spent=15).mark == "✘"


@pytest.mark.parametrize("change", ["younger", "entry given up"])
def test_experience_spent_is_over_once_what_paid_for_it_has_gone(
    path: Path, strict: bool, stages: Catalog, change: str
):
    writer = SingleWriter(path, dice=SeededDice(1220), catalog=stages)
    writer.admit("ana", "player")
    try:
        edit(writer, path, virtues_and_flaws=(TakenEntry(id="vf_taught"),))
        send(writer, path, BuyCharacteristic, characteristic="stamina", score=1)
        # Of 285, in Abilities none of which is too high.
        for target, amount in (("ab_swim", 100), ("ab_stealth", 90), ("ab_guile", 95)):
            paid = send(
                writer,
                path,
                SpendCreationXp,
                budget=LATER,
                amount=amount,
                target=target,
            )
        assert marks(paid) == ["✔", *UNSPENT]
        if change == "younger":
            edit(writer, path, year_of_birth=1201)
        else:
            edit(writer, path, virtues_and_flaws=())
        before = everything(path)
        result = send(writer, path, FinishCreation)
        assert isinstance(result, Refused if strict else Applied)
        later = next(c for c in result.checks if c.step == "Later Life")
        assert later.mark == "✘" and later.budget is not None
        assert later.budget.total == (-15 if change == "younger" else -60)
        assert (everything(path) == before) == strict
    finally:
        writer.close()


@pytest.mark.parametrize(
    ("age", "most"),
    [(5, 5), (29, 5), (30, 6), (35, 6), (36, 7), (40, 7), (41, 8), (45, 8), (46, 9)]
    + [(120, 9)],
)
def test_an_ability_starts_no_higher_than_their_age_allows(
    stages: Catalog, age: int, most: int
):
    """The table of DE p. 48, against the score bought. What a Virtue adds to
    the Ability isn't counted; what one adds to the limit is."""

    def highest(score: int, *held_ids: str) -> Check:
        return stands(
            stages,
            year_of_birth=1220 - age,
            virtues_and_flaws=tuple(TakenEntry(id=key) for key in held_ids),
            abilities=(AbilityXp(id="ab_swim", xp=5 * score * (score + 1) // 2),),
        )["Highest Ability"]

    allowed = highest(most)
    assert (allowed.mark, allowed.citation.page) == ("✔", 48)
    for too_high in (highest(most + 1), highest(most + 1, "vf_able")):
        words = f"An Ability may be at most {most}: Swim {most + 1}."
        assert (too_high.mark, too_high.words) == ("✘", words)
    assert highest(most, "vf_able").mark == "✔"
    raised = highest(most + 2, "vf_gifted")
    assert raised.mark == "✔" and raised.limit is not None
    assert [line.amount for line in raised.limit.lines] == [most, 2]


def test_no_limit_is_told_for_an_age_the_table_leaves_out(tmp_path: Path):
    """Their age is known, so nothing asks for it."""
    table = {
        "id": "table_ours",
        "kind": "table",
        "name": "Ours",
        "measures": "creation_ability_cap",
        "columns": {"cap": "number"},
        "rows": [{"min": 30, "values": {"cap": 6}}],
    }
    ours = made_up_pack(tmp_path, table)
    assert "Highest Ability" not in stands(ours, year_of_birth=1200)
    assert stands(ours, year_of_birth=None)["Highest Ability"].mark == "☞"


def test_only_a_character_over_35_owes_aging_rolls(stages: Catalog):
    """DE p. 43 says over 35, and p. 52 "from the age of 35"."""
    assert "Aging" not in stands(stages, year_of_birth=1185)
    assert "Aging" not in stands(stages, year_of_birth=None)
    for born, owed in ((1184, 1), (1170, 15)):
        check = stands(stages, year_of_birth=born)["Aging"]
        (line,) = check.pending
        assert (check.mark, line.amount, line.citation.page) == ("☞", owed, 43)
    assert stands(stages, year_of_birth=None)["Highest Ability"].mark == "☞"


def test_a_packs_budget_is_spent_like_the_books_and_told_of_once_it_is_gone(
    path: Path, strict: bool, stages: Catalog
):
    writer = SingleWriter(path, dice=SeededDice(1220), catalog=stages)
    writer.admit("ana", "player")
    try:
        within = send(
            writer,
            path,
            SpendCreationXp,
            budget="stage_ours",
            amount=20,
            target="ab_ours",
        )
        assert isinstance(within, Applied) and marks(within) == ["✔", *UNSPENT]
        over = send(
            writer,
            path,
            SpendCreationXp,
            budget="stage_ours",
            amount=1,
            target="ab_awareness",
        )
        assert marks(over) == [*UNSPENT[:3], "✘", "✔"]
        send(
            writer, path, SpendCreationXp, budget=CHILDHOOD, amount=15, target="ab_ours"
        )
        send(writer, path, BuyCharacteristic, characteristic="stamina", score=1)
        assert isinstance(
            send(writer, path, FinishCreation), Refused if strict else Applied
        )
    finally:
        writer.close()
    now = replace(held(path)[0], play_state="In Creation")
    gone = stands(
        load_definitive_edition(),
        abilities=now.abilities,
        creation_ledger=now.creation_ledger,
    )
    assert "Ours" not in gone
    assert gone["Experience by hand"].words == (
        "The catalog has no entry for the step that gave 21 experience points."
    )
    assert gone["Early Childhood"].mark == "☞"
    # Its id could be anything, so nothing sent repeats it.
    assert "ab_ours" not in repr([(c.words, c.budget) for c in gone.values()])


def xp_of(score: int, step: int) -> int:
    """What a score has cost, by the tables of DE pp. 42-43."""
    return step * score * (score + 1) // 2


@pytest.fixture
def spells(tmp_path: Path) -> Catalog:
    """The shipped catalog, with spells of Perdo Corpus and what adds to a
    score whenever it is used."""
    adds: dict[str, dict[str, object]] = {
        "vf_theory": {"total": "ability", "target": "ab_magic_theory", "amount": 2},
        "vf_perdo": {"total": "art", "target": "perdo", "amount": 3},
        "vf_rego": {"total": "art", "target": "rego", "amount": 3},
        "vf_levels": {"total": "creation_xp", "target": SPELLS, "amount": 30},
    }
    entries = [
        *(
            {"id": key, "name": key, "kind": "virtue", "size": "minor"}
            | {"category": "hermetic", "modifiers": [modifier]}
            for key, modifier in adds.items()
        ),
        *(
            {"id": key, "name": key, "kind": "spell", "technique": "perdo"}
            | {"form": "corpus", "level": level, "requisites": requisites}
            for key, level, requisites in (
                ("spell_limit", 26, []),
                ("spell_over", 27, []),
                ("spell_twice", 60, ["rego"]),
            )
        ),
        {"id": "vf_taught", "name": "Taught", "kind": "virtue"}
        | {"size": "major", "category": "general"}
        | {"facts": [{"name": "opens", "target": SPELLS}]},
    ]
    folder = tmp_path / "spells"
    return made_up_pack(folder, *entries, base=load_definitive_edition())


#: The magus of DE p. 50 at the end of his apprenticeship: "+11 to his
#: Technique and Form", for Intelligence 3, Magic Theory 4 with a specialty in
#: inventing spells, and the 3 everyone has.
APPRENTICED = replace(
    MAKING,
    type="magus",
    intelligence=3,
    arts=(ArtXp(art="perdo", xp=xp_of(10, 1)), ArtXp(art="corpus", xp=xp_of(2, 1))),
    abilities=(AbilityXp(id="ab_magic_theory", xp=50, specialty="Inventing Spells"),),
)


def test_the_highest_starting_spell_counts_every_score_as_it_is_used(spells: Catalog):
    stage, spell, both = (
        spells.get(key) for key in (SPELLS, "spell_limit", "spell_twice")
    )
    assert isinstance(stage, CreationStage)
    assert isinstance(spell, Spell) and isinstance(both, Spell)

    def limit(of: Spell, *held_ids: str, **changed: Any) -> Breakdown:
        virtues = tuple(TakenEntry(id=key) for key in held_ids)
        who = replace(APPRENTICED, virtues_and_flaws=virtues, **changed)
        context = RuleContext(saga=INFO, character=who, place=NO_AURA, catalog=spells)
        return starting_spell_limit(context, stage, of)

    # His Puissant Perdo makes 13 of 10, and his Puissant Magic Theory 6 of 4.
    lines = limit(spell, "vf_perdo", "vf_theory").lines
    assert [(line.label, line.amount, line.citation.page) for line in lines] == [
        ("Perdo", 10, 44),
        ("vf_perdo", 3, 9),
        ("Corpus", 2, 44),
        ("Intelligence", 3, 44),
        ("Magic Theory", 4, 44),
        ("Specialty: Inventing Spells", 1, 50),
        ("vf_theory", 2, 9),
        ("Starting spells", 3, 44),
    ]
    assert limit(spell).total == 2 + 10 + 11
    # A requisite counts when it is lower, with what adds to it (DE p. 105).
    rego = (*APPRENTICED.arts, ArtXp(art="rego", xp=xp_of(8, 1)))
    assert limit(both).total == 2 + 0 + 11
    assert limit(both, arts=rego).total == 2 + 8 + 11
    assert limit(both, "vf_rego", arts=rego).total == 2 + 10 + 11
    untrained = limit(spell, abilities=())
    assert untrained.total == 2 + 10 + 6
    # What adds to an Ability gives no score in one never learnt.
    assert limit(spell, "vf_theory", abilities=()).total == untrained.total


@pytest.fixture
def caster(path: Path, spells: Catalog) -> Iterator[SingleWriter]:
    single = SingleWriter(path, dice=SeededDice(1220), catalog=spells)
    single.admit("ana", "player")
    yield single
    single.close()


def step_of(result: Result, name: str) -> Check | None:
    assert isinstance(result, Applied | Refused)
    return next((check for check in result.checks if check.step == name), None)


def apprenticed(writer: SingleWriter, path: Path, *held_ids: str) -> None:
    """Make Darius the magus of DE p. 50, who holds these too."""
    edit(
        writer,
        path,
        type="magus",
        intelligence=3,
        arts=APPRENTICED.arts,
        abilities=APPRENTICED.abilities,
        virtues_and_flaws=tuple(TakenEntry(id=key) for key in held_ids),
    )


def test_only_a_magus_or_whoever_it_is_opened_to_takes_starting_spells(
    path: Path, caster: SingleWriter
):
    """Refused whatever the saga's switch says."""

    def refused(result: Result) -> None:
        assert isinstance(result, Refused) and result.reason == "invalid"
        assert "elsewhere" not in result.words
        assert everything(path) == before

    before = everything(path)
    refused(send(caster, path, TakeStartingSpell, spell="spell_limit", budget=SPELLS))
    opened = (TakenEntry(id="vf_taught"),)
    edit(caster, path, type="companion", virtues_and_flaws=opened)
    assert isinstance(
        send(caster, path, TakeStartingSpell, spell="spell_limit", budget=SPELLS),
        Applied,
    )
    # What was taken before the step was closed to them can still go back.
    edit(caster, path, virtues_and_flaws=())
    (closed,) = (c for c in checks_of(caster, path) if c.step == "Starting Spells")
    assert closed.mark == "✘" and "opens this step" in closed.words
    assert isinstance(send(caster, path, RefundCreationXp, line=0), Applied)
    assert held(path)[0].spells == ()
    assert "Starting Spells" not in {c.step for c in checks_of(caster, path)}

    apprenticed(caster, path, "vf_perdo")
    assert isinstance(
        send(caster, path, TakeStartingSpell, spell="spell_limit", budget=SPELLS),
        Applied,
    )
    before = everything(path)
    refused(send(caster, path, TakeStartingSpell, spell="spell_limit", budget=SPELLS))
    refused(
        send(caster, path, TakeStartingSpell, spell="spell_elsewhere", budget=SPELLS)
    )
    refused(send(caster, path, TakeStartingSpell, spell="ab_swim", budget=SPELLS))
    refused(
        send(
            caster,
            path,
            TakeStartingSpell,
            spell="spell_over",
            budget="stage_elsewhere",
        )
    )
    refused(send(caster, path, TakeStartingSpell, spell="spell_over", budget=CHILDHOOD))
    refused(
        send(
            caster,
            path,
            SpendCreationXp,
            budget=SPELLS,
            amount=5,
            target="ab_awareness",
        )
    )


def test_a_starting_spell_over_its_limit_or_its_budget_is_saved_and_marked(
    path: Path, strict: bool, caster: SingleWriter
):
    apprenticed(caster, path, "vf_perdo")
    within = send(caster, path, TakeStartingSpell, spell="spell_limit", budget=SPELLS)
    budget = step_of(within, "Starting Spells")
    assert budget and (budget.mark, budget.citation.page) == ("✔", 49)
    assert budget.words == "94 spell levels left to spend."
    assert step_of(within, "spell_limit") is None
    now, _ = held(path)
    assert now.spells == (TakenEntry(id="spell_limit"),)
    paid = CreationSpend(budget=SPELLS, buys="spells", target="spell_limit", amount=26)
    assert now.creation_ledger == (paid,)

    over = step_of(
        send(caster, path, TakeStartingSpell, spell="spell_over", budget=SPELLS),
        "spell_over",
    )
    assert over and over.limit and (over.mark, over.limit.total) == ("✘", 26)
    assert over.words == "It is level 27, and the highest they may start with is 26."
    assert isinstance(
        send(caster, path, FinishCreation), Refused if strict else Applied
    )
    edit(caster, path, play_state="In Creation")
    assert isinstance(send(caster, path, RefundCreationXp, line=1), Applied)
    with SagaReader.open(path) as saga:
        words = {entry.words for entry in saga.diary()}
    assert words >= {
        "spell_over, level 27, was taken from Starting Spells for Darius.",
        "27 spell levels spent on spell_over went back to Starting Spells for Darius.",
    }

    # What raised the limit goes, and the spell stays, marked.
    edit(caster, path, virtues_and_flaws=())
    lowered = {check.step: check.mark for check in checks_of(caster, path)}
    assert lowered["spell_limit"] == "✘"
    assert held(path)[0].spells == (TakenEntry(id="spell_limit"),)

    # An entry gives 30 levels more, which 26, 27, 60 and 20 need.
    for spell in ("spell_over", "spell_twice", "spell_pilum_of_fire"):
        most = send(caster, path, TakeStartingSpell, spell=spell, budget=SPELLS)
    budget = step_of(most, "Starting Spells")
    assert budget and budget.words == "13 spell levels too many spent."
    edit(caster, path, virtues_and_flaws=(TakenEntry(id="vf_levels"),))
    (budget,) = (c for c in checks_of(caster, path) if c.step == "Starting Spells")
    assert (budget.mark, budget.words) == ("✔", "17 spell levels left to spend.")


def test_lab_seasons_and_yearly_points_are_refused_to_whoever_has_none(
    path: Path, caster: SingleWriter
):
    """Refused whatever the saga's switch says, as is a spend that doesn't say
    its year or says one its budget has no use for."""

    def refused(result: Result) -> None:
        assert isinstance(result, Refused) and result.reason == "invalid"
        assert "elsewhere" not in result.words
        assert everything(path) == before

    before = everything(path)
    refused(
        send(caster, path, DeclareLabSeasons, age=26, seasons=1, budget=AFTER)
    )  # No magus yet.
    refused(
        send(
            caster, path, SpendCreationXp, budget=AFTER, amount=5, target="creo", age=26
        )
    )
    apprenticed(caster, path, "vf_perdo")
    edit(caster, path, year_of_birth=1190, apprenticed_at=10)
    before = everything(path)
    for seasons in (-1, 5, False):
        refused(
            send(caster, path, DeclareLabSeasons, age=26, seasons=seasons, budget=AFTER)
        )
    refused(send(caster, path, DeclareLabSeasons, age=-1, seasons=1, budget=AFTER))
    refused(
        send(
            caster, path, DeclareLabSeasons, age=26, seasons=1, budget="stage_elsewhere"
        )
    )
    refused(send(caster, path, DeclareLabSeasons, age=26, seasons=1, budget=APPRENTICE))
    # Every spend says its year, and only from a budget given by the year.
    refused(send(caster, path, SpendCreationXp, budget=AFTER, amount=5, target="creo"))
    refused(send(caster, path, TakeStartingSpell, spell="spell_limit", budget=AFTER))
    refused(
        send(
            caster,
            path,
            SpendCreationXp,
            budget=APPRENTICE,
            amount=5,
            target="creo",
            age=26,
        )
    )
    refused(
        send(
            caster, path, TakeStartingSpell, spell="spell_limit", budget=SPELLS, age=26
        )
    )


def test_the_year_asked_about_is_the_one_spent(path: Path, caster: SingleWriter):
    """A budget that gives each year's points apart asks which year."""
    apprenticed(caster, path, "vf_perdo")
    edit(caster, path, year_of_birth=1190, apprenticed_at=10)
    with SagaReader.open(path) as saga:
        request = spend_creation_xp(saga, DESKTOP, "ch", load_definitive_edition())
    assert request is not None
    asked = request.asked({"budget": AFTER, "ability": "ab_swim"})
    answers = {question.key: question.now for question in asked.questions}
    assert answers[f"age:{AFTER}"] == 26
    command = request.command(answers)
    assert isinstance(command, SpendCreationXp) and command.age == 26
    # One point is one point, in what is asked before taking it back.
    spent = send(
        caster, path, SpendCreationXp, budget=AFTER, amount=1, target="ab_swim", age=26
    )
    assert isinstance(spent, Applied), spent
    character, read = held(path)
    line = len(character.creation_ledger) - 1
    catalog = load_definitive_edition()
    switch = SwitchRule(actor=Desk(), key="lump_sum_years", on=True)
    with SagaReader.open(path) as saga:
        back = refund_creation_xp(
            saga, DESKTOP, "ch", line, read.versions["ch"], catalog
        )
    assert back is not None
    assert back.asked().says == "Take back the 1 point spent on Swim at age 26?"
    # The ledger says which year paid, which is all that parts two such lines.
    with SagaReader.open(path) as saga:
        sheet = character_sheet(saga, DESKTOP, "ch", catalog)
    assert sheet is not None and sheet.creation is not None
    assert sheet.creation.ledger[-1].source.endswith(", age 26")
    # A saga that lumps the years together asks for none.
    assert isinstance(caster.submit(switch).result(10), Applied)
    with SagaReader.open(path) as saga:
        request = spend_creation_xp(saga, DESKTOP, "ch", catalog)
    assert request is not None
    asked = request.asked({"budget": AFTER, "ability": "ab_swim"})
    assert f"age:{AFTER}" not in {question.key for question in asked.questions}


def test_each_year_after_apprenticeship_has_points_of_its_own(
    path: Path, strict: bool, caster: SingleWriter
):
    """DE pp. 50-51: 30 points a year, 10 fewer for each season of lab work.
    Darius was apprenticed at 10, so his first year on his own is his 26th."""

    def year(result: Result, age: int) -> tuple[Mark, int] | None:
        check = step_of(result, f"After Apprenticeship: age {age}")
        if check is None:
            return None
        assert check.budget
        return check.mark, check.budget.total

    apprenticed(caster, path, "vf_perdo")
    edit(caster, path, year_of_birth=1190, apprenticed_at=10)
    spent = send(
        caster, path, SpendCreationXp, budget=AFTER, amount=4, target="creo", age=26
    )
    assert year(spent, 26) == ("✔", 26)
    spent = send(
        caster, path, TakeStartingSpell, spell="spell_limit", budget=AFTER, age=26
    )
    assert year(spent, 26) == ("✔", 0)
    assert step_of(spent, "spell_limit") is None
    # What a later year will give doesn't cover this one.
    spent = send(
        caster, path, SpendCreationXp, budget=AFTER, amount=1, target="ab_swim", age=26
    )
    assert year(spent, 26) == ("✘", -1)
    whole = step_of(spent, "After Apprenticeship")
    assert whole and whole.budget
    assert (whole.mark, whole.citation.page) == ("☞", 50)
    assert whole.budget.total == 5 * 30 - 31
    send(caster, path, RefundCreationXp, line=2)

    for seasons, left in ((1, 20), (2, 10), (3, 0), (4, 0), (2, 10)):
        declared = send(
            caster, path, DeclareLabSeasons, age=27, seasons=seasons, budget=AFTER
        )
        assert year(declared, 27) == ("✔", left)
    assert held(path)[0].creation_ledger[2:] == (
        LabSeasons(budget=AFTER, age=27, seasons=2),
    )
    spent = send(
        caster, path, SpendCreationXp, budget=AFTER, amount=10, target="ab_swim", age=27
    )
    assert year(spent, 27) == ("✔", 0)
    declared = send(caster, path, DeclareLabSeasons, age=27, seasons=3, budget=AFTER)
    assert year(declared, 27) == ("✘", -10)
    # A spell is limited as before.
    over = step_of(
        send(caster, path, TakeStartingSpell, spell="spell_over", budget=AFTER, age=28),
        "spell_over",
    )
    assert over and over.mark == "✘"
    assert isinstance(send(caster, path, RefundCreationXp, line=4), Applied)
    # A year they haven't had gives nothing.
    early = send(
        caster, path, SpendCreationXp, budget=AFTER, amount=1, target="ab_swim", age=25
    )
    assert year(early, 25) == ("✘", -1)
    send(caster, path, RefundCreationXp, line=4)

    checks = {check.step: check for check in checks_of(caster, path)}
    others = checks["After Apprenticeship: other years"]
    assert others.budget and others.budget.total == 30
    assert others.words == (
        "3 years from age 26 to 30 with nothing spent or declared: 30 points in each. "
        "What a year leaves goes into the next."
    )
    year_27 = checks["After Apprenticeship: age 27"]
    assert year_27.budget
    assert [(line.amount, line.citation.page) for line in year_27.budget.lines] == [
        *((30, 50), (-30, 51), (-10, 50))
    ]
    assert year_27.mark == "✘"
    assert isinstance(
        send(caster, path, FinishCreation), Refused if strict else Applied
    )
    edit(caster, path, play_state="In Creation")
    send(caster, path, DeclareLabSeasons, age=27, seasons=0, budget=AFTER)
    assert len(held(path)[0].creation_ledger) == 3
    with SagaReader.open(path) as saga:
        words = [entry.words for entry in saga.diary()]
    assert "3 lab seasons were declared for Darius at age 27." in words
    assert words[-1] == "No lab seasons were declared for Darius at age 27."


def paid_later(age: int, target: str, amount: int) -> CreationSpend:
    buys = "spells" if target.startswith("spell") else "arts"
    return CreationSpend(budget=AFTER, buys=buys, target=target, amount=amount, age=age)


def later_steps(
    catalog: Catalog, *ledger: CreationSpend | LabSeasons, **changed: Any
) -> dict[str, Check]:
    """Every check on Darius, who was apprenticed at 10 and is 33 now, so his
    years on his own are those he reached 26 to 33 in."""
    arts = tuple(ArtXp(art=art, xp=xp_of(25, 1)) for art in ("perdo", "corpus", "rego"))
    who = {"type": "magus", "year_of_birth": 1187, "apprenticed_at": 10}
    who |= {"intelligence": 3, "abilities": APPRENTICED.abilities, "arts": arts}
    who |= {"spells": (TakenEntry(id="spell_twice"),), "creation_ledger": ledger}
    return stands(catalog, **who | changed)


def test_what_a_year_leaves_goes_into_the_next(spells: Catalog):
    """DE pp. 50-51."""
    once = replace(
        spells.entries["vf_taught"],
        id="vf_once",
        name="vf_once",
        facts=(),
        modifiers=(Modifier(total="creation_xp", target=AFTER, amount=30),),
    )
    catalog = replace(spells, entries={**spells.entries, once.id: once})
    after = "After Apprenticeship"

    def steps(*ledger: CreationSpend | LabSeasons, **changed: Any) -> dict[str, Check]:
        return later_steps(catalog, *ledger, **changed)

    def lines(check: Check) -> list[int]:
        assert check.budget
        return [line.amount for line in check.budget.lines]

    # Two years or more pay for a spell of level 60, which one can't.
    spell = paid_later(28, "spell_twice", 60)
    found = steps(spell)
    assert lines(found[f"{after}: age 28"]) == [60, 30, -60]
    assert found[f"{after}: age 28"].mark == "✔"
    assert "spell_twice" not in found
    assert steps(replace(spell, age=26))[f"{after}: age 26"].mark == "✘"
    # Lab work takes no more than its own year gives, and nothing saved.
    worked = LabSeasons(budget=AFTER, age=27, seasons=4)
    found = steps(paid_later(26, "perdo", 10), worked, spell)
    assert lines(found[f"{after}: age 26"]) == [30, -10]
    assert found[f"{after}: age 26"].words == (
        "20 points left, which go into the next year."
    )
    assert lines(found[f"{after}: age 27"]) == [20, 30, -30]
    assert lines(found[f"{after}: age 28"]) == [20, 30, -60]
    assert found[f"{after}: age 28"].mark == "✘"
    found = steps(spell, paid_later(26, "perdo", 40), paid_later(33, "perdo", 1))
    # What one year is over by comes off the next.
    assert lines(found[f"{after}: age 26"]) == [30, -40]
    assert lines(found[f"{after}: age 28"]) == [20, 30, -60]
    last, whole = found[f"{after}: age 33"], found[after]
    assert last.budget and whole.budget
    assert last.budget.total == whole.budget.total == 8 * 30 - 101
    assert (last.mark, last.words) == ("✔", "139 points left to spend.")
    # What the last year leaves is kept, and they are reminded of it.
    assert (whole.mark, whole.words) == (
        "☞",
        "139 points left to spend. Spend them all before you finish.",
    )
    every = [paid_later(age, "perdo", 30) for age in range(26, 34)]
    assert steps(*every)[after].mark == "✔"

    # What an entry adds once is in the first year, spent from or not.
    found = steps(
        paid_later(33, "perdo", 1), virtues_and_flaws=(TakenEntry(id="vf_once"),)
    )
    assert lines(found[f"{after}: age 26"]) == [30, 30]
    last, whole = found[f"{after}: age 33"], found[after]
    assert last.budget and whole.budget
    assert last.budget.total == whole.budget.total == 8 * 30 + 30 - 1


def test_a_spell_is_held_to_the_scores_they_had_when_it_was_learnt(spells: Catalog):
    """DE pp. 44, 50."""
    spell = paid_later(28, "spell_twice", 60)
    # A spell is held to the scores they had by its year, 25 in each here.
    later = [paid_later(29, art, 25) for art in ("perdo", "corpus")]
    name = "spell_twice"
    assert name not in later_steps(spells, spell, later[0])
    over = later_steps(spells, spell, *later)[name]
    assert over.mark == "✘" and over.limit and over.limit.total == 24 + 24 + 11
    assert "at age 28 is 59" in over.words
    assert name not in later_steps(
        spells, spell, *(replace(each, age=28) for each in later)
    )
    # One from the apprenticeship is held to the scores it ended with, whether
    # or not what came after says its year, and one from no year to them all.
    learnt = replace(spell, budget=SPELLS, age=None)
    assert name not in later_steps(spells, learnt)
    undated = [replace(each, age=None) for each in later]
    for after_it in (later, undated):
        over = later_steps(spells, learnt, *after_it)[name]
        assert over.mark == "✘" and over.limit and over.limit.total == 59
        assert over.words == (
            "It is level 60, and the highest they may start with before any later "
            "years is 59."
        )
    assert name not in later_steps(spells, replace(spell, age=None), *undated)
    # Magic Theory learnt later doesn't count either: 2 of its 4 here.
    theory = replace(later[0], buys="abilities", target="ab_magic_theory", amount=35)
    over = later_steps(spells, spell, theory)[name]
    assert over.limit and over.limit.total == 25 + 25 + 11 - 2
    # A saga that spends the years as one sum holds a spell from any of them to
    # the scores they end with, and still not one from the apprenticeship.
    as_one = switched(INFO, "lump_sum_years", on=True)
    assert name not in later_steps(spells, spell, *later, saga=as_one)
    assert name in later_steps(spells, learnt, *later, saga=as_one)


def test_a_saga_may_spend_the_years_after_apprenticeship_as_one_sum(
    path: Path, strict: bool, caster: SingleWriter
):
    """DE p. 51, where eight years of Darius's are "lumped together"."""
    after = "After Apprenticeship"

    def switch(on: bool) -> None:
        command = SwitchRule(actor=Desk(), key="lump_sum_years", on=on)
        assert isinstance(caster.submit(command).result(10), Applied)

    def found() -> dict[str, Check]:
        checks = {check.step: check for check in checks_of(caster, path)}
        return {k: v for k, v in checks.items() if k.startswith(after)}

    apprenticed(caster, path)
    edit(caster, path, year_of_birth=1190, apprenticed_at=10)
    before = everything(path)
    refused = send(caster, path, SpendCreationXp, budget=AFTER, amount=5, target="creo")
    assert isinstance(refused, Refused) and everything(path) == before
    refused = send(caster, path, TakeStartingSpell, spell="spell_limit", budget=AFTER)
    assert isinstance(refused, Refused) and everything(path) == before
    switch(True)
    taken = send(caster, path, TakeStartingSpell, spell="spell_limit", budget=AFTER)
    assert isinstance(taken, Applied)
    send(caster, path, RefundCreationXp, line=0)
    # Of 5 years at 30. Four seasons take 30 in one year, and 40 in four.
    for worked, left in (({27: 4}, 120), (dict.fromkeys(range(26, 30), 1), 110)):
        for age, seasons in worked.items():
            assert isinstance(
                send(
                    caster,
                    path,
                    DeclareLabSeasons,
                    age=age,
                    seasons=seasons,
                    budget=AFTER,
                ),
                Applied,
            )
        budget = found()[after].budget
        assert budget and budget.total == left
        for age in worked:
            send(caster, path, DeclareLabSeasons, age=age, seasons=0, budget=AFTER)
    assert isinstance(
        send(caster, path, DeclareLabSeasons, age=27, seasons=1, budget=AFTER), Applied
    )
    assert isinstance(
        send(caster, path, SpendCreationXp, budget=AFTER, amount=100, target="creo"),
        Applied,
    )
    assert isinstance(
        send(
            caster,
            path,
            SpendCreationXp,
            budget=AFTER,
            amount=40,
            target="rego",
            age=26,
        ),
        Applied,
    )
    checks = found()
    assert set(checks) == {after, f"{after}: vis"}
    assert checks[after].mark == "✔" and checks[after].budget
    assert checks[after].budget.total == 0
    # Lab work in a year they haven't had is still wrong.
    send(caster, path, DeclareLabSeasons, age=40, seasons=1, budget=AFTER)
    assert found()[f"{after}: age 40"].mark == "✘"
    send(caster, path, DeclareLabSeasons, age=40, seasons=0, budget=AFTER)
    # Switched off again, what has no year is told of, and so is what a year
    # didn't have yet.
    switch(False)
    checks = found()
    assert checks[f"{after}: no year"].mark == "✘"
    assert checks[f"{after}: age 26"].mark == "✘"
    switch(True)
    send(caster, path, SpendCreationXp, budget=AFTER, amount=1, target="creo")
    assert found()[after].mark == "✘"
    assert isinstance(
        send(caster, path, FinishCreation), Refused if strict else Applied
    )


def test_a_year_keeps_what_was_done_in_it_when_others_change(
    path: Path, caster: SingleWriter
):
    apprenticed(caster, path)
    edit(caster, path, year_of_birth=1190, apprenticed_at=10)
    send(caster, path, SpendCreationXp, budget=AFTER, amount=4, target="creo", age=26)
    for age in (27, 29):
        send(caster, path, DeclareLabSeasons, age=age, seasons=1, budget=AFTER)
    paid, *worked = held(path)[0].creation_ledger
    assert worked == [LabSeasons(budget=AFTER, age=at, seasons=1) for at in (27, 29)]
    # A line of lab work goes back like a spend.
    assert isinstance(send(caster, path, RefundCreationXp, line=1), Applied)
    assert held(path)[0].creation_ledger == (paid, worked[1])
    # What was spent stays when an edit moves the years, and is over.
    edit(caster, path, apprenticed_at=11)
    moved = {check.step: check for check in checks_of(caster, path)}
    assert moved["After Apprenticeship: age 26"].mark == "✘"
    assert held(path)[0].creation_ledger == (paid, worked[1])
    # However long ago a player says they were born, the answer is short.
    edit(caster, path, year_of_birth=-(10**30))
    assert len(checks_of(caster, path)) < 30


def test_a_magus_has_later_years_only_before_and_after_apprenticeship(spells: Catalog):
    """DE pp. 44, 49-51. Darius was apprenticed at 10, with 75 experience points
    for the five years since 5, and was on his own from 26 to 33."""

    def left(step: str, **changed: Any) -> int:
        check = stands(spells, **{"type": "magus", "apprenticed_at": 10} | changed)[
            step
        ]
        assert check.budget
        return check.budget.total

    born = {age: 1220 - age for age in (8, 25, 26, 33)}
    assert left("Later Life", year_of_birth=born[33]) == 75
    assert left("Later Life", year_of_birth=born[8]) == 45
    assert left("Later Life", year_of_birth=born[33], type="companion") == 28 * 15
    after = "After Apprenticeship"
    assert [left(after, year_of_birth=born[age]) for age in (25, 26, 33)] == [
        0,
        30,
        240,
    ]
    for unknown in ({"apprenticed_at": None}, {"year_of_birth": None}):
        steps = stands(spells, **{"type": "magus", "apprenticed_at": 10} | unknown)
        for step in ("Later Life", after):
            assert steps[step].mark == "☞" and "isn't known" in steps[step].words
            assert left(step, **unknown) == 0

    # What adds to Magic Theory counts, and its specialty is no use here.
    whole = replace(
        APPRENTICED,
        year_of_birth=born[33],
        apprenticed_at=10,
        virtues_and_flaws=(TakenEntry(id="vf_theory"),),
        creation_ledger=(LabSeasons(budget=AFTER, age=40, seasons=1),),
    )
    context = RuleContext(saga=INFO, character=whole, place=NO_AURA, catalog=spells)
    stage = spells.get(AFTER)
    assert isinstance(stage, CreationStage)
    vis = yearly_vis(context, stage)
    assert vis is not None
    assert [(line.amount, line.citation.page) for line in vis.lines] == [
        *((20, 51), (10, 9))
    ]
    checks = {
        check.step: check
        for check in FinishSteps(checks=CHARACTER_CHECKS).check(context)
    }
    assert checks[f"{after}: vis"].limit == vis
    # Lab work in a year they haven't had takes nothing from any, and is only
    # advice while their years aren't known.
    assert checks[f"{after}: age 40"].mark == "✘"
    unsure = {"type": "magus", "creation_ledger": whole.creation_ledger}
    steps = stands(spells, **unsure, apprenticed_at=None)
    assert steps[f"{after}: age 40"].mark == "☞"
    assert year_left(context, stage, 40).total == 0
    assert left(after, year_of_birth=born[33], creation_ledger=()) == 240
    with pytest.raises(ValueError, match="lab seasons"):
        replace(whole, creation_ledger=whole.creation_ledger * 2)
    # Points from no year are over, as no year gives them.
    paid = CreationSpend(budget=AFTER, buys="arts", target="creo", amount=4)
    late = {"year_of_birth": -(10**30), "creation_ledger": (paid,)}
    steps = stands(spells, **{"type": "magus", "apprenticed_at": 10} | late)
    assert steps[f"{after}: no year"].mark == "✘"
    assert "4 points too many spent." in steps[f"{after}: no year"].words
    # A step closed to them, or opened without the one before it, gives none.
    late["creation_ledger"] = (replace(paid, age=26),)
    more = Modifier(total="creation_xp", target=AFTER, amount=30)
    gives = replace(spells.entries["vf_taught"], facts=(), modifiers=(more,))
    opened = replace(
        spells.entries["vf_taught"],
        facts=(Fact(name="opens", target=AFTER),),
        id="vf_after",
        name="vf_after",
    )
    wider = replace(
        spells, entries={**spells.entries, opened.id: opened, gives.id: gives}
    )
    for held_now in ((), (TakenEntry(id=opened.id),), (TakenEntry(id=gives.id),)):
        steps = stands(wider, type="companion", virtues_and_flaws=held_now, **late)
        assert steps[f"{after}: age 26"].mark == "✘"
        assert f"{after}: vis" not in steps
        assert (budget := steps[after].budget) and budget.total == -4
        # Lab work in one is no less wrong while their ages aren't known.
        steps = stands(
            wider,
            type="companion",
            virtues_and_flaws=held_now,
            apprenticed_at=None,
            creation_ledger=(LabSeasons(budget=AFTER, age=26, seasons=1),),
        )
        assert steps[f"{after}: age 26"].mark == "✘"
    # The pack that had the step has gone.
    lost = (LabSeasons(budget="stage_ours", age=30, seasons=1),)
    by_hand = stands(spells, creation_ledger=lost)["Experience by hand"]
    assert by_hand.words == "The catalog has no entry for a step with lab seasons."


def test_a_spell_line_is_still_one_once_the_catalog_has_lost_what_it_names():
    shipped = load_definitive_edition()
    line = CreationSpend(budget=SPELLS, buys="spells", target="spell_ours", amount=20)

    # The spell has gone from the catalog and from them.
    gone = stands(shipped, type="magus", creation_ledger=(line,))
    assert "Experience by hand" not in gone
    assert gone["Spells by hand"].words == (
        "Paid for and not known: Something the catalog doesn't have."
    )

    # So has the step.
    gone = stands(
        shipped, type="magus", creation_ledger=(replace(line, budget="stage_ours"),)
    )
    assert "Experience by hand" not in gone
    assert gone["Spells by hand"].words.endswith("the step that gave 20 spell levels.")

    # The step has gone, and the spell hasn't.
    line = replace(line, budget="stage_ours", target="spell_pilum_of_fire")
    known = (TakenEntry(id="spell_pilum_of_fire"),)
    gone = stands(shipped, type="magus", spells=known, creation_ledger=(line,))
    assert "Experience by hand" not in gone
    assert (gone["Spells by hand"].mark, gone["Spells by hand"].words) == (
        "☞",
        "The catalog has no entry for the step that gave 20 spell levels.",
    )

    # They know a spell by an Art's name, or by an Ability's id, and what was
    # paid for is still the Art or the Ability.
    bought: tuple[tuple[str, dict[str, Any]], ...] = (
        ("creo", {"arts": (ArtXp(art="creo", xp=20),)}),
        ("ab_swim", {"abilities": (AbilityXp(id="ab_swim", xp=20),)}),
    )
    for target, has in bought:
        buys = "arts" if target == "creo" else "abilities"
        paid = CreationSpend(budget=APPRENTICE, buys=buys, target=target, amount=20)
        has |= {"spells": (TakenEntry(id=target),), "creation_ledger": (paid,)}
        steps = stands(shipped, type="magus", **has)
        assert "Experience by hand" not in steps
        assert steps["Spells by hand"].words.startswith("From no step: ")

    # The id is now something no step buys.
    line = replace(line, budget=SPELLS, target="vf_tough")
    known = (TakenEntry(id="vf_tough"),)
    gone = stands(shipped, type="magus", spells=known, creation_ledger=(line,))
    check = gone["Starting Spells"]
    assert check.mark == "☞" and "no entry for something" in check.words


def test_a_refund_takes_back_only_the_kind_of_thing_its_line_bought():
    """Whatever else has come to have the same id since."""
    has = replace(
        MAKING,
        arts=(ArtXp(art="creo", xp=10),),
        abilities=(AbilityXp(id="creo", xp=5), AbilityXp(id="spell_ours", xp=25)),
        spells=(TakenEntry(id="creo"), TakenEntry(id="spell_ours")),
    )
    line = CreationSpend(budget=APPRENTICE, target="creo", amount=5)
    assert line.buys == "abilities"  # As a line saved without one reads.
    spell = CreationSpend(budget=SPELLS, buys="spells", target="spell_ours", amount=20)
    now = replace(has, creation_ledger=(line,))
    assert refund_xp(now, 0) == replace(has, abilities=has.abilities[1:])
    now = replace(has, creation_ledger=(replace(line, buys="arts"),))
    assert refund_xp(now, 0) == replace(has, arts=(ArtXp(art="creo", xp=5),))
    now = replace(has, creation_ledger=(spell,))
    assert refund_xp(now, 0) == replace(has, spells=has.spells[:1])
    # And a spell's line never puts experience in an Ability.
    with pytest.raises(ValueError, match="spell"):
        spend_xp(has, spell)


#: The types of Ability each step's experience may buy with no Virtue that
#: opens another (DE pp. 48-49). Childhood and the native language have a list
#: of their own.
TYPES = {
    NATIVE: set[str](),
    CHILDHOOD: set[str](),
    LATER: {"general"},
    APPRENTICE: {"general", "academic", "arcane", "martial"},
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
    held_now = (TakenEntry(id="vf_opener"),) if opened else ()
    edit(writer, path, type="magus", house="house_plain", stamina=1, abilities=LEAST)
    edit(writer, path, virtues_and_flaws=held_now)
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
    assert broken == (set() if allowed else {names[stage]})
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
    for each in least:
        assert of({**least, each: 0})[0].mark == "○"
        assert of({**least, each: 4})[0].mark == "✘"
    # What adds to an Ability in use doesn't count towards either.
    able = {"virtues_and_flaws": (TakenEntry(id="vf_able"),)}
    assert of({**least, theory: 4}, **able)[0].mark == "✘"
    assert of({**least, theory: 0}, **able)[0].mark == "○"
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
        must, advice = of(whole, creation_ledger=(late,))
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
        edit(writer, path, type="magus", house="house_plain", stamina=1)
        least = "Apprenticeship: least Abilities"
        begun = replace(parma, xp=4, granted_xp=4)
        for mark, held_now in (("○", ()), ("✘", (begun,))):
            result = finished(mark, least, *held_now)
            assert isinstance(result, Refused if strict else Applied)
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
        assert (check.mark, check.words[:15]) == ("☞", "150 points left")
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


@pytest.mark.parametrize("score", PRICE)
def test_a_score_costs_what_the_table_says(
    path: Path, writer: SingleWriter, score: int
):
    assert (
        bought(
            send(writer, path, BuyCharacteristic, characteristic="stamina", score=score)
        )[1]
        == 7 - PRICE[score]
    )
    assert (
        bought(
            send(writer, path, BuyCharacteristic, characteristic="stamina", score=0)
        )[1]
        == 7
    )
    with SagaReader.open(path) as saga:
        said = [entry.words for entry in saga.diary() if "bought" in entry.words]
    # Nothing changed, nothing said.
    assert said == [
        f"Stamina {paid} was bought for Darius."
        for paid in ((f"{score:+d}", "0") if score else ())
    ]


def test_taking_away_an_entry_that_paid_for_a_score_leaves_it_over(
    pack: Catalog, path: Path, strict: bool
):
    writer = SingleWriter(path, dice=SeededDice(1220), catalog=pack)
    writer.admit("ana", "player")

    def hold(*entries: TakenEntry) -> None:
        now, read = held(path)
        edited = replace(now, virtues_and_flaws=entries)
        asked = Put(actor=Desk(), read=read, record=edited, words="Set.")
        assert isinstance(writer.submit(asked).result(10), Applied)

    try:
        hold(TakenEntry(id="vf_more"))
        send(writer, path, BuyCharacteristic, characteristic="stamina", score=3)
        assert bought(
            send(writer, path, BuyCharacteristic, characteristic="presence", score=2)
        ) == ("✔", 1)
        hold()
        before = everything(path)
        result = send(writer, path, FinishCreation)
        assert bought(result) == ("✘", -2)
        assert isinstance(result, Refused if strict else Applied)
        assert (everything(path) == before) == strict
    finally:
        writer.close()


@pytest.mark.parametrize(
    ("gone", "reason"),
    [(False, "stale"), (True, "not permitted")],
    ids=["changed", "deleted"],
)
def test_finishing_a_character_changed_or_deleted_since_does_nothing(
    path: Path, gone: bool, reason: str
):
    ran: list[str] = []
    effect = FinishEffect[RuleContext](
        step="The gift", run=lambda _, context: ran.append(context.character.id)
    )
    asked = FinishCreation(
        actor=Desk(),
        read=held(path)[1],
        character_id="ch",
        steps=FinishSteps(checks=(), effects=(effect,)),
    )
    with SagaStore.open(path) as saga, saga.write() as tx:
        if gone:
            tx.delete(Character, "ch")
        else:
            tx.put(replace(MAKING, concept="Bold"))
    before = everything(path)
    writer = SingleWriter(path, dice=SeededDice(1220))
    try:
        result = writer.submit(asked).result(10)
    finally:
        writer.close()
    assert isinstance(result, Refused) and result.reason == reason
    assert (ran, everything(path)) == ([], before)


@pytest.mark.parametrize(
    ("entries", "points", "mark"),
    [
        # Darius of Flambeau, DE p. 48: every point spent and none over.
        ((), 0, "✔"),
        (("vf_more",), 3, "✔"),
        (("vf_fewer",), -3, "✘"),
        (("vf_more", "vf_more", "vf_fewer"), 3, "✔"),
    ],
)
def test_an_entry_that_changes_the_points_shows_as_a_line(
    pack: Catalog, entries: tuple[str, ...], points: int, mark: Mark
):
    darius = replace(
        MAKING,
        intelligence=3,
        perception=1,
        presence=-3,
        communication=-1,
        quickness=2,
        strength=2,
        dexterity=1,
        virtues_and_flaws=tuple(TakenEntry(id=key) for key in entries),
    )
    context = RuleContext(saga=INFO, character=darius, place=NO_AURA, catalog=pack)
    budget = characteristic_points(context)

    assert budget.total == points
    assert [(line.source_id, line.amount) for line in budget.lines] == [
        ("characteristic_points", 7),
        *((key, 3 if key == "vf_more" else -3) for key in entries),
        ("intelligence", -6),
        ("perception", -1),
        ("presence", 6),
        ("communication", 1),
        ("strength", -3),
        ("dexterity", -1),
        ("quickness", -3),
    ]
    checks = FinishSteps(checks=CHARACTER_CHECKS).check(context)
    assert [check.mark for check in checks] == [mark, "✔", "✔"]


@pytest.mark.parametrize(
    ("kind", "category", "size", "mark"),
    [
        ("flaw", "personality", "major", "✔"),
        ("virtue", "personality", "major", "☞"),
        ("flaw", "personality", "minor", "☞"),
        ("flaw", "story", "major", "☞"),
        (None, None, None, "☞"),
    ],
)
def test_a_trait_beyond_three_is_advice_without_a_major_personality_flaw(
    tmp_path: Path,
    path: Path,
    strict: bool,
    kind: str | None,
    category: str | None,
    size: str | None,
    mark: Mark,
):
    """DE p. 28 says "normally", so it holds no one back."""
    flaw = {
        "id": "vf_house_wrath",
        "name": "Wrath",
        "kind": kind,
        "size": size,
        "category": category,
    }
    pack = made_up_pack(tmp_path / "flaws", *([flaw] if kind else []))
    now, _ = held(path)
    # Held already, so a pack that has lost it is no bar to the edit.
    seed(path, replace(now, virtues_and_flaws=(TakenEntry(id="vf_house_wrath"),)))
    now, read = held(path)
    edited = replace(
        now,
        stamina=1,
        personality_traits=(
            PersonalityTrait(name="Brave", score=3),
            PersonalityTrait(name="Wrathful", score=4),
            PersonalityTrait(name="Calm", score=-6),
        ),
    )
    writer = SingleWriter(path, dice=SeededDice(1220), catalog=pack)
    writer.admit("ana", "player")
    try:
        put = Put(actor=Desk(), read=read, record=edited, words="Set.")
        assert isinstance(writer.submit(put).result(10), Applied)
        result = send(writer, path, FinishCreation)
    finally:
        writer.close()
    assert isinstance(result, Applied)
    assert marks(result) == ["✔", mark, "✔"]
    if mark == "☞":
        assert result.checks[1].words.endswith("goes with it: Wrathful +4, Calm -6.")


def test_a_reputation_given_by_hand_in_creation_is_marked(
    path: Path, writer: SingleWriter, strict: bool
):
    """DE p. 52: they start only with what a Virtue or Flaw gives. It is saved
    all the same, and holds the character back only in a strict saga."""
    now, read = held(path)
    known = Reputation(content="Theft", type="table_reputation_local", xp=5)
    given = replace(now, stamina=1, reputations=(known,))
    put = Put(actor=Desk(), read=read, record=given, words="Set.")
    assert isinstance(writer.submit(put).result(10), Applied)
    before = everything(path)

    result = send(writer, path, FinishCreation)

    assert marks(result) == ["✔", *UNSPENT, "✔", "✘"]
    assert isinstance(result, Refused if strict else Applied)
    assert (everything(path) == before) == strict
    assert result.checks[-1].citation.page == 52
    assert held(path)[0].reputations == (known,)


def _marked(mark: Mark) -> Callable[[RuleContext], Check]:
    return lambda _: Check(step="House", mark=mark, words="Said.", citation=P48)


@pytest.mark.parametrize("mark", ["✔", "✘", "○", "☞"])
def test_only_an_unmet_must_holds_back_a_strict_saga(
    path: Path, writer: SingleWriter, strict: bool, mark: Mark
):
    """A check and an effect are added with no change to the Command."""
    ran: list[str] = []

    def effect(_: Change, context: RuleContext) -> None:
        ran.append(context.character.id)

    steps = FinishSteps(
        checks=(_marked("✔"), _marked(mark)),
        effects=(FinishEffect(step="The gift", run=effect),),
    )
    before = everything(path)
    result = send(writer, path, FinishCreation, steps=steps)

    assert marks(result) == ["✔", mark]
    held_back = strict and mark in "✘○"
    assert isinstance(result, Refused if held_back else Applied)
    assert ran == ([] if held_back else ["ch"])
    assert (everything(path) == before) == held_back


def test_effects_run_in_order_in_one_transaction_and_again_the_next_time(
    path: Path, writer: SingleWriter
):
    def add(word: str) -> FinishEffect[RuleContext]:
        def run(change: Change, context: RuleContext) -> None:
            now = context.character
            change.write.put(replace(now, concept=f"{now.concept}{word}"))

        return FinishEffect(step=f"Gaining {word}", run=run)

    def refuse(_: Change, context: RuleContext) -> None:
        raise Refusal(f"{context.character.concept} is secret.")

    def break_a_link(change: Change, context: RuleContext) -> None:
        change.write.put(replace(context.character, covenant_id="secret"))

    done = FinishSteps(checks=(), effects=(add("a"), add("b")))
    before = everything(path)
    for run in (refuse, break_a_link):
        failing = (*done.effects, FinishEffect(step="The gift", run=run))
        # What the effect said isn't passed on: it may have read a Secret.
        assert send(
            writer, path, FinishCreation, steps=replace(done, effects=failing)
        ) == Refused("invalid", "The gift couldn't be done, so nothing was changed.")
        assert everything(path) == before

    for concept in ("ab", "abab"):
        assert isinstance(send(writer, path, FinishCreation, steps=done), Applied)
        now, read = held(path)
        assert (now.concept, now.play_state) == (concept, "In Play")
        again = replace(now, play_state="In Creation")
        asked = Put(actor=Desk(), read=read, record=again, words="Reopened.")
        assert isinstance(writer.submit(asked).result(10), Applied)
    with SagaReader.open(path) as saga:
        assert [entry.words for entry in saga.diary()][-2:] == [
            "The creation of Darius was finished.",
            "Reopened.",
        ]


def test_a_check_is_told_only_what_whoever_plays_the_character_may_read(
    path: Path, writer: SingleWriter
):
    """And the same whoever asks, since its words are sent; an effect, which
    has none to send, has the whole character."""
    hidden = Covenant(id="", name="Unknown", storyguide_id="host")
    made = writer.submit(Create(actor=Desk(), record=hidden, words="Made.")).result(10)
    assert isinstance(made, Applied)
    whole = replace(
        MAKING,
        covenant_id=made.created_id,
        storyguide_id="host",
        secrets=(Secret(id="s", title="Lineage", text="Merinita's."),),
        private_notes="Ana's own.",
    )
    edited = Put(actor=Desk(), read=held(path)[1], record=whole, words="Set.")
    assert isinstance(writer.submit(edited).result(10), Applied)
    told: list[Character] = []
    given: list[Character] = []

    def check(context: RuleContext) -> Check:
        told.append(context.character)
        return _marked("✔")(context)

    def effect(_: Change, context: RuleContext) -> None:
        given.append(context.character)

    steps = FinishSteps(
        checks=(check,), effects=(FinishEffect(step="The gift", run=effect),)
    )
    for actor in (ANA, Desk()):
        asked = FinishCreation(
            actor=actor, read=held(path)[1], character_id="ch", steps=steps
        )
        with SagaReader.open(path) as saga:
            assert isinstance(writer.creation_checklist(asked, saga), tuple)
    assert isinstance(writer.submit(asked).result(10), Applied)

    assert told == [replace(MAKING, private_notes="Ana's own.")] * 3
    assert given == [whole]


@pytest.fixture
def houses(tmp_path: Path) -> Catalog:
    """The shipped catalog, with homebrew Houses, one of them offering an Ability
    as a Virtue, a homebrew kind of Mythic Companion, and what their slots may
    hold."""
    slot = {"kind": "virtue", "size": "minor", "category": "hermetic"}
    entries = [
        *(
            {"id": key, "name": key, "kind": kind, "size": size}
            | {"category": category}
            for key, kind, size, category in (
                ("vf_quiet", "virtue", "minor", "hermetic"),
                ("vf_sight", "virtue", "major", "supernatural"),
                ("vf_weak", "flaw", "major", "hermetic"),
                ("vf_scholar", "virtue", "minor", "general"),
                ("vf_hex", "virtue", "minor", "supernatural"),
                ("vf_luck", "virtue", "minor", "supernatural"),
                ("vf_omen", "virtue", "minor", "supernatural"),
                ("vf_slip", "flaw", "minor", "general"),
            )
        ),
        {
            "id": "vf_chosen",
            "kind": "virtue",
            "name": "Chosen",
            "size": "free",
            "category": "special",
            "facts": [{"name": "opens", "target": "kind_ours"}],
        },
        {
            "id": "kind_ours",
            "kind": "mythic_companion_kind",
            "name": "Ours",
            "type_virtue": "vf_scholar",
            "free": {
                "entries": [{"id": "vf_scholar"}],
                "abilities": [{"id": "ab_awareness"}],
            },
            "required": {
                "flaws": [
                    {
                        "key": "flaw",
                        "name": "Flaw",
                        "entry": {"id": "vf_slip"},
                        "size": "minor",
                    }
                ]
            },
            "minimums": [{"id": "ab_awareness", "score": 2}],
        },
        {
            "id": "house_ours",
            "kind": "house",
            "name": "Ours",
            "grants": {
                "entries": [{"id": "vf_scholar"}],
                "slots": [{"key": "gift", "name": "Gift", **slot}],
                "abilities": [{"id": "ab_awareness"}],
            },
        },
        {
            "id": "vf_fond",
            "name": "Fond of {thing}",
            "kind": "virtue",
            "size": "minor",
            "category": "general",
            "most_copies": None,
        },
        {
            "id": "house_fond",
            "kind": "house",
            "name": "Fond",
            "grants": {"entries": [{"id": "vf_fond", "detail": "Creo"}]},
        },
        {
            "id": "house_odd",
            "kind": "house",
            "name": "Odd",
            "grants": {
                "picks": [
                    {
                        "key": "virtue",
                        "name": "Free Virtue",
                        "options": [{"id": "ab_awareness"}, {"id": "vf_quiet"}],
                    }
                ]
            },
        },
    ]
    folder = tmp_path / "houses"
    return made_up_pack(folder, *entries, base=load_definitive_edition())


@pytest.fixture
def chooser(path: Path, houses: Catalog) -> Iterator[SingleWriter]:
    single = SingleWriter(path, dice=SeededDice(1220), catalog=houses)
    single.admit("ana", "player")
    yield single
    single.close()


def edit(writer: SingleWriter, path: Path, **changed: Any) -> None:
    now, read = held(path)
    edited = replace(now, **changed)
    asked = Put(actor=Desk(), read=read, record=edited, words="Set.")
    assert isinstance(writer.submit(asked).result(10), Applied)


def checks_of(writer: SingleWriter, path: Path) -> tuple[Check, ...]:
    asked = FinishCreation(actor=ANA, read=held(path)[1], character_id="ch")
    with SagaReader.open(path) as saga:
        checks = writer.creation_checklist(asked, saga)
    assert isinstance(checks, tuple)
    return checks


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
    "bonisagus": ((("virtue", "vf_puissant_ability", "Intrigue"),), (), "", "✔"),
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
    "flambeau": ((("virtue", "vf_puissant_art", "Ignem"),), (), "", "✔"),
    "guernicus": ((), (("vf_hermetic_prestige", ""),), "", "✔"),
    # Whether it relates to scholarship and the rest is the troupe's to say.
    "jerbiton": ((("virtue", "vf_scholar", ""),), (), "", "☞"),
    "mercere": ((("virtue", "vf_puissant_art", "Creo"),), (), "", "✔"),
    "merinita": ((), (("vf_faerie_magic", ""),), "ab_faerie_magic", "✔"),
    "tremere": ((), (FOCUS,), "", "✔"),
    "tytalus": ((), (("vf_self_confident", ""),), "", "✔"),
    "verditius": ((), (("vf_verditius_magic", ""),), "", "✔"),
}


#: The other of the two that some offer.
OTHER_OPTION = {"bonisagus": "Magic Theory", "flambeau": "Perdo", "mercere": "Muto"}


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
        (taken.grant.choice, taken.id, taken.detail)
        for taken in now.virtues_and_flaws
        if taken.grant
    ] == [*(("", *entry) for entry in outright), *picks]
    grants = [taken.grant for taken in now.virtues_and_flaws]
    grants += [grant for held_one in now.abilities for grant in held_one.grants]
    assert {
        (grant.by, grant.reason, grant.book, grant.page) for grant in grants if grant
    } == {(f"house_{name}", f"House {name.replace('_', ' ').title()}", DE_BOOK, 46)}
    assert [(held.id, held.xp, held.granted_xp) for held in now.abilities] == (
        [(ability, 5, 5)] if ability else []
    )
    (check,) = result.checks
    named = {ability, *(entry for entry, _ in outright), *(pick[1] for pick in picks)}
    unknown = any(key not in houses for key in named if key)
    assert ("catalog has no entry" in check.words) == unknown
    # Merinita's Warping Point is told of, and nothing is done about it.
    pending = [(line.amount, line.label, line.citation.page) for line in check.pending]
    unless = "Warping Point, unless they have a faerie-related Virtue or Flaw"
    assert pending == ([(1, unless, 46)] if name == "merinita" else [])


OURS = ("gift", "vf_quiet", "")


@pytest.mark.parametrize(
    ("house", "picks", "mark"),
    [
        (None, (), "○"),
        ("house_flambeau", (), "○"),
        ("house_flambeau", (("virtue", "vf_puissant_art", "Creo"),), "✘"),
        ("house_ours", (OURS,), "✔"),
        ("house_ours", (), "○"),
        ("house_ours", (("gift", "vf_major_magical_focus", ""),), "✘"),
        ("house_ours", (("gift", "vf_tough", ""),), "✘"),
        (
            "house_ex_miscellanea",
            (
                ("minor_virtue", "vf_quiet", ""),
                ("major_virtue", "vf_major_magical_focus", ""),
                ("major_flaw", "vf_weak", ""),
            ),
            "✘",
        ),
        (
            "house_ex_miscellanea",
            (
                ("minor_virtue", "vf_quiet", ""),
                ("major_virtue", "vf_sight", ""),
                ("major_flaw", "vf_major_magical_focus", ""),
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
    edit(chooser, path, type="magus", stamina=3, presence=1, abilities=LEAST)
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
    by_it = _from_copy(now.virtues_and_flaws[1].copy_id, "vf_scholar")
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
    # One of their own beside it takes nothing back.
    scholar = TakenEntry(id="vf_scholar")
    edit(chooser, path, virtues_and_flaws=(*then.virtues_and_flaws, scholar))
    beside, _ = held(path)
    send(chooser, path, ChooseHouse, house="house_ours", picks=picked(OURS))
    assert held(path)[0] == beside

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
    with closing(
        SingleWriter(path, dice=SeededDice(1220), catalog=Catalog(left))
    ) as without:
        without.admit("ana", "player")
        with SagaReader.open(path) as saga:
            asked = FinishCreation(actor=ANA, read=held(path)[1], character_id="ch")
            checks = without.creation_checklist(asked, saga)
        assert isinstance(checks, tuple) and checks[0].mark == "☞"
        assert "quiet" not in checks[0].words
        left_it = send(without, path, ChooseHouse, house=None)
    assert held(path)[0] == before
    assert marks(left_it) == ["○"]


def test_what_a_house_gives_that_they_took_already_is_marked(
    path: Path, chooser: SingleWriter
):
    """It is kept as they took it, with no second copy, till they drop it."""
    edit(chooser, path, type="magus")
    send(chooser, path, TakeVirtueOrFlaw, entry=EntryRef(id="vf_scholar"))
    result = send(chooser, path, ChooseHouse, house="house_ours", picks=picked(OURS))
    assert isinstance(result, Applied) and marks(result) == ["✘"]
    assert "vf_scholar, which can be taken only once" in result.checks[0].words
    assert "missing" not in result.checks[0].words
    own, quiet = held(path)[0].virtues_and_flaws
    assert (own.id, own.grant, quiet.id) == ("vf_scholar", None, "vf_quiet")

    drop(chooser, path, "vf_scholar")
    assert marks(
        send(chooser, path, ChooseHouse, house="house_ours", picks=picked(OURS))
    ) == ["✔"]
    before = everything(path)
    assert isinstance(
        send(chooser, path, TakeVirtueOrFlaw, entry=EntryRef(id="vf_scholar")), Refused
    )
    assert everything(path) == before
    # One they name for a choice is refused, as any second copy is.
    drop(chooser, path, "vf_quiet")
    send(chooser, path, TakeVirtueOrFlaw, entry=EntryRef(id="vf_quiet"))
    before = everything(path)
    assert isinstance(
        send(chooser, path, ChooseHouse, house="house_ours", picks=picked(OURS)),
        Refused,
    )
    assert everything(path) == before
    # One they took with another detail leaves room for it, and one alike doesn't.
    own, alike = (TakenEntry(id="vf_fond", detail=each) for each in ("Vim", "creo"))
    edit(chooser, path, virtues_and_flaws=(own,))
    assert marks(send(chooser, path, ChooseHouse, house="house_fond")) == ["✔"]
    # A second copy of what it gave takes nothing from the first.
    given = held(path)[0].virtues_and_flaws[-1]
    edit(chooser, path, virtues_and_flaws=(own, given, replace(given, copy_id="")))
    (check,) = (each for each in checks_of(chooser, path) if each.step == "House")
    assert check.mark == "✔"
    edit(chooser, path, virtues_and_flaws=(own, alike))
    result = send(chooser, path, ChooseHouse, house="house_fond")
    assert bare(held(path)[0].virtues_and_flaws) == (own, alike)
    assert isinstance(result, Applied) and marks(result) == ["✘"]
    words = "Fond of Creo, which can be taken only once for each choice"
    assert words in result.checks[0].words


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
    theirs = TakenEntry(id=own[0], detail=own[1])
    edit(chooser, path, virtues_and_flaws=(theirs, *given))
    (check,) = (each for each in checks_of(chooser, path) if each.step == "House")
    assert check.mark == "✘" and words in check.words
    assert ("no room" in check.words) == (alone != "✘")
    # So it is where a damaged save gives none of them an id.
    now, _ = held(path)
    without = replace(now, virtues_and_flaws=bare(now.virtues_and_flaws))
    context = RuleContext(saga=INFO, character=without, place=NO_AURA, catalog=houses)
    assert check_house(context) == check


def test_a_choice_the_catalog_has_as_something_else_is_told_of(houses: Catalog):
    """An option may be chosen before a pack has it, and the pack may then add
    it as an Ability."""
    gave = Grant(reason="House Odd", book="House Rules", page=9)
    gave = replace(gave, by="house_odd", by_house=True, choice="virtue")
    odd = TakenEntry(id="ab_awareness", grant=gave)
    magus = replace(MAKING, type="magus", house="house_odd", virtues_and_flaws=(odd,))
    check = check_house(
        RuleContext(saga=INFO, character=magus, place=NO_AURA, catalog=houses)
    )
    assert check and check.mark == "✔"
    assert "no entry yet for what they hold" in check.words


def drop(
    writer: SingleWriter, path: Path, entry: str, detail: str = "", actor: Actor = ANA
) -> Result:
    now, _ = held(path)
    copies = (t for t in now.virtues_and_flaws if (t.id, t.detail) == (entry, detail))
    named = next(copies, TakenEntry(id=entry, copy_id="not_held"))
    return send(writer, path, DropVirtueOrFlaw, actor=actor, copy_id=named.copy_id)


def test_a_take_or_drop_the_rules_dont_know_is_refused(
    path: Path, request: pytest.FixtureRequest
):
    """DE p. 63: most may be taken only once. One the catalog no longer has
    is kept until a storyguide's edit takes it off."""
    gone = TakenEntry(id="vf_elsewhere", copy_id="gone")
    seed(path, replace(held(path)[0], virtues_and_flaws=(gone,)))
    chooser: SingleWriter = request.getfixturevalue("chooser")
    assert isinstance(
        send(chooser, path, TakeVirtueOrFlaw, entry=EntryRef(id="vf_tough")), Applied
    )
    before = everything(path)
    for refused in (
        send(chooser, path, TakeVirtueOrFlaw, entry=EntryRef(id="vf_elsewhere")),
        send(chooser, path, TakeVirtueOrFlaw, entry=EntryRef(id="ab_awareness")),
        send(chooser, path, TakeVirtueOrFlaw, entry=EntryRef(id="house_flambeau")),
        send(chooser, path, TakeVirtueOrFlaw, entry=EntryRef(id="vf_tough")),
        send(
            chooser,
            path,
            TakeVirtueOrFlaw,
            entry=EntryRef(id="vf_berserk", detail="hide"),
        ),
        drop(chooser, path, "vf_elsewhere"),
        drop(chooser, path, "vf_berserk"),
        drop(chooser, path, "vf_tough", "hide"),
    ):
        assert isinstance(refused, Refused) and refused.reason == "invalid"
        assert "_" not in refused.words
        assert everything(path) == before
    assert isinstance(drop(chooser, path, "vf_tough"), Applied)
    assert held(path)[0].virtues_and_flaws == (gone,)
    with SagaReader.open(path) as saga:
        assert [entry.words for entry in saga.diary()][-2:] == [
            "Tough was taken for Darius.",
            "Tough was dropped from Darius.",
        ]


ONCE_EACH = "only once for each choice."


@pytest.mark.parametrize(
    ("limits", "tries"),
    [
        ({}, {"Creo": "", "Vim": "only once."}),
        (
            {"most_copies": 2},
            {"Creo": "", "creo": ONCE_EACH, "Vim": "", "Ignem": "only 2 times."},
        ),
        (
            {"most_copies": 2, "most_alike": 2},
            {"Creo": "", "creo": "", "Vim": "only 2 times."},
        ),
        (
            {"most_copies": None},
            {"Magic Theory": "", "magic  theory": ONCE_EACH, "Vim": "", "Ignem": ""},
        ),
        (
            {"most_copies": None, "most_alike": 2},
            {"Creo": "", "creo": "", "CREO": "only 2 times for each choice."}
            | {"Vim": ""},
        ),
        (
            {"most_copies": None, "most_alike": None},
            {"Creo": "", "creo": "", "CREO": "", "Vim": ""},
        ),
    ],
)
def test_one_is_taken_as_often_as_its_entry_says_and_no_more(
    path: Path, tmp_path: Path, limits: dict[str, int | None], tries: dict[str, str]
):
    """DE p. 63: once unless it says otherwise, as pp. 69, 83, 86, 105 and 152
    do. A copy past that, put there by an edit, neither counts nor takes the
    room of one that would."""
    folder = tmp_path / "fond"
    fond: dict[str, object] = {
        "id": "vf_fond",
        "name": "Fond of {thing}",
        "kind": "virtue",
        "size": "minor",
        "category": "general",
        "modifiers": [{"total": "soak", "amount": 1}],
        **limits,
    }
    catalog = made_up_pack(folder, fond)
    every = [TakenEntry(id="vf_fond", detail=detail) for detail in tries]
    taken = [detail for detail, words in tries.items() if not words]

    def counted() -> list[str]:
        context = RuleContext(
            saga=INFO, character=held(path)[0], place=NO_AURA, catalog=catalog
        )
        lines = soak_total(context).lines
        return [line.label for line in lines if line.source_id == "vf_fond"]

    with closing(SingleWriter(path, dice=SeededDice(1220), catalog=catalog)) as writer:
        writer.admit("ana", "player")
        for detail, words in tries.items():
            before = everything(path)
            result = send(
                writer,
                path,
                TakeVirtueOrFlaw,
                entry=EntryRef(id="vf_fond", detail=detail),
            )
            if not words:
                assert isinstance(result, Applied)
                continue
            assert isinstance(result, Refused) and result.reason == "invalid"
            assert result.words.endswith(f" {words}") and "_" not in result.words
            assert everything(path) == before
        edit(writer, path, virtues_and_flaws=tuple(every), stamina=0)
        assert counted() == [f"Fond of {detail}" for detail in taken]

        last = taken[-1]
        there = tuple(every[: list(tries).index(last)])
        edit(writer, path, virtues_and_flaws=there)
        assert isinstance(
            send(
                writer,
                path,
                TakeVirtueOrFlaw,
                entry=EntryRef(id="vf_fond", detail=last),
            ),
            Applied,
        )
        assert counted() == [f"Fond of {detail}" for detail in taken]
        assert isinstance(drop(writer, path, "vf_fond", last), Applied)
        assert bare(held(path)[0].virtues_and_flaws) == there


def test_one_taken_in_play_says_how_it_was_gained(path: Path, writer: SingleWriter):
    """DE p. 272: what is gained after creation counts at once."""
    edit(writer, path, stamina=1)
    assert isinstance(
        send(writer, path, TakeVirtueOrFlaw, entry=EntryRef(id="vf_berserk")), Applied
    )
    unchecked = FinishSteps[RuleContext](checks=())
    assert isinstance(send(writer, path, FinishCreation, steps=unchecked), Applied)
    assert isinstance(
        send(writer, path, TakeVirtueOrFlaw, entry=EntryRef(id="vf_tough")), Refused
    )
    result = send(
        writer, path, TakeVirtueOrFlaw, entry=EntryRef(id="vf_tough"), actor=Desk()
    )
    assert isinstance(result, Applied) and result.checks == ()
    now, _ = held(path)
    berserk, tough = now.virtues_and_flaws
    assert berserk.grant is None
    assert tough.grant and (tough.grant.gained, tough.grant.page) == (
        "gained In Play",
        272,
    )
    context = RuleContext(
        saga=INFO, character=now, place=NO_AURA, catalog=load_definitive_edition()
    )
    assert soak_total(context).total == 1 + 3
    # What gives it may say how instead.
    by = Grant(gained="gained in Twilight", reason="Twilight", book=DE_BOOK, page=230)
    given = take_entry(context, EntryRef(id="vf_redcap"), by)
    assert given.virtues_and_flaws[-1].grant == by
    # A giver the catalog has may name one it hasn't yet, and no other may.
    awaited = EntryRef(id="vf_awaited")
    from_redcap = replace(by, by="vf_redcap")
    given = take_entry(context, awaited, from_redcap)
    assert given.virtues_and_flaws[-1].grant == from_redcap
    with pytest.raises(ValueError, match="no such Virtue or Flaw"):
        take_entry(context, awaited, replace(by, by="vf_nobody"))
    # Of copies alike, the one named goes, whatever gave it and wherever it is.
    house = Grant(by="house_tremere", reason="House", book=DE_BOOK, page=46)
    alike = replace(tough, copy_id="")
    three = tuple(replace(alike, grant=each) for each in (None, house, tough.grant))
    edit(writer, path, virtues_and_flaws=three)
    for at in (1, 1, 0):
        copies = list(held(path)[0].virtues_and_flaws)
        named = copies.pop(at)
        asked = DropVirtueOrFlaw(
            actor=Desk(),
            read=held(path)[1],
            character_id="ch",
            copy_id=named.copy_id,
        )
        assert isinstance(writer.submit(asked).result(10), Applied)
        assert held(path)[0].virtues_and_flaws == tuple(copies)


def _from_copy(copy_id: str, by: str = "vf_tough") -> Grant:
    return Grant(by=by, by_copy=copy_id, reason="Given", book="House Rules", page=9)


def test_a_copy_dropped_takes_with_it_all_it_gave_and_what_that_gave(
    path: Path, chooser: SingleWriter
):
    """By the Command, by a storyguide's edit, or by leaving the House that
    gave the first of them. What they earned themselves stays."""
    chooser.close()
    bjornaer = Grant(
        by="house_bjornaer", by_house=True, reason="House", book=DE_BOOK, page=45
    )
    chain = (
        TakenEntry(id="vf_tough", copy_id="first", grant=bjornaer),
        TakenEntry(id="vf_quiet", copy_id="own"),
        # Held before what gave it, and two that gave each other.
        TakenEntry(id="vf_sight", copy_id="third", grant=_from_copy("second")),
        TakenEntry(id="vf_scholar", copy_id="second", grant=_from_copy("first")),
        TakenEntry(id="vf_slip", copy_id="loop", grant=_from_copy("round")),
        TakenEntry(id="vf_hex", copy_id="round", grant=_from_copy("loop")),
    )
    third, own = _from_copy("third"), _from_copy("own")
    learnt = AbilityXp(id="ab_awareness", xp=20, granted_xp=5, grants=(third,))
    only_given = AbilityXp(id="ab_swim", xp=5, granted_xp=5, grants=(third,))
    twice = AbilityXp(id="ab_ride", xp=5, granted_xp=5, grants=(third, own))
    held_all = replace(
        held(path)[0],
        type="magus",
        house="house_bjornaer",
        virtues_and_flaws=chain,
        abilities=(learnt, only_given, twice),
        spells=(TakenEntry(id="spell_pilum_of_fire", grant=third),),
    )

    def dropped(writer: SingleWriter) -> Result:
        return drop(writer, path, "vf_tough")

    def edited(writer: SingleWriter) -> Result:
        now, read = held(path)
        left = replace(now, virtues_and_flaws=now.virtues_and_flaws[1:])
        asked = Put(actor=Desk(), read=read, record=left, words="Set.")
        return writer.submit(asked).result(10)

    def left_house(writer: SingleWriter) -> Result:
        return send(writer, path, ChooseHouse, house=None)

    for goes in (dropped, edited, left_house):
        seed(path, held_all)
        with closing(SingleWriter(path, dice=SeededDice(1220))) as writer:
            writer.admit("ana", "player")
            assert isinstance(goes(writer), Applied)
        now, _ = held(path)
        assert [t.copy_id for t in now.virtues_and_flaws] == [*("own", "loop", "round")]
        assert now.abilities == (
            replace(learnt, xp=15, granted_xp=0, grants=()),
            replace(twice, grants=(own,)),
        )
        assert now.spells == ()
    with closing(SingleWriter(path, dice=SeededDice(1220))) as writer:
        own_copy, loop, _ = held(path)[0].virtues_and_flaws
        edit(writer, path, virtues_and_flaws=(own_copy, loop))
    assert [t.copy_id for t in held(path)[0].virtues_and_flaws] == ["own"]


def test_an_edit_makes_up_no_copy_id_and_moves_none(path: Path, chooser: SingleWriter):
    """A storyguide's edit may add and drop what is held, and the writer alone
    says which copy is which."""
    edit(chooser, path, virtues_and_flaws=(TakenEntry(id="vf_tough"),))
    now, read = held(path)
    (tough,) = now.virtues_and_flaws
    assert tough.copy_id
    before = everything(path)
    new = replace(now, id="", virtues_and_flaws=(tough,))
    refused = [chooser.submit(Create(actor=Desk(), record=new, words="Added."))]
    for entries in (
        (tough, TakenEntry(id="vf_sight", copy_id="made_up")),
        (replace(tough, id="vf_sight"),),
        (tough, TakenEntry(id="vf_sight", grant=_from_copy("made_up"))),
        (TakenEntry(id="vf_sight", grant=_from_copy(tough.copy_id)),),
        # The copy named is of another entry.
        (tough, TakenEntry(id="vf_sight", grant=_from_copy(tough.copy_id, "vf_quiet"))),
    ):
        record = replace(now, virtues_and_flaws=entries)
        asked = Put(actor=Desk(), read=read, record=record, words="Set.")
        refused.append(chooser.submit(asked))
    for each in refused:
        result = each.result(10)
        assert isinstance(result, Refused) and result.reason == "invalid"
        assert "made_up" not in result.words
    assert everything(path) == before

    given = TakenEntry(id="vf_sight", grant=_from_copy(tough.copy_id))
    marked = replace(tough, detail="hide")
    edit(chooser, path, virtues_and_flaws=(marked, given))
    first, second = held(path)[0].virtues_and_flaws
    assert first == marked
    assert second == replace(given, copy_id=second.copy_id)
    assert second.copy_id not in ("", tough.copy_id)

    # A mark saved with no such copy lets no other be added, nor moves to
    # another, and nor does one that goes in the same edit.
    chooser.close()
    stray = _from_copy("lost")
    lost = TakenEntry(id="vf_quiet", copy_id="kept", grant=stray)
    lore = AbilityXp(
        id="ab_area_lore", detail="Normandy", xp=5, granted_xp=5, grants=(stray,)
    )
    # One id may be both a spell and an Ability only where the save is damaged.
    spell = TakenEntry(id="ab_area_lore", detail="Provence", grant=stray)
    seed(
        path,
        replace(
            now,
            virtues_and_flaws=(first, second, lost),
            abilities=(lore,),
            spells=(spell,),
        ),
    )
    before = everything(path)
    now, read = held(path)
    of_second = _from_copy(second.copy_id, "vf_sight")
    with closing(SingleWriter(path, dice=SeededDice(1220))) as writer:
        for changed in (
            {"virtues_and_flaws": (first, second, lost, replace(lost, copy_id=""))},
            {"virtues_and_flaws": (first, second, replace(lost, copy_id=""))},
            {
                "virtues_and_flaws": (
                    *(second, lost),
                    TakenEntry(id="vf_slip", grant=of_second),
                )
            },
            {"abilities": (replace(lore, detail="Rhine"),)},
            {"abilities": (lore, replace(lore, detail="Provence")), "spells": ()},
        ):
            asked = Put(
                actor=Desk(), read=read, record=replace(now, **changed), words="Set."
            )
            result = writer.submit(asked).result(10)
            assert isinstance(result, Refused) and result.reason == "invalid"
            assert everything(path) == before
        edit(writer, path, virtues_and_flaws=(first, second, replace(lost, detail="x")))


def test_a_state_is_entered_only_while_something_they_go_on_holding_offers_it(
    path: Path, chooser: SingleWriter
):
    """DE p. 72. A player says it of their own character, and an edit that
    drops what gave the Virtue that offers it can't say it too."""

    def say(actor: Actor, **changed: Any) -> Result:
        now, read = held(path)
        record = replace(now, **changed)
        asked = Put(actor=actor, read=read, record=record, words="Set.")
        return chooser.submit(asked).result(10)

    before = everything(path)
    refused = say(ANA, states=("berserk",))
    assert isinstance(refused, Refused) and refused.reason == "invalid"
    assert "berserk" not in refused.words
    assert everything(path) == before

    edit(chooser, path, virtues_and_flaws=(TakenEntry(id="vf_tough"),))
    (tough,) = held(path)[0].virtues_and_flaws
    given = TakenEntry(id="vf_berserk", grant=_from_copy(tough.copy_id))
    edit(chooser, path, virtues_and_flaws=(tough, given))
    berserk = held(path)[0].virtues_and_flaws[1]
    before = everything(path)
    refused = say(Desk(), states=("berserk",), virtues_and_flaws=(berserk,))
    assert isinstance(refused, Refused) and refused.reason == "invalid"
    assert everything(path) == before
    for states in (("berserk",), ()):
        assert isinstance(say(ANA, states=states), Applied)
        assert held(path)[0].states == states


def test_a_held_copy_and_what_it_gave_are_told_apart():
    """Two copies never share an id, a spell has none, and a mark names one
    giver by its entry too."""
    tough = TakenEntry(id="vf_tough", copy_id="one")
    for held_twice in (
        {"virtues_and_flaws": (tough, replace(tough, id="vf_quiet"))},
        {"spells": (TakenEntry(id="spell_pilum_of_fire", copy_id="one"),)},
    ):
        with pytest.raises(ValueError, match="copy id"):
            replace(MAKING, **held_twice)
    mark = _from_copy("one")
    for wrong in ({"by": ""}, {"by_house": True}, {"by_kind": True}):
        with pytest.raises(ValueError, match="giver|not two"):
            replace(mark, **wrong)


#: Homebrew entries by what each is: its kind, size, category and whether it may
#: be taken again.
SORTS: dict[str, tuple[str, str, str, bool]] = {
    "vf_small": ("virtue", "minor", "general", True),
    "vf_great": ("virtue", "major", "general", True),
    "vf_once": ("virtue", "minor", "general", False),
    "vf_slight": ("flaw", "minor", "general", True),
    "vf_grave": ("flaw", "major", "general", True),
    "vf_rank": ("virtue", "free", "social_status", False),
    "vf_magic": ("flaw", "minor", "hermetic", False),
    "vf_gift": ("virtue", "free", "special", False),
    "vf_noble": ("virtue", "free", "general", False),
    "vf_seer": ("virtue", "free", "mythic_companion", False),
}
#: DE p. 63, copied here so a slip in the app's shows: the most points of Flaws,
#: the most Minor Flaws, what each point pays for and the most they pay for.
LIMITS: dict[CharacterType, tuple[int, int | None, int, int]] = {
    "grog": (3, None, 1, 3),
    "companion": (10, 5, 1, 10),
    "Mythic Companion": (10, 5, 2, 20),
    "magus": (10, 5, 1, 10),
}
WORTH = {"free": 0, "minor": 1, "major": 3}
#: What finishing asks, but for the kind a Mythic Companion must choose.
OF_NO_KIND = FinishSteps(
    checks=tuple(check for check in CHARACTER_CHECKS if check != check_mythic_kind)
)
GAINED = Grant(gained="gained in Twilight", reason="Twilight", book=DE_BOOK, page=230)


NO_GROGS = {
    "condition": {
        "kind": "not",
        "condition": {"kind": "character_type", "type": "grog"},
    }
}


@pytest.fixture(scope="module")
def sorts(tmp_path_factory: pytest.TempPathFactory) -> Catalog:
    entries: list[dict[str, object]] = [
        {"id": key, "name": key, "kind": kind, "size": size}
        | {"category": category}
        | ({"most_copies": None, "most_alike": None} if again else {})
        | ({"requires": [NO_GROGS]} if key == "vf_noble" else {})
        for key, (kind, size, category, again) in SORTS.items()
    ]
    entries.append({"id": "house_plain", "kind": "house", "name": "Plain"})
    folder = tmp_path_factory.mktemp("sorts")
    return made_up_pack(folder, *entries, base=load_definitive_edition())


def broken_limits(kind: CharacterType, taken: tuple[TakenEntry, ...]) -> set[str]:
    """The steps at which what they hold is more than the book allows."""
    counted: list[str] = []
    for each in taken:
        again = SORTS[each.id][3]
        if not each.grant and (again or each.id not in counted):
            counted.append(each.id)
    most, most_minor, rate, ceiling = LIMITS[kind]
    flaws = [SORTS[key][1] for key in counted if SORTS[key][0] == "flaw"]
    virtues = [SORTS[key][1] for key in counted if SORTS[key][0] == "virtue"]
    gained = sum(WORTH[size] for size in flaws)
    spent = sum(WORTH[size] for size in virtues)
    minor = flaws.count("minor")
    broken: set[str] = set()
    if gained > most or (most_minor is not None and minor > most_minor):
        broken.add("Flaws")
    if spent > min(gained * rate, ceiling):
        broken.add("Virtues")
    barred = {"vf_great", "vf_grave", "vf_magic", "vf_gift", "vf_noble"}
    if kind == "grog" and barred.intersection(counted):
        broken.add("Virtues and Flaws for their type")
    return broken


def put_entries(
    writer: SingleWriter, path: Path, actor: Actor, entries: tuple[TakenEntry, ...]
) -> Result:
    now, read = held(path)
    edited = replace(now, virtues_and_flaws=entries)
    asked = Put(actor=actor, read=read, record=edited, words="Set.")
    return writer.submit(asked).result(10)


def marked(checks: tuple[Check, ...]) -> set[str]:
    """The steps on Virtues and Flaws marked as broken, out of all of them."""
    on_points = {c.step: c.mark for c in checks if c.step in ON_POINTS}
    assert tuple(on_points) == ON_POINTS and set(on_points.values()) <= {"✔", "✘"}
    return {step for step, mark in on_points.items() if mark == "✘"}


@pytest.mark.parametrize(
    ("kind", "taken", "broken", "words"),
    [
        ("grog", "3 slight 3 small rank", "", ""),
        ("grog", "4 slight", "Flaws", "1 point of Flaws too many. 3 points left"),
        ("grog", "slight great", "Virtues type", "Not for their type: vf_great."),
        ("grog", "grave", "type", "Not for their type: vf_grave."),
        ("grog", "magic", "type", "Not for their type: vf_magic."),
        ("grog", "gift", "type", "Not for their type: vf_gift."),
        ("grog", "noble", "type", "Not for their type: vf_noble."),
        ("companion", "slight 3 grave 3 great small gift noble", "", ""),
        ("companion", "2 slight 3 grave", "Flaws", "1 point of Flaws too many. 10"),
        ("companion", "5 slight rank", "", ""),
        ("companion", "6 slight", "Flaws", "6 Minor Flaws, and no more than 5"),
        ("companion", "slight 2 small", "Virtues", "1 point of Virtues their Flaws"),
        ("companion", "slight 3 grave 2 small 3 great", "Virtues", "1 point more than"),
        ("Mythic Companion", "slight 3 grave 6 great 2 small seer", "", ""),
        ("Mythic Companion", "grave 7 small", "Virtues", "1 point of Virtues their"),
        ("Mythic Companion", "slight 3 grave 7 great", "Virtues", "1 point more than"),
        ("Mythic Companion", "6 slight", "Flaws", "6 Minor Flaws"),
        ("Mythic Companion", "4 grave", "Flaws", "2 points of Flaws too many. 20"),
        ("magus", "slight 3 grave 3 great small gift", "", ""),
        ("magus", "6 slight", "Flaws", "6 Minor Flaws"),
        ("magus", "4 grave", "Flaws", "2 points of Flaws too many. 10 points left"),
        ("magus", "magic 2 small", "Virtues", "1 point of Virtues their Flaws"),
    ],
)
def test_a_limit_the_book_sets_on_a_type_is_marked_where_it_is_broken(
    path: Path,
    strict: bool,
    sorts: Catalog,
    kind: CharacterType,
    taken: str,
    broken: str,
    words: str,
):
    """DE pp. 61-63. One is taken by the Command and the rest are there
    already. The limit itself is no more than allowed."""
    entries: list[TakenEntry] = []
    count = 1
    for word in taken.split():
        if word.isdecimal():
            count = int(word)
        else:
            entries += [TakenEntry(id=f"vf_{word}")] * count
            count = 1
    house = "house_plain" if kind == "magus" else None
    writer = SingleWriter(path, dice=SeededDice(1220), catalog=sorts)
    writer.admit("ana", "player")
    steps = {step.split()[-1]: step for step in ON_POINTS}
    expected = {steps[word] for word in broken.split()}
    assert broken_limits(kind, tuple(entries)) == expected
    try:
        *there, last = entries
        edit(
            writer,
            path,
            type=kind,
            house=house,
            stamina=1,
            abilities=LEAST,
            virtues_and_flaws=tuple(there),
        )
        result = send(writer, path, TakeVirtueOrFlaw, entry=EntryRef(id=last.id))
        assert isinstance(result, Applied) and marked(result.checks) == expected
        assert words in " ".join(check.words for check in result.checks)
        assert {check.citation.page for check in result.checks} == {63}
        before = everything(path)
        finished = send(writer, path, FinishCreation, steps=OF_NO_KIND)
    finally:
        writer.close()
    assert isinstance(finished, Refused if strict and expected else Applied)
    assert marked(finished.checks) == expected
    assert (everything(path) == before) == (strict and bool(expected))


_ENTRY = st.sampled_from(tuple(SORTS))
_HELD = st.builds(TakenEntry, id=_ENTRY, grant=st.sampled_from((None, None, GAINED)))
_CHANGE = st.one_of(
    st.tuples(st.just("takes"), st.lists(st.builds(TakenEntry, id=_ENTRY), min_size=1)),
    st.tuples(st.just("drops"), st.lists(_HELD, min_size=1, max_size=1)),
    st.tuples(st.sampled_from(("edits", "rules")), st.lists(_HELD, max_size=14)),
)


@given(
    steps=st.lists(_CHANGE, max_size=5),
    kind=st.sampled_from(tuple(LIMITS)),
    strict=st.booleans(),
)
def test_every_broken_limit_is_marked_and_a_strict_saga_holds_it_back(
    sorts: Catalog,
    steps: list[tuple[str, list[TakenEntry]]],
    kind: CharacterType,
    strict: bool,
):
    """Taking and dropping by the player, their plain edit, which is refused if
    it changes anything, and a storyguide's edit by hand, which isn't."""
    with tempfile.TemporaryDirectory() as folder:
        path = saga_at(Path(folder), strict=strict)
        writer = SingleWriter(path, dice=SeededDice(1220), catalog=sorts)
        writer.admit("ana", "player")
        house = "house_plain" if kind == "magus" else None
        try:
            edit(writer, path, type=kind, house=house, stamina=1, abilities=LEAST)
            for who, entries in steps:
                before, now = everything(path), held(path)[0].virtues_and_flaws
                if who in ("edits", "rules"):
                    listed = tuple(entries)
                    actor = ANA if who == "edits" else Desk()
                    result = put_entries(writer, path, actor, listed)
                    lands = who == "rules" or listed == now == ()
                    assert isinstance(result, Applied if lands else Refused)
                    if not lands:
                        assert everything(path) == before
                    after = held(path)[0].virtues_and_flaws
                    assert marked(checks_of(writer, path)) == broken_limits(kind, after)
                    continue
                for each in entries:
                    before, now = everything(path), held(path)[0].virtues_and_flaws
                    has = any(one.id == each.id for one in now)
                    if who == "takes":
                        result = send(
                            writer, path, TakeVirtueOrFlaw, entry=EntryRef(id=each.id)
                        )
                        lands = SORTS[each.id][3] or not has
                    else:
                        result = drop(writer, path, each.id)
                        lands = has
                    assert isinstance(result, Applied if lands else Refused)
                    after = held(path)[0].virtues_and_flaws
                    if lands:
                        assert len(after) - len(now) == (1 if who == "takes" else -1)
                        assert isinstance(result, Applied)
                        assert marked(result.checks) == broken_limits(kind, after)
                    else:
                        assert everything(path) == before

            now, _ = held(path)
            broken, before = (
                broken_limits(kind, now.virtues_and_flaws),
                everything(path),
            )
            result = send(writer, path, FinishCreation, steps=OF_NO_KIND)
            assert isinstance(result, Applied | Refused)
            assert marked(result.checks) == broken
            if strict and broken:
                assert isinstance(result, Refused)
                assert everything(path) == before
            else:
                assert isinstance(result, Applied)
                assert held(path)[0] == replace(now, play_state="In Play")
        finally:
            writer.close()


def test_what_was_free_or_gained_later_is_outside_the_points(sorts: Catalog):
    """DE p. 63: a House's Virtue needs no Flaw. DE p. 272: what is gained
    after creation was never bought. One the catalog lacks can't be priced."""
    house = Grant(
        by="house_plain", by_house=True, reason="House Plain", book="Ours", page=12
    )
    entries = (
        TakenEntry(id="vf_grave"),
        *(TakenEntry(id="vf_slight", grant=house) for _ in range(6)),
        TakenEntry(id="vf_great", grant=house),
        TakenEntry(id="vf_great", grant=GAINED),
        TakenEntry(id="vf_grave", grant=GAINED),
        TakenEntry(id="vf_later", grant=GAINED),
        TakenEntry(id="vf_given", grant=house),
        TakenEntry(id="vf_rank"),
        TakenEntry(id="vf_small", grant=replace(house, by="vf_rank", by_house=False)),
    )
    character = replace(MAKING, type="companion", virtues_and_flaws=entries)
    context = RuleContext(saga=INFO, character=character, place=NO_AURA, catalog=sorts)
    flaws, virtues = flaw_points(context), virtue_points(context)
    assert flaws and virtues
    assert [
        (line.label, line.amount, line.citation.book, line.citation.page)
        for line in (*flaws.lines, *virtues.lines)
    ] == [
        ("Points of Flaws a Companion may take", 10, DE_BOOK, 63),
        ("vf_grave", -3, "House Rules", 9),
        *([("vf_slight (free, House Plain)", 0, "Ours", 12)] * 6),
        ("Points of Virtues their Flaws pay for", 3, DE_BOOK, 63),
        ("vf_great (free, House Plain)", 0, "Ours", 12),
        ("vf_rank (free)", 0, "House Rules", 9),
        ("vf_small", -1, "House Rules", 9),
    ]
    assert flaws.unknown == virtues.unknown == ("vf_given",)

    def standing_now(entries: tuple[TakenEntry, ...]) -> list[tuple[str, str]]:
        now = replace(context, character=replace(character, virtues_and_flaws=entries))
        checks = FinishSteps(checks=CHARACTER_CHECKS).check(now)
        return [(check.mark, check.words) for check in checks if check.budget][:2]

    assert standing_now(entries) == [
        ("✔", "Room for 7 points more."),
        ("✔", "2 points left to spend."),
    ]
    # One of their own that can't be priced is advice, and isn't named.
    uncounted = "Something the catalog doesn't have isn't counted."
    assert standing_now((*entries, TakenEntry(id="vf_lost"))) == [
        ("☞", f"Room for 7 points more. {uncounted}"),
        ("☞", f"2 points left to spend. {uncounted}"),
    ]
    # An entry of the catalog's may change the points itself, by its data.
    rank = sorts.entries["vf_rank"]
    assert isinstance(rank, VirtueOrFlaw)
    more = replace(rank, modifiers=(Modifier(total="virtue_points", amount=2),))
    raised = replace(context, catalog=Catalog({**sorts.entries, "vf_rank": more}))
    points = virtue_points(raised)
    assert points and points.total == virtues.total + 2
    # A catalog that says nothing of their type has nothing to check them by.
    bare = replace(context, catalog=Catalog({"vf_grave": sorts.entries["vf_grave"]}))
    assert (flaw_points(bare), virtue_points(bare)) == (None, None)
    steps = {c.step for c in FinishSteps(checks=CHARACTER_CHECKS).check(bare)}
    assert steps.isdisjoint(ON_POINTS)


def test_nothing_else_writes_what_a_character_holds():
    """Every Command takes and drops through `rules/taking.py`. A plain edit
    carries the whole record, so it names no field."""
    writes = re.compile(
        r"""\bTakenEntry\(|\bvirtues_and_flaws\s*=[^=]|["']virtues_and_flaws["'](?!: F)"""
    )
    package = Path(armarius.__file__).parent
    found = {
        path.relative_to(package).as_posix()
        for folder in ("commands", "remote", "rules", "seats", "store")
        for path in (package / folder).rglob("*.py")
        if writes.search(path.read_text("utf-8"))
    }
    # A save from before copies had ids is given them as it opens.
    assert found == {"rules/taking.py", "store/schema.py"}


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
    edit(chooser, path, virtues_and_flaws=(TakenEntry(id="vf_redcap"),))
    refused("house_flambeau")
    refused("house_elsewhere")
    refused("vf_redcap")
    refused("house_mercere", ("virtue", "vf_puissant_art", "Creo"))

    assert checklist(chooser, path) == ["☞", "○", *UNSPENT, "✔", "✔"]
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
        picks=picked(("virtue", "vf_puissant_art", "Ignem")),
    )
    edit(chooser, path, stamina=1, abilities=LEAST)
    assert isinstance(send(chooser, path, FinishCreation), Applied)
    refused("house_flambeau")


def test_what_a_house_gave_a_magus_is_marked_once_it_isnt_theirs(
    path: Path, chooser: SingleWriter, strict: bool
):
    """A player may change their character's type, and can't edit away what
    was given: only choosing again takes it back."""
    redcap = TakenEntry(id="vf_redcap")
    edit(chooser, path, type="magus", virtues_and_flaws=(redcap,), stamina=1)
    send(
        chooser,
        path,
        ChooseHouse,
        house="house_mercere",
        picks=picked(("virtue", "vf_puissant_art", "Creo")),
    )
    now, read = held(path)
    turned = replace(now, type="companion")
    asked = Put(actor=ANA, read=read, record=turned, words="Set.")
    assert isinstance(chooser.submit(asked).result(10), Applied)
    assert checklist(chooser, path) == ["✘", "✔", *UNSPENT, "✔", "✔"]
    edit(chooser, path, house=None)
    assert checklist(chooser, path) == ["✘", "✔", *UNSPENT, "✔", "✔"]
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
    assert check(of(joined)) == "○"
    assert check(of(replace(joined, abilities=(odd,)))) == "✘"
    # Nor is it the House's, and so taken back with it, unless it says so.
    unsaid = replace(awareness, grants=(replace(grant, by_house=False),))
    assert check(of(replace(joined, abilities=(unsaid,)))) == "✘"


MIGHT = ("free_virtue", "vf_demonic_might", "")
POWERS = ("free_virtue", "vf_demonic_powers", "")
SIGHT = ("supernatural_virtue", "vf_sight", "")
#: Three Minor ones in place of the Major one.
THREE = tuple(
    ("supernatural_virtue", key, "") for key in ("vf_hex", "vf_luck", "vf_omen")
)
IMMUNE = ("", "vf_greater_immunity", "Disease")
FREE = "Points of Virtues at no cost"
OWED = "Points of Flaws to pay for what it requires"
FURTHER = "Further points of Flaws they may take"
RATE = "Points of Virtues for each of those"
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
        dict[str, int],
    ],
] = {
    "devil_child": (
        56,
        (MIGHT,),
        {("", "vf_devil_child", ""), MIGHT},
        {
            ("", "vf_demonic_blood", ""),
            ("", "vf_puissant_ability", "Guile"),
            ("flaw", "vf_tragic_life", ""),
        },
        set(),
        set(),
        {FREE: 3, FURTHER: 7, RATE: 2},
    ),
    "faerie_doctor": (
        57,
        (),
        {("", "vf_faerie_doctor", ""), ("", "vf_dowsing", "")},
        {
            ("", "vf_wise_one", ""),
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
        {},
    ),
    "nephilim": (
        58,
        (),
        {("", "vf_nephilim", ""), ("", "vf_strong_angelic_heritage", "")},
        {
            ("", "vf_blood_of_the_nephilim", ""),
            IMMUNE,
            ("", "vf_great_characteristic", "Stamina"),
            ("", "vf_great_characteristic", "Strength"),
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
        {OWED: 5, FURTHER: 5, RATE: 2},
    ),
    "spirit_votary": (
        58,
        (SIGHT,),
        {("", "vf_spirit_votary", ""), ("", "vf_second_sight", "")},
        {("", "vf_spiritual_pact", ""), ("flaw", "vf_pagan", ""), SIGHT},
        {"ab_second_sight"},
        {
            ("ab_area_lore", "", 1),
            ("ab_magic_lore", "", 4),
            ("ab_penetration", "", 1),
            ("ab_second_sight", "", 3),
        },
        {},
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
            (grant.choice, taken.id, taken.detail)
            for taken, grant in entries
            if grant and grant.reason == f"{reason} by {label}"
        } == expected
    assert len(entries) == len(free) + len(required)
    grants = [grant for _, grant in entries]
    grants += [grant for held_one in now.abilities for grant in held_one.grants]
    assert {
        (grant.by, grant.by_kind, grant.book, grant.page) for grant in grants if grant
    } == {(f"kind_{name}", True, DE_BOOK, page)}
    assert {held.id for held in now.abilities} == abilities
    # A first point costs no experience, so no line in the ledger pays for it.
    assert {(a.xp, a.granted_xp) for a in now.abilities} <= {(5, 5)}
    assert now.creation_ledger == ()

    chosen, *asked = result.checks
    assert (chosen.mark, chosen.citation.page) == ("✔", page)
    assert {line.label: line.amount for line in chosen.pending} == points
    assert {line.citation.page for line in chosen.pending} <= {page}
    kind = houses.get(f"kind_{name}")
    assert isinstance(kind, MythicCompanionKind)
    assert kind.type_virtue == f"vf_{name}"
    assert {(need.id, need.detail, need.score) for need in kind.minimums} == least
    # None has been reached yet, and a kind that asks for none has no check.
    begun: Mark = "✘" if abilities else "○"
    assert [(check.mark, check.citation.page) for check in asked] == (
        [(begun, page)] if least else []
    )


@pytest.mark.parametrize(
    ("kind", "picks", "mark", "words"),
    [
        (None, (), "○", "None chosen yet"),
        ("kind_devil_child", (), "○", "none chosen yet"),
        ("kind_devil_child", (("free_virtue", "vf_hex", ""),), "✘", "the options"),
        ("kind_devil_child", (MIGHT, ("flaw", "vf_weak", "")), "☞", "is suitable"),
        ("kind_devil_child", (MIGHT, ("flaw", "vf_slip", "")), "✘", "a Major Flaw"),
        ("kind_devil_child", (MIGHT, ("flaw", "vf_sight", "")), "✘", "a Major Flaw"),
        ("kind_devil_child", (MIGHT,), "✔", "Flaw: the catalog has no entry yet"),
        (
            "kind_devil_child",
            (MIGHT, ("flaw", "vf_tragic_life", "")),
            "✔",
            "Flaw: the catalog has no entry yet",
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
    by_it = _from_copy(now.virtues_and_flaws[1].copy_id, "vf_scholar")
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
    send(
        chooser, path, ChooseMythicKind, kind="kind_spirit_votary", picks=picked(*THREE)
    )
    now, _ = held(path)
    kept = tuple(
        replace(taken, id="vf_hex", copy_id="")
        if taken.id in ("vf_luck", "vf_omen")
        else taken
        for taken in now.virtues_and_flaws
    )
    edit(chooser, path, virtues_and_flaws=kept)
    check = checks_of(chooser, path)[0]
    assert (check.mark, "vf_hex, which can be" in check.words) == ("✘", True)
    # Three alike in all but which copy each is count once too.
    hexed = next(taken for taken in kept if taken.id == "vf_hex")
    rest = tuple(taken for taken in kept if taken.id != "vf_hex")
    awry = replace(hexed, id="ab_awareness")
    now, _ = held(path)
    for copies, mark, words in (
        ((hexed,) * 3, "✘", "vf_hex, which can be taken only once"),
        ((awry,), "✘", "Awareness isn't one"),
        (
            tuple(replace(hexed, id=key) for _, key, _ in (*THREE, SIGHT)),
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
    left = Catalog({k: e for k, e in houses.entries.items() if k != "vf_luck"})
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
    refused("kind_devil_child", ("elsewhere", "vf_hex", ""))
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
