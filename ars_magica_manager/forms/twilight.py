"""Resolve Twilight (More on Aging & Warping): the storyguide's choice of a
Twilight's effects, applied (DE pp. 229-230). A comprehended Twilight
gives a good Twilight Scar and xp in an Art, Magic Theory or Enigmatic
Wisdom (twice the Warping Points gained), a Hermetic or Supernatural
Virtue (Minor from 7 points, Major from 11), or a spell of that many
magnitudes; a Twilight not comprehended gives a bad scar and the same
taken away: xp lost, a Flaw (Minor from 7, Major from 11), or spells lost.
The scar is kept on Aging & Warping and the whole is written in the
Diary."""

from __future__ import annotations

from typing import Any

from .. import catalog, diaries, sourcebooks, spells
from ..arts import ARTS
from ..commands import Command, Form, Picked, carried_on, notes
from ..form_spec import DialogField
from ..markup import PROBLEM_GLYPH, escape
from ..models import (
    Ability,
    ArtScore,
    Character,
    Saga,
    Spell,
    VirtueFlawDef,
    VirtueFlawInstance,
)
from ..rules import creation_characteristics as cch
from ..rules import general_spells, warping, xp
from ..rules.rounding import round_up
from . import spell as spell_forms
from . import virtue as virtue_forms

TITLE = "Resolve Twilight"
#: Resolve Twilight's own help page.
HELP_ID = "resolve-twilight"
SOURCE = "Ars Magica Definitive Edition, Effects of Twilight, pp. 229-230"

XP, VIRTUE, SPELL, SCAR_ONLY = "xp", "virtue", "spell", "scar"
EFFECTS: list[tuple[str, str]] = [
    ("Experience (twice the points, gained or lost)", XP),
    ("A Virtue or Flaw (7 points or more)", VIRTUE),
    ("A spell (learned or lost)", SPELL),
    ("Only the scar", SCAR_ONLY),
]
#: What Twilight's experience may go to, besides the Arts.
KNOWLEDGE = ("Magic Theory", "Enigmatic Wisdom")
XP_PER_POINT = 2


def _offered(entry: VirtueFlawDef) -> bool:
    return bool(
        {"Hermetic", "Supernatural"}.intersection(
            (entry.category, *entry.extra_categories)
        )
    )


def virtue_options(
    *, comprehended: bool, saga: Saga | None = None
) -> list[tuple[str, str]]:
    side = "Virtue" if comprehended else "Flaw"
    books = sourcebooks.content_books(saga)
    return [
        (f"{escape(e.name)} ({e.tier} {e.category})", e.id)
        for e in catalog.virtue_flaws_by_name(catalog.load_virtue_flaw_catalog())
        if e.side == side and _offered(e) and books.offers(e.source)
    ]


def magnitude(level: int | None) -> int:
    """A spell's magnitude; a spell of no set level (a general one) is 1."""
    return max(1, round_up((level or 0) / 5))


def _comprehended(values: dict[str, Any]) -> bool:
    return bool(values.get("comprehended"))


def _effect(kind: str, *, comprehended: bool | None = None) -> Any:
    return lambda v: (
        (v.get("effect") == kind)
        and (comprehended is None or _comprehended(v) == comprehended)
    )


def _learned(values: dict[str, Any]) -> Spell | None:
    """The catalog spell chosen as the one learned."""
    return catalog.load_spell_catalog_by_id().get(values.get("spell") or "")


def _learns_general(values: dict[str, Any]) -> bool:
    """Whether a comprehended Twilight is to teach a General spell, which
    is learned at a level (DE p. 313)."""
    return _effect(SPELL, comprehended=True)(values) and general_spells.at_no_level(
        _learned(values)
    )


def _known_already(
    saga: Saga, character: Character, values: dict[str, Any]
) -> str | None:
    """Why the General spell chosen can't be learned: the magus knows that
    version already."""
    if not _learns_general(values):
        return None
    return spell_forms.known_already(
        saga, character, _learned(values), values.get("spell_level")
    )


def _spell_option(spell: Spell) -> tuple[str, str]:
    level = "General" if spell.level is None else spell.level
    return (
        f"{escape(spell.name)} ({spell.technique[:2]}{spell.form[:2]} {level})",
        spell.id,
    )


def _known_spells(saga: Saga, character: Character) -> dict[str, Spell]:
    return {
        k.spell_id: spell
        for k in character.spells_known
        if (spell := catalog.find_spell(saga, k.spell_id)) is not None
    }


def _lost_key(index: int) -> str:
    return f"lost_spell_{index}" if index else "lost_spell"


def _lost_spells(values: dict[str, Any]) -> list[str]:
    selected: list[str] = []
    while chosen := values.get(_lost_key(len(selected))):
        selected.append(chosen)
    return selected


def _loss_check(points: int, total: int) -> str:
    return f"{total} of {points} magnitudes chosen."


