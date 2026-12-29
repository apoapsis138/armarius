"""The spells a magus is made with and the highest level each may be (DE
pp. 44, 50), and the highest they may learn later (DE p. 251)."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from dataclasses import replace
from functools import partial

from ..catalog import DE_BOOK, Ability, Citation, CreationStage, Spell
from ..records import AbilityXp, NonBlankText
from .abilities import ability_held, specialty_in_use
from .arts import applicable_art, arts_added
from .breakdown import Breakdown, Line, entry_line
from .characteristics import characteristic_total
from .context import RuleContext
from .counted_xp import ability_score
from .creation import Check
from .ledger import (
    BEFORE_LATER,
    as_they_were,
    label_of,
    listed,
    lost_step,
    spends_from,
    spends_of,
)
from .modifiers import collect_modifiers, collect_ratios
from .options import is_on
from .structural import magical_focus

LIMIT_CITATION = Citation(book=DE_BOOK, page=44, verified=True)
SPECIALTY_CITATION = Citation(book=DE_BOOK, page=50, verified=True)
LAB_TOTAL_CITATION = Citation(book=DE_BOOK, page=249, verified=True)
LIMIT_BONUS = 3


def starting_spell_limit(
    context: RuleContext, stage: CreationStage, spell: Spell, *, within_focus: bool
) -> Breakdown:
    """The highest level `spell` may be to start with: Technique + Form +
    Intelligence + Magic Theory + 3 (DE p. 44), each as it counts in use, and
    1 more for a specialty in inventing spells (DE p. 50). A Magical Focus
    counts for one `within_focus`, as in a Lab Total. The stage says which
    Ability is Magic Theory and what that specialty is called."""
    beside = partial(_specialty, context, stage)
    lines = _basic_lab_lines(
        context, stage, spell, LIMIT_CITATION, beside, within_focus=within_focus
    )
    lines.append(_line("starting_spells", "Starting spells", LIMIT_BONUS))
    modifiers, unknown = collect_modifiers(context, "starting_spell_limit")
    return Breakdown(
        total_kind="starting_spell_limit",
        lines=(*lines, *modifiers),
        unknown=unknown,
    )


def learning_limit(
    context: RuleContext, spell: Spell, *, within_focus: bool
) -> Breakdown:
    """The highest level `spell` may be for them to learn it: their Lab Total in
    its Arts (DE p. 251), which is Technique + Form + Intelligence + Magic
    Theory + Aura Modifier (DE p. 249), in a place with no aura, with a Magical
    Focus for one `within_focus` (DE p. 94). A creation stage says which Ability
    is Magic Theory."""
    stages = context.catalog.entries.values()
    stage = next(
        (s for s in stages if isinstance(s, CreationStage) and s.lab_ability), None
    )
    lines = _basic_lab_lines(
        context, stage, spell, LAB_TOTAL_CITATION, within_focus=within_focus
    )
    made = Breakdown(total_kind="lab_total", lines=tuple(lines))
    return replace(made, ratios=collect_ratios(context, "lab_total", arts_added(made)))


def _basic_lab_lines(
    context: RuleContext,
    stage: CreationStage | None,
    spell: Spell,
    page: Citation,
    beside: Callable[[Ability], Iterable[Line]] = lambda _: (),
    *,
    within_focus: bool,
) -> list[Line]:
    """Technique + Form + Intelligence + Magic Theory, each as it counts in
    use, what goes `beside` the last, and what a Magical Focus adds."""
    arts = [
        applicable_art(context, art, spell.requisites, page)
        for art in (spell.technique, spell.form)
    ]
    lines = [line for art in arts for line in art.lines]
    lines += characteristic_total(context, "intelligence", page).lines
    ability = context.catalog.get(stage.lab_ability or "") if stage else None
    if isinstance(ability, Ability):
        score, *added = score_in_use(context, ability, page).lines
        lines += (score, *beside(ability), *added)
    if within_focus:
        lines += magical_focus(context, arts)
    return lines


def check_starting_spells(
    context: RuleContext, stage: CreationStage
) -> Iterator[Check]:
    """One check for each spell the stage paid for that is over its limit,
    which says what the limit is made of. One from a year is held to the
    scores they had by the end of it, or to those they end with in a saga that
    spends the years as one sum, and one from a stage with no years to those
    they had before any later ones."""
    as_one = is_on(context.saga, "lump_sum_years")
    known = {held.id: held for held in context.character.spells}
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
            when = BEFORE_LATER
        ticked = known[spell.id].within_focus
        limit = starting_spell_limit(then, stage, spell, within_focus=ticked)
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
    score = entry_line(ability, ability.label(), ability_score(context, held))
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
    own = specialty_in_use(context, held)
    if (
        stage.lab_specialty
        and own
        and NonBlankText(own) == NonBlankText(stage.lab_specialty)
    ):
        yield replace(
            _line("specialty", f"Specialty: {own}", 1),
            citation=SPECIALTY_CITATION,
        )


def _held(context: RuleContext, ability: Ability) -> AbilityXp:
    return ability_held(context.character, ability.id, "")


def _line(source_id: str, label: str, amount: int) -> Line:
    return Line(
        source_id=source_id, label=label, amount=amount, citation=LIMIT_CITATION
    )
