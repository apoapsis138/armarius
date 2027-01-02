"""The experience a character is made with (DE pp. 44, 48-51), and the ledger
that says which creation budget paid for what.

Pattern: Strategy reduced to a catalog entry. Each budget is a
`CreationStage`, and one function works out any of them, so a pack that adds a
stage adds a budget.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from fractions import Fraction

from ..catalog import (
    DE_BOOK,
    Ability,
    Citation,
    CreationStage,
    GivenStage,
)
from ..records import (
    AbilityKey,
    AbilityXp,
    Art,
    ArtXp,
    Character,
    CreationSpend,
    LabSeasons,
    Purchase,
    check_int,
)
from .abilities import ability_held, ability_key
from .access import (
    ability_access,
    check_access,
    check_languages_known,
    check_must_spend,
    check_specializations,
)
from .breakdown import Breakdown, Line, entry_line
from .characteristics import age
from .context import RuleContext
from .counted_xp import ability_score
from .creation import Check, Mark, worst
from .creation_limits import creation_ability_cap, halvings, is_limited_by_age
from .ledger import (
    SpendRow,
    as_art,
    bought_label,
    count,
    is_begun,
    is_lost,
    lab_seasons,
    label_of,
    listed,
    lost_step,
    spend_lines,
    spend_row,
    spends_from,
    spends_of,
)
from .modifiers import held_entries
from .scores import multiplied
from .stage_abilities import check_stage_abilities
from .stage_years import (
    SharedApprenticeship,
    begins_at,
    check_years,
    given_once,
    is_abandoned_apprentice,
    is_by_seasons,
    is_open_to,
    is_theirs,
    lab_work_lines,
    replacement_of,
    shared_apprenticeship,
    yearly_xp,
    years_given,
)
from .starting_spells import (
    check_spells_by_hand,
    check_starting_spells,
)
from .supernatural import check_supernatural_abilities

LATER_LIFE_CITATION = Citation(book=DE_BOOK, page=49, verified=True)
ABANDONED_CITATION = Citation(book=DE_BOOK, page=119, verified=True)
#: P. 52 has the rolls start "from the age of 35"; p. 43, the rule itself, has
#: them for "over 35".
AGING_ROLLS_CITATION = Citation(book=DE_BOOK, page=43, verified=True)
LAST_YEAR_UNAGED = 35


def spend_xp(
    character: Character, spend: CreationSpend, specialty: str = ""
) -> Character:
    """The character with the experience in their Art or Ability, and the line
    that says what paid for it last in their ledger. An Ability they have in
    another case is the same one, and the line names it as they have it. A
    `specialty` takes the place of the Ability's, and an empty one changes
    nothing. ValueError for a spell, which has no experience, and for an Art
    given a specialty."""
    if spend.buys == "spells":
        raise ValueError("A spell has no experience to add to.")
    ledger = character.creation_ledger
    if spend.buys == "arts" and (art := as_art(spend.target)):
        if specialty:
            raise ValueError("An Art has no specialty.")
        paid = with_art_xp(character, art, spend.amount)
        return replace(paid, creation_ledger=(*ledger, spend))
    held = ability_held(character, spend.target, spend.detail)
    spend = replace(spend, detail=held.detail)
    paid = replace(
        held, xp=held.xp + spend.amount, specialty=specialty or held.specialty
    )
    return replace(with_ability(character, paid), creation_ledger=(*ledger, spend))


def refund_xp(character: Character, line: int, *, keep_paid: bool = False) -> Character:
    """The character without that line of their ledger, counted from 0, or
    what it bought. What a storyguide has since taken away by hand isn't taken
    twice, and what was given for free stays. With `keep_paid`, so does as
    much of what they have as the lines left paid for. An Ability's specialty
    goes with the last of its experience. ValueError for no such line."""
    ledger = character.creation_ledger
    if type(line) is not int or not 0 <= line < len(ledger):
        raise ValueError("The creation ledger has no such line.")
    spend = ledger[line]
    character = replace(character, creation_ledger=ledger[:line] + ledger[line + 1 :])
    if isinstance(spend, LabSeasons):
        return character
    if spend.buys == "arts" and (art := as_art(spend.target)):
        has = next((a.xp for a in character.arts if a.art == art), 0)
        spare = has - (_paid_for(character, spend) if keep_paid else 0)
        return with_art_xp(character, art, -min(spend.amount, max(spare, 0)))
    if spend.buys == "spells":
        known = tuple(s for s in character.spells if s.grant or s.id != spend.target)
        return replace(character, spells=known)
    held = ability_held(character, spend.target, spend.detail)
    if held not in character.abilities:
        return character
    kept = held.granted_xp + (_paid_for(character, spend) if keep_paid else 0)
    left = max(held.xp - spend.amount, min(held.xp, kept))
    specialty = held.specialty if left else ""
    return with_ability(character, replace(held, xp=left, specialty=specialty))


def _paid_for(character: Character, spend: CreationSpend) -> int:
    """What the lines of their ledger put in the Art or Ability `spend` did."""

    row = spend_row(spend.buys, spend.target, spend.detail)
    return sum(
        line.amount
        for line in spends_of(character)
        if spend_row(line.buys, line.target, line.detail) == row
    )


def set_xp(
    character: Character,
    budget: str,
    ability: AbilityXp,
    amount: int,
    age: int | None = None,
    *,
    all_years: bool = False,
) -> Character:
    """The character with exactly `amount` of the budget's experience in the
    Ability, from the year they reached `age` in if it says, and with the
    specialty `ability` has, an empty one included. What was given for free
    stays. ValueError for less than none, and for a specialty with no
    experience left under it."""
    held = ability_held(character, ability.id, ability.detail)
    asked = held.id, held.detail
    character, added = _set_line(
        character, budget, "abilities", asked, amount, age, all_years=all_years
    )
    xp = max(held.xp + added, held.granted_xp)
    held = replace(held, xp=xp, specialty=ability.specialty)
    if held.specialty and not held.xp:
        raise ValueError(
            "Give it some xp before its Specialty, or clear the Specialty."
        )
    return with_ability(character, held)


def set_art_xp(
    character: Character,
    budget: str,
    art: Art,
    amount: int,
    age: int | None = None,
    *,
    all_years: bool = False,
) -> Character:
    """`set_xp` for an Art."""
    character, added = _set_line(
        character, budget, "arts", (art, ""), amount, age, all_years=all_years
    )
    return with_art_xp(character, art, added) if added else character


def _set_line(
    character: Character,
    budget: str,
    buys: Purchase,
    asked: tuple[str, str],
    amount: int,
    age: int | None,
    *,
    all_years: bool = False,
) -> tuple[Character, int]:
    """The character whose ledger has the budget pay exactly `amount` for what
    `asked` names, by target and detail, in the year they reached `age` in, and
    how much more than before that is. It is one line where the first one stood,
    or none for 0, and an `amount` that is what it pays already leaves its lines
    as they are, notes and all."""
    check_int(amount, "Experience", minimum=0)
    target, detail = asked
    row = spend_row(buys, target, detail)
    ledger: list[CreationSpend | LabSeasons] = []
    paid, at = 0, None
    for line in character.creation_ledger:
        if (
            isinstance(line, CreationSpend)
            and line.budget == budget
            and (all_years or line.age == age)
            and spend_row(line.buys, line.target, line.detail) == row
        ):
            at = len(ledger) if at is None else at
            paid += line.amount
        else:
            ledger.append(line)
    if amount == paid:
        return character, 0
    if amount:
        spend = CreationSpend(
            budget=budget,
            buys=buys,
            target=target,
            detail=detail,
            amount=amount,
            age=age,
        )
        ledger.insert(len(ledger) if at is None else at, spend)
    return replace(character, creation_ledger=tuple(ledger)), amount - paid


def renameable(context: RuleContext, held: AbilityXp) -> Ability | None:
    """The catalog's entry for an Ability of theirs, if it may be given another
    name: one with a blank, which nothing gave them for free."""
    ability = context.catalog.get(held.id)
    if held not in context.character.abilities or held.grants:
        return None
    return ability if isinstance(ability, Ability) and ability.has_blank else None


def rename_ability(character: Character, held: AbilityXp, to: str) -> Character:
    """The character with `to` filling the blank of the Ability they have, and
    of each line of their ledger that paid for it, so that the two still agree.
    ValueError if another Ability of theirs, or a line that paid for one since
    taken away, is that one already."""
    now = ability_key(held.id, to)
    ledger: list[CreationSpend | LabSeasons] = []
    others = {each.key for each in character.abilities if each != held}
    for line in character.creation_ledger:
        if isinstance(line, CreationSpend) and line.buys == "abilities":
            if line.ability_key == held.key:
                line = replace(line, detail=to)
            else:
                others.add(line.ability_key)
        ledger.append(line)
    if now in others:
        raise ValueError("Another of their Abilities has that name.")
    return replace(
        character,
        abilities=tuple(
            replace(each, detail=to) if each == held else each
            for each in character.abilities
        ),
        creation_ledger=tuple(ledger),
    )


def creation_stages(context: RuleContext) -> tuple[CreationStage, ...]:
    """Every stage there is, in the catalog's order, then what each Virtue and
    Flaw they hold, or have spent from, gives them to spend."""
    ids = [entry.id for entry, _ in held_entries(context)[0]]
    ids += (spend.budget for spend in spends_of(context.character))
    given = [context.budget(id) for id in dict.fromkeys(ids)]
    return *context.catalog.creation_stages, *(
        each for each in given if isinstance(each, GivenStage)
    )


def apprenticeship_stage(context: RuleContext) -> CreationStage | None:
    """The stage open to them that turns on the age they were apprenticed at,
    if one does: it takes a set number of years, or another open stage ends at
    it or comes after it."""
    stages = [s for s in creation_stages(context) if is_open_to(context, s)]
    named = {id for stage in stages for id in (stage.until, stage.follows)}
    return next((s for s in stages if s.years or s.id in named), None)


def has_apprenticeship(context: RuleContext) -> bool:
    return apprenticeship_stage(context) is not None


def check_apprenticeship(context: RuleContext) -> Check | None:
    """That their apprenticeship starts after the saga's year; None if it
    doesn't, they have none, or a date isn't known."""
    born, begun = context.character.year_of_birth, context.character.apprenticed_at
    if born is None or begun is None or born + begun <= context.year:
        return None
    stage = apprenticeship_stage(context)
    return stage and _apprenticed(
        stage,
        "An apprenticeship can't start in the future. They reach "
        f"{begun} in {born + begun}, and it is {context.year}.",
    )


def check_abandoned_age(context: RuleContext) -> Check | None:
    """That an abandoned age is neither before apprenticeship began nor after
    their current age; None if they are not an abandoned apprentice, or the
    date is unset or valid."""
    abandoned = context.character.abandoned_at
    if abandoned is None or not is_abandoned_apprentice(context):
        return None
    begun = context.character.apprenticed_at
    if begun is not None and abandoned < begun:
        return Check(
            step="Age Abandoned At",
            mark="✘",
            words=(
                "The age they were abandoned at can't be before they began "
                "Apprenticeship."
            ),
            citation=ABANDONED_CITATION,
        )
    born = context.character.year_of_birth
    if born is not None and born + abandoned > context.year:
        return Check(
            step="Age Abandoned At",
            mark="✘",
            words=(
                "They can't have been abandoned in the future. They reach "
                f"{abandoned} in {born + abandoned}, and it is {context.year}."
            ),
            citation=ABANDONED_CITATION,
        )
    return None


def check_apprenticeship_years(context: RuleContext) -> Check | None:
    """That their apprenticeship starts after the saga's year, or that not all
    its years are served by then; None as `check_apprenticeship`. Shared
    apprenticeships are exempt from the full-years check, and an abandoned
    apprentice's apprenticeship date is checked on the Apprenticeship step."""
    if is_abandoned_apprentice(context):
        return None
    if late := check_apprenticeship(context):
        return late
    reached, begun = age(context), context.character.apprenticed_at
    stage = apprenticeship_stage(context)
    if (
        reached is None
        or begun is None
        or stage is None
        or shared_apprenticeship(context, stage) is not None
    ):
        return None
    served = reached - begun
    if served >= stage.years:
        return None
    return _apprenticed(stage, f"Only {served} of {count(stage.years, 'year')} served.")


