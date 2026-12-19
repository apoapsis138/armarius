"""Harm from more than weapons: injuries, poisons, diseases, deprivation
and, with the Lords of Men option, bruises.

- **Injury** (DE p. 407): a damage bonus + stress die (one botch die, a
  botch doing nothing) against Soak + stress die; the excess is read on the
  Damage Table for the character's Size. Heat and corrosion multiply their
  bonus by how much of the body they cover (x1 a hand, x2 a limb, x3 half
  the body, x4 immersion); falling does +1 per two feet, doubled on a hard
  surface and halved on a soft one.
- **Poison and disease** (DE p. 406, "Debilitation"; City & Guild pp.
  25-28): a Stamina check (stress die) against the agent's Ease Factor;
  failure inflicts its wound, which heals with Medicine. A disease spirit's
  is a magical attack, resisted by Magic Resistance first.
- **Deprivation** of air (30 seconds), water (a day) or food (three days),
  for some number of those periods (DE p. 407): a Stamina check each period
  against 3, then 1 more each period; a failure costs a Fatigue level
  (long-term for food and water); once unconscious each failure is a Light
  Wound, the next one a level worse.
- **Bruise** (Lords of Men pp. 131-132, an optional rule): the blow's
  excess read on the Damage Table as a bruise, which heals within hours and
  leaves a residual wound when it first improves (Heavy: Light;
  Incapacitating: Medium; Fatal: Incapacitating).
- **Form Bonuses** (DE pp. 206-209): a magus's Form score / 5, rounded up,
  adds to Soak or to the roll resisting harm of that Form: Ignem fire and
  cold, Animal animals' attacks and venoms, Corpus a human's unarmed blow
  and disease, Herbam wooden weapons, herbal poisons and starvation, Terram
  metal or stone weapons and mineral poisons, Aquam water and thirst, Auram
  weather, lightning and suffocation (drowning too), Vim one's own
  spell-casting. They don't stack: where two apply, only the higher counts.
- **Lasting damage** (Art & Academe p. 43, with its own option): an
  Incapacitating crushing wound an injury deals calls for
  rules.serious_damage's Stamina roll against 6.
- **A volcano's hazards** (Hermetic Projects pp. 13-14, with that book in
  play): lava +15, boiling mud +3, the heat within 30 yards of lava +3
  each Diameter, falling rocks in an eruption +5 to +20, and the fumes a
  Stamina check against 6 each Diameter or a Medium Wound. Armour counts
  against lava only while it covers less than half the body.

Pattern: each kind is a Strategy, a function kept in HARMS by its name.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Final, NamedTuple

from .. import sourcebooks
from ..arts import Form
from ..markup import a_or_an
from ..models import BRUISE_SEVERITIES, Character, Saga, Wounds, WoundState
from ..models.character import WOUND_SEVERITIES, BruiseSeverity
from ..models.checked import one_of
from ..models.common import WoundSource, is_one_of
from . import (
    body,
    derived,
    dice,
    disease,
    fatigue,
    living,
    medicine,
    options,
    penetration,
    realms,
    recovery,
    roll_engine,
    serious_damage,
    virtue_states,
)
from .breakdown import Line
from .devotion import capitalised
from .roll_engine import RollContext

SOURCE = (
    "Ars Magica Definitive Edition, Chapter Eleven: Obstacles, Other Perils, "
    "pp. 406-407"
)
BRUISE_SOURCE = "Lords of Men, Chapter Nine: Non-Lethal Combat, pp. 131-132"
BRUISES_OPTION = "bruises"

INJURY: Final = "injury"
POISON: Final = "poison"
DISEASE: Final = "disease"
DEPRIVATION: Final = "deprivation"
BRUISE: Final = "bruise"

#: (name, damage bonus) from the Heat and Corrosion table (DE p. 407).
HEAT: tuple[tuple[str, int], ...] = (
    ("Wood fire", 5),
    ("Boiling water", 3),
    ("Boiling oil", 6),
    ("Molten lead", 9),
    ("Molten iron", 12),
    ("Ice", 1),
    ("Lye", 3),
    ("Quicklime", 6),
    ("Vitriol", 9),
)
#: How much of the body it covers -> the multiple of its bonus.
COVERAGE: tuple[tuple[str, int], ...] = (
    ("A hand or foot", 1),
    ("A limb", 2),
    ("Half the body", 3),
    ("All of it", 4),
)
#: The Impact table's examples (DE p. 407).
IMPACT: tuple[tuple[str, int], ...] = (
    ("Jug dropped from a second floor", 6),
    ("Inside a collapsing wooden house", 15),
    ("Mature tree felled onto the character", 18),
    ("Inside a collapsing stone building", 21),
)
#: (name, Ease Factor, wound) from the Poison table (DE p. 406).
POISONS: tuple[tuple[str, int, str], ...] = (
    ("Adder bite", 6, "light"),
    ("Asp bite", 9, "incapacitating"),
    ("Monkshood", 9, "heavy"),
    ("Arsenic", 9, "medium"),
)
#: A volcano's heat, blows and fumes (Hermetic Projects pp. 13-14).
VOLCANO_BOOK = "HP"
LAVA = "Lava"
VOLCANIC_HEAT: tuple[tuple[str, int], ...] = (
    (LAVA, 15),
    ("Boiling mud", 3),
    ("Heat within 30 yards of lava, a Diameter", 3),
)
VOLCANIC_IMPACT: tuple[tuple[str, int], ...] = (
    ("Falling rocks at an eruption's edge", 5),
    ("Falling rocks at an eruption's heart", 20),
)
VOLCANIC_POISONS: tuple[tuple[str, int, str], ...] = (
    ("Volcanic fumes, a Diameter", 6, "medium"),
)
#: Every preset by name, whichever books are in play.
ALL_PRESETS: dict[str, int] = dict(HEAT + IMPACT + VOLCANIC_HEAT + VOLCANIC_IMPACT)
#: Lava covering this much (half the body) or more gets behind armour.
LAVA_PAST_ARMOUR = 3
#: (name, Ease Factor or None when already resident, wound) for City &
#: Guild's diseases (pp. 27-28): the Ague's Ease Factor is 3, 6 or 9 by
#: the air, continual fever Heavy and other fevers Light or Medium; St.
#: Anthony's Fire escalates each season from Light to Fatal in the fifth.
DISEASES: tuple[tuple[str, int | None, str], ...] = (
    ("The Ague, continual fever (bad air 3)", 3, "heavy"),
    ("The Ague, continual fever (bad air 6)", 6, "heavy"),
    ("The Ague, continual fever (bad air 9)", 9, "heavy"),
    ("The Ague, other fever, Light (bad air 3)", 3, "light"),
    ("The Ague, other fever, Light (bad air 6)", 6, "light"),
    ("The Ague, other fever, Light (bad air 9)", 9, "light"),
    ("The Ague, other fever, Medium (bad air 3)", 3, "medium"),
    ("The Ague, other fever, Medium (bad air 6)", 6, "medium"),
    ("The Ague, other fever, Medium (bad air 9)", 9, "medium"),
    ("Bloody Flux, mild", 3, "medium"),
    ("Bloody Flux", 6, "heavy"),
    ("Bloody Flux, severe", 9, "incapacitating"),
    ("Childbed Fever (a demon; Magic Resistance resists)", 6, "heavy"),
    ("Childbed Fever with complications", 6, "incapacitating"),
    ("Worms (each season)", 6, "medium"),
    ("St. Anthony's Fire, season 1 (magical attack)", 9, "light"),
    ("St. Anthony's Fire, season 2", None, "medium"),
    ("St. Anthony's Fire, season 3", None, "heavy"),
    ("St. Anthony's Fire, season 4", None, "incapacitating"),
    ("St. Anthony's Fire, season 5", None, "dead"),
)
#: (kind, the check's period) for deprivation (DE p. 407).
DEPRIVATIONS: tuple[tuple[str, str], ...] = (
    ("air", "30 seconds"),
    ("water", "a day"),
    ("food", "three days"),
)
FORM_SOURCE = (
    "Ars Magica Definitive Edition, Chapter Seven: Hermetic Magic, Form "
    "Bonuses, pp. 206-209"
)
#: What a blow or burn comes from -> (its label, the Forms whose bonus adds
#: to Soak against it) (DE pp. 208-209).
INJURY_SOURCES: dict[str, tuple[str, tuple[str, ...]]] = {
    "fire": ("Fire or heat", ("Ignem",)),
    "cold": ("Cold or ice", ("Ignem",)),
    "animal": ("An animal's claws, teeth or horns", ("Animal",)),
    "unarmed": ("A human's unarmed blow", ("Corpus",)),
    "wood": ("A wooden weapon or timber", ("Herbam",)),
    "metal_stone": ("A metal or stone weapon, or stone", ("Terram",)),
    "water": ("A jet or wave of water", ("Aquam",)),
    "weather": ("Lightning or other weather", ("Auram",)),
    "own_casting": ("One's own spell-casting gone wrong", ("Vim",)),
}
#: A poison's kind -> (its label, the Forms whose bonus adds to resisting it).
POISON_SOURCES: dict[str, tuple[str, tuple[str, ...]]] = {
    "animal": ("An animal's venom", ("Animal",)),
    "herbal": ("A herbal poison", ("Herbam",)),
    "mineral": ("A mineral poison", ("Terram",)),
}
#: What each table entry comes from (none for corrosion or a clay jug).
PRESET_SOURCES: dict[str, str] = {
    "Wood fire": "fire",
    "Boiling water": "fire",
    "Boiling oil": "fire",
    "Molten lead": "fire",
    "Molten iron": "fire",
    "Ice": "cold",
    "Inside a collapsing wooden house": "wood",
    "Mature tree felled onto the character": "wood",
    "Inside a collapsing stone building": "metal_stone",
    LAVA: "fire",
    "Boiling mud": "fire",
    "Heat within 30 yards of lava, a Diameter": "fire",
    "Falling rocks at an eruption's edge": "metal_stone",
    "Falling rocks at an eruption's heart": "metal_stone",
    "Adder bite": "animal",
    "Asp bite": "animal",
    "Monkshood": "herbal",
    "Arsenic": "mineral",
}
#: Deprivation's Forms: suffocation Auram, thirst Aquam, starvation Herbam,
#: drowning Auram or Aquam, the higher.
DEPRIVATION_FORMS: dict[str, tuple[str, ...]] = {
    "air": ("Auram",),
    "water": ("Aquam",),
    "food": ("Herbam",),
    "drowning": ("Auram", "Aquam"),
}
#: Corpus resists disease, though not aging (DE p. 209).
DISEASE_FORMS: tuple[Form, ...] = ("Corpus",)
SEVERITY_OF_BAND = {
    "Light": "light",
    "Medium": "medium",
    "Heavy": "heavy",
    "Incapacitating": "incapacitating",
    "Dead": "dead",
}
#: The Damage Table's last column: no wound but death (DE p. 404).
DEAD: Final = "dead"


def take_wound(
    wounds: Wounds,
    severity: str,
    source: WoundSource = body.INJURY,
    *,
    crushing: bool | None,
) -> body.Dealt | None:
    """A wound of the Damage Table's `severity` onto `wounds`, handed over
    with its source and whether it crushed (None: the path can't tell);
    its "dead" is death, which is no wound (DE p. 404), and hands over
    nothing."""
    if severity == DEAD:
        body.die(wounds)
        return None
    dealt = body.Dealt(one_of(severity, WOUND_SEVERITIES, "a wound"), source, crushing)
    body.add_wound(wounds, dealt)
    return dealt


def take_back_wound(wounds: Wounds, severity: str) -> None:
    """Take back a wound `take_wound` gave: its "dead" clears the Dead
    mark."""
    if severity == DEAD:
        body.clear_death(wounds)
        return
    body.heal_wound(wounds, one_of(severity, WOUND_SEVERITIES, "a wound"))


def volcanoes(saga: Saga | None) -> bool:
    """Whether a volcano's hazards are offered: Hermetic Projects in play."""
    return sourcebooks.rules_apply(saga, VOLCANO_BOOK)


def heat_table(saga: Saga | None) -> tuple[tuple[str, int], ...]:
    return HEAT + (VOLCANIC_HEAT if volcanoes(saga) else ())


def impact_table(saga: Saga | None) -> tuple[tuple[str, int], ...]:
    return IMPACT + (VOLCANIC_IMPACT if volcanoes(saga) else ())


def poison_table(saga: Saga | None) -> tuple[tuple[str, int, str], ...]:
    return POISONS + (VOLCANIC_POISONS if volcanoes(saga) else ())


def armour_counts(values: dict[str, Any]) -> bool:
    """Whether armour adds to Soak: as ticked, and never against lava
    covering half the body or more (Hermetic Projects p. 14)."""
    covers = int(values.get("coverage") or 1)
    if values.get("preset") == LAVA and covers >= LAVA_PAST_ARMOUR:
        return False
    return bool(values.get("armour", True))


@dataclass
class Harmed:
    """What befell the character, in words, and the wounds it left; an
    injury's handed over as `dealt`."""

    lines: list[str] = field(default_factory=list)
    wounds: list[str] = field(default_factory=list)
    dealt: list[body.Dealt] = field(default_factory=list)


def resisting_form(
    character: Character, forms: tuple[str, ...]
) -> tuple[str, int] | None:
    """The Form whose bonus resists this harm, and the bonus: the highest of
    `forms`, as they don't stack (DE p. 207); None when none helps."""
    bonuses = [(form, derived.form_bonus(character, form)) for form in forms]
    best = max(bonuses, key=lambda pair: pair[1], default=None)
    return best if best is not None and best[1] > 0 else None


def _resisting(character: Character, forms: tuple[str, ...]) -> tuple[int, str]:
    """The Form Bonus and the words naming it (" (Ignem Form Bonus +2)")."""
    found = resisting_form(character, forms)
    if found is None:
        return 0, ""
    return found[1], f" ({found[0]} Form Bonus +{found[1]})"


def _sources(
    table: dict[str, tuple[str, tuple[str, ...]]], key: object
) -> tuple[str, ...]:
    entry = table.get(str(key or ""))
    return entry[1] if entry is not None else ()


def _form_bonus_line(bonus: int) -> list[Line]:
    """The Form Bonus resisting the harm (DE pp. 206-209)."""
    return [Line("Form Bonus", amount=bonus, source=SOURCE)] if bonus else []


def _resisted_lines(context: RollContext, form_bonus: int) -> list[Line]:
    """Stamina, the Form Bonus resisting the harm (DE pp. 406-407), and the
    Wound and Fatigue Penalties, as on every roll (DE pp. 403-404)."""
    stamina = context.roller.characteristics.stamina
    return [
        Line("Stamina", amount=stamina, source=SOURCE),
        *_form_bonus_line(form_bonus),
        *derived.body_lines(context.roller),
    ]


#: A Stamina check against poison, disease or deprivation (DE pp. 406-407).
STAMINA_CHECK = roll_engine.RollKind[int]("Stamina check", sources=(_resisted_lines,))


def _stamina_check(
    character: Character,
    ease: int,
    rng: random.Random,
    saga: Saga | None,
    bonus: int = 0,
    which: str = "",
) -> tuple[int, bool]:
    dice.rolling(rng, f"{character.name}'s Stamina check{which}")
    die = dice.stress_die(rng, saga=saga)
    base = roll_engine.run(STAMINA_CHECK, RollContext(roller=character), bonus)
    result = dice.rolled_total(int(base.total), die.value, die.botched)
    return result, not die.botched and result >= ease


class Guard(NamedTuple):
    """What changes Soak against a non-combat blow: the Form Bonus that
    adds to it, and whether the armour counts."""

    form_bonus: int
    armour: bool


def _bonus_line(_context: None, bonus: int) -> list[Line]:
    return [Line("Damage bonus", amount=bonus, source=SOURCE)]


def _soak_lines(context: RollContext, guard: Guard) -> list[Line]:
    """Soak, with the Form Bonus, and without the armour where it doesn't
    count (DE p. 407)."""
    character = context.roller
    lines = list(derived.soak(character).lines) + _form_bonus_line(guard.form_bonus)
    if not guard.armour and (worn := derived.armour_soak(character)):
        lines.append(Line("Armour left out", amount=-worn, source=SOURCE))
    return lines


#: A non-combat blow's damage and the Soak against it (DE p. 407).
DAMAGE = roll_engine.RollKind[int, None]("The harm's damage", sources=(_bonus_line,))
SOAK = roll_engine.RollKind[Guard]("Soak", sources=(_soak_lines,))


def damage(
    character: Character,
    bonus: int,
    rng: random.Random,
    saga: Saga | None = None,
    *,
    armour: bool = True,
    form_bonus: int = 0,
) -> tuple[int, int, str | None]:
    """A non-combat blow: (damage total, soak total, the wound it deals or
    None). `armour` False leaves the armour out of Soak (boiling water);
    `form_bonus` is the Form Bonus that adds to Soak against it. A botch
    does no damage, however low the Soak (DE p. 407)."""
    dice.rolling(rng, "The harm's damage")
    die = dice.stress_die(rng, saga=saga)
    blow = roll_engine.run(DAMAGE, None, bonus)
    hit = dice.rolled_total(int(blow.total), die.value, die.botched)
    dice.rolling(rng, f"{character.name}'s Soak")
    guard = dice.stress_die(rng, 0, saga=saga)
    soak = roll_engine.run(
        SOAK, RollContext(roller=character), Guard(form_bonus, armour)
    )
    soaked = dice.rolled_total(int(soak.total), guard.value, guard.botched)
    if die.botched:
        return hit, soaked, None
    size = int(derived.size(character).total)
    band = derived.wound_for(hit - soaked, size)
    return hit, soaked, SEVERITY_OF_BAND[band] if band is not None else None


def injury(
    saga: Saga | None, character: Character, values: dict[str, Any], rng: random.Random
) -> Harmed:
    bonus = int(values.get("bonus") or 0) * int(values.get("coverage") or 1)
    resist, named = _resisting(
        character, _sources(INJURY_SOURCES, values.get("harm_from"))
    )
    hit, soaked, wound = damage(
        character,
        bonus,
        rng,
        saga,
        armour=armour_counts(values),
        form_bonus=resist,
    )
    done = Harmed([f"Damage {hit} against Soak {soaked}{named}"])
    if wound is None:
        done.lines.append("No wound.")
        return done
    found = values.get("crushing")
    crushing = None if found is None else bool(found)
    if dealt := take_wound(character.wounds, wound, crushing=crushing):
        done.dealt.append(dealt)
    done.wounds.append(wound)
    done.lines.append(
        "Killed outright." if wound == DEAD else f"A {wound.title()} Wound."
    )
    return done


def _debilitation(source: WoundSource) -> Callable[..., Harmed]:
    def apply(
        saga: Saga | None,
        character: Character,
        values: dict[str, Any],
        rng: random.Random,
    ) -> Harmed:
        raw_ease = values.get("ease")
        wound = str(values.get("wound") or "light")
        if raw_ease is None and "ease" in values:
            done = Harmed([str(values.get("disease") or "A disease")])
        else:
            ease = int(raw_ease or 0)
            forms = (
                DISEASE_FORMS
                if source == DISEASE
                else _sources(POISON_SOURCES, values.get("poison_kind"))
            )
            resist, named = _resisting(character, forms)
            result, resisted = _stamina_check(character, ease, rng, saga, resist)
            done = Harmed([f"Stamina check {result} against {ease}{named}"])
            if resisted:
                done.lines.append("Resisted: nothing more than discomfort.")
                return done
        take_wound(character.wounds, wound, source, crushing=False)
        done.wounds.append(wound)
        if wound == DEAD:
            done.lines.append("Killed outright.")
            return done
        done.lines.append(f"A {wound.title()} Wound ({source}), healed with Medicine.")
        return done

    return apply


def lose_fatigue(
    character: Character, long_term: bool, said: list[str] | None = None
) -> bool:
    """One Fatigue level more; whether the character was already
    unconscious. Unconscious ends the Ríastradh, its line added to `said`
    (where the caller's own lines go) when one is given."""
    out = fatigue.tire(character, 1, long_term) == 0
    ended = virtue_states.end_at_unconscious(character)
    if said is not None:
        said += ended
    return out


def deprivation(
    saga: Saga | None, character: Character, values: dict[str, Any], rng: random.Random
) -> Harmed:
    kind = str(values.get("kind") or "food")
    periods = max(1, int(values.get("periods") or 1))
    long_term = kind != "air"
    drowning = kind == "air" and bool(values.get("drowning"))
    resist, named = _resisting(
        character, DEPRIVATION_FORMS.get("drowning" if drowning else kind, ())
    )
    done = Harmed([f"Each check{named}."] if named else [])
    wound: WoundState | None = None
    for period in range(1, periods + 1):
        ease = 3 + period - 1
        result, resisted = _stamina_check(
            character, ease, rng, saga, resist, f", period {period}"
        )
        if resisted:
            done.lines.append(f"Period {period}: {result} against {ease}, holds out.")
            continue
        ended: list[str] = []
        if lose_fatigue(character, long_term, ended):
            if wound is None:
                wound = body.add_wound(
                    character.wounds, body.Dealt("light", DEPRIVATION, crushing=False)
                )
                said = "a Light Wound"
            elif wound.severity == "incapacitating":
                said = "the wound stays Incapacitating"
            elif wound.severity == "heavy" and character.wounds.incapacitated:
                said = "Incapacitating already, the wound stays Heavy"
            else:
                body.worsen_kept(character.wounds, wound)
                said = f"the wound worsens to {wound.severity.title()}"
            done.lines.append(f"Period {period}: {result} against {ease}, {said}.")
        else:
            if long_term:
                body.mark_deprived_fatigue(character.wounds)
            done.lines.append(
                f"Period {period}: {result} against {ease}, "
                f"{'a long-term' if long_term else 'a'} Fatigue level "
                f"({character.fatigue_level.title()})."
            )
        done.lines += ended
    if wound is not None:
        done.wounds.append(wound.severity)
    return done


def bruise(
    saga: Saga | None, character: Character, values: dict[str, Any], rng: random.Random
) -> Harmed:
    bonus = int(values.get("bonus") or 0)
    resist, named = _resisting(
        character, _sources(INJURY_SOURCES, values.get("harm_from"))
    )
    hit, soaked, wound = damage(character, bonus, rng, saga, form_bonus=resist)
    done = Harmed([f"Damage {hit} against Soak {soaked}{named}"])
    if wound is None:
        done.lines.append("No bruise.")
        return done
    severity = add_bruise(character.wounds, wound)
    done.lines.append(f"{capitalised(a_or_an(severity.title()))} Bruise.")
    # Knocked out "from Fatigue or other means" (The Contested Isle p. 121).
    done.lines += virtue_states.end_at_unconscious(
        character, knocked_out=knocked_out(character.wounds)
    )
    return done


#: The bruises that leave their bearer unconscious (Lords of Men p. 131).
UNCONSCIOUS_BRUISES: tuple[BruiseSeverity, ...] = ("incapacitating", "fatal")


def add_bruise(wounds: Wounds, severity: str) -> BruiseSeverity:
    """One bruise of the Damage Table's `severity` ("dead" is a Fatal
    Bruise) onto `wounds`; the bruise's severity."""
    bruise = one_of(bruise_name(severity), BRUISE_SEVERITIES, "a bruise")
    body.add_bruise(wounds, bruise)
    return bruise


def bruise_name(severity: str) -> str:
    """The bruise a Damage Table `severity` leaves ("dead": "fatal")."""
    return "fatal" if severity == "dead" else severity


def remove_bruise(wounds: Wounds, bruise: str) -> None:
    """Take back one bruise `add_bruise` left, if it is still there, never
    leaving more of its severity spent than held."""
    if not (is_one_of(bruise, BRUISE_SEVERITIES) and wounds.bruises.get(bruise, 0)):
        return
    spent = wounds.spent_bruises.get(bruise, 0) >= wounds.bruises[bruise]
    body.take_bruise(wounds, bruise, spent=spent)


def knocked_out(wounds: Wounds) -> bool:
    """Unconscious from an Incapacitating or Fatal Bruise (Lords of Men p.
    131)."""
    return knockout_bruise(wounds) is not None


def knockout_bruise(wounds: Wounds) -> str | None:
    """The worst bruise leaving its bearer Unconscious ("fatal" or
    "incapacitating"), or None (Lords of Men p. 131)."""
    return next(
        (b for b in reversed(UNCONSCIOUS_BRUISES) if wounds.bruises.get(b, 0)), None
    )


def catch_disease(
    saga: Saga | None,
    character: Character,
    values: dict[str, Any],
    rng: random.Random,
) -> Harmed:
    """Art & Academe's Disease Avoidance roll (p. 46): Stamina + Living
    Conditions + Corpus / 5 + the Wound Penalty + stress die must exceed
    the Stable Ease Factor; failing catches the disease as its own record,
    a botch a stage worse."""
    found = disease.CATALOG_BY_NAME.get(str(values.get("aa_disease") or ""))
    if found is None:
        level = str(values.get("level") or "Minor")
        interval = str(values.get("interval") or "week")
        stable = values.get("stable")
        improve = values.get("improve") if interval != disease.LIFELONG else None
        found = disease.DiseaseDef(
            str(values.get("name") or "A disease"),
            level,
            disease.severity_of(level, interval, stable, improve),
            stable,
            improve,
            interval,
        )
    if found.blight and _resists_blight(character, saga):
        return Harmed(
            [
                f"{found.name}: {character.name}'s Magic Resistance stops the "
                "blight (Dies Irae p. 94)."
            ]
        )
    living_now = living.living_conditions(saga, character) if saga is not None else 0
    avoidance = roll_engine.run(
        disease.AVOIDANCE, RollContext(roller=character), living_now
    )
    die = dice.stress_die(rng, saga=saga)
    rolled = dice.rolled_total(int(avoidance.total), die.value, die.botched)
    caught = disease.from_def(found, worse=die.botched and found.avoidable)
    ill_suited_note = (
        "The place is ill-suited to their temperament: worth a roll or two in "
        "their first season there (A&A p. 46)."
        if values.get("ill_suited")
        else ""
    )
    if not found.avoidable:
        done = Harmed(
            [
                f"{found.name} is a power's: no Disease Avoidance, its Penetration decides."
            ]
        )
    elif found.stable is None:
        done = Harmed([f"{found.name} can't be avoided."])
    else:
        done = Harmed([f"Disease Avoidance {rolled} against {found.stable}"])
        if disease.avoids(rolled, caught):
            done.lines.append("Avoided.")
            if ill_suited_note:
                done.lines.append(ill_suited_note)
            return done
    if die.botched and found.avoidable:
        done.lines.append("Botched: caught a stage worse.")
    ended: list[str] = []
    for _ in range(found.fatigue):
        lose_fatigue(character, long_term=True, said=ended)
    if found.fatigue:
        done.lines.append(
            f"{found.fatigue} long-term Fatigue levels lost, regained only when "
            f"{found.name} abates."
        )
    done.lines += ended
    body.add_disease(character.wounds, caught)
    done.wounds.append(caught.level.lower())
    done.lines.append(disease.describe(caught))
    if ill_suited_note:
        done.lines.append(ill_suited_note)
    if (
        saga is not None
        and medicine.on(saga)
        and (lost := medicine.lose_eucrasia(character, saga.current_year, found.name))
    ):
        done.lines.append(lost)
    return done


def _resists_blight(character: Character, saga: Saga | None) -> bool:
    """Whether the character's Magic Resistance stops a blight of
    Penetration 0: magi and all others with Magic Resistance are immune
    (Dies Irae pp. 88, 94). The highest resistance counts, as they don't
    add: a magus's Corpus and Parma, or True Faith's, an office's and
    relic's, or Angelic Might's (DE pp. 109, 419-420). A magus's counts
    the aura where they are (DE p. 411)."""
    aura, realm = (
        realms.present_aura(saga, character)
        if saga is not None
        else (0, realms.HERMETIC)
    )
    hermetic = (
        int(
            penetration.magic_resistance(
                character, "Corpus", aura=aura, aura_realm=realm
            ).total
        )
        if character.type == "magus" or character.arts
        else 0
    )
    return max(hermetic, penetration.faith_magic_resistance(character, saga)) > 0


HARMS: dict[str, Callable[..., Harmed]] = {
    INJURY: injury,
    POISON: _debilitation(POISON),
    DISEASE: _debilitation(DISEASE),
    DEPRIVATION: deprivation,
    BRUISE: bruise,
}


def kinds(saga: Saga | None) -> list[str]:
    """The kinds of harm the saga offers: bruises only with their option."""
    return [k for k in HARMS if k != BRUISE or bruising(saga)]


def bruising(saga: Saga | None) -> bool:
    """Whether Lords of Men's Bruises option is on (pp. 131-132)."""
    return options.is_on(saga, BRUISES_OPTION)


def apply(
    saga: Saga | None,
    character: Character,
    kind: str,
    values: dict[str, Any],
    rng: random.Random,
) -> Harmed:
    """Harm the character by `kind`'s rule: a disease by Art & Academe's
    when its option is on."""
    if kind == DISEASE and disease.on(saga):
        return catch_disease(saga, character, values, rng)
    done = HARMS[kind](saga, character, values, rng)
    if any(serious_damage.due(saga, dealt) for dealt in done.dealt):
        done.lines += serious_damage.roll(
            saga, character, str(values.get("location") or "torso"), rng
        )
    return done


#: A bruise's (Recovery Interval in hours, Improvement Ease Factor) (Lords
#: of Men p. 131).
BRUISE_RECOVERY: dict[BruiseSeverity, tuple[float, int]] = {
    "light": (0.25, 10),
    "medium": (1, 12),
    "heavy": (2, 15),
    "incapacitating": (2, 15),
    "fatal": (2, 15),
}


def roll_bruises(
    saga: Saga | None, character: Character, rng: random.Random
) -> list[str]:
    """A Recovery roll for each bruise, the worst first, with the Recovery
    Total of a wound: meeting the bruise's Improvement Ease Factor improves
    it a category, and a bruise's first improvement leaves its residual
    wound, its only one (Lords of Men p. 131). Short of it, the bruise
    holds."""
    wounds = character.wounds
    lines: list[str] = []
    if wounds.dead:
        return lines
    # As they were: a bruise improved now isn't rolled again.
    bruises, spent_bruises = dict(wounds.bruises), dict(wounds.spent_bruises)
    for severity in reversed(BRUISE_SEVERITIES):
        count = bruises.get(severity, 0)
        spent = spent_bruises.get(severity, 0)
        hours, improve = BRUISE_RECOVERY[severity]
        for index in range(count):
            dice.rolling(
                rng, f"{character.name}'s Recovery roll, {severity.title()} Bruise"
            )
            # An injury's Recovery Total, over the bruise's own interval.
            base = roll_engine.run(
                recovery.RECOVERY,
                RollContext(roller=character, saga=saga),
                recovery.RecoveryInputs(WoundState(), hours / 24),
            )
            die = dice.stress_die(
                rng, disease.botch_dice(character, medicine=False), saga=saga
            )
            result = dice.rolled_total(int(base.total), die.value, die.botched)
            if result < improve:
                lines.append(f"{severity.title()} Bruise holds ({result})")
                continue
            lines.append(
                _improve_bruise(wounds, severity, result, was_spent=index < spent)
            )
    return lines


def _improve_bruise(
    wounds: Wounds, severity: BruiseSeverity, result: int, *, was_spent: bool
) -> str:
    """One bruise of `severity` a category better, its residual wound left
    unless it already has; the roll in words."""
    body.take_bruise(wounds, severity, spent=was_spent)
    index = BRUISE_SEVERITIES.index(severity)
    if index == 0:
        return f"{severity.title()} Bruise heals ({result})"
    better = BRUISE_SEVERITIES[index - 1]
    text = f"{severity.title()} Bruise improves to {better.title()} ({result})"
    residual = None if was_spent else body.BRUISE_RESIDUAL.get(severity)
    body.add_bruise(wounds, better, spent=was_spent or residual is not None)
    if residual is not None and body.leave_bruise_wound(wounds, residual):
        text += f", leaving {a_or_an(residual.title())} Wound"
    return text


def bruise_counts(wounds: Wounds) -> list[tuple[str, int]]:
    """The bruises on `wounds` by severity, lightest first."""
    return [(s, n) for s in BRUISE_SEVERITIES if (n := wounds.bruises.get(s, 0))]
