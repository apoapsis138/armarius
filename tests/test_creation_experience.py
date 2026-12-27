"""Creation's Characteristics and the experience of the years before a magus's:
what each costs, what each step gives and what going over is marked as."""

from __future__ import annotations

import itertools
import tempfile
from dataclasses import dataclass, field, replace
from pathlib import Path

import pytest
from conftest import INFO, made_up_pack
from creation_kit import (
    ADVICE,
    ANA,
    APPRENTICE,
    ASKED,
    CHILDHOOD,
    LATER,
    LEAST,
    LEVELS,
    NATIVE,
    ON_POINTS,
    P48,
    PRICE,
    RANKED,
    SERVED,
    SPELLS,
    SUITED,
    UNSPENT,
    XP,
    bought,
    drawn,
    edit,
    everything,
    held,
    marks,
    path_fixture,  # noqa: F401
    saga_at,
    seed,
    send,
    stages_fixture,  # noqa: F401
    stands,
    strict_fixture,  # noqa: F401
    writer_fixture,  # noqa: F401
    xp_of,
)
from hypothesis import example, given
from hypothesis import strategies as st

from armarius.catalog import (
    Catalog,
    load_definitive_edition,
)
from armarius.commands import (
    AbilitySpend,
    Applied,
    BuyCharacteristics,
    Desk,
    FinishCreation,
    Put,
    RecordsRead,
    RefundCreationXp,
    Refused,
    Result,
    SetAllCreationXp,
    SetCreationXp,
    SingleWriter,
    SpendCreationXp,
    TakeStartingSpell,
)
from armarius.records import (
    CHARACTERISTICS,
    AbilityXp,
    ArtXp,
    Character,
    Characteristic,
    CreationSpend,
    Grant,
    TakenEntry,
)
from armarius.rules import (
    NO_AURA,
    Check,
    Mark,
    RuleContext,
    ability_score,
    art_total,
    spends_of,
)
from armarius.rules.dice import SeededDice
from armarius.store import SagaReader


def standing(scores: dict[str, int]) -> tuple[Mark, int]:
    """The mark for `scores` with 7 points to spend, and the points left."""
    left = 7 - sum(PRICE[score] for score in scores.values())
    return left_over(left, begun=any(scores.values())), left


def left_over(left: int, *, begun: bool) -> Mark:
    return ("☞" if begun else "○") if left > 0 else "✘" if left else "✔"


SPELL_LEVELS = 120


_WHO = st.sampled_from(("buys", "edits", "rules"))


#: No record can hold a score past 3, so only a Command can ask for one.
_SCORE = st.tuples(
    _WHO, st.sampled_from(CHARACTERISTICS), st.integers(-3, 3)
) | st.tuples(
    st.just("buys"), st.sampled_from(CHARACTERISTICS), st.sampled_from((-5, -4, 4, 5))
)


_XP = st.tuples(_WHO, st.sampled_from(sorted(XP)), st.integers(0, 160))


_SET = st.tuples(st.just("sets"), st.sampled_from(sorted(XP)[1:]), st.integers(0, 160))


_REFUND = st.tuples(st.just("refunds"), st.just(""), st.integers(0, 3))


_SPELL = st.tuples(_WHO, st.sampled_from(sorted(LEVELS)), st.integers(0, 1))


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
        elif who == "sets":
            self.xp[name] = max(0, self.xp[name] + value - self.paid(name))
            if value != self.paid(name):
                names = [each for each, _ in self.spends]
                at = names.index(name) if name in names else len(names)
                others = [each for each in self.spends if each[0] != name]
                self.spends = [*others[:at], (name, value), *others[at:]]
                self.spends = [each for each in self.spends if each[1]]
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
            found.append((left_over(left, begun=bool(self.paid(budget))), left))
        # They have the least a magus must, and not all that is recommended.
        found += [("✔", None), ("☞", None)]
        paid_for = [name for name, _ in self.spends if name in LEVELS]
        left = SPELL_LEVELS - sum(LEVELS[spell] for spell in paid_for)
        found.append((left_over(left, begun=bool(paid_for)), left))
        # No Creo, 1 in Magic Theory, and 3 (DE p. 44).
        ignem = max(n for n in range(200) if xp_of(n, 1) <= self.xp[APPRENTICE])
        limit = ignem + self.scores["intelligence"] + 1 + 3
        found += [
            ("✘", None)
            for spell in paid_for
            if spell in self.spells and LEVELS[spell] > limit
        ]
        found.append(("✔", 0))  # No year since apprenticeship.
        # 140 experience points make a score of 7, and at 35 none is above 6.
        most = max(xp for budget, xp in self.xp.items() if budget != APPRENTICE)
        found.append(("✘" if most >= 140 else "✔", None))
        if any(self.xp[budget] != self.paid(budget) for budget in XP):
            found.append(("☞", None))
        if set(self.spells) != set(paid_for):
            found.append(("☞", None))
        return [*found, ("✔", None), ("✔", None)]