def _apprenticed(stage: CreationStage, words: str) -> Check:
    return Check(
        step="Age of Apprenticeship", mark="✘", words=words, citation=stage.citation
    )


def _given(context: RuleContext, stage: GivenStage) -> Iterator[Line]:
    """What each copy they hold of the stage's Virtue or Flaw gives them."""
    gives = stage.gives
    for entry, taken in held_entries(context)[0]:
        if entry.id != stage.id:
            continue
        if gives.xp:
            yield entry_line(entry, context.catalog.label(taken), gives.xp)
        if years := entry.years_of(taken):
            each = f"{gives.yearly_xp:+d} for each of {count(years, 'year')}"
            label = f"{context.catalog.label(taken)}, {each}"
            yield entry_line(entry, label, gives.yearly_xp * years)


def _scaled_lines(
    stage: CreationStage,
    modifiers: tuple[Line, ...],
    part: Fraction,
    label_suffix: str = "",
) -> tuple[list[Line], tuple[Line, ...]]:
    """Base and modifier lines scaled by `part`."""
    lines: list[Line] = []
    if stage.xp:
        amount = multiplied(stage.xp, part)
        if amount:
            lines.append(
                Line(
                    source_id=stage.id,
                    label=f"{stage.unit.capitalize()}s to spend{label_suffix}",
                    amount=amount,
                    citation=stage.citation,
                )
            )
    scaled = tuple(
        replace(line, amount=multiplied(line.amount, part))
        for line in modifiers
        if multiplied(line.amount, part)
    )
    return lines, scaled


