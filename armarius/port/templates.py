"""What New Character asks and says of the book's templates, and of the quick
starts listed with them."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Final

from ..catalog import (
    Catalog,
    CharacterTemplate,
    EntryRef,
    House,
    QuickStart,
    VirtueOrFlaw,
    VirtueSize,
)
from ..records import CharacterType, ordered
from ..rules import times
from .forms import Answer, Question
from .quick_starts import told_of
from .sheet import Entry, SectionView

_NONE: Final = "none"
#: How many of the Arts they are best at are named.
_BEST_ARTS: Final = 4
#: The order the book lists Virtues and Flaws in.
_SIZES: Final = ordered(VirtueSize, ("free", "major", "minor"))
NO_TEMPLATE: Final = (
    "None: the character starts In Creation, built step by step. A template is a "
    "ready-to-play character from the book, or its Virtues and Flaws for one."
)
_COMES_NEXT: Final = (
    "Its choices come next: the character starts In Creation with those Virtues "
    "and Flaws, finished on the worksheet."
)


@dataclass(frozen=True, slots=True, kw_only=True)
class TemplateAsked:
    """The question of which template to start from, and what its answer asks
    and says in turn."""

    question: Question
    #: None for a character built step by step, or from a quick start.
    template: CharacterTemplate | None = None
    quick_start: QuickStart | None = None
    #: What it leaves open.
    blanks: tuple[Question, ...] = ()
    #: What fills each of them, by its key in the template.
    answers: Mapping[str, str] = field(default_factory=dict[str, str])
    says: str
    #: What is wrong with the answers; empty if nothing is.
    problem: str = ""


def ask_template(
    catalog: Catalog, kind: CharacterType, given: Mapping[str, Answer]
) -> TemplateAsked | None:
    """Ask which of the book's templates or quick starts of that type to start
    from; None if it has none. A blank not given yet is not wrong yet."""
    offered = {
        each.id: each
        for each in catalog.entries.values()
        if isinstance(each, (CharacterTemplate, QuickStart)) and each.type == kind
    }
    if not offered:
        return None
    question = Question(
        # One for each type, so that a change of type leaves no pick of another's.
        key=f"template:{kind}",
        label="Template",
        kind="pick",
        now=_NONE,
        listing=SectionView(
            key="Templates",
            title="Templates",
            columns=("Name",),
            entries=(
                Entry(key=_NONE, cells=("None",)),
                *(
                    Entry(key=each.id, cells=(each.name,))
                    for each in sorted(offered.values(), key=lambda each: each.name)
                ),
            ),
        ),
        opens="Choose Template",
    )
    picked = offered.get(str(given.get(question.key, _NONE)))
    if picked is None:
        return TemplateAsked(question=question, says=NO_TEMPLATE)
    if isinstance(picked, QuickStart):
        says = "\n".join((*told_of(catalog, picked), _COMES_NEXT))
        return TemplateAsked(question=question, quick_start=picked, says=says)
    blanks = {
        ask.key: Question(
            key=f"blank:{ask.key}",
            label=ask.label,
            kind="text",
            now="",
            example=ask.example,
        )
        for ask in picked.asks
    }
    answers = {
        key: str(given.get(blank.key, "")).strip() for key, blank in blanks.items()
    }
    unsaid = (
        f"Say which {blank.label.lower()}."
        for key, blank in blanks.items()
        if blank.key in given and not answers[key]
    )
    return TemplateAsked(
        question=question,
        template=picked,
        blanks=tuple(blanks.values()),
        answers=answers,
        says=_summed_up(catalog, picked),
        problem=next(unsaid, ""),
    )


def _summed_up(catalog: Catalog, template: CharacterTemplate) -> str:
    """Who they are, what they have and are best at, and how to change them."""
    house = catalog.get(template.house) if template.house else None
    of_house = f", House {house.label()}" if isinstance(house, House) else ""
    arts = ", ".join(
        f"{each.art.capitalize()} {each.score}"
        for each in template.best_arts[:_BEST_ARTS]
    )
    return "\n".join(
        (
            f"{template.name} (age {template.age}{of_house})",
            f"Virtues and Flaws: {_listed_once(_virtues_and_flaws(catalog, template))}",
            *([f"Best Arts: {arts}"] if arts else []),
            template.advice,
        )
    )


def _listed_once(names: list[str]) -> str:
    """`names` in their order, a repeated one once with how often."""
    return ", ".join(times(name, taken) for name, taken in Counter(names).items())


def _virtues_and_flaws(catalog: Catalog, template: CharacterTemplate) -> list[str]:
    """Those of their type and then the rest, Virtues first and the free and
    then the major ones before the minor, as the book lists them."""
    allowed = catalog.allowance_for(template.type)
    house = catalog.get(template.house) if template.house else None
    theirs: list[EntryRef] = [
        *(house.grants.entries if isinstance(house, House) else ()),
        *(pick.entry for pick in template.house_picks),
        *template.virtues_and_flaws,
    ]
    named: list[tuple[bool, int, str]] = []
    for ref in theirs:
        entry = catalog.get(ref.id)
        if isinstance(entry, VirtueOrFlaw):
            rank = _SIZES.index(entry.size)
            named.append((entry.kind == "flaw", rank, _named(catalog, ref)))
    given = allowed.grants.entries if allowed else ()
    return [
        *(_named(catalog, ref) for ref in given),
        *(name for _, _, name in sorted(named)),
    ]


def _named(catalog: Catalog, ref: EntryRef) -> str:
    """What it is called, without what fills a blank its name leaves out."""
    entry = catalog.known(ref.id)
    if not isinstance(entry, VirtueOrFlaw):
        return catalog.label(ref)
    return catalog.with_tier(entry, catalog.filled(entry, ref, entry.name))
