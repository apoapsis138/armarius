"""What each thing a season may be spent at asks of whoever plans it.

Pattern: Strategy, a dict by activity. Each reads what it needs of the saga,
then adds its own questions to a form's, so that Plan Season knows none of them
by name.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from typing import Final, Protocol

from ..catalog import Ability, Citation
from ..records import ARTS, Activity, ActivityName, PlanSubject
from ..rules import (
    EXPOSURE_CITATION,
    TEACHING_CITATION,
    TRAINING_CITATION,
    RuleContext,
    ability_access,
    arts_hindrance,
    default_activity,
    has_the_gift,
    subject_label,
    subject_score,
)
from ..seats import Viewer
from ..store import SagaReads
from .entry_choices import Asking, listed_ability
from .forms import Question
from .sheet import Entry, Fact, Group, SeasonKind, SectionView, Summary, with_text
from .subject import Subject

#: Asks what the activity must, and gives what the answers come to; None while
#: one is missing or wrong.
type Asks = Callable[[Asking], Activity | None]


class Reads(Protocol):
    """What an activity asks of `found`, starting from what they `was` to do.
    It is called inside its form's snapshot, and what it gives reads no saga."""

    def __call__(
        self, saga: SagaReads, viewer: Viewer, found: Subject, was: Activity | None
    ) -> Asks: ...


@dataclass(frozen=True, slots=True)
class Sort:
    """What kind of season an activity makes, and where the book has it."""

    kind: SeasonKind
    citation: Citation


#: Everything a season may be planned for, whether or not a form offers it.
SORTS: Final[Mapping[ActivityName, Sort]] = {
    "exposure": Sort("work", EXPOSURE_CITATION),
    "teaching": Sort("writing", TEACHING_CITATION),
    "taught": Sort("study", TEACHING_CITATION),
    "training": Sort("writing", TRAINING_CITATION),
    "trained": Sort("study", TRAINING_CITATION),
}


#: As `Reads`, for a default of everyone like the character in the context, who
#: is nobody, starting from what that default was.
type Usual = Callable[[RuleContext, Activity | None], Asks]


@dataclass(frozen=True, slots=True, kw_only=True)
class Offered:
    """One thing a season may be spent at, as a list to pick from has it."""

    about: str
    reads: Reads
    #: None for what can't be anybody's default.
    usual: Usual | None = None


def _exposure(
    saga: SagaReads, viewer: Viewer, found: Subject, was: Activity | None
) -> Asks:
    context = found.context
    start = was or default_activity(context)
    began = start.subjects if start else ()
    subjects = _learnable(context, began)
    return _exposure_to(began, subjects, _listed(context, subjects))


def _usual_exposure(context: RuleContext, was: Activity | None) -> Asks:
    """Any Ability, and any Art for a magus: who can't learn it is passed over."""
    start = was or default_activity(context)
    began = start.subjects if start else ()
    arts = ARTS if context.character.type == "magus" else ()
    every = (
        *began,
        *(
            PlanSubject(ability_id=each.id)
            for each in context.catalog.entries.values()
            if isinstance(each, Ability)
        ),
        *(PlanSubject(art=each) for each in arts),
    )
    subjects = {_key(each): each for each in every}
    listed = _listed(context, subjects)
    # Nobody has a score yet, so none is said.
    unscored = tuple(replace(each, alone="") for each in listed.entries)
    groups = tuple(
        replace(each, title="Abilities") if each.key == _MORE else each
        for each in listed.groups
    )
    return _exposure_to(
        began, subjects, replace(listed, entries=unscored, groups=groups)
    )


def _exposure_to(
    began: tuple[PlanSubject, ...],
    subjects: Mapping[str, PlanSubject],
    listed: SectionView,
) -> Asks:
    """The one or two of `subjects` it is to, starting from those it `began`
    with."""
    with_none = replace(listed, entries=(_ONE_ONLY, *listed.entries))
    first = _key(began[0]) if began else ""
    second = _key(began[1]) if len(began) > 1 else _ALONE

    def asks(asking: Asking) -> Activity | None:
        one = asking.picked(
            Question(
                key="first",
                label="Experience in",
                kind="pick",
                now=first,
                listing=listed,
                opens="Experience In",
            )
        )
        learnt = [_which(asking, "first", subjects.get(one))]
        other = asking.picked(
            Question(
                key="second",
                label="…and in",
                kind="pick",
                now=second,
                listing=with_none,
                opens="And In",
                note="One subject gets 2, or two get 1 each.",
            )
        )
        if other != _ALONE:
            learnt.append(_which(asking, "second", subjects.get(other)))
        made = tuple(each for each in learnt if each is not None)
        if len(made) < len(learnt):
            return None
        if len({each.key for each in made}) < len(made):
            asking.wrong("Pick two different subjects.")
            return None
        return Activity(name="exposure", subjects=made)

    return asks