def prorated_rate(
    context: RuleContext, stage: CreationStage, shared: SharedApprenticeship
) -> Fraction:
    """Exact per-year rate of a shared apprenticeship stage, matching the
    prorated meter total (`rate * served == budget`) when years are served."""
    modifiers = given_once(context, stage)
    if shared.served:
        base, mods, _ = _prorated(stage, shared, modifiers)
        divisor = shared.served
    else:
        base, mods = _scaled_lines(stage, modifiers, Fraction(1))
        divisor = shared.parent.years
    lines = [*base, *mods]
    if not stage.follows:
        lines.extend(halvings(context, stage, lines))
    return Fraction(max(0, sum(line.amount for line in lines)), divisor)


def _prorated(
    stage: CreationStage,
    shared: SharedApprenticeship,
    modifiers: tuple[Line, ...],
) -> tuple[list[Line], tuple[Line, ...], tuple[str, ...]]:
    """Base and modifier lines scaled to `shared.served / shared.parent.years`."""
    if shared.served is None:
        return [], (), shared.notes
    part = Fraction(shared.served, shared.parent.years)
    lines, scaled = _scaled_lines(
        stage, modifiers, part, f" ({count(shared.served, 'year')})"
    )
    return lines, scaled, ()


def _served(context: RuleContext, stage: CreationStage) -> Fraction:
    """How much of a stage whose years give their points together they have had."""
    years = next(
        (
            each.years
            for each in (stage, _during(context, stage))
            if each and each.years
        ),
        0,
    )
    begins, born = begins_at(context, stage), context.character.year_of_birth
    if not years or begins is None or born is None:
        return Fraction(1)
    return Fraction(min(max(context.year - born - begins, 0), years), years)


