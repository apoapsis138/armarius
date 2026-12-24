"""The spells a magus is made with and the highest level each may be (DE
pp. 44, 50)."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace

from ..catalog import DE_BOOK, Ability, Citation, CreationStage, Spell, folded
from ..records import AbilityXp
from .abilities import ability_modifiers, ability_score
from .arts import applicable_art
from .breakdown import Breakdown, Line, entry_line
from .characteristics import characteristic_total
from .context import RuleContext
from .creation import Check
from .ledger import label_of, listed, lost_step, spends_from
from .modifiers import collect_modifiers

LIMIT_CITATION = Citation(book=DE_BOOK, page=44, verified=True)
SPECIALTY_CITATION = Citation(book=DE_BOOK, page=50, verified=True)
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


def check_starting_spells(
    context: RuleContext, stage: CreationStage
) -> Iterator[Check]:
    """One check for each spell the stage paid for that is over its limit,
    which says what the limit is made of."""
    known = {held.id for held in context.character.spells}
    for spend in spends_from(context, stage.id):
        spell = context.catalog.get(spend.target)
        if spend.buys != "spells" or not isinstance(spell, Spell):
            continue
        if spell.id not in known:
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
    they don't know, as a storyguide's edit leaves them, and about what a
    step the catalog has lost paid for. None if there is nothing to say."""
    character = context.character
    spends = [s for s in character.creation_ledger if s.buys == "spells"]
    paid = {spend.target for spend in spends}
    known = {held.id for held in character.spells}
    unpaid = {held.id for held in character.spells if not held.grant} - paid
    words = [
        f"{what}: {listed(label_of(context, 'spells', each) for each in ids)}."
        for what, ids in (
            ("From no step", unpaid),
            ("Paid for and not known", paid - known),
        )
        if ids
    ]
    if gone := lost_step(context, spends, "spell level"):
        words.append(gone)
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
    if not held.xp:  # Never learnt, so nothing adds to it.
        return
    named = folded(stage.lab_specialty)
    if named and folded(held.specialty) == named:
        yield replace(
            _line("specialty", f"Specialty: {held.specialty}", 1),
            citation=SPECIALTY_CITATION,
        )
    yield from ability_modifiers(context, ability.id)[0]


def _line(source_id: str, label: str, amount: int) -> Line:
    return Line(
        source_id=source_id, label=label, amount=amount, citation=LIMIT_CITATION
    )
