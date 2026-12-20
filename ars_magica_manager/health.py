"""More's Take Harm and Recovery Roll on a character's Health: the forms,
their rolls and the Diary entries -- no UI in here. The rules are
rules.harm's and rules.recovery's."""

from __future__ import annotations

import copy
import random
from dataclasses import dataclass
from typing import Any

from . import dice_text, table_rolls, viewing
from . import entered_dice as entering
from .commands import Command, Confirm, Form, Refuse
from .form_spec import DialogField, pairs
from .markup import a_or_an, escape
from .models import (
    Character,
    Condition,
    DiaryEntry,
    Disease,
    FatigueLevel,
    Saga,
    Wounds,
    character_age,
)
from .rules import (
    body,
    chirurgy,
    dice,
    disease,
    harm,
    living,
    recovery,
    serious_damage,
)
from .seasons.character_effects import age_character

HARM_TITLE = "Take Harm"
RECOVERY_TITLE = "Recovery Roll"

KIND_LABELS = {
    harm.INJURY: "An injury: fire, a fall, a blow",
    harm.POISON: "A poison",
    harm.DISEASE: "A disease",
    harm.DEPRIVATION: "Deprivation of air, water or food",
    harm.BRUISE: "A bruise (a non-lethal blow)",
}
SEVERITY_OPTIONS = [
    ("Light", "light"),
    ("Medium", "medium"),
    ("Heavy", "heavy"),
    ("Incapacitating", "incapacitating"),
    ("Fatal", "dead"),
]


def _kind_is(*kinds: str):
    return lambda values: values.get("kind") in kinds


def harm_fields(saga: Saga) -> list[DialogField]:
    """What Take Harm asks: the kind, then that kind's own fields. What an
    injury comes from, how much it covers and whether armour protects are
    Advanced rows; hidden, the rule takes them as the table's source (or
    none), a hand or foot, and armour on."""
    kinds = harm.kinds(saga)
    academe = disease.on(saga)
    injury, poison = _kind_is(harm.INJURY, harm.BRUISE), _kind_is(harm.POISON)
    sickness = _kind_is() if academe else _kind_is(harm.DISEASE)
    agents = _kind_is(harm.POISON) if academe else _kind_is(harm.POISON, harm.DISEASE)
    heat = [(f"{name} (+{bonus})", name) for name, bonus in harm.heat_table(saga)]
    impact = [(f"{name} (+{bonus})", name) for name, bonus in harm.impact_table(saga)]
    return [
        DialogField(
            "kind",
            "Kind",
            "select",
            harm.INJURY,
            options=[(KIND_LABELS[k], k) for k in kinds],
        ),
        DialogField(
            "preset",
            "From the tables",
            "select",
            None,
            options=heat + impact,
            allow_blank=True,
            placeholder="(type the damage bonus)",
            hint="The Heat and Corrosion and Impact tables (DE p. 407); falling "
            "is +1 per two feet, doubled on a hard surface, halved on a soft one."
            + (
                " Lava is each round, armour no help once it covers half the "
                "body (Hermetic Projects p. 14)."
                if harm.volcanoes(saga)
                else ""
            ),
            show_if=injury,
        ),
        DialogField("bonus", "Damage bonus", "int", 0, show_if=injury),
        DialogField(
            "harm_from",
            "What it comes from",
            "select",
            None,
            options=[
                (f"{label} ({'/'.join(forms)})", key)
                for key, (label, forms) in harm.INJURY_SOURCES.items()
            ],
            allow_blank=True,
            placeholder="(the table's, or nothing a Form resists)",
            hint="A magus's Form Bonus for it (Form / 5, rounded up) adds to "
            "Soak (DE pp. 206-209).",
            show_if=injury,
            advanced=True,
        ),
        DialogField(
            "coverage",
            "How much it covers (heat, corrosion)",
            "select",
            "1",
            options=[(name, str(n)) for name, n in harm.COVERAGE],
            show_if=_kind_is(harm.INJURY),
            advanced=True,
        ),
        DialogField(
            "armour",
            "Armour protects",
            "check",
            True,
            hint="Untick for boiling water and the like.",
            show_if=_kind_is(harm.INJURY),
            advanced=True,
        ),
        *(lasting_fields() if serious_damage.applies(saga) else []),
        DialogField(
            "poison",
            "Poison",
            "select",
            None,
            options=[
                (f"{n} (Ease Factor {e}, {w})", n)
                for n, e, w in harm.poison_table(saga)
            ],
            allow_blank=True,
            placeholder="(type it below)",
            show_if=poison,
        ),
        DialogField(
            "poison_kind",
            "Kind of poison",
            "select",
            None,
            options=[
                (f"{label} ({'/'.join(forms)})", key)
                for key, (label, forms) in harm.POISON_SOURCES.items()
            ],
            allow_blank=True,
            placeholder="(the table's, or another kind)",
            hint="A magus's Form Bonus for it adds to the Stamina check "
            "(DE pp. 208-209).",
            show_if=poison,
        ),
        DialogField(
            "disease",
            "Disease",
            "select",
            None,
            options=[
                (
                    f"{n} (Ease Factor {e}, {w})" if e is not None else f"{n} ({w})",
                    n,
                )
                for n, e, w in harm.DISEASES
            ],
            allow_blank=True,
            placeholder="(type it below)",
            show_if=sickness,
        ),
        *(academe_fields() if academe else []),
        DialogField(
            "ease",
            "Stamina check Ease Factor",
            "int",
            6,
            show_if=agents,
        ),
        DialogField(
            "wound",
            "Wound on a failure",
            "select",
            "light",
            options=SEVERITY_OPTIONS,
            show_if=agents,
        ),
        DialogField(
            "deprived",
            "Deprived of",
            "select",
            "food",
            options=[
                (f"{k.title()} (a check every {p})", k) for k, p in harm.DEPRIVATIONS
            ],
            show_if=_kind_is(harm.DEPRIVATION),
        ),
        DialogField(
            "drowning",
            "Drowning",
            "check",
            False,
            hint="Under water: Auram or Aquam's Form Bonus, the higher, adds "
            "to each check (DE pp. 208-209).",
            show_if=lambda values: (
                values.get("kind") == harm.DEPRIVATION
                and values.get("deprived") == "air"
            ),
        ),
        DialogField(
            "periods",
            "For how many periods",
            "int",
            1,
            show_if=_kind_is(harm.DEPRIVATION),
        ),
    ]