def _during(context: RuleContext, stage: CreationStage) -> CreationStage | None:
    found = context.catalog.get(stage.during or "")
    return found if isinstance(found, CreationStage) else None


def experience_left(context: RuleContext, stage: CreationStage) -> Breakdown:
    """The points left of the stage's, less than 0 if too many are
    spent. The years it gives them for are counted from the character's age,
    and none are while that isn't known. One that is replaced gives none, and one
    planned season by season only what the entries they hold add to it."""
    modifiers = given_once(context, stage)
    by_seasons = is_by_seasons(context, stage)
    if by_seasons:
        # What is taken is taken from what its seasons teach (`weak_years`).
        modifiers = tuple(each for each in modifiers if each.amount > 0)
    _, unknown = held_entries(context)
    lines: list[Line] = []
    replaced = replacement_of(context, stage)
    notes: tuple[str, ...] = ()
    shared = None if replaced else shared_apprenticeship(context, stage)
    if isinstance(stage, GivenStage):
        lines.extend(_given(context, stage))
    elif shared is not None:
        lines, modifiers, notes = _prorated(stage, shared, modifiers)
        lines = [] if by_seasons else lines
    elif by_seasons and not replaced and (part := _served(context, stage)) < 1:
        _, modifiers = _scaled_lines(stage, modifiers, part)
    elif stage.xp and not replaced and not by_seasons:
        lines.append(
            Line(
                source_id=stage.id,
                label=f"{stage.unit.capitalize()}s to spend",
                amount=stage.xp,
                citation=stage.citation,
            )
        )
    if replaced:
        modifiers = ()
    elif shared is None and (yearly := yearly_xp(context, stage).lines):
        years, notes = years_given(context, stage)
        # No budget yet, or no year of one, so nothing to add to.
        if (notes and not stage.xp) or (stage.follows and not years and not by_seasons):
            modifiers = ()
        if years:
            lines.extend(
                replace(
                    line,
                    label=f"{line.label}, {line.amount:+d} for each of "
                    f"{count(years.count, 'year')}",
                    amount=line.amount * years.count,
                )
                for line in yearly
            )
    lines.extend(modifiers)
    if not stage.follows:
        lines.extend(halvings(context, stage, lines))
    lines.extend(line for _, line in lab_work_lines(context, stage))
    lines.extend(spend_lines(context, stage, spends_from(context, stage.id)))
    return Breakdown(
        total_kind="creation_xp", lines=tuple(lines), unknown=unknown, notes=notes
    )


