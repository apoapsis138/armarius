"""The roll engine (ADR 0044): a roll kind's declared sources, run over
one roll context, give its Breakdown. The Casting Score is the first roll
kind on it."""

from __future__ import annotations

import ast
import inspect
import random
from dataclasses import dataclass, field
from pathlib import Path

import pytest

from ars_magica_manager.models import Character, Modifier, Saga, VirtueFlawInstance
from ars_magica_manager.rules import (
    casting,
    dice,
    effects,
    lab,
    penetration,
    realms,
    roll_engine,
    scores,
    stages,
)
from ars_magica_manager.rules.breakdown import Breakdown, Line
from tests.casting_score_cases import CASES, magus, vf

EXPECTED = {
    "plain": (23, (("Creo", 10, None), ("Ignem", 8, None), ("Stamina", 2, None), ("Aura (Magic 3)", 3, None))),
    "puissant": (23, (("Creo", 13, None), ("Ignem", 8, None), ("Stamina", 2, None), ("Aura (Magic 0)", 0, None))),
    "focus": (28, (("Creo", 10, None), ("Ignem", 8, None), ("Stamina", 2, None), ("Aura (Magic 0)", 0, None), ("Magical Focus (Ignem again)", 8, None))),
    "deficient": (22, (("Creo", 10, None), ("Ignem", 8, None), ("Stamina", 2, None), ("Aura (Magic 2)", 2, None), ("Deficient Form", None, 0.5))),
    "deficient requisite": (18, (("Creo", 10, None), ("Ignem (requisite Auram)", 6, None), ("Stamina", 2, None), ("Aura (Magic 0)", 0, None), ("Deficient Form", None, 0.5))),
    "condition": (19, (("Creo", 10, None), ("Creo -2", -2, None), ("Ignem", 8, None), ("Stamina", 2, None), ("Aura (Magic 1)", 1, None))),
    "puissant and condition": (26, (("Creo", 10, None), ("Ignem", 11, None), ("Ignem +3", 3, None), ("Stamina", 2, None), ("Aura (Magic 0)", 0, None))),
    "aligned aura": (28, (("Creo", 10, None), ("Ignem", 8, None), ("Stamina", 2, None), ("Aura (Magic 4)", 4, None), ("Aura aligned with Ignem", 4, None))),
    "aligned with a requisite": (26, (("Creo", 10, None), ("Ignem (requisite Auram)", 6, None), ("Stamina", 2, None), ("Aura (Magic 4)", 4, None), ("Aura aligned with Auram", 4, None))),
    "unaligned aura": (24, (("Creo", 10, None), ("Ignem", 8, None), ("Stamina", 2, None), ("Aura (Magic 4)", 4, None))),
    "divine aura": (11, (("Creo", 10, None), ("Ignem", 8, None), ("Stamina", 2, None), ("Aura (Divine 3)", -9, None))),
    "infernal aura": (12, (("Rego", 4, None), ("Ignem", 8, None), ("Stamina", 2, None), ("Aura (Infernal 2)", -2, None))),
    "ritual": (21, (("Rego", 4, None), ("Ignem", 8, None), ("Stamina", 2, None), ("Aura (Magic 0)", 0, None), ("2 extra pawns of vis", 4, None), ("Artes Liberales", 2, None), ("Philosophiae", 1, None))),
    "ceremonial": (28, (("Creo", 10, None), ("Ignem", 8, None), ("Stamina", 2, None), ("Aura (Magic 0)", 0, None), ("Artes Liberales", 2, None), ("Philosophiae", 1, None), ("Ceremonial props", 5, None))),
    "fast": (10, (("Creo", 10, None), ("Ignem", 8, None), ("Stamina", 2, None), ("Aura (Magic 0)", 0, None), ("Fast casting", -10, None))),
    "vis": (37, (("Creo", 10, None), ("Ignem", 8, None), ("Stamina", 2, None), ("Aura (Magic 0)", 0, None), ("2 pawns of vis, dedicated", 8, None), ("2 pawns of vis", 4, None), ("1 pawns of vis, Infernal", 5, None))),
    "words and gestures": (23, (("Creo", 10, None), ("Ignem", 8, None), ("Stamina", 2, None), ("Encumbrance", -3, None), ("Aura (Magic 0)", 0, None), ("Exaggerated gestures", 1, None), ("Spell Mastery", 2, None), ("Talisman attunement", 3, None))),
    "afflicted tongue": (19, (("Creo", 10, None), ("Ignem", 8, None), ("Stamina", 2, None), ("Aura (Magic 0)", 0, None), ("Loud words", 1, None), ("Afflicted Tongue", -2, None))),
    "mute": (10, (("Creo", 10, None), ("Ignem", 8, None), ("Stamina", 2, None), ("Aura (Magic 0)", 0, None), ("Mute", -10, None))),
    "ritual unspoken": (17, (("Rego", 4, None), ("Ignem", 8, None), ("Stamina", 2, None), ("Aura (Magic 0)", 0, None), ("Artes Liberales", 2, None), ("Philosophiae", 1, None))),
    "method caster": (18, (("Creo", 10, None), ("Ignem", 8, None), ("Stamina", 2, None), ("Aura (Magic 0)", 0, None), ("Method Caster", 3, None), ("Poor Formulaic Magic", -5, None))),
    "spontaneous": (23, (("Creo", 10, None), ("Ignem", 8, None), ("Stamina", 2, None), ("Aura (Magic 3)", 3, None))),
}  # fmt: skip


