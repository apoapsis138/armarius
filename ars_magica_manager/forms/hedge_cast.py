"""Cast a Power (More on a hedge wizard): one casting rolled by the
tradition's own rule (rules.hedge_casting): the Casting Score, the die the
rule rolls, divided as it says, against the effect's level or Ease
Factor; a botch's zeroes give Warping Points (DE pp. 227, 389), and the result
goes in the Diary. Each tradition's rule is data on its catalog record
(Hedge Magic RE and the other books), so one form casts them all."""

from __future__ import annotations

import random
from dataclasses import replace
from typing import Any

from .. import (
    diaries,
    roll_record,
    scene_aura,
    seasons,
    table_rolls,
    vis,
    warping_response,
)
from .. import entered_dice as entering
from ..commands import Form, Then, notes
from ..dice_text import die_text as dice_words
from ..dice_text import simple as dice_simple
from ..form_spec import DialogField
from ..markup import escape
from ..models import CastingRule, Character, Saga, TraditionDef
from ..rules import casting as hermetic_casting
from ..rules import creation_access as access
from ..rules import dice, realms
from ..rules import folk_witches as fw
from ..rules import hedge_casting as hc
from ..rules.breakdown import Breakdown
from . import cast_ritual

TITLE = "Cast a Power"
#: Cast a Power's own help page.
HELP_ID = "hedge-cast"


def _rules(character: Character) -> list[tuple[TraditionDef, int, str]]:
    """(tradition, rule index, the choice's value) for every casting rule
    of the character's traditions that Cast a Power rolls."""
    return [
        (t, i, f"{t.id}|{i}")
        for t in access.traditions_of(character)
        for i, rule in enumerate(t.casting)
        if hc.plain_casting(rule)
    ]


def _chosen(character: Character, values: dict[str, Any]):
    """The tradition, rule and casting the form's values name."""
    for tradition, index, key in _rules(character):
        if key == values.get("rule"):
            rule = tradition.casting[index]
            castings = hc.castings(character, tradition, rule)
            casting = next(
                (c for c in castings if c.label == values.get("casting")),
                castings[0] if castings else None,
            )
            return tradition, rule, casting
    return None, None, None


def fields(saga: Saga, character: Character) -> list[DialogField]:
    found = _rules(character)
    aura, realm = scene_aura.aura_now(saga, character)
    castings: list[tuple[str, str]] = []
    for tradition, index, _key in found:
        for c in hc.castings(character, tradition, tradition.casting[index]):
            if (c.label, c.label) not in castings:
                castings.append((escape(c.label), c.label))
    return [
        DialogField(
            "rule",
            "Way of casting",
            "select",
            found[0][2] if found else None,
            options=[
                (f"{escape(t.name)}: {escape(t.casting[i].name)}", key)
                for t, i, key in found
            ],
        ),
        DialogField(
            "casting",
            "Arts or Ability used",
            "select",
            castings[0][1] if castings else None,
            options=castings,
            hint="What the casting adds, as the tradition's chapter lists it.",
        ),
        DialogField(
            "level",
            "Level or Ease Factor",
            "int",
            0,
            hint="The effect's level (its guideline), or the Ease Factor the "
            "rule rolls against.",
        ),
        DialogField("aura", "Aura", "int", aura, hint="Where it is cast."),
        DialogField(
            "aura_realm",
            "Aura realm",
            "select",
            realm,
            options=[(r, r) for r in realms.aura_realms(saga, realm)],
        ),
        DialogField("vis", "Pawns of vis", "int", 0),
        *_effect_vis_fields(saga, character),
    ]


def _heals(character: Character, values: dict[str, Any]) -> bool:
    """Whether the form's casting is a folk witch's healing, whose effect
    costs vis of its own (Hedge Magic RE pp. 35, 38)."""
    tradition, _rule, casting = _chosen(character, values)
    return (
        tradition is not None
        and tradition.chapter == fw.CHAPTER
        and casting is not None
        and casting.label in fw.EFFECT_VIS_FORMS
    )


