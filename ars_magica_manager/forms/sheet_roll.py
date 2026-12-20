"""Roll from the sheet (the Virtual Tabletop preview): a character's
Characteristic, with an Ability or none, rolled at the host while a
Session is Under way. The form asks only what the sheet can't know. Quick
(the default) asks the Characteristic, the Ability, whether its
Specialty applies, the Ease Factor and the die; its Advanced rows
(form_spec.with_advanced, remembered on this computer) add other modifiers, what the roll is
for and who sees it, which Quick leaves at none, nothing and the
default (Public, or Blind for the storyguide's roll for a character
they don't play: table_rules.default_visibility).
The roll at its foot (roll_words) says what will be rolled. The host
adds the scores and the wound and Fatigue penalties itself
(chronicle.sheet_terms), so the form never sends a number from the sheet.

An Ability with no score is offered too, unless the book says it needs
experience (DE p. 157): rolled at 0 with three extra botch dice.

A Supernatural Ability or hedge Art is rolled in an aura, taken as Magic
(DE p. 411): the playing Scene's to start with, as whoever rolls may know
it (scene_aura), which the roller can change.

Where the roll goes: to the table as this copy acts at it
(host_table.here): the Chronicle open here on the host's own copy, or the
host, from a Remote seat. Its die is entered as a Free roll's is
(free_roll.rolled_here).

Pattern: the core Form (a FieldsDialog builder), its apply making a
Command (chronicle.RollRequest with a SheetRoll) for the host to carry out
once, as the Free roll's does."""

from __future__ import annotations

from typing import Any, Literal, get_args

from .. import (
    catalog,
    chronicle,
    dice_text,
    entered_dice,
    form_spec,
    host_table,
    scene_aura,
    table_rules,
)
from ..commands import Form, Refuse
from ..form_spec import DialogField
from ..markup import escape
from ..models import Character, Saga
from ..models.definitions import ROLL_CHARACTERISTICS
from ..rules import bjornaer, realms, scores, turbulence
from ..rules import characteristics as characteristic_rules
from . import free_roll

HELP_ID = "sheet-roll"

#: The section names whose Roll this is (section_verbs' ids).
ABILITIES = "tab-abilities"
CHARACTERISTICS = "section-char-characteristics"


def last_characteristic(
    book: chronicle.HasEntries, character_id: str, ability: str
) -> str:
    """The Characteristic last rolled with `ability` by `character_id` in
    this Chronicle, else the first of the book's list."""
    for entry in reversed(book.entries):
        if entry.kind != chronicle.ROLL:
            continue
        if entry.body.get("character_id") != character_id:
            continue
        rolled_with = chronicle.characteristic_of(entry.body)
        if not rolled_with:
            continue
        names = [term[0] for term in chronicle.terms_of(entry.body)]
        rolled = names[1] if len(names) > 1 and names[1] not in _PENALTIES else ""
        if rolled.removesuffix(" (no score)") == ability:
            return rolled_with
    return "Intelligence"


_PENALTIES = frozenset({"Wounds", "Fatigue", "Modifier"})


def characteristic_options(character: Character) -> list[tuple[str, str]]:
    """The Characteristics with their scores as the sheet writes them
    ("Perception 0", "Strength +1"), Cunning for an animal (DE p. 436);
    each one's value is the book's name."""
    cunning = character.animal is not None
    return [
        (
            f"{characteristic_rules.shown_name(name.lower(), cunning).title()} "
            f"{characteristic_rules.signed(turbulence.characteristic(character, name))}",
            name,
        )
        for name in ROLL_CHARACTERISTICS
    ]


#: The Ability list's choice that opens the list of Abilities with no score.
UNTRAINED = "__untrained"


def ability_options(character: Character) -> list[tuple[str, str]]:
    """The Abilities the card offers: the Characteristic alone, Untrained…
    (the Abilities with no score, in a list of their own), then the
    character's own with their scores."""
    shown: list[tuple[str, str]] = [
        ("Characteristic only", ""),
        ("Untrained…", UNTRAINED),
    ]
    for ability in sorted(character.abilities, key=lambda a: a.name):
        level, bonus = scores.ability_score(character, ability.name)
        shown.append((escape(f"{ability.name} {level + bonus}"), ability.name))
    return shown


#: The typed Abilities anyone may try with no score, each named in a box
#: of its own: any Craft or Profession (DE p. 157, p. 159).
NamedInABox = Literal["Craft", "Profession"]
NAMED_IN_A_BOX: tuple[NamedInABox, ...] = get_args(NamedInABox)