def _context() -> roll_engine.RollContext:
    return roll_engine.RollContext(
        roller=magus(vf("vf_method_caster"), vf("vf_deficient_form", form="ignem"))
    )


def _virtues(ctx: roll_engine.RollContext, _n: int) -> list[effects.Effect]:
    found = effects.collect(scores.sources(ctx.roller), "casting_total")
    return [e for e in found if e.modifier.activity in (None, "formulaic")]


def test_a_roll_kind_adds_its_sources_lines_in_order_then_its_effects():
    kind = roll_engine.RollKind[int](
        "sample",
        sources=(
            lambda _ctx, n: [Line("First", amount=n)],
            lambda _ctx, _n: [Line("Second", amount=2), Line("Third", amount=-1)],
        ),
        effects=_virtues,
    )
    found = roll_engine.run(kind, _context(), 5)
    assert found.total == 5 + 2 - 1 + 3
    assert [(line.label, line.amount, line.multiplier) for line in found.lines] == [
        ("First", 5, None),
        ("Second", 2, None),
        ("Third", -1, None),
        ("Method Caster", 3, None),
        ("Deficient Form", None, 0.5),
    ]


class _Fixed(random.Random):
    def __init__(self, faces: list[int]) -> None:
        self._faces = iter(faces)

    def randrange(self, *args: object, **kwargs: object) -> int:
        return next(self._faces)


def test_roll_throws_the_die_applies_botch_cap_and_returns_lines():
    """A botch totals no more than 0, or the sum when it is below 0 (DE p. 7)."""
    kind = roll_engine.RollKind[int, None]("sample", sources=(_amount,))

    plain = roll_engine.roll(kind, None, 3, _Fixed([7]))
    assert plain.total == 10
    assert plain.die == dice.DieResult(value=7, faces=(7,))
    assert not plain.botched
    assert [(line.label, line.amount) for line in plain.lines] == [("Sum", 3)]

    botched_pos = roll_engine.roll(kind, None, 3, _Fixed([0, 0]))
    assert botched_pos.total == 0
    assert botched_pos.botched

    botched_neg = roll_engine.roll(kind, None, -2, _Fixed([0, 0]))
    assert botched_neg.total == -2
    assert botched_neg.botched


def test_a_kind_s_botch_dice_read_the_computed_breakdown():
    """A count that hangs on a computed line reads it, not the rules again."""
    kind = roll_engine.RollKind[int, None](
        "reads its lines",
        sources=(_amount,),
        botch_dice=lambda _ctx, _n, found: len(found.lines) + int(found.total),
    )
    rolled = roll_engine.roll(kind, None, 2, _Fixed([0, 5, 5, 0]))
    assert rolled.die.botch_faces == (5, 5, 0)