def _effect_vis_fields(saga: Saga, character: Character) -> list[DialogField]:
    """What a folk witch's healing heals, on whom, and whose vis pays for
    the effect, shown only while the casting is Healing or Animal Healing."""

    def shown(values: dict[str, Any]) -> bool:
        return _heals(character, values)

    def familiar_shown(values: dict[str, Any]) -> bool:
        # Animal Healing spends Animal vis already, on any animal.
        return shown(values) and values.get("casting") != fw.ANIMAL_HEALING

    places = cast_ritual.vis_places(saga, character)
    return [
        DialogField(
            "heals",
            "It heals",
            "select",
            fw.HEALS_WOUND,
            options=[
                ("A wound", fw.HEALS_WOUND),
                ("A Fatigue level", fw.HEALS_FATIGUE),
            ],
            hint="Ease Factor 6, 9, 12 or 15: a Light to an Incapacitating "
            "Wound, or Winded to Dazed.",
            show_if=shown,
        ),
        DialogField(
            "on_familiar",
            "On their familiar (Animal vis)",
            "check",
            False,
            show_if=familiar_shown,
        ),
        DialogField(
            "effect_vis_from",
            "The effect's vis from",
            "select",
            places[0][1] if places else vis.CHARACTER,
            options=places,
            hint="The healing's own vis, besides any Pawns of vis above; "
            "without it the power has no effect.",
            show_if=shown,
        ),
    ]


def _effect_cost(
    character: Character, values: dict[str, Any]
) -> tuple[str, int] | None:
    """(Form, pawns) the chosen healing's effect costs; None when the
    casting's effect costs no vis. Raises ValueError for an Ease Factor the
    book gives no healing."""
    if not _heals(character, values):
        return None
    _tradition, _rule, casting = _chosen(character, values)
    assert casting is not None
    return fw.effect_vis(
        casting.label,
        values.get("level") or 0,
        fatigue=values.get("heals") == fw.HEALS_FATIGUE,
        familiar=bool(values.get("on_familiar")),
    )


def _effect_vis_store(values: dict[str, Any]) -> str:
    """Whose vis pays for the healing's effect (vis.PLACES)."""
    return values.get("effect_vis_from") or vis.CHARACTER


def _held(saga: Saga, character: Character, values: dict[str, Any], form: str) -> int:
    pool = vis.pool_of(saga, character, _effect_vis_store(values))
    return pool.get(form.lower(), 0)


def _spend_effect_vis(saga: Saga, character: Character, values: dict[str, Any]) -> str:
    """Pay the healing's own vis, whatever the roll (p. 38), from the store
    chosen: the words the cast's line ends with ("" when it costs none).
    Vis gone since the form was checked (dice entered later) is not
    spent, and the power has no effect."""
    cost = _effect_cost(character, values)
    if cost is None:
        return ""
    form, spent = cost
    if _held(saga, character, values, form) < spent:
        return f" Short of its {spent} pawns of {form} vis: the power has no effect."
    pool = vis.pool_of(saga, character, _effect_vis_store(values))
    vis.pay(pool, {form: spent})
    return f" Spends {spent} pawns of {form} vis on the effect."


def problem(saga: Saga, character: Character, values: dict[str, Any]) -> str | None:
    tradition, rule, casting = _chosen(character, values)
    if tradition is None or rule is None:
        return "Choose the way of casting."
    if casting is None:
        return f"{escape(character.name)} has no Art or Ability this rule uses."
    if (values.get("vis") or 0) < 0:
        return "Pawns of vis can't be fewer than 0."
    try:
        cost = _effect_cost(character, values)
    except ValueError:
        return (
            f"{escape(casting.label)}'s Ease Factor is 6, 9, 12 or 15: a Light, "
            "Medium, Heavy or Incapacitating Wound, or Winded to Dazed."
        )
    if cost is None:
        return None
    if _effect_vis_store(values) not in [
        place for _label, place in cast_ritual.vis_places(saga, character)
    ]:
        return (
            "That vis isn't theirs to spend here: pay from their own, their "
            "laboratory's, or the covenant's with covenant rights."
        )
    form, pawns = cost
    held = _held(saga, character, values, form)
    if held < pawns:
        return (
            f"{escape(casting.label)} at Ease Factor {values.get('level')} takes "
            f"{pawns} pawns of {form} vis, and there are {held}: without it the "
            "power has no effect."
        )
    return None