def _lost_spell_state(
    known: dict[str, Spell], values: dict[str, Any]
) -> tuple[list[str], int, bool, bool]:
    selected = _lost_spells(values)
    unique = set(selected)
    total = sum(magnitude(known[key].level) for key in unique if key in known)
    return selected, total, len(unique) != len(selected), unique <= known.keys()


def _loss_fields(known: dict[str, Spell]) -> list[DialogField]:
    losing = _effect(SPELL, comprehended=False)
    choices = [(escape(spell.name), key) for key, spell in known.items()]

    def check(values: dict[str, Any]) -> str:
        points = values.get("points") or 0
        _selected, total, duplicated, all_known = _lost_spell_state(known, values)
        exact = points == total and not duplicated and all_known
        mark = "✓" if exact else PROBLEM_GLYPH
        return (
            f"{mark} {points} Warping Points: lose {points} magnitudes' worth of spells "
            "(magnitude is Level / 5).\n"
            f"{_loss_check(points, total)} If no spells add up exactly, the storyguide decides (DE p. 230)."
        )

    return [
        *(
            DialogField(
                _lost_key(index),
                "" if index else "Spells lost",
                "select",
                None,
                options=choices,
                allow_blank=True,
                placeholder="(and another)" if index else "(choose)",
                show_if=lambda values, index=index: (
                    losing(values) and len(_lost_spells(values)) >= index
                ),
            )
            for index in range(max(1, len(known)))
        ),
        DialogField("_loss_check", "", "info", live_info=check, show_if=losing),
    ]


def _trait_hint(values: dict[str, Any]) -> str:
    points = values.get("points") or 0
    tier = warping.twilight_trait_tier(points)
    side = "Virtue" if _comprehended(values) else "Flaw"
    return (
        f"{points} Warping Points: choose a {tier} {side} (DE p. 230)." if tier else ""
    )


def fields(saga: Saga, character: Character) -> list[DialogField]:
    return [
        DialogField(
            "comprehended",
            "Comprehended",
            "check",
            False,
            hint="A Twilight understood marks the maga well; one not, badly.",
        ),
        DialogField(
            "points",
            "Warping Points gained",
            "int",
            2,
            hint="In all: those that brought on the Twilight and the simple "
            "die more (DE p. 229).",
        ),
        DialogField("effect", "Effect", "select", XP, options=EFFECTS),
        DialogField(
            "art",
            "Art or Ability",
            "select",
            "Magic Theory",
            options=[(a, a) for a in (*KNOWLEDGE, *ARTS)],
            show_if=_effect(XP),
        ),
        DialogField(
            "virtue",
            "Virtue gained",
            "select",
            None,
            options=virtue_options(comprehended=True, saga=saga),
            allow_blank=True,
            placeholder="(choose)",
            show_if=_effect(VIRTUE, comprehended=True),
            live_hint=_trait_hint,
        ),
        DialogField(
            "flaw",
            "Flaw gained",
            "select",
            None,
            options=virtue_options(comprehended=False, saga=saga),
            allow_blank=True,
            placeholder="(choose)",
            show_if=_effect(VIRTUE, comprehended=False),
            live_hint=_trait_hint,
        ),
        DialogField(
            "spell",
            "Spell learned",
            "select",
            None,
            options=[_spell_option(s) for s in catalog.load_spell_catalog()],
            allow_blank=True,
            placeholder="(choose)",
            show_if=_effect(SPELL, comprehended=True),
            hint="The storyguide's choice, of as many magnitudes as the points; they "
            "need not be able to cast it.",
        ),
        DialogField(
            "spell_level",
            "Level learned",
            "optint",
            None,
            placeholder="e.g. 15",
            show_if=_learns_general,
            hint="A General spell is learned at a level, as the magus's own "
            "version, of as many magnitudes as the points (DE p. 313).",
        ),
        *_loss_fields(_known_spells(saga, character)),
        DialogField(
            "scar",
            "Twilight Scar",
            "area",
            "",
            hint="Something minor and magical: pleasant if comprehended, "
            "annoying if not (DE pp. 229-230).",
        ),
    ]


def problem(values: dict[str, Any], saga: Saga | None = None) -> str | None:
    """Why the choice can't be applied (None if it can)."""
    points = values.get("points") or 0
    comprehended = _comprehended(values)
    if points < 1:
        return "Type the Warping Points the Twilight gave."
    effect = values.get("effect")
    if effect == VIRTUE:
        tier = warping.twilight_trait_tier(points)
        if not tier:
            return f"A Virtue or Flaw needs {warping.TWILIGHT_TRAIT_MINIMUM} Warping Points or more."
        chosen = values.get("virtue" if comprehended else "flaw")
        if not chosen:
            return "Choose the Virtue." if comprehended else "Choose the Flaw."
        entry = catalog.load_virtue_flaw_catalog_by_id().get(chosen)
        if (
            entry is None
            or entry.side != ("Virtue" if comprehended else "Flaw")
            or not _offered(entry)
            or not sourcebooks.content_books(saga).offers(entry.source)
        ):
            return "Choose an offered Virtue or Flaw."
        if entry.tier != tier:
            return f"{points} points give a {tier} one, not {entry.tier}."
    if effect == SPELL:
        if comprehended:
            spell = _learned(values)
            if spell is None:
                return "Choose the spell learned."
            name, level = escape(spell.name), spell.level
            if level is None:
                level = values.get("spell_level")
                if not level or level < 1:
                    return f"Type the level {name} is learned at."
                name = f"{name} at level {level}"
            if magnitude(level) != points:
                return (
                    f"The spell should be of {points} magnitudes; "
                    f"{name} is of {magnitude(level)}."
                )
        elif not values.get("lost_spell"):
            return "Choose a spell lost."
    return None