def test_roll_supports_no_botch_simple_callable_botch_dice_and_simple_only_saga():
    no_botch = roll_engine.RollKind[int, None](
        "no-botch", sources=(_amount,), botch_dice=0
    )
    zero = roll_engine.roll(no_botch, None, 4, _Fixed([0]))
    assert zero.total == 4
    assert not zero.botched
    assert zero.die.botch_faces == ()

    simple_kind = roll_engine.RollKind[int, None](
        "simple", sources=(_amount,), stress=False
    )
    ten = roll_engine.roll(simple_kind, None, 4, _Fixed([0]))
    assert ten.total == 14
    assert not ten.die.stress

    dynamic = roll_engine.RollKind[int, None](
        "dynamic", sources=(_amount,), botch_dice=lambda _ctx, n, _found: n
    )
    botch = roll_engine.roll(dynamic, None, 3, _Fixed([0, 5, 5, 0]))
    assert botch.botched
    assert botch.die.botch_faces == (5, 5, 0)

    seated = roll_engine.RollKind[int, roll_engine.SagaOnly](
        "seated", sources=(_amount,)
    )
    as_simple = roll_engine.roll(seated, roll_engine.SagaOnly(_SIMPLE), 3, _Fixed([0]))
    assert as_simple.total == 13
    assert not as_simple.die.stress

    override_simple = roll_engine.roll(dynamic, None, 3, _Fixed([0]), stress=False)
    assert override_simple.total == 13
    assert not override_simple.die.stress


_SIMPLE = Saga(id="s", name="Simple", rule_options={"simple_dice_only": True})


def test_the_die_takes_its_saga_from_the_roll_context():
    kind = roll_engine.RollKind[None]("sample", sources=())
    context = roll_engine.RollContext(roller=magus(), saga=_SIMPLE)
    rolled = roll_engine.roll(kind, context, None, _Fixed([0]))
    assert not rolled.die.stress
    assert rolled.total == 10


def test_a_context_whose_saga_rolls_stress_dice_still_botches():
    stressed = Saga(id="o", name="Stress")
    rolled = roll_engine.roll(
        roll_engine.RollKind[None]("sample", sources=()),
        roll_engine.RollContext(roller=magus(), saga=stressed),
        None,
        _Fixed([0, 0]),
    )
    assert rolled.die.stress and rolled.botched
    seated = roll_engine.roll(
        roll_engine.RollKind[int, roll_engine.SagaOnly]("seated", sources=(_amount,)),
        roll_engine.SagaOnly(stressed),
        3,
        _Fixed([0, 0]),
    )
    assert seated.die.stress and seated.botched


def test_roll_takes_no_second_saga_that_could_disagree_with_its_context():
    assert "saga" not in inspect.signature(roll_engine.roll).parameters


def test_roll_takes_no_botch_dice_past_its_kind():
    assert "botch_dice" not in inspect.signature(roll_engine.roll).parameters


def test_roll_notifies_listening_rng_and_propagates_deferred_die():
    class Spy(_Fixed):
        def __init__(self, faces: list[int]) -> None:
            super().__init__(faces)
            self.botch_counts: list[int] = []
            self.made: list[dice.DieResult] = []

        def rolling(self, label: str) -> None:
            pass

        def throwing(self, throw: dice.Throw) -> None:
            pass

        def taking_botch_dice(self, count: int) -> None:
            self.botch_counts.append(count)

        def die_made(self, die: dice.DieResult) -> None:
            self.made.append(die)

    kind = roll_engine.RollKind[int, None]("sample", sources=(_amount,), botch_dice=2)
    spy = Spy([0, 4, 0])
    rolled = roll_engine.roll(kind, None, 3, spy)
    assert spy.botch_counts == [2]
    assert spy.made == [rolled.die]

    class Defer(Exception):
        pass

    class Deferred(random.Random):
        def randrange(self, *args: object, **kwargs: object) -> int:
            raise Defer

    with pytest.raises(Defer):
        roll_engine.roll(kind, None, 3, Deferred())