def check_experience(context: RuleContext) -> tuple[Check, ...]:
    """How every creation budget stands, whether an Ability is too high or a
    Supernatural one needs a Virtue, and what no budget accounts for."""
    checks: list[Check | None] = []
    for stage in creation_stages(context):
        about: list[Check] = []
        lines = (*spends_from(context, stage.id), *lab_seasons(context, stage.id))
        theirs = is_theirs(context, stage)
        if theirs or lines:
            about.append(_check_stage(context, stage))
            about.extend(check_years(context, stage))
            about.extend(check_starting_spells(context, stage))
        # What its seasons teach them isn't theirs until creation ends.
        if theirs and not is_by_seasons(context, stage):
            about.extend(check_stage_abilities(context, stage))
        if (
            stage.years
            and (shared := shared_apprenticeship(context, stage)) is not None
            and shared.share == "abandoned"
        ):
            if bad_begun := check_apprenticeship(context):
                about.append(bad_begun)
            if bad_abandoned := check_abandoned_age(context):
                about.append(bad_abandoned)
        checks.extend(replace(check, stage=stage.id) for check in about)
    checks += check_access(context, creation_stages(context))
    checks += check_must_spend(context, creation_stages(context))
    checks += check_languages_known(context)
    checks += (check_specializations(context),)
    checks += _check_cap(context), check_supernatural_abilities(context)
    checks += (_check_ability_blanks(context),)
    checks += _check_by_hand(context), check_spells_by_hand(context)
    return tuple(filter(None, checks))


def _check_ability_blanks(context: RuleContext) -> Check | None:
    """Whether every held Ability on an In Creation character matches whether
    its catalog entry takes a detail."""
    if context.character.play_state != "In Creation":
        return None
    unfit: list[tuple[Ability, str]] = []
    for held in context.character.abilities:
        ability = context.catalog.get(held.id)
        if not isinstance(ability, Ability):
            continue
        if ability.has_blank and not held.detail:
            unfit.append(
                (ability, f"{ability.unfilled()} needs its {ability.blank} named.")
            )
        elif held.detail and not ability.has_blank:
            unfit.append(
                (ability, f"{ability.label(held.detail)} no longer takes a choice.")
            )
    if not unfit:
        return None
    return Check(
        step="Abilities",
        mark="✘",
        words=" ".join(words for _, words in unfit),
        citation=unfit[0][0].citation,
    )