def untrained_options(character: Character) -> list[tuple[str, str]]:
    """The Abilities the character holds no score in that the book lets
    anyone try (DE p. 157): not one that needs experience (asterisked, or
    Supernatural), nor one with a parameter but Craft and Profession,
    whose box names which."""
    held = {a.name for a in character.abilities}
    shown = [
        (escape(entry.name), entry.name)
        for entry in catalog.load_ability_catalog()
        if not entry.parameters
        and entry.name not in held
        and not scores.needs_experience(entry.name)
    ]
    shown += [(f"{name} (name it below)", name) for name in NAMED_IN_A_BOX]
    return sorted(shown, key=lambda option: option[1])


def typed_fields() -> list[DialogField]:
    """A box for each of Craft and Profession, shown while it is the
    untrained choice: it names which craft or profession is tried."""
    return [
        DialogField(
            _typed_key(name),
            f"Which {name.casefold()}",
            "text",
            "",
            show_if=lambda values, name=name: (
                values.get("ability") == UNTRAINED and values.get("untrained") == name
            ),
        )
        for name in NAMED_IN_A_BOX
    ]


def _typed_key(name: str) -> str:
    return f"{name.casefold()}_type"


def specialty_fields(character: Character) -> list[DialogField]:
    """A check for each of the character's Specialties, shown only while
    its Ability is chosen: it adds one (DE p. 157)."""
    return [
        DialogField(
            _specialty_key(ability.name),
            escape(f"Specialty: {ability.specialty} (+1)"),
            "check",
            False,
            show_if=lambda values, name=ability.name: values.get("ability") == name,
        )
        for ability in sorted(character.abilities, key=lambda a: a.name)
        if ability.specialty
    ]


def _specialty_key(ability: str) -> str:
    return f"specialty_{ability}"


def _rolled_ability(values: dict[str, Any]) -> str:
    ability = values.get("ability") or ""
    if ability != UNTRAINED:
        return ability
    chosen = values.get("untrained") or ""
    named = _typed_name(values, chosen) if chosen in NAMED_IN_A_BOX else ""
    return f"{chosen}: {named}" if named else chosen


def _typed_name(values: dict[str, Any], name: str) -> str:
    return (values.get(_typed_key(name)) or "").strip()


def roll_form(
    saga: Saga,
    character: Character,
    *,
    ability: str = "",
    characteristic: str = "",
) -> Form | Refuse:
    """Roll from `character`'s sheet at the Session Under way, by whoever
    uses this copy of the app."""
    session = chronicle.under_way(saga)
    if session is None:
        return Refuse("Roll", "No Session is under way.")
    character = bjornaer.as_played(character)
    who = chronicle.here()
    table = host_table.here(saga, session, who)
    book = table.held()
    chosen = characteristic or (
        last_characteristic(book, character.id, ability)
        if book is not None
        else "Intelligence"
    )
    untrained = bool(ability) and all(a.name != ability for a in character.abilities)
    here = scene_aura.for_character(
        saga, session, who, scene_aura.book_of(session, book), character.id
    )
    # A player's roll starts Public; the storyguide's for a character they
    # don't play, Blind, Quick or Advanced.
    seen_by = table_rules.default_visibility(saga, session, who, character.id)

    def fields() -> list[DialogField]:
        return [
            DialogField(
                "characteristic",
                "Characteristic",
                "select",
                chosen,
                options=characteristic_options(character),
            ),
            DialogField(
                "ability",
                "Ability",
                "select",
                UNTRAINED if untrained else ability,
                options=ability_options(character),
            ),
            DialogField(
                "untrained",
                "Untrained Ability",
                "select",
                ability if untrained else "",
                options=untrained_options(character),
                show_if=lambda values: values.get("ability") == UNTRAINED,
                hint="Rolled at 0, with three more botch dice.",
            ),
            *typed_fields(),
            *specialty_fields(character),
            DialogField(
                "ease_factor",
                "Ease Factor",
                "optint",
                None,
                hint="Blank for none; with one, the margin is shown.",
            ),
            DialogField(
                "modifier",
                "Other modifiers",
                "int",
                0,
                advanced=True,
                hint="A tool, the storyguide's call. The sheet's scores, "
                "wounds and Fatigue are added for you.",
            ),
            DialogField(
                "die",
                "Die",
                "tiles",
                free_roll.STRESS,
                options=[("Stress", free_roll.STRESS), ("Simple", free_roll.SIMPLE)],
                pictures={
                    free_roll.STRESS: form_spec.STRESS_DIE,
                    free_roll.SIMPLE: "d10",
                },
            ),
            *aura_fields(saga, here),
            DialogField(
                "for_what",
                "For",
                "text",
                "",
                placeholder="Climb the wall",
                advanced=True,
            ),
            DialogField(
                "visibility",
                "Who sees it",
                "select",
                seen_by,
                options=free_roll.visibility_options(saga, session, who),
                advanced=True,
            ),
            *entered_dice.dice_fields(saga),
        ]

    def request_of(values: dict[str, Any]) -> chronicle.RollRequest:
        stress = values.get("die", free_roll.STRESS) == free_roll.STRESS
        # Advanced's rows count only while they show.
        advanced = values if values.get(form_spec.ADVANCED) else {}
        return chronicle.RollRequest(
            stress=stress,
            modifier=advanced.get("modifier") or 0,
            botch_dice=1 if stress else 0,
            ease_factor=values.get("ease_factor"),
            for_what=(advanced.get("for_what") or "").strip(),
            character_id=character.id,
            visibility=advanced.get("visibility") or seen_by,
            sheet=chronicle.SheetRoll(
                values.get("characteristic") or "Intelligence",
                _rolled_ability(values),
                bool(values.get(_specialty_key(_rolled_ability(values)))),
                aura=values.get("aura") or 0,
                aura_realm=values.get("aura_realm") or "",
                in_regio=bool(values.get("aura_regio")),
            ),
        )

    def validate(values: dict[str, Any]) -> str | None:
        if values.get("ability") == UNTRAINED and not values.get("untrained"):
            return "Choose the untrained Ability."
        typed = values.get("untrained") if values.get("ability") == UNTRAINED else ""
        if typed in NAMED_IN_A_BOX and not _typed_name(values, typed):
            return f"Name the {typed.casefold()}."
        return chronicle.why_not_roll(saga, session, request_of(values), who)

    def the_roll(values: dict[str, Any]) -> str:
        return roll_words(saga, request_of(values))

    def apply(values: dict[str, Any]) -> Any:
        return free_roll.rolled_here(saga, values, request_of(values), table.roll)

    return Form(
        f"Roll: {escape(character.name)}",
        fields,
        apply,
        validate=validate,
        live=the_roll,
        inspector="The roll",
        save_label="Roll",
        help_id=HELP_ID,
    )