def _amount(_context: object, n: int) -> list[Line]:
    return [Line("Sum", amount=n)]


@dataclass
class _Entry:
    id: str = "vf_both"
    name: str = "Both"
    type: str = "Flaw"
    modifiers: list[Modifier] = field(default_factory=list)


def test_an_effect_with_an_amount_and_a_multiplier_halves_once():
    # A halving applies to the total once (DE p. 125), however many lines
    # carry the effect that halves it.
    both = effects.Effect(
        "character",
        _Entry(),
        VirtueFlawInstance(vf_id="vf_both"),
        Modifier("casting_total", amount=4, multiplier=0.5),
        None,
        4,
    )
    kind = roll_engine.RollKind[int](
        "sample",
        sources=(lambda _ctx, n: [Line("First", amount=n)],),
        effects=lambda _ctx, _n: [both],
    )
    found = roll_engine.run(kind, _context(), 6)
    assert found.total == 10
    assert [(line.label, line.amount, line.multiplier) for line in found.lines] == [
        ("First", 6, None),
        ("Both", 4, None),
        ("Both", None, 0.5),
    ]
    assert casting.casting_total(found, 0) == 5


#: What applies a multiplier: the roll engine only lists them, or the
#: casting total would apply each one twice.
FINISHERS = frozenset({"combine", "finish", "finished"})


def finishing_calls(source: str) -> list[str]:
    """The calls in `source` that finish a total (FINISHERS)."""
    called = [
        node.func.attr if isinstance(node.func, ast.Attribute) else node.func.id
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute | ast.Name)
    ]
    return [name for name in called if name in FINISHERS]


def _function_source(module_source: str, name: str) -> str:
    found = next(
        node
        for node in ast.walk(ast.parse(module_source))
        if isinstance(node, ast.FunctionDef) and node.name == name
    )
    return ast.unparse(found)


def test_the_roll_engine_lists_a_multiplier_and_only_roll_finishes_a_total():
    source = Path(roll_engine.__file__).read_text(encoding="utf-8")
    assert finishing_calls(_function_source(source, "run")) == [], (
        "roll_engine.run lists each multiplier as a line and leaves it to "
        "the total's stages (roll_engine.roll after the die, casting.finish, "
        "lab._finished): don't call effects.combine or stages.finish there."
    )
    assert finishing_calls(source) == finishing_calls(
        _function_source(source, "roll")
    ), "Only roll_engine.roll runs a total's stages, after the die."


def test_a_breakdown_becomes_a_records_terms_without_its_multipliers():
    found = Breakdown(
        total=4,
        lines=[
            Line("Creo", amount=3),
            Line("Aura", amount=1),
            Line("Half", multiplier=0.5),
        ],
    )
    assert roll_engine.to_terms(found) == (("Creo", 3), ("Aura", 1))


def test_botch_dice_add_up_their_own_sources():
    kind = roll_engine.BotchKind[int](
        "sample", sources=(lambda _c, _n: 1, lambda _c, n: n)
    )
    assert roll_engine.count_dice(kind, None, 3) == 4


def _foreign_aura(context: roll_engine.RollContext | None, _inputs: int) -> int:
    """DE p. 227: a non-Magic aura's level in botch dice."""
    if context is None or context.aura_realm == realms.HERMETIC:
        return 0
    return context.aura


@pytest.mark.parametrize(("realm", "expected"), [("Divine", 4), (realms.HERMETIC, 1)])
def test_a_botch_dice_source_reads_the_roll_context(realm: str, expected: int) -> None:
    kind = roll_engine.BotchKind[int](
        "sample", sources=(lambda _c, _n: 1, _foreign_aura)
    )
    context = roll_engine.RollContext(
        roller=Character(id="c", name="C", type="magus"), aura=3, aura_realm=realm
    )
    assert roll_engine.count_dice(kind, context, 0) == expected