def lasting_fields() -> list[DialogField]:
    """Where an injury struck and whether it crushed, with Art & Academe's
    lasting damage: an Incapacitating crushing wound's lasting complication
    fits the place (A&A p. 43)."""
    return [
        DialogField(
            "location",
            "Where it struck",
            "select",
            "torso",
            options=LOCATION_OPTIONS,
            show_if=_kind_is(harm.INJURY),
        ),
        DialogField(
            "crushing",
            "Crushing damage",
            "check",
            False,
            hint="A blow, a fall or a weight; ticked for the Impact table's "
            "rows. An Incapacitating crushing wound calls for a Stamina roll "
            "against 6, with Wound and Fatigue Penalties; failing leaves a "
            "Minor Flaw fitting the place (A&A p. 43).",
            show_if=_kind_is(harm.INJURY),
        ),
    ]


def academe_fields() -> list[DialogField]:
    """Take Harm's disease, with Art & Academe's medicine: one of the
    book's, or one the troupe makes from its parts."""
    sick = _kind_is(harm.DISEASE)

    def typed(values: dict[str, Any]) -> bool:
        return sick(values) and not values.get("aa_disease")

    return [
        DialogField(
            "aa_disease",
            "Disease",
            "select",
            None,
            options=[
                (f"{d.name} ({d.level}, Severity {d.severity})", d.name)
                for d in disease.CATALOG
            ],
            allow_blank=True,
            placeholder="(make one below)",
            hint="Art & Academe pp. 47-51. The Disease Avoidance roll is made "
            "against its Stable Ease Factor.",
            show_if=sick,
        ),
        *(
            [
                DialogField(
                    "ill_suited",
                    "A place ill-suited\nto their temperament",
                    "check",
                    False,
                    hint="The book leaves which places suit a temperament to the "
                    "storyguide; ticked, the result advises a roll or two in their "
                    "first season there (A&A p. 46).",
                    show_if=sick,
                )
            ]
            if viewing.current().is_storyguide
            else []
        ),
        DialogField("name", "Its name", "text", "", show_if=typed),
        DialogField(
            "level",
            "Stage",
            "select",
            "Minor",
            options=pairs(disease.LEVELS),
            show_if=typed,
        ),
        DialogField(
            "interval",
            "Interval",
            "select",
            "week",
            options=pairs(disease.INTERVALS),
            show_if=typed,
        ),
        DialogField(
            "stable",
            "Stable Ease Factor",
            "select",
            "6",
            options=[(str(n), str(n)) for n in disease.STABLE_MOD],
            show_if=typed,
        ),
        DialogField(
            "improve",
            "Improvement Ease Factor",
            "select",
            "12",
            options=[(str(n), str(n)) for n in disease.IMPROVE_MOD],
            show_if=typed,
        ),
    ]