def ask(writer: SingleWriter, path: Path, who: str, name: str, value: int) -> Result:
    """One move of the property below."""
    if who == "refunds":
        return send(writer, path, RefundCreationXp, line=value)
    if who == "sets":
        target, detail = XP[name][1]
        row = AbilitySpend(target=target, detail=detail, amount=value)
        return send(writer, path, SetCreationXp, budget=name, spends=(row,))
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
            BuyCharacteristics,
            scores={_characteristic(name): value},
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
    steps=st.lists(_SCORE | _XP | _SET | _SPELL | _REFUND, max_size=12),
    strict=st.booleans(),
)
@example(steps=[("rules", "stamina", 3), ("buys", "stamina", 4)], strict=False)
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
    a storyguide's edit by hand, which may give experience or a spell no budget
    paid for: that is advice."""
    with tempfile.TemporaryDirectory() as folder:
        path = saga_at(Path(folder), strict=strict)
        writer = SingleWriter(path, dice=SeededDice(1220), catalog=drawn())
        writer.admit("ana", "player")
        edit(writer, path, type="magus", house="house_plain", year_of_birth=SERVED)
        edit(writer, path, abilities=LEAST, virtues_and_flaws=SUITED)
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
                if check.step not in (*ON_POINTS, *ASKED, *ADVICE)
            ]
            assert stands == expected.marks()
            if strict and any(mark == "✘" for mark, _ in stands):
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
        context = RuleContext(saga=INFO, character=now, place=NO_AURA, catalog=drawn())
        if art:
            return now.arts[0].xp, art_total(context, "creo", P48).total
        return now.abilities[0].xp, ability_score(context, now.abilities[0])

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
    assert isinstance(bought, Applied) and marks(bought) == ["○", "☞", "○", "✔"]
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
    # specialty goes with the last of the experience.
    lowered = replace(given, xp=20, specialty="Alertness")
    trained = AbilityXp(id="ab_swim", xp=5, specialty="Rivers")
    for target, amount in (("ab_awareness", 30), ("ab_swim", 5)):
        paying = {"budget": CHILDHOOD, "target": target, "amount": amount}
        send(writer, path, SpendCreationXp, **paying)
    edit(writer, path, abilities=(lowered, trained))
    for _ in range(2):
        assert isinstance(send(writer, path, RefundCreationXp, line=0), Applied)
    assert held(path)[0].abilities == (replace(lowered, xp=5),)

    edit(writer, path, stamina=1, virtues_and_flaws=RANKED)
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


def test_a_table_sets_what_one_step_pays_for_or_nothing(
    path: Path, writer: SingleWriter
):
    """Each Ability named has just that much from the step, whatever it had,
    and one not named keeps its own. One thing wrong and none is saved."""

    def ask(budget: str, *spends: AbilitySpend) -> Result:
        return send(writer, path, SetCreationXp, budget=budget, spends=spends)

    def row(
        target: str, amount: int, detail: str = "", words: str = ""
    ) -> AbilitySpend:
        return AbilitySpend(
            target=target, amount=amount, detail=detail, specialty=words
        )

    tongue = "ab_living_language"
    assert isinstance(ask(NATIVE, row(tongue, 75, "Occitan")), Applied)
    # Another native language, in one move.
    result = ask(NATIVE, row(tongue, 0, "occitan"), row(tongue, 75, "Greek"))
    assert isinstance(result, Applied) and marks(result) == ["✔", "○", "○", "✔"]
    ask(CHILDHOOD, row("ab_swim", 10, words="Rivers"), row("ab_awareness", 35))
    given = Grant(reason="Taught by a friend", book="House Rules", page=9)
    swim = AbilityXp(id="ab_swim", xp=15, granted_xp=5, grants=(given,))
    others = tuple(a for a in held(path)[0].abilities if a.id != "ab_swim")
    edit(writer, path, abilities=(*others, swim))
    assert isinstance(ask(LATER, row("ab_swim", 20, words="Lakes")), Applied)
    assert isinstance(ask(CHILDHOOD, row("ab_swim", 5, words="Lakes")), Applied)
    now, _ = held(path)
    assert now.abilities == (
        AbilityXp(id=tongue, detail="Greek", xp=75),
        AbilityXp(id="ab_awareness", xp=35),
        replace(swim, xp=30, specialty="Lakes"),
    )
    assert [(each.budget, each.target, each.amount) for each in spends_of(now)] == [
        (NATIVE, tongue, 75),
        (CHILDHOOD, "ab_swim", 5),
        (CHILDHOOD, "ab_awareness", 35),
        (LATER, "ab_swim", 20),
    ]
    with SagaReader.open(path) as saga:
        assert "The Early Childhood experience of Darius was set: Swim 5." in {
            entry.words for entry in saga.diary()
        }

    before = everything(path)
    first = row("ab_awareness", 1)
    for budget, bad, words in (
        (CHILDHOOD, row("ab_guile", -1), "Guile: Experience must not be negative."),
        (CHILDHOOD, row("ab_guile", 0, words="Lies"), "Guile: Give it some xp before"),
        (CHILDHOOD, row("ab_awareness", 2), "Awareness is there twice."),
        (CHILDHOOD, row("creo", 5), "can't be spent on that."),
        (CHILDHOOD, row("ab_elsewhere", 5), "no such Art or Ability"),
        (NATIVE, row("ab_dead_language", 75, "Latin"), "can't be spent on that."),
        (NATIVE, row("ab_dead_language", 0, "Latin"), "can't be spent on that."),
        ("stage_after_apprenticeship", row("ab_guile", 5), "opens"),
        ("stage_elsewhere", row("ab_guile", 5), "no such creation budget"),
    ):
        refused = ask(budget, first, bad)
        assert isinstance(refused, Refused) and refused.reason == "invalid"
        assert words in refused.words and "elsewhere" not in refused.words
        assert everything(path) == before
        steps = {NATIVE: (row(tongue, 60, "Greek"),), budget: (first, bad)}
        assert send(writer, path, SetAllCreationXp, budgets=steps) == refused
        assert everything(path) == before
    nothing = ask(CHILDHOOD)
    assert nothing == Refused("invalid", "No Ability was named.")
    assert everything(path) == before

    # Several steps at once, each on what the one before it left.
    steps = {
        CHILDHOOD: (row("ab_swim", 0), row("ab_awareness", 0)),
        LATER: (row("ab_swim", 0), row("ab_awareness", 5, words="Alertness")),
    }
    assert isinstance(send(writer, path, SetAllCreationXp, budgets=steps), Applied)
    now, _ = held(path)
    assert now.abilities == (
        AbilityXp(id=tongue, detail="Greek", xp=75),
        AbilityXp(id="ab_awareness", xp=5, specialty="Alertness"),
        replace(swim, xp=5),
    )


def test_an_ability_saved_in_two_cases_has_a_row_for_each(
    path: Path, request: pytest.FixtureRequest
):
    """None of what paid for the first is taken for the second."""
    tongue = "ab_living_language"
    first = AbilityXp(id=tongue, detail="Greek", xp=75)
    second = AbilityXp(id=tongue, detail="greek", xp=10)
    paid = CreationSpend(budget=NATIVE, target=tongue, detail="Greek", amount=75)
    now, _ = held(path)
    seed(path, replace(now, abilities=(first, second), creation_ledger=(paid,)))
    writer: SingleWriter = request.getfixturevalue("writer")

    def ask(*amounts: tuple[int, str]) -> object:
        spends = tuple(
            AbilitySpend(target=tongue, amount=amount, detail=detail, specialty="")
            for amount, detail in amounts
        )
        asked = send(writer, path, SetCreationXp, budget=NATIVE, spends=spends)
        assert isinstance(asked, Applied)
        return held(path)[0].abilities

    def move(*amounts: tuple[str, int, str]) -> object:
        """Set what each budget pays for in one Ability, in turn."""
        steps = {
            budget: (AbilitySpend(target=tongue, amount=amount, detail=detail),)
            for budget, amount, detail in amounts
        }
        moved = send(writer, path, SetAllCreationXp, budgets=steps)
        assert isinstance(moved, Applied)
        return held(path)[0].abilities

    assert ask((0, "greek")) == (first, second)
    # Emptied by one step, it still is the one the next step names, in a third
    # case too, which goes to whichever was listed first.
    moved = (replace(first, xp=10), second)
    assert move((NATIVE, 0, "Greek"), (LATER, 10, "GREEK")) == moved
    assert move((LATER, 0, "Greek"), (NATIVE, 75, "Greek")) == (first, second)
    assert ask((0, "Greek"), (5, "greek")) == (replace(second, xp=15),)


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
    send(writer, path, BuyCharacteristics, scores={"stamina": 1})
    edit(writer, path, abilities=LEAST[2:], virtues_and_flaws=RANKED)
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
    # The first step gives 75, of which 60 were spent already.
    stands: list[Mark] = ["☞", *UNSPENT[1:]]
    at = (NATIVE, CHILDHOOD, LATER).index(budget)
    stands[at] = "☞" if at else "✔"
    if marked is not None:
        stands[marked] = "✘"
    assert marks(result) == stands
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
    changed = later(1195, "vf_wealthy", "vf_taught")
    assert changed.budget is not None
    assert [(line.source_id, line.amount) for line in changed.budget.lines] == [
        *((LATER, 300), ("vf_wealthy", 100), ("vf_taught", 60))
    ]
    assert left(later(1195, "vf_poor")) == 200  # DE p. 141
    assert (later(1195, spent=300).mark, later(1196, spent=300).mark) == ("✔", "✘")
    assert later(1195, "vf_taught", spent=360).mark == "✔"
    unknown = later(None)
    assert (unknown.mark, left(unknown)) == ("☞", 0)
    assert unknown.words.endswith("Their year of birth gives it.")
    assert (later(1220).mark, later(1220).words) == ("✔", "")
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
        send(writer, path, BuyCharacteristics, scores={"stamina": 1})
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
        assert marks(paid) == ["○", "○", "✔", "○", "✔"]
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
        assert marks(within) == [*UNSPENT[:3], "✔", "✔"]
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
        send(writer, path, BuyCharacteristics, scores={"stamina": 1})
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


@pytest.mark.parametrize("score", PRICE)
def test_a_score_costs_what_the_table_says(
    path: Path, writer: SingleWriter, score: int
):
    assert (
        bought(send(writer, path, BuyCharacteristics, scores={"stamina": score}))[1]
        == 7 - PRICE[score]
    )
    assert bought(send(writer, path, BuyCharacteristics, scores={"stamina": 0}))[1] == 7
    with SagaReader.open(path) as saga:
        said = [entry.words for entry in saga.diary() if "bought" in entry.words]
    # Nothing changed, nothing said.
    assert said == [
        f"Stamina {paid} was bought for Darius."
        for paid in ((f"{score:+d}", "0") if score else ())
    ]


def test_no_characteristic_is_kept_past_three_by_anyone(
    path: Path, writer: SingleWriter
):
    """DE p. 48. A Command that buys one is refused, and no edit, the
    storyguide's own included, can hold one to be saved."""
    ends = {"presence": -3, "stamina": 3}
    assert isinstance(send(writer, path, BuyCharacteristics, scores=ends), Applied)
    waiting = BuyCharacteristics(
        actor=ANA, read=RecordsRead({}), character_id="", scores=ends
    )
    ends["stamina"] = 0
    assert waiting.scores == {"presence": -3, "stamina": 3}
    now, before = held(path)[0], everything(path)
    for actor, score in itertools.product((ANA, Desk()), (-4, 4)):
        asked = {"presence": 0, "stamina": score}
        refused = send(writer, path, BuyCharacteristics, actor=actor, scores=asked)
        words = "Stamina must be from -3 to +3."
        assert refused == Refused("invalid", words) and everything(path) == before
        with pytest.raises(ValueError, match=r"^Stamina must be from -3 to \+3\.$"):
            replace(now, stamina=score)