#: Botch dice in words, as The roll says them.
_COUNTS = ("one", "two", "three", "four", "five", "six", "seven", "eight", "nine")


def roll_words(saga: Saga, request: chronicle.RollRequest) -> str:
    """The roll as the form will make it, from the terms the Chronicle's
    card shows (chronicle.sheet_terms), in markup: "[b]Stress die +5[/]
    against Ease Factor 9: Strength +1, Athletics +3."; "" when the sheet
    can't be rolled (the form says why)."""
    try:
        terms, extra = chronicle.sheet_terms(saga, request)
    except ValueError:
        return ""
    die = "Stress die" if request.stress else "Simple die"
    total = sum(amount for _label, amount in terms)
    said = f"[b]{die} {dice_text.signed(total)}[/]"
    if request.ease_factor is not None:
        said += f" against Ease Factor {request.ease_factor}"
    said += f": {escape(dice_text.terms_text(terms))}"
    if extra and request.stress:
        count = _COUNTS[extra - 1] if extra <= len(_COUNTS) else str(extra)
        said += f", {count} more botch {'die' if extra == 1 else 'dice'}"
    return said + "."


def aura_fields(
    saga: Saga, here: scene_aura.AuraHere | None, ability_key: str = "ability"
) -> list[DialogField]:
    """The aura a supernatural Ability is rolled in, shown while one is
    chosen (in `ability_key`): the playing Scene's to start with."""

    def shown(values: dict[str, Any]) -> bool:
        return chronicle.supernatural(str(values.get(ability_key) or ""))

    start_realm = here.realm if here is not None else ""

    return [
        DialogField(
            "aura",
            "Aura",
            "int",
            here.aura if here is not None else 0,
            show_if=shown,
            hint="The aura it is rolled in, taken as Magic: the Scene's to "
            "start with. A foreign realm's adds a botch die a point.",
        ),
        DialogField(
            "aura_realm",
            "Aura's realm",
            "select",
            start_realm,
            options=[
                ("(no aura)", ""),
                *((r, r) for r in realms.aura_realms(saga, start_realm)),
            ],
            show_if=shown,
        ),
        DialogField(
            "aura_regio",
            "In a regio",
            "check",
            here.in_regio if here is not None else False,
            show_if=shown,
            hint="Twice the botch dice in a regio of another realm.",
        ),
    ]


def why_not_offered(saga: Saga, character: Character) -> str | None:
    """Why the sheet offers no Roll for `character` now, or None: a Session
    must be Under way, and whoever uses this copy may roll for them (a
    player for a character cast to them tonight). One who can't act is
    still offered it, and told why when they try."""
    session = chronicle.under_way(saga)
    if session is None:
        return "No Session is under way."
    who = chronicle.here()
    return table_rules.why_not_roll_for(
        saga, session, who, character.id, table_rules.PUBLIC
    )


def why_not_roll_here(saga: Saga, character: Character) -> str | None:
    """Why `character` can't be rolled for from the sheet now, or None: it
    must be offered (`why_not_offered`) and the character able to act."""
    return why_not_offered(saga, character) or table_rules.why_not_act(character, saga)