def _values(values: dict[str, Any]) -> dict[str, Any]:
    """The form's values as the rule takes them: a preset fills its own."""
    found = dict(values)
    kind = found.get("kind")
    preset = found.get("preset")
    if kind in (harm.INJURY, harm.BRUISE) and preset:
        found["bonus"] = harm.ALL_PRESETS[preset]
        found["harm_from"] = found.get("harm_from") or harm.PRESET_SOURCES.get(preset)
    for key, table in (
        ("poison", harm.POISONS + harm.VOLCANIC_POISONS),
        ("disease", harm.DISEASES),
    ):
        name = found.get(key)
        if kind == key and name:
            entry = next(e for e in table if e[0] == name)
            found["ease"], found["wound"] = entry[1], entry[2]
    if kind == harm.POISON and found.get("poison"):
        found["poison_kind"] = found.get("poison_kind") or harm.PRESET_SOURCES.get(
            found["poison"]
        )
    if kind == harm.DEPRIVATION:
        found["kind"] = found.get("deprived") or "food"
    for key in ("stable", "improve"):
        if isinstance(found.get(key), str) and found[key]:
            found[key] = int(found[key])
    return found


@dataclass(frozen=True)
class _Health:
    """What a rolled harm or recovery may change, put back until Keep:
    the wounds, Fatigue, the Conditions (Unconscious ends the Ríastradh)
    and the Diary (a death writes its entry)."""

    wounds: Wounds
    fatigue_level: FatigueLevel
    long_term_fatigue: int
    conditions: list[Condition]
    diary: list[DiaryEntry]


def _health(character: Character) -> _Health:
    return _Health(
        copy.deepcopy(character.wounds),
        character.fatigue_level,
        character.long_term_fatigue,
        list(character.conditions),
        list(character.diary),
    )


def _restore(character: Character, health: _Health) -> None:
    character.wounds = copy.deepcopy(health.wounds)
    character.fatigue_level = health.fatigue_level
    character.long_term_fatigue = health.long_term_fatigue
    character.conditions = list(health.conditions)
    character.diary = list(health.diary)


def _marked_last(lines: list[str]) -> list[str]:
    """`lines` with the last marked with who entered its dice, if anyone."""
    return [*lines[:-1], table_rolls.marked(lines[-1])] if lines else []


def take_harm_form(
    saga: Saga, character: Character | None, rng: random.Random | None = None
) -> Command:
    """More's Take Harm: the harm's kind and what it is; rolled at once,
    and kept (with a Diary entry) when confirmed."""
    if character is None:
        return Refuse(HARM_TITLE, "Choose a character first.")
    harmed_id = character.id

    def build(on: Saga, source: random.Random) -> Form:
        harmed = entering.found(on.character(harmed_id))

        def apply(values: dict[str, Any]) -> Command:
            kind = values["kind"]
            before = _health(harmed)
            done = harm.apply(on, harmed, kind, _values(values), source)
            after = _health(harmed)
            _restore(harmed, before)
            # Marked now: Keep comes after the roll is played.
            noted = _marked_last(done.lines)

            def keep() -> None:
                _restore(harmed, after)
                harmed.diary.append(
                    DiaryEntry(
                        on.current_year,
                        on.current_season,
                        f"{KIND_LABELS[kind].split(':')[0]}: "
                        + (", ".join(w.title() for w in done.wounds) or "no wound"),
                        "\n".join(noted),
                    )
                )

            return Confirm(
                "\n".join(escape(line) for line in done.lines),
                keep,
                yes_label="Keep",
                title=HARM_TITLE,
                roll_result=True,
            )

        return Form(
            f"{HARM_TITLE}: {escape(harmed.name)}",
            lambda: harm_fields(on),
            apply,
            save_label="Roll",
            help_id="take-harm",
        )

    # Harm falls on anyone, in any state (DE pp. 405, 407): suffered, not
    # an action, so made at a Session whether or not they can act.
    return table_rolls.rolled(
        saga,
        build,
        rng=rng,
        character_id=harmed_id,
        where=character.name,
        suffered=True,
    )