def check_aging_rolls(context: RuleContext) -> Check | None:
    """The aging rolls a character over 35 makes before play, one for each
    year past it (DE p. 43); None if they owe none, or their age isn't
    known."""
    reached = age(context)
    if reached is None or reached <= LAST_YEAR_UNAGED:
        return None
    owed = reached - LAST_YEAR_UNAGED
    line = Line(
        source_id="aging_rolls",
        label="Aging rolls before play",
        amount=owed,
        citation=AGING_ROLLS_CITATION,
    )
    return Check(
        step="Aging",
        mark="☞",
        words=f"{count(owed, 'aging roll')} to make before play, "
        f"for the years past {LAST_YEAR_UNAGED}.",
        citation=AGING_ROLLS_CITATION,
        pending=(line,),
    )


def _check_stage(context: RuleContext, stage: CreationStage) -> Check:
    budget = experience_left(context, stage)
    left = budget.total
    points = count(abs(left), stage.unit)
    parts: list[tuple[Mark, str]] = [("☞", note) for note in budget.notes]
    if instead := replacement_of(context, stage):
        words = f"{instead} gives them other experience in place of this step's."
        parts.append(("✘", words))
    elif left < 0:
        parts.append(("✘", f"{points} too many spent."))
    elif left:
        begun = is_begun(context.character, stage.id)
        remind = " Spend them all before you finish." if stage.follows else ""
        parts.append(("☞" if begun else "○", f"{points} left to spend.{remind}"))
    else:
        parts.append(("✔", ""))
    if not is_open_to(context, stage):
        parts.append(("✘", "Nothing they are or hold opens this step to them."))
    parts.extend(_misspent(context, stage))
    return Check(
        step=stage.label(),
        mark=worst(mark for mark, _ in parts),
        words=" ".join(words for _, words in parts if words),
        citation=stage.citation,
        budget=budget,
        unspent=0 if instead else max(0, left),
    )


def _misspent(context: RuleContext, stage: CreationStage) -> Iterator[tuple[Mark, str]]:
    """The broken limits on where the stage's experience goes, with the
    Abilities that break each. A kind of Ability is the same one in any case,
    so "occitan" is Occitan."""
    bought = _bought(context, stage.id)
    elsewhere = _bought(context, stage.apart_from or "")
    unlisted: set[str] = set()
    untaught: set[str] = set()
    for (buys, target), label in bought.items():
        if buys != "abilities" or not isinstance(target, AbilityKey):
            continue
        ability = context.catalog.get(target.ability_id)
        if not isinstance(ability, Ability):
            continue
        match ability_access(context, ability, stage, target.detail).reason:
            case "unlisted":
                unlisted.add(label)
            case "unopened":
                untaught.add(label)
            case _:  # The rest have a check of their own, whichever stage it was.
                pass
    if unlisted:
        yield "✘", f"This experience can't be spent on {listed(unlisted)}."
    if untaught:
        yield "✘", f"This experience needs a Virtue to be spent on {listed(untaught)}."
    if apart := {label for key, label in bought.items() if key in elsewhere}:
        yield "✘", f"Another step's experience is for {listed(apart)}."
    if stage.one_ability and len(bought) > 1:
        spread = listed(set(bought.values()))
        yield "✘", f"All of it goes into one Ability, not {spread}."
    if any(is_lost(context, spend) for spend in spends_from(context, stage.id)):
        yield "☞", "The catalog has no entry for something it was spent on."


def _bought(context: RuleContext, stage_id: str) -> dict[SpendRow, str]:
    """What each thing the stage's points went into is called."""
    return {
        spend_row(spend.buys, spend.target, spend.detail): bought_label(context, spend)
        for spend in spends_from(context, stage_id)
    }


