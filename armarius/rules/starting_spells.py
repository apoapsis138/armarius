"""The spells a magus is made with and the highest level each may be (DE
pp. 44, 50)."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from dataclasses import replace

from ..catalog import DE_BOOK, Ability, Citation, CreationStage, Spell, folded
from ..records import AbilityXp, Character
from .abilities import ability_score
from .arts import applicable_art
from .breakdown import Breakdown, Line, entry_line
from .characteristics import characteristic_total
from .context import RuleContext
from .creation import Check
from .ledger import label_of, listed, lost_step, spends_from, spends_of
from .modifiers import collect_modifiers
from .options import is_on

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
    ability = context.catalog.get(stage.lab_ability or "")
    if isinstance(ability, Ability):
        score, *added = score_in_use(context, ability, LIMIT_CITATION).lines
        lines += (score, *_specialty(context, stage, ability), *added)
    lines.append(_line("starting_spells", "Starting spells", LIMIT_BONUS))
    modifiers, unknown = collect_modifiers(context, "starting_spell_limit")
    return Breakdown(
        total_kind="starting_spell_limit",
        lines=(*lines, *modifiers),
        unknown=unknown,
    )


def as_they_were(
    context: RuleContext, stage: CreationStage, at_age: int | None
) -> Character:
    """The character without the experience they put in Arts and Abilities
    after the year of the stage they reached `at_age` in. None is no year: all
    they have for a stage that follows another, and for any other what they had
    before one that does."""
    character = context.character
    later: Counter[tuple[str, str, str]] = Counter()
    for spend in spends_of(character):
        if stage.follows:
            is_later = (
                at_age is not None and spend.age is not None and spend.age > at_age
            )
        else:
            paid_by = context.catalog.get(spend.budget)
            is_later = isinstance(paid_by, CreationStage) and bool(paid_by.follows)
        if is_later:
            later[spend.buys, spend.target, folded(spend.detail)] += spend.amount
    return replace(
        character,
        arts=tuple(
            replace(held, xp=max(0, held.xp - later["arts", held.art, ""]))
            for held in character.arts
        ),
        abilities=tuple(
            replace(
                held,
                xp=max(
                    held.granted_xp,
                    held.xp - later["abilities", held.id, folded(held.detail)],
                ),
            )
            for held in character.abilities
        ),
    )


def check_starting_spells(
    context: RuleContext, stage: CreationStage
) -> Iterator[Check]:
    """One check for each spell the stage paid for that is over its limit,
    which says what the limit is made of. One from a year is held to the
    scores they had by the end of it, or to those they end with in a saga that
    spends the years as one sum, and one from a stage with no years to those
    they had before any later ones."""
    as_one = is_on(context.saga, "lump_sum_years")
    known = {held.id for held in context.character.spells}
    for spend in spends_from(context, stage.id):
        spell = context.catalog.get(spend.target)
        if spend.buys != "spells" or not isinstance(spell, Spell):
            continue
        if spell.id not in known:
            continue
        at_age = None if as_one else spend.age
        character = as_they_were(context, stage, at_age)
        then = replace(context, character=character)
        when = ""
        if at_age is not None:
            when = f" at age {at_age}"
        elif character != context.character:
            when = " before any later years"
        limit = starting_spell_limit(then, stage, spell)
        if spell.level > limit.total:
            yield Check(
                step=spell.label(),
                mark="✘",
                words=f"It is level {spell.level}, and the highest they may start "
                f"with{when} is {limit.total}.",
                citation=LIMIT_CITATION,
                limit=limit,
            )


def check_spells_by_hand(context: RuleContext) -> Check | None:
    """Advice about each spell no step paid for, and each one paid for that
    they don't know, as a storyguide's edit leaves them, and about what a
    step the catalog has lost paid for. None if there is nothing to say."""
    character = context.character
    spends = [s for s in spends_of(character) if s.buys == "spells"]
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


def score_in_use(
    context: RuleContext, ability: Ability, citation: Citation
) -> Breakdown:
    """The score they have in an Ability with no blank and what adds to it,
    which is nothing in one never learnt. `citation` is the page that reads
    it."""
    held = _held(context, ability)
    score = entry_line(ability, ability.label(), ability_score(held))
    added, unknown = (
        collect_modifiers(context, "ability", ability.id) if held.xp else ((), ())
    )
    return Breakdown(
        total_kind="ability",
        lines=(replace(score, citation=citation), *added),
        unknown=unknown,
    )


def _specialty(
    context: RuleContext, stage: CreationStage, ability: Ability
) -> Iterator[Line]:
    held = _held(context, ability)
    named = folded(stage.lab_specialty)
    if held.xp and named and folded(held.specialty) == named:
        yield replace(
            _line("specialty", f"Specialty: {held.specialty}", 1),
            citation=SPECIALTY_CITATION,
        )


def _held(context: RuleContext, ability: Ability) -> AbilityXp:
    key = (ability.id, "")
    held = (a for a in context.character.abilities if (a.id, a.detail) == key)
    return next(held, AbilityXp(id=ability.id, xp=0))


def _line(source_id: str, label: str, amount: int) -> Line:
    return Line(
        source_id=source_id, label=label, amount=amount, citation=LIMIT_CITATION
    )