FIRST_AID = "first aid"
SURGERY = "surgery"
WORST = "worst"
ROLLS = ("all", WORST)
LOCATION_OPTIONS = [
    ("The head", "head"),
    ("The torso", "torso"),
    ("A limb", "limbs"),
]


def _rolling(values: dict[str, Any]) -> bool:
    return (values.get("which") or "all") in ROLLS


def _needs_chirurgeon(values: dict[str, Any]) -> bool:
    return not _rolling(values) or bool(values.get("intervene"))


def _instruments(values: dict[str, Any]) -> bool:
    return not values.get("no_instruments")


def characteristic_hurt(place: str) -> DialogField:
    """Which of `place`'s Characteristics a Medium wound's surgery hurts,
    shown while intervening there; blank leaves it to the storyguide."""
    return DialogField(
        f"characteristic_{place}",
        "Characteristic hurt",
        "select",
        "",
        options=[(c.title(), c) for c in chirurgy.LOCATIONS[place][2]],
        allow_blank=True,
        placeholder="(the storyguide picks, by the place)",
        hint="A Medium wound's surgery leaves 2 Aging Points in a "
        "Characteristic fitting where it struck (A&A p. 62).",
        show_if=lambda values: (
            _rolling(values)
            and bool(values.get("intervene"))
            and (values.get("location") or "torso") == place
        ),
    )


def recovery_fields(
    character: Character, saga: Saga | None = None
) -> list[DialogField]:
    """What Recovery Roll asks: which rolls, and with Art & Academe's
    medicine, first aid, surgery on a disease, or a chirurgeon standing by
    to intervene when a roll fails."""
    academe = saga is not None and chirurgy.on(saga)
    which = list(pairs(ROLLS))
    if not body.states(character.wounds):  # a bruise heals only at rest
        which = [(value, label) for value, label in which if value != WORST]
    chirurgeons: list[Character] = []
    if academe and saga is not None:
        if any(s.source == body.INJURY for s in body.states(character.wounds)):
            which.append((FIRST_AID, FIRST_AID))
        if character.wounds.diseases:
            which.append((SURGERY, SURGERY))
        chirurgeons = chirurgy.chirurgeons(saga, character)
    fields = [
        DialogField(
            "which",
            "Roll for",
            "select",
            "all",
            options=which,
            hint="all: one roll for each wound and bruise now; worst: the roll "
            "for doing "
            "more than the wounds allow (it can only hold or worsen)."
            + (
                " first aid: within a day of the wounds (A&A p. 61); surgery: "
                "on a disease (A&A p. 61)."
                if len(which) > len(ROLLS)
                else ""
            ),
        ),
    ]
    if academe:
        fields += [
            DialogField(
                "intervene",
                "Surgery when a roll fails",
                "check",
                False,
                hint="Surgery against 9: it holds the wound, but leaves a lasting "
                "consequence (A&A p. 62).",
                show_if=_rolling,
            ),
            DialogField(
                "location",
                "Where the wounds are",
                "select",
                "torso",
                options=LOCATION_OPTIONS,
                show_if=lambda values: (
                    _rolling(values) and bool(values.get("intervene"))
                ),
            ),
            *(characteristic_hurt(place) for _, place in LOCATION_OPTIONS),
            DialogField(
                "chirurgeon",
                "Chirurgeon",
                "select",
                next(
                    (c.id for c in chirurgeons if c.id != character.id),
                    chirurgeons[0].id if chirurgeons else None,
                ),
                options=[
                    (f"{escape(c.name)} (Chirurgy {chirurgy.chirurgy(c)})", c.id)
                    for c in chirurgeons
                ],
                allow_blank=True,
                placeholder="(no one with Chirurgy)",
                show_if=_needs_chirurgeon,
            ),
            DialogField(
                "no_instruments",
                "No chirurgical instruments (-3)",
                "check",
                False,
                hint="Chirurgy rolls only. A chirurgeon treating themself takes "
                "-3 more, the Prognosis too (A&A p. 54).",
                show_if=_needs_chirurgeon,
            ),
            DialogField(
                "disease",
                "Disease",
                "select",
                character.wounds.diseases[0].name
                if character.wounds.diseases
                else None,
                options=pairs(d.name for d in character.wounds.diseases),
                show_if=lambda values: values.get("which") == SURGERY,
            ),
            DialogField(
                "procedure",
                "Procedure",
                "select",
                chirurgy.PROCEDURES[0][0],
                options=[
                    (f"{name} (Ease Factor {ease}, {_wound_label(wound)})", name)
                    for name, ease, wound in chirurgy.PROCEDURES
                ],
                hint="Phlebotomy, cautery and cupping help only a disease of "
                "Severity 5 or less (A&A p. 61).",
                show_if=lambda values: values.get("which") == SURGERY,
            ),
        ]
    fields.append(
        DialogField(
            "aid",
            "Magical aid to every Recovery roll",
            "int",
            character.wounds.aid,
            hint="A Zenodochium's +9; kept until changed. A healing spell's "
            "aid is a Condition instead.",
        )
    )
    return fields