#: The value of one subject only, and how it is listed.
_ALONE: Final = "alone"
_ONE_ONLY: Final = Entry(key=_ALONE, cells=("(one subject only)",))
_KNOWN, _ARTS, _MORE = "known", "arts", "more"


def _key(subject: PlanSubject) -> str:
    return subject.art or f"{subject.ability_id} {subject.detail.casefold()}".rstrip()


def _which(asking: Asking, key: str, picked: PlanSubject | None) -> PlanSubject | None:
    """The subject picked, once which kind of the Ability it is has been said."""
    if picked is None or picked.ability_id is None or picked.detail:
        return picked
    ability = asking.context.catalog.get(picked.ability_id)
    if not isinstance(ability, Ability) or not ability.has_blank:
        return picked
    detail = asking.words(
        f"{key}:{ability.id}",
        f"Which {ability.blank}",
        "",
        f"Say which {ability.blank}.",
    )
    if not detail:
        return None
    try:
        return replace(picked, detail=detail)
    except ValueError as error:
        asking.wrong(str(error))
        return None


def _learnable(
    context: RuleContext, began: tuple[PlanSubject, ...]
) -> dict[str, PlanSubject]:
    """All they could put a season's experience into, by what it is picked by:
    what they know first, then the Arts, then any other Ability open to them.
    What they `began` with is among them even if it isn't open any more, so that
    the form can say why."""
    who = context.character
    known = [
        PlanSubject(ability_id=each.id, detail=each.detail)
        for each in who.abilities
        if each.xp and isinstance(context.catalog.get(each.id), Ability)
    ]
    magi = has_the_gift(context) and arts_hindrance(context) is None
    arts = [PlanSubject(art=each) for each in ARTS] if magi else []
    more = [
        PlanSubject(ability_id=each.id)
        for each in context.catalog.entries.values()
        if isinstance(each, Ability)
    ]
    abilities = [each for each in (*known, *more) if _is_open(context, each)]
    return {_key(each): each for each in (*began, *abilities, *arts)}


def _is_open(context: RuleContext, subject: PlanSubject) -> bool:
    ability = context.catalog.get(subject.ability_id or "")
    return (
        isinstance(ability, Ability)
        and ability_access(context, ability, "in_play", subject.detail or None).allowed
    )


def _listed(context: RuleContext, subjects: Mapping[str, PlanSubject]) -> SectionView:
    return SectionView(
        key="Subjects",
        title="Subjects",
        columns=("Name", "Type"),
        entries=tuple(
            sorted(
                (_entry(context, key, each) for key, each in subjects.items()),
                # The Arts stay in the book's order.
                key=lambda each: (
                    "" if each.group == _ARTS else each.cells[0].casefold()
                ),
            )
        ),
        groups=(
            Group(key=_KNOWN, title="Known Already"),
            Group(key=_ARTS, title="Arts"),
            Group(key=_MORE, title="Other Abilities"),
        ),
    )


def _entry(context: RuleContext, key: str, subject: PlanSubject) -> Entry:
    catalog, name = context.catalog, subject_label(context, subject)
    alone = f"{name} (score {subject_score(context, subject)})"
    if subject.art is not None:
        art = catalog.art(subject.art)
        facets = (
            Fact(label="Type", value="Art"),
            *(
                [Fact(label="Book", value=catalog.book_code(art.citation))]
                if art
                else []
            ),
        )
        return Entry(
            key=key,
            cells=(name, "Art"),
            alone=alone,
            group=_ARTS,
            facets=facets,
            citation=art.citation if art else None,
            details=with_text(Summary(title=name), art) if art else None,
        )
    ability = catalog.get(subject.ability_id or "")
    if not isinstance(ability, Ability):
        return Entry(key=key, cells=(name,), group=_MORE)
    listed = listed_ability(ability, catalog)
    if ability.has_blank and not subject.detail:
        return replace(listed, key=key, group=_MORE)
    knows = any(held.key == subject.key for held in context.character.abilities)
    return replace(
        listed,
        key=key,
        cells=(name, *listed.cells[1:]),
        alone=alone,
        group=_KNOWN if knows else _MORE,
    )


#: Each thing a season may be spent at, in the order they are offered.
OFFERED: Final[Mapping[ActivityName, Offered]] = {
    "exposure": Offered(
        about="What a season teaches whoever spends it at their work, or at "
        "nothing that teaches them more: 2 experience in one Art or Ability, "
        "or 1 in each of two.",
        reads=_exposure,
        usual=_usual_exposure,
    ),
}