def test_the_context_holds_the_rollers_conditions():
    context = roll_engine.RollContext(
        roller=CASES["condition"]()[0], aura=3, aura_realm="Magic", aura_kind="Ignem"
    )
    assert [c.name for c in context.conditions] == ["Creo -2"]


@pytest.mark.parametrize("name", sorted(CASES))
def test_the_casting_score_from_a_roll_context_reads_as_before(name: str) -> None:
    magus, technique, form, terms = CASES[name]()
    context = roll_engine.RollContext(
        roller=magus,
        aura=terms.pop("aura", 0),
        aura_realm=terms.pop("aura_realm", realms.HERMETIC),
        aura_kind=terms.pop("aura_kind", ""),
    )
    score = casting.casting_score_in(context, technique, form, **terms)
    lines = tuple((line.label, line.amount, line.multiplier) for line in score.lines)
    assert (score.total, lines) == EXPECTED[name]


def test_the_casting_scores_sources_are_declared_in_one_roll_kind():
    assert isinstance(casting.CASTING_SCORE, roll_engine.RollKind)
    assert casting.CASTING_SCORE.sources
    assert isinstance(casting.CASTING_BOTCH_DICE, roll_engine.BotchKind)


def test_the_lab_total_and_penetration_are_roll_kinds():
    assert isinstance(lab.LAB_TOTAL, roll_engine.RollKind)
    assert lab.LAB_TOTAL.sources and lab.LAB_TOTAL.effects
    assert isinstance(penetration.PENETRATION_BONUS, roll_engine.RollKind)
    assert penetration.PENETRATION_BONUS.sources


@pytest.mark.parametrize("name", sorted(CASES))
def test_the_casting_score_reads_as_before(name: str) -> None:
    magus, technique, form, terms = CASES[name]()
    score = casting.casting_score(magus, technique, form, **terms)
    lines = tuple((line.label, line.amount, line.multiplier) for line in score.lines)
    assert (score.total, lines) == EXPECTED[name]


def test_a_roll_with_no_multiplier_or_stage_shows_no_working():
    kind = roll_engine.RollKind[int, None]("sample", sources=(_amount,))
    rolled = roll_engine.roll(kind, None, 7, _Fixed([6]))
    assert (rolled.total, rolled.worked) == (13, ())


def _halved(_context: None, n: int) -> list[Line]:
    return [Line("Sum", amount=n), Line("Deficient Form", multiplier=0.5)]


def test_a_multiplier_line_halves_the_total_after_the_die():
    """A Deficiency halves the Casting Total, die and all, rounded down
    (DE p. 125; Through the Aegis p. 78): (7 + 6) / 2 = 6.5, so 6."""
    kind = roll_engine.RollKind[int, None]("sample", sources=(_halved,))
    rolled = roll_engine.roll(kind, None, 7, _Fixed([6]))
    assert rolled.total == 6
    assert [(w.stage.name, w.before, w.after) for w in rolled.worked] == [
        ("Halve", 13, 6)
    ]


@pytest.mark.parametrize(
    ("score", "expected"),
    [
        # A botch counts no die and is no higher than 0 (DE p. 7): halving
        # 9 gives 4, which the botch holds at 0.
        (9, 0),
        # Below 0 the botch keeps the sum (DE p. 7), halved and rounded
        # down (DE pp. 6, 125): -3 / 2 = -1.5, so -2, still not above 0.
        (-3, -2),
    ],
)
def test_a_halving_never_lifts_a_botch_above_zero(score: int, expected: int):
    kind = roll_engine.RollKind[int, None]("sample", sources=(_halved,))
    rolled = roll_engine.roll(kind, None, score, _Fixed([0, 0]))
    assert rolled.botched
    assert rolled.total == expected