def _wound_label(wound: str) -> str:
    return (
        "a Fatigue level" if wound == "fatigue" else f"{a_or_an(wound.title())} Wound"
    )


def _record(character: Character, name: str) -> Disease | None:
    return next((d for d in character.wounds.diseases if d.name == name), None)


def recovery_problem(
    saga: Saga, character: Character, values: dict[str, Any]
) -> str | None:
    """Why the Recovery Roll can't go ahead as chosen, or None."""
    if not chirurgy.on(saga):
        if values.get("which") in (FIRST_AID, SURGERY):
            return "Art & Academe medicine isn't in play."
        return None
    if not _needs_chirurgeon(values):
        return None
    if saga.character(values.get("chirurgeon")) is None:
        return "Choose a chirurgeon."
    if values.get("which") == SURGERY:
        record = _record(character, str(values.get("disease") or ""))
        if record is None:
            return "Choose the disease."
        return chirurgy.surgery_problem(record, str(values.get("procedure") or ""))
    return None


def _first_aid(
    saga: Saga,
    character: Character,
    chirurgeon: Character,
    rng: random.Random,
    instruments: bool,
) -> list[str]:
    found = body.states(character.wounds)
    worst = found[-1].severity if found else ""
    ease = recovery.TABLE[worst][2] if worst in recovery.TABLE else None
    rolled, lines = chirurgy.first_aid(
        saga, character, chirurgeon, ease, found, rng, instruments=instruments
    )
    body.set_states(character.wounds, found)
    if rolled is not None and rolled.botched:  # an immediate roll (A&A p. 61)
        lines += recovery.texts(recovery.roll_now(saga, character, rng))
    return lines


def _shown(said: recovery.Roll | str) -> str:
    if isinstance(said, str):
        return escape(said)
    note = f" ({escape(said.note)})" if said.note else ""
    return f"[b]{escape(said.head)}[/]{note}:\n[i]{escape(_working(said))}[/]"


def _working(rolled: recovery.Roll) -> str:
    """A botch counts no more than 0 (DE p. 7)."""
    if rolled.die.botched:
        return f"Recovery Total {rolled.total} (botch)"
    terms = "".join(
        f" {'+' if line.amount >= 0 else '−'} {line.label} {abs(int(line.amount))}"
        for line in rolled.lines
        if line.amount
    )
    return f"Recovery Total {rolled.total} (die {dice_text.doubled(rolled.die)}{terms})"


def _surgery(
    saga: Saga,
    character: Character,
    chirurgeon: Character,
    values: dict[str, Any],
    rng: random.Random,
) -> list[str]:
    record = _record(character, str(values.get("disease") or ""))
    if record is None:
        return []
    done = chirurgy.surgery(
        saga,
        character,
        chirurgeon,
        record,
        str(values.get("procedure")),
        rng,
        instruments=_instruments(values),
    )
    if done.wound == "fatigue":
        ended: list[str] = []
        harm.lose_fatigue(character, long_term=False, said=ended)
        return [*done.lines, *ended]
    harm.take_wound(
        character, harm.wound_result(done.wound), crushing=False, when=body.today(saga)
    )
    return done.lines


