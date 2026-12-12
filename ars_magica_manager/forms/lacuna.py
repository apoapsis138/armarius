"""More's Cast in a Lacuna on a magus's Known Spells: a spell cast in a
city, from a lacuna or in the Dominion, ceremonially or not -- the Casting
Score the place gives, the ceremony's time in its prepared space, and a
roll of it, cast calmly or not (DE pp. 213, 225). No UI in here, and nothing
kept. The rules and their pages are rules.lacunae's (HoH:S pp. 57-60; DE pp.
99, 217-218) and rules.casting's.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from typing import Any

from .. import catalog, roll_record, table_rolls
from .. import entered_dice as entering
from .. import spells as spl
from ..arts import FORMS, TECHNIQUES
from ..commands import Command, Form, Refuse, notes
from ..form_spec import DialogField, calm_tick, focus_tick, pairs
from ..markup import BULLET, a_or_an, escape
from ..models import Character, KnownSpell, Saga, Spell
from ..rules import casting, casting_virtues, lacunae, magical_focus
from ..rules.breakdown import Breakdown

TITLE = "Cast in a Lacuna"
HELP_ID = "cast-in-lacuna"
#: The spell choice for a Spontaneous spell, its Arts and level typed.
SPONTANEOUS = "spontaneous"
#: A Ritual's Cast calmly tick: its own, as it starts ticked.
RITUAL_CALM = "calm_ritual"
REALM_LABELS = {
    lacunae.NO_AURA: "No aura (the commonest)",
    "Magic": "A Magic aura",
    "Faerie": "A Faerie aura",
    "Infernal": "An Infernal aura",
}
PROP_LABELS = (
    "No props",
    "+1 gemstones and tiny items",
    "+2 small props",
    "+3 medium props",
    "+4 large props",
    "+5 props too large to move",
)


def _known(saga: Saga, magus: Character) -> list[tuple[KnownSpell, Spell]]:
    found = []
    for known in magus.spells_known:
        spell = catalog.find_spell(saga, known.spell_id)
        if spell is not None and spell.level is not None:
            found.append((known, spell))
    return found


def _chosen(
    saga: Saga, magus: Character, values: dict[str, Any]
) -> tuple[KnownSpell, Spell] | None:
    """The known spell chosen (None: a Spontaneous spell)."""
    key = values.get("spell") or SPONTANEOUS
    return next(((k, s) for k, s in _known(saga, magus) if k.spell_id == key), None)


def _int(values: dict[str, Any], key: str, default: int = 0) -> int:
    found = values.get(key)
    return found if isinstance(found, int) else default


def _may_ceremony(saga: Saga, magus: Character, values: dict[str, Any]) -> bool:
    """A Spontaneous spell, or a Formulaic one with Ceremonial Casting
    Mastery, by a magus with Artes Liberales or Philosophiae (DE pp. 218,
    226)."""
    if not casting.can_ceremonial(magus):
        return False
    chosen = _chosen(saga, magus, values)
    if chosen is None:
        return True
    known, spell = chosen
    mastery = casting.mastery_counts(known.mastery_abilities)
    return not spell.ritual and bool(mastery.get(casting.CEREMONIAL_CASTING))


def _ceremonial(saga: Saga, magus: Character, values: dict[str, Any]) -> bool:
    return bool(values.get("ceremonial")) and _may_ceremony(saga, magus, values)


def _focus_fields(
    saga: Saga, magus: Character, spontaneous: Callable[[dict[str, Any]], bool]
) -> list[DialogField]:
    """The "Within my Focus" tick for a Spontaneous spell or a Depends one,
    when the magus has a Magical Focus (DE p. 94)."""
    if not casting_virtues.has_focus(magus):
        return []

    def asked(values: dict[str, Any]) -> bool:
        chosen = _chosen(saga, magus, values)
        return spontaneous(values) or (
            chosen is not None and magical_focus.asks(magus, chosen[0])
        )

    return [focus_tick(asked)]


def lacuna_fields(saga: Saga, magus: Character) -> list[DialogField]:
    """What Cast in a Lacuna asks."""
    spells = [
        (f"{s.name} ({s.technique} {s.form} {s.level})", k.spell_id)
        for k, s in _known(saga, magus)
    ]
    spells.append(("A Spontaneous spell", SPONTANEOUS))

    def spontaneous(values: dict[str, Any]) -> bool:
        return _chosen(saga, magus, values) is None

    def ritual(values: dict[str, Any]) -> bool:
        chosen = _chosen(saga, magus, values)
        return chosen is not None and chosen[1].ritual

    def formulaic(values: dict[str, Any]) -> bool:
        return not spontaneous(values) and not ritual(values)

    def in_lacuna(values: dict[str, Any]) -> bool:
        return bool(values.get("in_lacuna"))

    def plain(values: dict[str, Any]) -> bool:
        return not ritual(values) and not _ceremonial(saga, magus, values)

    return [
        DialogField(
            "spell",
            "Spell",
            "select",
            spells[0][1],
            options=spells,
            required=True,
            fills=lambda _values: {"in_focus": False},
        ),
        DialogField(
            "technique",
            "Technique",
            "select",
            "Creo",
            options=pairs(TECHNIQUES),
            show_if=spontaneous,
        ),
        DialogField(
            "form",
            "Form",
            "select",
            "Animal",
            options=pairs(FORMS),
            show_if=spontaneous,
        ),
        DialogField(
            "level",
            "Level wanted",
            "int",
            5,
            show_if=spontaneous,
            hint="A fatiguing Spontaneous spell: (score + stress die) / 2.",
        ),
        *_focus_fields(saga, magus, spontaneous),
        DialogField(
            "city_aura",
            "The city's Dominion",
            "int",
            lacunae.CITY_DOMINION,
            hint="Most cities have a Dominion of 3: -9 to a Hermetic Casting "
            "Score (HoH:S p. 58).",
        ),
        DialogField(
            "in_lacuna",
            "Cast from a lacuna",
            "check",
            True,
        ),
        DialogField(
            "realm",
            "The lacuna's aura",
            "select",
            lacunae.NO_AURA,
            options=[(REALM_LABELS[r], r) for r in lacunae.LACUNA_REALMS],
            show_if=in_lacuna,
        ),
        DialogField(
            "lacuna_aura",
            "Its aura's strength",
            "int",
            1,
            show_if=lambda v: in_lacuna(v) and bool(v.get("realm")),
        ),
        DialogField(
            "target_in_dominion",
            "Target within the Dominion",
            "check",
            False,
            show_if=in_lacuna,
            hint="A lacuna helps only a spell at a target outside the Dominion "
            "(HoH:S p. 57).",
        ),
        DialogField(
            "ceremonial",
            "Cast ceremonially",
            "check",
            False,
            show_if=lambda v: _may_ceremony(saga, magus, v),
            hint="+ Artes Liberales + Philosophiae and props, in place of words "
            "and gestures (DE p. 218).",
        ),
        DialogField(
            "props",
            "Props",
            "select",
            "0",
            options=[(label, str(i)) for i, label in enumerate(PROP_LABELS)],
            show_if=lambda v: _ceremonial(saga, magus, v),
        ),
        DialogField(
            "space",
            "Prepared space",
            "select",
            "none",
            options=[
                (f"{space.label} ({space.minutes} min a magnitude)", space.key)
                for space in lacunae.SPACES
            ],
            show_if=lambda v: _ceremonial(saga, magus, v),
        ),
        DialogField(
            "words",
            "Words",
            "select",
            "Firm",
            options=pairs(casting.WORDS),
            show_if=plain,
            hint="Subtle gestures and quiet words (-7) or neither (-15) keep "
            "witnesses from seeing a magus (HoH:S p. 58).",
        ),
        DialogField(
            "gestures",
            "Gestures",
            "select",
            "Bold",
            options=pairs(casting.GESTURES),
            show_if=plain,
        ),
        calm_tick(formulaic),
        calm_tick(ritual, ritual=True, key=RITUAL_CALM),
    ]


def _validate(values: dict[str, Any]) -> str | None:
    for key, label in (
        ("city_aura", "The city's Dominion"),
        ("lacuna_aura", "An aura's strength"),
    ):
        if _int(values, key) < 0 or _int(values, key) > 10:
            return f"{label} is 0 to 10."
    if values.get("spell") == SPONTANEOUS and _int(values, "level", 1) < 1:
        return "A Spontaneous spell's level is 1 or more."
    return None


def _aura(values: dict[str, Any], *, in_lacuna: bool | None = None) -> tuple[str, int]:
    return lacunae.casting_aura(
        _int(values, "city_aura", lacunae.CITY_DOMINION),
        in_lacuna=bool(values.get("in_lacuna")) if in_lacuna is None else in_lacuna,
        lacuna_realm=str(values.get("realm") or lacunae.NO_AURA),
        lacuna_aura=_int(values, "lacuna_aura"),
        target_in_dominion=bool(values.get("target_in_dominion")),
    )


def _score(
    saga: Saga,
    magus: Character,
    values: dict[str, Any],
    realm: str,
    aura: int,
) -> Breakdown:
    ceremonial = _ceremonial(saga, magus, values)
    how: dict[str, Any] = {
        "words": str(values.get("words") or "Firm"),
        "gestures": str(values.get("gestures") or "Bold"),
        "ceremonial": ceremonial,
        "props": int(str(values.get("props") or "0")) if ceremonial else 0,
    }
    chosen = _chosen(saga, magus, values)
    if chosen is None:
        return casting.casting_score(
            magus,
            str(values.get("technique") or "Creo"),
            str(values.get("form") or "Animal"),
            aura=aura,
            aura_realm=realm,
            spontaneous=True,
            focus=magical_focus.counts(None, bool(values.get("in_focus"))),
            **how,
        )
    known, spell = chosen
    return casting.spell_casting_score(
        magus,
        spell,
        aura=aura,
        aura_realm=realm,
        mastery=known.mastery_score,
        mastery_abilities=casting.mastery_counts(known.mastery_abilities),
        focus=magical_focus.counts(known, bool(values.get("in_focus"))),
        **how,
    )


def _level(saga: Saga, magus: Character, values: dict[str, Any]) -> int:
    chosen = _chosen(saga, magus, values)
    if chosen is None:
        return max(1, _int(values, "level", 5))
    return int(chosen[1].level or 0)


def _calm(chosen: tuple[KnownSpell, Spell] | None, values: dict[str, Any]) -> bool:
    if chosen is None:
        return False
    return bool(values.get(RITUAL_CALM if chosen[1].ritual else "calm"))


def _simple_die(saga: Saga, magus: Character, values: dict[str, Any]) -> bool:
    chosen = _chosen(saga, magus, values)
    return chosen is not None and casting.takes_simple_die(
        calm=_calm(chosen, values),
        mastery=chosen[0].mastery_score,
        ritual=chosen[1].ritual,
    )


def _botch_dice(
    saga: Saga, magus: Character, values: dict[str, Any], realm: str, aura: int
) -> int:
    chosen = _chosen(saga, magus, values)
    mastery = chosen[0].mastery_score if chosen is not None else 0
    vis = (spl.vis_cost(chosen[1]) or 0) if chosen is not None else 0
    return casting.botch_dice(
        calm=_calm(chosen, values),
        vis_pawns=vis,
        aura_realm=realm,
        aura=aura,
        mastery=mastery,
        golden_cord=casting.golden_cord(saga, magus),
        virtues_flaws=magus.virtues_flaws,
        magus=magus,
        saga=saga,
    )


def _aura_text(realm: str, aura: int) -> str:
    if realm == lacunae.DOMINION:
        return f"the Dominion {aura}"
    if not aura:
        return "no aura"
    return f"{a_or_an(realm)} aura of {aura}"


def lines(saga: Saga, magus: Character, values: dict[str, Any]) -> list[str]:
    """What the casting is, plain."""
    realm, aura = _aura(values)
    score = _score(saga, magus, values, realm, aura)
    level = _level(saga, magus, values)
    times = casting.times_text(score)
    said = [f"Casting Score {int(score.total)} in {_aura_text(realm, aura)}."]
    if values.get("in_lacuna"):
        city_realm, city = _aura(values, in_lacuna=False)
        outside = int(_score(saga, magus, values, city_realm, city).total)
        if values.get("target_in_dominion"):
            said.append(
                "Its target is within the Dominion: the lacuna doesn't spare it "
                "the Dominion's penalty."
            )
        else:
            said.append(f"Outside the lacuna, in the Dominion: {outside}.")
    chosen = _chosen(saga, magus, values)
    # The die needed comes through the Casting Total itself, so a Deficient
    # Art's halving after the die counts (TtA p. 78).
    if chosen is None:
        need = casting.die_needed(score, level, spontaneous=True)
        said.append(
            f"Spontaneous, fatiguing: (score + stress die) / 2{times} must reach "
            f"{level}; the die must reach {need}."
        )
    elif chosen[1].ritual:
        sum_ = "(score + stress die)" + times if times else "score + stress die"
        said.append(
            f"Ritual: {sum_} against {level}; the die must reach "
            f"{casting.die_needed(score, level)} (long-term Fatigue as it falls "
            "short)."
        )
    else:
        sum_ = "(score + die)" + times if times else "score + die"
        said.append(
            f"Formulaic: {sum_} against {level}; the die must reach "
            f"{casting.die_needed(score, level)}, or "
            f"{casting.die_needed(score, level - 10)} with a Fatigue level."
        )
    if _ceremonial(saga, magus, values):
        magnitudes = casting.magnitude(level)
        space = str(values.get("space") or "none")
        choreography = lacunae.has_choreography(magus)
        minutes = lacunae.ceremony_minutes(magnitudes, space, choreography)
        said.append(
            f"The ceremony: {minutes} minutes for {magnitudes} magnitude(s) "
            f"({lacunae.minutes_per_magnitude(space, choreography)} a magnitude"
            + (", Mystical Choreography" if choreography else "")
            + "); a spell no greater than the magnitudes the time spent allows."
        )
    if _simple_die(saga, magus, values):
        said.append("Cast calmly: a simple die, no botch dice.")
    else:
        botch = _botch_dice(saga, magus, values, realm, aura)
        said.append(f"{botch} botch {'die' if botch == 1 else 'dice'} on a stress die.")
    areas = lacunae.found_areas(magus)
    if areas:
        said.append(f"Lacunae found: {', '.join(areas)}.")
    return said


def _live(saga: Saga, magus: Character):
    def live(values: dict[str, Any]) -> str:
        return "\n".join(
            f"{BULLET} {escape(line)}" for line in lines(saga, magus, values)
        )

    return live


def roll(
    saga: Saga, magus: Character, values: dict[str, Any], rng: random.Random
) -> list[str]:
    """The casting roll, said: nothing is kept but its record on the roll
    card."""
    realm, aura = _aura(values)
    score = _score(saga, magus, values, realm, aura)
    level = _level(saga, magus, values)
    die = casting.casting_die(
        rng,
        simple=_simple_die(saga, magus, values),
        botches=_botch_dice(saga, magus, values, realm, aura),
        saga=saga,
    )
    chosen = _chosen(saga, magus, values)

    def record(
        total: int, *, cast: bool, fatigue: int, long_term: bool = False
    ) -> None:
        made = roll_record.casting_roll(
            magus.name,
            chosen[1].name if chosen is not None else "a Spontaneous spell",
            score,
            die,
            total,
            against=level,
            divisor=1 if chosen is not None else 2,
        )
        table_rolls.record(
            roll_record.casting_verdict(
                made, cast=cast, fatigue=fatigue, long_term=long_term
            )
        )

    if die.botched:
        record(0, cast=False, fatigue=0)
        return notes(
            f"Die 0 with {die.botches} botch(es) in {_aura_text(realm, aura)}: the "
            "spell botches; each 0 is a Warping Point (DE p. 227)."
        )
    times = casting.times_text(score)
    if chosen is None:
        total = casting.spontaneous_total(score, die.value)
        cast = total >= level
        record(total, cast=cast, fatigue=1)
        return notes(
            f"({int(score.total)} + {die.value}) / 2{times} = {total} against "
            f"{level}: "
            + ("cast" if cast else "the spell fails")
            + ", for a Fatigue level."
        )
    total = casting.casting_total(score, die.value)
    if chosen[1].ritual:
        outcome = casting.ritual_outcome(total, level)
    else:
        outcome = casting.formulaic_outcome(total, level)
    cost = casting.fatigue_levels(
        outcome.fatigue,
        magus.virtues_flaws,
        "ritual" if chosen[1].ritual else "formulaic",
    )
    record(total, cast=outcome.cast, fatigue=cost, long_term=outcome.long_term)
    return notes(
        (
            f"({int(score.total)} + {die.value}){times}"
            if times
            else f"{int(score.total)} + {die.value}"
        )
        + f" = {total} against {level}: "
        + ("cast" if outcome.cast else "the spell fails")
        + (
            f", {cost} {'long-term ' if outcome.long_term else ''}Fatigue level(s)."
            if cost
            else "."
        ),
        f"Penetration before its Ability: {total - level}." if outcome.cast else "",
    )


def lacuna_form(
    saga: Saga, magus: Character | None, rng: random.Random | None = None
) -> Command:
    """More's Cast in a Lacuna: the calculator; Roll rolls it once."""
    if magus is None or magus.type != "magus":
        return Refuse(TITLE, "Only a magus casts Hermetic spells.")
    magus_id = magus.id

    def build(on: Saga, source: random.Random) -> Form:
        caster = entering.found(on.character(magus_id))
        return Form(
            f"{TITLE}: {escape(caster.name)}",
            lambda: lacuna_fields(on, caster),
            lambda values: roll(on, caster, values, source),
            validate=_validate,
            live=_live(on, caster),
            save_label="Roll",
            cancel_label="Close",
            help_id=HELP_ID,
            inspector="The Casting",
        )

    return table_rolls.rolled(
        saga, build, rng=rng, character_id=magus_id, where=magus.name
    )