def test_a_stage_after_the_die_divides_score_and_die():
    """A spontaneous spell with a stress die: (score + die) / 2, rounded
    down (DE p. 214): (11 + 6) / 2 = 8.5, so 8."""
    kind = roll_engine.RollKind[int, None]("sample", sources=(_amount,))
    divide = stages.divide("Divided by 2", 2)
    rolled = roll_engine.roll(kind, None, 11, _Fixed([6]), after=[divide])
    assert rolled.total == 8
    assert [w.stage.name for w in rolled.worked] == ["Divide"]


def _halved_and_raised(_context: None, n: int) -> list[Line]:
    return [*_halved(None, n), Line("Affinity with Ignem", multiplier=1.5)]


def test_a_halving_and_an_increase_run_in_stage_order_each_rounded_once():
    """Halve, rounded down (DE p. 125), then Affinity's half again, rounded
    up (DE p. 69): (7 + 6) / 2 = 6.5, so 6; 6 x 1.5 = 9. The other order
    would give 13 x 1.5 = 19.5, so 20, then 10."""
    kind = roll_engine.RollKind[int, None]("sample", sources=(_halved_and_raised,))
    rolled = roll_engine.roll(kind, None, 7, _Fixed([6]))
    assert rolled.total == 9
    assert [(w.stage.name, w.after) for w in rolled.worked] == [
        ("Halve", 6),
        ("Increase", 9),
    ]


def test_an_increase_rounds_up_once_after_the_halving():
    """(5 + 6) / 2 = 5.5, so 5 (DE p. 125); 5 x 1.5 = 7.5, rounded up to 8
    (DE p. 69)."""
    kind = roll_engine.RollKind[int, None]("sample", sources=(_halved_and_raised,))
    assert roll_engine.roll(kind, None, 5, _Fixed([6])).total == 8


def _raised(_context: None, n: float) -> list[Line]:
    return [Line("Sum", amount=n), Line("Affinity with Ignem", multiplier=1.5)]


def test_a_fractional_sum_reaches_an_increase_unrounded():
    """Each stage rounds once (DE p. 6): 2.5 + a non-botching 0 is 2.5,
    x 1.5 = 3.75, rounded up to 4 (DE p. 69); rounding the sum first would
    give 2 x 1.5 = 3."""
    kind = roll_engine.RollKind[float, None]("sample", sources=(_raised,))
    rolled = roll_engine.roll(kind, None, 2.5, _Fixed([0, 5]))
    assert not rolled.botched
    assert rolled.total == 4


def test_a_stage_passed_in_and_a_multiplier_line_run_in_stage_order():
    """Divide first (DE p. 214), then the Deficiency's halving (DE p. 125):
    (11 + 6) / 2 = 8.5, so 8; 8 / 2 = 4."""
    kind = roll_engine.RollKind[int, None]("sample", sources=(_halved,))
    divide = stages.divide("Divided by 2", 2)
    rolled = roll_engine.roll(kind, None, 11, _Fixed([6]), after=[divide])
    assert rolled.total == 4
    assert [(w.stage.name, w.after) for w in rolled.worked] == [
        ("Divide", 8),
        ("Halve", 4),
    ]


def test_a_botchs_cap_is_the_last_stage_of_its_working():
    """The working ends where the total does: halving 9 gives 4, and the
    botch holds it at 0 (DE p. 7)."""
    kind = roll_engine.RollKind[int, None]("sample", sources=(_halved,))
    rolled = roll_engine.roll(kind, None, 9, _Fixed([0, 0]))
    assert [(w.stage.name, w.after) for w in rolled.worked] == [
        ("Halve", 4),
        ("Cap", 0),
    ]
    assert rolled.worked[-1].after == rolled.total


def test_a_negative_fractional_botchs_working_ends_at_its_total():
    """-1.5 rounds down to -2 (DE p. 6) and the botch keeps it (DE p. 7):
    the cap, the working's last stage, shows the same -2."""
    rolled = roll_engine.roll(
        roll_engine.RollKind[float, None]("sample", sources=(_amount,)),
        None,
        -1.5,
        _Fixed([0, 0]),
    )
    assert rolled.worked[-1].after == rolled.total == -2