def cast(
    saga: Saga,
    character: Character,
    values: dict[str, Any],
    rng: random.Random | None = None,
) -> list[str] | Then:
    """Roll the casting, write it in the Diary, and give Warping for a
    botch's zeroes; when they set off Vituperation, the question whether
    to resist it follows (warping_response)."""
    rng = rng or table_rolls.dice()
    tradition, rule, casting = _chosen(character, values)
    assert tradition is not None and rule is not None and casting is not None
    level = values.get("level") or 0
    aura, realm = values.get("aura") or 0, values.get("aura_realm") or realms.HERMETIC
    pawns = values.get("vis") or 0
    score = hc.casting_score(
        character,
        tradition,
        rule,
        casting.uses,
        aura=aura,
        aura_realm=realm,
        vis_pawns=pawns,
        saga=saga,
    )
    botch_dice = hc.botch_dice(
        tradition,
        rule,
        level=level,
        vis_pawns=pawns,
        aura=aura,
        aura_realm=realm,
        realm=hc.power_realm(
            character, tradition, rule, casting.uses, aura=aura, aura_realm=realm
        ),
        character=character,
        uses=casting.uses,
    )
    # A familiar's Golden Cord takes dice off any magic, never to none (DE
    # p. 267).
    cord = hermetic_casting.golden_cord(saga, character)
    if botch_dice > 1 and cord:
        botch_dice = max(1, botch_dice - cord)
    zeroes = 0
    thrown: dice.DieResult | None = None
    if rule.die == "none":
        die_text, value = "no die", 0
    elif rule.die == "simple":
        value = dice.simple_die(rng)
        thrown = dice_simple(value)
        die_text = dice_words(thrown)
    else:
        rolled = thrown = dice.stress_die(rng, botch_dice, saga=saga)
        value = rolled.value
        zeroes = rolled.botches
        # The one dice line's words: each doubling and the botch dice.
        die_text = dice_words(rolled)
    total = hc.casting_total(
        rule, int(score.total), value, times=hermetic_casting.multiplier(score)
    )
    against = "Ease Factor" if rule.against != "level" else "level"
    result = hc.outcome(rule, total, level)
    table_rolls.record(
        roll_of(character, casting.label, score, thrown, total, rule, level, result)
    )
    if zeroes:
        verdict = "It botches."
    elif result.works:
        verdict = "It works" + (", for a Fatigue level." if result.fatigue else ".")
    else:
        verdict = "It fails."
    effect_vis = _spend_effect_vis(saga, character, values)
    line = (
        f"{casting.label} ({rule.name}): Casting Score {int(score.total)}, "
        f"{die_text}{hermetic_casting.times_text(score)}: {total} against "
        f"{against} {level}. {verdict}{effect_vis}"
    )
    # Entered dice: the line, the Diary's too, ends with who entered them.
    line = table_rolls.marked(line)
    told = [line]
    diaries.write(
        saga.current_year,
        saga.current_season,
        f"Cast: {casting.label}",
        line,
        characters=[character],
    )
    if zeroes:
        # A botch on a supernatural power: a Warping Point a zero (DE pp. 227,
        # 389). An infernalist is asked about Vituperation next (RoP: The
        # Infernal p. 95); a hedge tradition's own answer is rolled at once.
        warping_response.unless_kept(character)
        warped = seasons.add_warping(saga, character, zeroes)
        told += warped.lines
        shown = [escape(t) for t in told]
        follow = warping_response.respond_or_ask(
            saga, character, warped, rng, aura=aura, told=shown, help_id=HELP_ID
        )
        if isinstance(follow, Form):
            return Then(follow, told=tuple(shown))
        told += follow
    return notes(*(escape(t) for t in told))


def roll_of(
    character: Character,
    what: str,
    score: Breakdown,
    die: dice.DieResult | None,
    total: int,
    rule: CastingRule,
    level: int,
    result: hc.Outcome,
) -> roll_record.Roll:
    """The casting's roll as the standard card keeps it: a botch counts as
    zero; within the rule's failure margin it works for a Fatigue level.
    Against a level it is a cast (DE p. 213), against an Ease Factor a
    check in an Ease Factor's words (DE p. 7)."""
    botched = die is not None and die.botched
    roll = roll_record.casting_roll(
        character.name,
        what,
        score,
        die,
        0 if botched else total,
        against=level,
        divisor=rule.divisor,
    )
    works = result.works and not botched
    fatigue = int(result.fatigue)
    if rule.against == "level":
        return roll_record.casting_verdict(roll, cast=works, fatigue=fatigue)
    if works and roll.total < level:  # within the margin: it works, tiring
        said = f"Succeeds, short by {level - roll.total}"
        cost = roll_record.fatigue_words(fatigue)
        said += f": costs {cost}" if cost else ""
    else:
        said = roll_record.ease_verdict(
            roll.total, level, botch=roll_record.botch_of(die)
        )
    return replace(roll, verdict=said, kind=roll_record.CHECK)


def cast_form(saga: Saga, character: Character) -> Form:
    def build(on: Saga, source: random.Random) -> Form:
        caster = entering.found(on.character(character.id))
        return Form(
            f"{TITLE}: {escape(caster.name)}",
            lambda: fields(on, caster),
            lambda values: cast(on, caster, values, source),
            validate=lambda values: problem(on, caster, values),
            save_label="Cast",
            help_id=HELP_ID,
        )

    return table_rolls.rolled(
        saga, build, character_id=character.id, where=character.name
    )