def _give_xp(character: Character, name: str, amount: int) -> int:
    """Add (or take, never below 0) `amount` xp; returns the change."""
    if name in ARTS:
        art = character.arts.setdefault(name.lower(), ArtScore())
        return xp.add_xp(art, amount)
    ability = next((a for a in character.abilities if a.name == name), None)
    if ability is None:
        if amount <= 0:
            return 0
        ability = Ability(name)
        character.abilities.append(ability)
    return xp.add_xp(ability, amount)


def _lost_spell_problem(
    saga: Saga, character: Character, values: dict[str, Any]
) -> str | None:
    if not _effect(SPELL, comprehended=False)(values):
        return None
    known = _known_spells(saga, character)
    _selected, total, duplicated, all_known = _lost_spell_state(known, values)
    if duplicated:
        return "Choose each lost spell once."
    if not all_known:
        return "Choose spells the magus knows."
    sizes = {key: magnitude(spell.level) for key, spell in known.items()}
    points = values["points"]
    if total == points:
        return None
    possible = {0}
    for size in sizes.values():
        possible |= {current + size for current in possible if current + size <= points}
        if points in possible:
            return _loss_check(points, total)
    return None


def apply(
    saga: Saga,
    character: Character,
    values: dict[str, Any],
    *,
    params: dict[str, str] | None = None,
) -> list[str]:
    points = int(values.get("points") or 0)
    comprehended = _comprehended(values)
    effect = values.get("effect")
    told: list[str] = []
    if effect == XP:
        name = values.get("art") or "Magic Theory"
        amount = XP_PER_POINT * points
        change = _give_xp(character, name, amount if comprehended else -amount)
        told.append(
            f"{abs(change)} xp {'gained' if change >= 0 else 'lost'} in {name}."
        )
    elif effect == VIRTUE:
        chosen = values.get("virtue" if comprehended else "flaw") or ""
        entry = catalog.load_virtue_flaw_catalog_by_id().get(chosen)
        instance = VirtueFlawInstance(chosen, params or {})
        character.virtues_flaws.append(instance)
        cch.apply_virtue(saga, character, instance)
        told.append(f"{entry.name if entry else chosen} gained.")
    elif effect == SPELL:
        if comprehended:
            chosen = values.get("spell") or ""
            learned = spells.learn_at_level(
                saga, character, chosen, values.get("spell_level")
            )
            spell = catalog.find_spell(saga, learned or chosen)
            name = spell.name if spell else chosen
            told.append(f"{name} learned." if learned else f"{name} known already.")
        else:
            lost = _lost_spells(values)
            known = _known_spells(saga, character)
            character.spells_known = [
                k for k in character.spells_known if k.spell_id not in lost
            ]
            told.extend(f"{known[key].name} forgotten." for key in lost if key in known)
    scar = (values.get("scar") or "").strip()
    if scar:
        aging = character.aging
        aging.twilight_scars = "\n".join(
            line for line in (aging.twilight_scars, scar) if line
        )
        told.append(f"Twilight Scar: {scar}")
    kind = "comprehended" if comprehended else "not comprehended"
    diaries.write(
        saga.current_year,
        saga.current_season,
        "Twilight",
        f"A Twilight {kind} ({points} Warping Points): " + " ".join(told),
        characters=[character],
    )
    return notes(*(escape(t) for t in told), "Written in the Diary.")


def resolve_twilight_form(saga: Saga, character: Character) -> Form:
    def save(values: dict[str, Any]) -> Command | list[str]:
        if values.get("effect") == VIRTUE:
            key = "virtue" if _comprehended(values) else "flaw"
            entry = catalog.load_virtue_flaw_catalog_by_id().get(values.get(key) or "")
            if entry is not None:

                def finish(found: Any) -> Command | list[str]:
                    if isinstance(found, Picked):
                        return apply(saga, character, values, params=found.value.params)
                    return found

                return carried_on(
                    virtue_forms.pick_gained_trait(saga, character, entry), finish
                )
        return apply(saga, character, values)

    return Form(
        f"{TITLE}: {escape(character.name)}",
        lambda: fields(saga, character),
        save,
        validate=lambda values: (
            problem(values, saga)
            or _known_already(saga, character, values)
            or _lost_spell_problem(saga, character, values)
        ),
        help_id=HELP_ID,
    )
