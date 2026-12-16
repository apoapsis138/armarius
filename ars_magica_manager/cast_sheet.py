"""The cast at a glance: one line of figures for each character of a
Session's or a chapter's cast, for the storyguide's side of the table:
Initiative, Attack and Defence with their readiest weapon (bare hands if
none), Soak, Magic Resistance (a magus with Parma Magica, against their
weakest Form, in the aura where they are), Wounds, Fatigue and
Confidence, then each one's Personality Traits and chosen spells (those
mastered, and those marked Favourite on Known Spells).

Where they are is `aura_of`'s answer: realms.present_aura by default, and
scene_aura.aura_now from the pages, which know the Scene playing.

print_layout.cast_document lays it out for paper in the Scriptorum style;
`text` is the same for a window.

Pattern: Composite, as rules.fight.Unit treats a group of fighters as
one: the cast is read as one whole, each member answering the same
questions."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from . import catalog, sessions
from .arts import FORMS
from .markup import escape
from .models import Character, Saga
from .rules import bjornaer, combat, derived, penetration, realms, study
from .rules.fight import bare_hands

#: The figures' column titles, in order.
COLUMNS = ("Init", "Atk", "Dfn", "Soak", "MR", "Wounds", "Fatigue", "Conf")

#: The aura (score, realm) a character is in now.
AuraOf = Callable[[Saga, Character], tuple[int, str]]


@dataclass(frozen=True)
class CastRow:
    """One of the cast: their name and weapon, the figures in COLUMNS'
    order, their traits and chosen spells (plain text)."""

    name: str
    weapon: str
    figures: tuple[str, ...]
    traits: str
    spells: str


def _signed(n: int) -> str:
    return f"{n:+d}"


def _weapon(character: Character) -> tuple[str, combat.CombatTotals]:
    played = bjornaer.as_played(character)
    weapons = [i for i in played.inventory if i.kind == "weapon"]
    weapon = weapons[0] if weapons else bare_hands()
    return combat.row_label(weapon), combat.combat_totals(played, weapon)


def _resistance(saga: Saga, character: Character, aura_of: AuraOf) -> str:
    """Their weakest Form's Magic Resistance, in the aura where they are,
    with its realm's modifier (DE p. 411)."""
    if not study.has_parma(character):
        return "-"
    aura, realm = aura_of(saga, character)
    worst = min(
        int(
            penetration.magic_resistance(
                character, form.title(), aura=aura, aura_realm=realm
            ).total
        )
        for form in FORMS
    )
    return str(worst)


def _wounds(character: Character) -> str:
    w = character.wounds
    if w.dead:
        return "Dead"
    if w.incapacitated:
        return "Incapacitated"
    penalty = derived.character_wound_penalty(character)
    return _signed(penalty) if penalty else "Unhurt"


def chosen_spells(saga: Saga, character: Character) -> list[str]:
    """The spells the cast sheet shows: mastered, or marked Favourite."""
    found = []
    for known in character.spells_known:
        if known.mastery_score <= 0 and not known.favourite:
            continue
        spell = catalog.find_spell(saga, known.spell_id)
        name = spell.name if spell is not None else known.spell_id
        if known.mastery_score > 0:
            name += f" (Mastery {known.mastery_score})"
        found.append(name)
    return found


def row(
    saga: Saga, character: Character, aura_of: AuraOf = realms.present_aura
) -> CastRow:
    weapon, totals = _weapon(character)
    attack = "-" if totals.attack is None else _signed(int(totals.attack.total))
    confidence = character.background
    return CastRow(
        character.name,
        weapon,
        (
            _signed(int(totals.initiative.total)),
            attack,
            _signed(int(totals.defence.total)),
            _signed(int(derived.soak(character).total)),
            _resistance(saga, character, aura_of),
            _wounds(character),
            character.fatigue_level.title(),
            f"{confidence.confidence_score} ({confidence.confidence_points})",
        ),
        ", ".join(f"{t.name} {t.score:+d}" for t in character.personality_traits),
        "; ".join(chosen_spells(saga, character)),
    )


def rows(
    saga: Saga, cast: list[Character], aura_of: AuraOf = realms.present_aura
) -> list[CastRow]:
    return [row(saga, c, aura_of) for c in cast]


def session_cast(saga: Saga, session_id: str | None = None) -> list[Character]:
    """Who plays at a Session (the next planned one by default, else the
    last played), in the order cast."""
    session = next((s for s in saga.sessions if s.id == session_id), None)
    session = session or sessions.next_planned(saga) or sessions.last_played(saga)
    if session is None:
        return []
    found = (saga.character(c.character_id) for c in session.castings)
    return [c for c in found if c is not None]


def text(
    saga: Saga, cast: list[Character], aura_of: AuraOf = realms.present_aura
) -> str:
    """The cast at a glance for a window (markup)."""
    if not cast:
        return "No one is cast yet: who played whom is set on the Session."
    lines = []
    for found in rows(saga, cast, aura_of):
        figures = ", ".join(f"{t} {v}" for t, v in zip(COLUMNS, found.figures))
        lines.append(f"[b]{escape(found.name)}[/] ({escape(found.weapon)}): {figures}")
        if found.traits:
            lines.append(f"  Traits: {escape(found.traits)}")
        if found.spells:
            lines.append(f"  Spells: {escape(found.spells)}")
    return "\n".join(lines)
