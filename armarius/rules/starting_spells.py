"""The spells a magus is made with and the highest level each may be (DE
pp. 44, 50)."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace

from ..catalog import DE_BOOK, Ability, Citation, CreationStage, Spell, folded
from ..records import AbilityXp, CreationSpend
from .abilities import ability_modifiers, ability_score
from .arts import applicable_art
from .breakdown import Breakdown, Line, entry_line
from .characteristics import characteristic_total
from .context import RuleContext
from .creation import Check
from .modifiers import collect_modifiers

LIMIT_CITATION = Citation(book=DE_BOOK, page=44, verified=True)
SPECIALTY_CITATION = Citation(book=DE_BOOK, page=50, verified=True)
#: What the limit adds to the scores.
LIMIT_BONUS = 3


def starting_spell_limit(
    context: RuleContext, stage: CreationStage, spell: Spell
) -> Breakdown:
    """The highest level `spell` may be to start with: Technique + Form +
    Intelligence + Magic Theory + 3 (DE p. 44), each as it counts in use, and
    1 more for a specialty in inventing spells (DE p. 50). The stage says
    which Ability is Magic Theory and what that specialty is called."""
    lines: list[Line] = []
    for art in (spell.technique, spell.form):
        lines += applicable_art(context, art, spell.requisites, LIMIT_CITATION).lines
    lines += characteristic_total(context, "intelligence", LIMIT_CITATION).lines
    notes: tuple[str, ...] = ()
    ability = context.catalog.get(stage.lab_ability or "")
    if isinstance(ability, Ability):
        lines += _lab_ability(context, stage, ability)
    elif stage.lab_ability:
        notes = ("The catalog has no entry for an Ability it counts.",)
    lines.append(_line("starting_spells", "Starting spells", LIMIT_BONUS))
    modifiers, unknown = collect_modifiers(context, "starting_spell_limit")
    return Breakdown(
        total_kind="starting_spell_limit",
        lines=(*lines, *modifiers),
        unknown=unknown,
        notes=notes,
    )


def is_for_a_spell(context: RuleContext, spend: CreationSpend) -> bool:
    """Whether a ledger line paid for a spell, one the catalog has lost
    included."""
    return isinstance(context.catalog.get(spend.target), Spell) or any(
        known.id == spend.target for known in context.character.spells
    )


def check_starting_spells(
    context: RuleContext, stage: CreationStage
) -> Iterator[Check]:
    """One check for each spell the stage paid for that is over its limit,
    which says what the limit is made of."""
    known = {held.id for held in context.character.spells}
    for spend in context.character.creation_ledger:
        spell = context.catalog.get(spend.target)
        if spend.budget != stage.id or spend.target not in known:
            continue
        if not isinstance(spell, Spell):
            continue
        limit = starting_spell_limit(context, stage, spell)
        if spell.level > limit.total:
            most = f"the highest they may start with is {limit.total}."
            yield Check(
                step=spell.label(),
                mark="✘",
                words=" ".join(
                    (f"It is level {spell.level}, and {most}", *limit.notes)
                ),
                citation=LIMIT_CITATION,
                limit=limit,
            )


def check_spells_by_hand(context: RuleContext) -> Check | None:
    """Advice about each spell no step paid for, and each one paid for that
    they don't know, as a storyguide's edit leaves them. None if there is
    nothing to say."""
    character = context.character
    paid = {s.target for s in character.creation_ledger if is_for_a_spell(context, s)}
    known = {held.id for held in character.spells}
    unpaid = {held.id for held in character.spells if not held.grant} - paid
    words = [
        f"{what}: {_listed(context, ids)}."
        for what, ids in (
            ("From no step", unpaid),
            ("Paid for and not known", paid - known),
        )
        if ids
    ]
    if not words:
        return None
    return Check(
        step="Spells by hand",
        mark="☞",
        words=" ".join(words),
        citation=LIMIT_CITATION,
    )


def _lab_ability(
    context: RuleContext, stage: CreationStage, ability: Ability
) -> Iterator[Line]:
    held = next(
        (
            a
            for a in context.character.abilities
            if (a.id, a.detail) == (ability.id, "")
        ),
        AbilityXp(id=ability.id, xp=0),
    )
    score = entry_line(ability, ability.label(), ability_score(held))
    yield replace(score, citation=LIMIT_CITATION)
    named = folded(stage.lab_specialty)
    if held.xp and named and folded(held.specialty) == named:
        yield replace(
            _line("specialty", f"Specialty: {held.specialty}", 1),
            citation=SPECIALTY_CITATION,
        )
    yield from ability_modifiers(context, ability.id)[0]


def _line(source_id: str, label: str, amount: int) -> Line:
    return Line(
        source_id=source_id, label=label, amount=amount, citation=LIMIT_CITATION
    )


def _listed(context: RuleContext, ids: set[str]) -> str:
    entries = (context.catalog.get(each) for each in ids)
    return ", ".join(
        sorted(
            {e.label() if e else "a spell the catalog doesn't have" for e in entries}
        )
    )