def _check_cap(context: RuleContext) -> Check | None:
    """Whether each Ability is as high as it may be at most, or lower. While
    their age isn't known, a limit that turns on it is only advised on."""
    table = context.catalog.table_for("creation_ability_cap")
    if table is None:
        return None
    cap = creation_ability_cap(context)
    usual = cap.total if cap else None
    by_age = is_limited_by_age(context)
    over: dict[int, set[str]] = {}
    limits = {usual}
    for held in context.character.abilities:
        most = creation_ability_cap(context, held.id, held.detail)
        limits.add(limit := most.total if most else None)
        score = ability_score(context, held)
        if limit is not None and score > limit:
            name = label_of(context, "abilities", held.id, held.detail)
            over.setdefault(limit, set()).add(f"{name} {score}")
    mark: Mark = "✔"
    if over:
        mark = "✘"
        words = " ".join(
            f"An Ability may be at most {limit}: {listed(over[limit])}."
            for limit in sorted(over)
        )
    elif by_age and age(context) is None:
        mark = "☞"
        words = (
            "Their age isn't known, and it says how high an Ability may be. "
            "Their year of birth gives it."
        )
    elif by_age and limits == {None}:
        return None
    elif len(limits) > 1 or usual is None:
        words = ""
    else:
        words = f"No Ability is above {usual}."
    return Check(
        step="Highest Ability",
        mark=mark,
        words=words,
        citation=table.citation,
        limit=cap,
    )


def _check_by_hand(context: RuleContext) -> Check | None:
    """Advice about each Art and Ability whose experience isn't what was given for
    free and what the ledger paid for, as a storyguide's edit leaves it, and
    about what a budget the catalog has lost paid for. None if there is
    nothing to say."""
    character = context.character
    unpaid: dict[SpendRow, int] = {}
    shown: dict[SpendRow, str] = {}
    for held in character.abilities:
        row = spend_row("abilities", held.id, held.detail)
        unpaid[row] = held.xp - held.granted_xp
        shown[row] = label_of(context, "abilities", held.id, held.detail)
    for art in character.arts:
        row = spend_row("arts", art.art)
        unpaid[row] = art.xp
        shown[row] = label_of(context, "arts", art.art)
    spends = [s for s in spends_of(character) if s.buys != "spells"]
    for spend in spends:
        row = spend_row(spend.buys, spend.target, spend.detail)
        unpaid[row] = unpaid.get(row, 0) - spend.amount
        shown.setdefault(row, label_of(context, spend.buys, spend.target, spend.detail))
    words = [
        f"{shown[row]}: {count(abs(xp), 'experience point')} "
        + ("from no step." if xp > 0 else "fewer than its steps paid for.")
        for row, xp in unpaid.items()
        if xp
    ]
    if gone := lost_step(context, spends, "experience point"):
        words.append(gone)
    if any(
        isinstance(line, LabSeasons) and not _has_lab_work(context, line.budget)
        for line in character.creation_ledger
    ):
        words.append("The catalog has no entry for a step with lab seasons.")
    if not words:
        return None
    return Check(
        step="Experience by hand",
        mark="☞",
        words=" ".join(words),
        citation=LATER_LIFE_CITATION,
    )


def _has_lab_work(context: RuleContext, stage_id: str) -> bool:
    stage = context.catalog.get(stage_id)
    return isinstance(stage, CreationStage) and stage.lab_work is not None


def with_ability(character: Character, ability: AbilityXp) -> Character:
    """The character with `ability` in place of what they had in it, or last;
    one with no experience left is gone, unless it has a specialty to keep."""
    kept = (ability,) if ability.xp or ability.specialty else ()
    abilities: list[AbilityXp] = []
    found = False
    for held in character.abilities:
        if held.key == ability.key:
            abilities.extend(kept)
            found = True
        else:
            abilities.append(held)
    return replace(character, abilities=(*abilities, *(() if found else kept)))


def with_art_xp(character: Character, art: Art, change: int) -> Character:
    """The character with `change` more experience in the Art, or less but
    never under none."""
    before = next((a for a in character.arts if a.art == art), None)
    xp = max((before.xp if before else 0) + change, 0)
    others = tuple(a for a in character.arts if a.art != art)
    return replace(character, arts=(*others, ArtXp(art=art, xp=xp)) if xp else others)