def recovery_form(
    saga: Saga, character: Character | None, rng: random.Random | None = None
) -> Command:
    """More's Recovery Roll: a roll for each wound now, or for the worst one
    when the character does more than the wounds allow; with Art & Academe's
    medicine, first aid or surgery instead, or a surgical intervention on
    each roll that fails."""
    if character is None:
        return Refuse(RECOVERY_TITLE, "Choose a character first.")
    wounds = character.wounds
    if not (body.states(wounds) or wounds.diseases or wounds.bruises):
        return Refuse(RECOVERY_TITLE, f"{character.name} has no wounds.")
    patient_id = character.id

    def build(on: Saga, source: random.Random) -> Form:
        patient = entering.found(on.character(patient_id))

        def apply(values: dict[str, Any]) -> Command:
            which = values.get("which") or "all"
            chosen = _chirurgeon_id(values) if chirurgy.on(on) else None
            chirurgeon = entering.found(on.character(chosen)) if chosen else None
            if problem := recovery_problem(on, patient, values):
                return Refuse(RECOVERY_TITLE, problem)
            # The whole patient: a surgery's Aging rolls change more than
            # their health, and are rolled now, with the roll's own dice.
            before = copy.deepcopy(patient)
            body.set_aid(patient.wounds, int(values.get("aid") or 0))
            surgeon = None
            rolled: list[recovery.Roll | str] = []
            if which == FIRST_AID and chirurgeon is not None:
                title = "First aid"
                dice.rolling(source, f"{chirurgeon.name}'s first aid")
                lines = _first_aid(
                    on, patient, chirurgeon, source, _instruments(values)
                )
            elif which == SURGERY and chirurgeon is not None:
                title = "Surgery"
                dice.rolling(source, f"{chirurgeon.name}'s surgery")
                lines = _surgery(on, patient, chirurgeon, values, source)
            else:
                title = "Recovery rolls"  # each die labelled as it is thrown
                if values.get("intervene") and chirurgeon is not None:
                    place = str(values.get("location") or "torso")
                    surgeon = chirurgy.Surgeon(
                        chirurgeon,
                        place,
                        instruments=_instruments(values),
                        characteristic=str(values.get(f"characteristic_{place}") or ""),
                    )
                rolled = recovery.roll_now(
                    on, patient, source, worst_only=which == WORST, surgeon=surgeon
                )
                lines = disease.roll_now(
                    on, patient, living.living_conditions(on, patient), source
                )
                if which != WORST:  # a bruise heals only at rest
                    lines += harm.roll_bruises(on, patient, source)
            shown = [_shown(said) for said in rolled] + [escape(line) for line in lines]
            lines = recovery.texts(rolled) + lines
            # Marked now: Keep comes after the roll is played.
            kept = _marked_last(lines)
            if surgeon is not None:
                kept += _consequences(on, patient, surgeon, source)
            after = copy.deepcopy(patient)
            vars(patient).update(vars(before))

            def keep() -> None:
                vars(patient).update(vars(after))
                patient.diary.append(
                    DiaryEntry(
                        on.current_year, on.current_season, title, "\n".join(kept)
                    )
                )

            return Confirm(
                "\n".join(shown),
                keep,
                yes_label="Keep",
                title=RECOVERY_TITLE,
                roll_result=True,
            )

        return Form(
            f"{RECOVERY_TITLE}: {escape(patient.name)}",
            lambda: recovery_fields(patient, on),
            apply,
            validate=lambda values: recovery_problem(on, patient, values),
            save_label="Roll",
            help_id="recovery-roll",
        )

    # Rolled abed (DE p. 405): never made at the table.
    return table_rolls.away(
        saga,
        build,
        rng=rng,
        character_id=patient_id,
        where=character.name,
        also=lambda values: [_chirurgeon_id(values)],  # theirs to enter too
    )


def _chirurgeon_id(values: dict[str, Any]) -> str:
    """The chirurgeon chosen, when what was chosen needs one; else ""."""
    return str(values.get("chirurgeon") or "") if _needs_chirurgeon(values) else ""


def _consequences(
    saga: Saga, character: Character, surgeon: chirurgy.Surgeon, rng: random.Random
) -> list[str]:
    """What the surgical interventions leave, once kept: the Aging Points
    due and the immediate Aging rolls (each written in the Diary)."""
    lines = chirurgy.aging_due_lines(
        character,
        surgeon.consequences,
        f"{saga.current_season} {saga.current_year}",
    )
    rolls = chirurgy.aging_rolls(surgeon.consequences)
    age = character_age(character.background.year_born, saga.current_year)
    for _ in range(rolls):
        if character.wounds.dead:
            break
        if age is None:
            lines.append("An Aging roll is due: the character has no birth year.")
            continue
        dice.rolling(rng, f"{character.name}'s Aging roll (surgery)")
        age_character(
            saga,
            character,
            age,
            rng,
            label="Aging (surgery)",
            marked=table_rolls.marked,
        )
        lines.append("An Aging roll for the surgery, in the Diary.")
    return lines
