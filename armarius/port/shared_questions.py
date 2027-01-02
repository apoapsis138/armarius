"""What Practice, an Adventure, Worship and Other work ask of whoever plans them
(DE pp. 376-378).

The first three share a Source Quality out among what they teach. Each subject has
a number of its own, and one more is added by picking it, with its number beside it.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from typing import Final

from ..calendarium import SeasonYear
from ..catalog import Ability
from ..commands.place_auras import church_quality
from ..commands.season_plans import home_place
from ..records import (
    MOST_SHARES,
    MOST_WORK_WORDS,
    RULED_QUALITY,
    Activity,
    ActivityName,
    Place,
    PlanSubject,
    is_same_activity,
    one_line,
)
from ..rules import (
    MOST_EACH,
    NO_CHURCH,
    PRACTICE_QUALITY,
    RuleContext,
    is_learned_in_worship,
    points_left,
    quality_to_share,
    subject_label,
)
from ..store import SagaReads
from .creation import number, text
from .entry_choices import Asking
from .forms import Question
from .season_questions import (
    Asks,
    Began,
    Doing,
    Offered,
    Planner,
    anyones_subjects,
    asked_exposure,
    is_open,
    learnable,
    subject_as_named,
    subject_key,
    subjects_listed,
    which_subject,
)
from .sheet import Entry, SectionView

#: What a storyguide is told beside the Source Quality they give.
QUALITY_NOTES: Final[Mapping[ActivityName, str]] = {
    "practice": f"Above {PRACTICE_QUALITY} only where the book's cases apply.",
    "adventure": "{} to {}.".format(*RULED_QUALITY["adventure"]),
}
_NO_MORE: Final = "(no more)"
_ANY, _ABILITY = "(choose an Art or Ability)", "(choose an Ability)"


def quality_key(name: ActivityName) -> str:
    """What a storyguide's Source Quality for it is answered under."""
    return f"quality:{name}"


@dataclass(frozen=True, slots=True, kw_only=True)
class _Row:
    """One subject of a season."""

    #: What its points are answered under.
    key: str
    subject: PlanSubject
    #: Its points; None for whatever the others leave it.
    said: int | None
    #: What it is picked under; empty for one it had already, which has its name on
    #: its number.
    picks: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class _Sharing:
    """How a season's points are shared out among what it may teach."""

    name: ActivityName
    was: Activity | None
    subjects: Mapping[str, PlanSubject]
    listed: SectionView
    #: What is said while no subject is picked to add.
    unmade: str = _ABILITY
    #: The most points one subject may have.
    most: int = MOST_SHARES

    def asked(
        self, asking: Asking, quality: int, note: Callable[[int, bool], str]
    ) -> Activity | None:
        """Ask how that Source Quality is shared out; None while that isn't said.
        `note` says how much there is, and if several share it."""
        rows = self._rows(asking)
        context = replace(asking.context, season_quality=quality)
        so_far = self.so_far(asking, quality)
        whole = quality_to_share(context, so_far) if so_far else quality
        left, points = whole - sum(each.said or 0 for each in rows), 0
        words = note(whole, len(rows) > 1)
        taught: list[tuple[PlanSubject, int]] = []
        missing = False
        for row in rows:
            points = row.said if row.said is not None else self._at_most(left)
            left -= points if row.said is None else 0
            subject = self._ask(
                asking, rows, row, points, words if row is rows[-1] else ""
            )
            if not 0 <= points <= MOST_SHARES:
                asking.wrong(f"Give each subject 0 to {MOST_SHARES} points.")
                missing = True
            elif subject is None:
                missing = True
            elif points:
                taught.append((subject, points))
        if len(rows) < MOST_SHARES:
            self._ask_more(asking, rows, self._at_most(left), "" if rows else words)
        if missing:
            return None
        if self.name != "adventure":
            if not taught:
                asking.wrong("Add a subject.")
                return None
            if stops := points_left(left):
                asking.wrong(stops)
                return None
        if len({each.key for each, _ in taught}) < len(taught):
            asking.wrong("Pick different subjects.")
            return None
        return self._doing(taught)

    def so_far(self, asking: Asking, quality: int) -> Activity | None:
        """The season with each subject that is to have points of that Source
        Quality, as it was named, and a point each; None if it has to have one and
        hasn't. One whose points aren't said has them if the others leave any, or
        if it is the only one."""
        context = replace(asking.context, season_quality=quality)
        rows = self._rows(asking)
        taught = [each for each in rows if each.said]
        points = sum(each.said or 0 for each in taught)
        for row in rows:
            if row.said is not None:
                continue
            others = self._a_point_each(asking, taught)
            whole = quality_to_share(context, others) if others else quality
            more = self._at_most(whole - points)
            if more or others is None:
                points += more
                taught.append(row)
        return self._a_point_each(asking, [each for each in rows if each in taught])

    def _a_point_each(self, asking: Asking, rows: list[_Row]) -> Activity | None:
        named = (subject_as_named(asking, each.picks, each.subject) for each in rows)
        distinct = {each.key: each for each in named}
        if not distinct and self.name != "adventure":
            return None
        return self._doing([(each, 1) for each in distinct.values()])

    def _key(self, asks: str, nth: int) -> str:
        """What that is answered under. Each activity has its own, as what one of
        them teaches another may not."""
        return f"{self.name}:{asks}:{nth}"

    def _at_most(self, left: int) -> int:
        return max(0, min(self.most, left))

    def _rows(self, asking: Asking) -> list[_Row]:
        """Each subject there is so far: what it was, and then each one added."""
        rows, given = list[_Row](), asking.given
        had = self.was.subjects if self.was else ()
        shares: tuple[int | None, ...] = self.was.shares if self.was else ()
        for nth, each in enumerate(had):
            key, share = self._key("points", nth), shares[nth] if shares else None
            said = number(given, key, 0) if key in given else share
            rows.append(_Row(key=key, subject=each, said=said))
        for nth in range(MOST_SHARES - len(rows)):
            key, picks = self._key("for", nth), self._key("add", nth)
            subject = self.subjects.get(text(given, picks))
            if subject is None or subject_key(subject) in _taken(asking, rows):
                break
            said = number(given, key, 0) if key in given else None
            rows.append(_Row(key=key, subject=subject, said=said, picks=picks))
        return rows

    def _ask(
        self, asking: Asking, rows: list[_Row], row: _Row, points: int, note: str
    ) -> PlanSubject | None:
        subject = row.subject
        if not row.picks:
            label = subject_label(asking.context, subject)
            asking.number(row.key, label, points, note)
            return subject
        others = [each for each in rows if each is not row]
        self._pick(asking, row.picks, subject_key(subject), others)
        named = which_subject(asking, row.picks, subject)
        asking.number(row.key, "Points for it", points, note)
        return named

    def _ask_more(
        self, asking: Asking, rows: list[_Row], points: int, note: str
    ) -> None:
        """Ask for one more subject, and the points it is to have."""
        nth = sum(bool(each.picks) for each in rows)
        self._pick(asking, self._key("add", nth), _NO_MORE, rows)
        key = self._key("for", nth)
        said = number(asking.given, key, points)
        asking.number(key, "Points for it", said, note)

    def _pick(self, asking: Asking, key: str, now: str, others: list[_Row]) -> None:
        """Ask for a subject that is none of the `others`."""
        taken = _taken(asking, others)
        entries = (each for each in self.listed.entries if each.key not in taken)
        nobody = Entry(key=_NO_MORE, cells=(self.unmade,))
        asking.picked(
            Question(
                key=key,
                label="Add a subject",
                kind="pick",
                now=now,
                listing=replace(self.listed, entries=(nobody, *entries)),
                opens="Add a Subject",
            )
        )

    def _doing(self, taught: list[tuple[PlanSubject, int]]) -> Activity:
        alone = len(taught) == 1 and self.name != "adventure"
        return Activity(
            name=self.name,
            subjects=tuple(each for each, _ in taught),
            shares=() if alone else tuple(points for _, points in taught),
        )


def _taken(asking: Asking, rows: list[_Row]) -> set[str]:
    """The subjects of `rows` that can't be picked again: one with a blank in its
    name may be there twice, each filled another way."""
    return {
        subject_key(each.subject)
        for each in rows
        if not _has_blank(asking.context, each.subject)
    }


def _has_blank(context: RuleContext, subject: PlanSubject) -> bool:
    """Whether which kind of the Ability it is is still to be said."""
    ability = context.catalog.get(subject.ability_id or "")
    return isinstance(ability, Ability) and ability.has_blank and not subject.detail


def _split(words: str, several: bool) -> str:
    return f"{words}, split between them." if several else f"{words}."


# --- Practice ---------------------------------------------------------------------


def _practice(_: SagaReads, planner: Planner, began: Began) -> Asks:
    context = planner.found.context
    had = began.activity.subjects if began.activity else ()
    subjects = _abilities(learnable(context, had))
    return _practice_of(
        began.activity, subjects, subjects_listed(context, subjects), planner, began
    )


def _usual_practice(context: RuleContext, was: Activity | None) -> Asks:
    every, listed = anyones_subjects(context, was.subjects if was else (), arts=False)
    return _practice_of(was, every, listed)


def _abilities(subjects: Mapping[str, PlanSubject]) -> dict[str, PlanSubject]:
    return {key: each for key, each in subjects.items() if each.art is None}


def _practice_of(
    was: Activity | None,
    subjects: Mapping[str, PlanSubject],
    listed: SectionView,
    planner: Planner | None = None,
    began: Began | None = None,
) -> Asks:
    sharing = _Sharing(name="practice", was=was, subjects=subjects, listed=listed)

    def asks(asking: Asking, _: SeasonYear) -> Doing:
        given = _given(asking, "practice", planner, began)
        if planner and planner.found.standing != "storyguide":
            # What was given for some subjects isn't for others.
            same = is_same_activity(
                was,
                sharing.so_far(asking, PRACTICE_QUALITY if given is None else given),
            )
            given = given if same else None
        quality = PRACTICE_QUALITY if given is None else given
        activity = sharing.asked(
            asking,
            quality,
            lambda whole, several: _split(f"Source Quality {whole}", several),
        )
        return Doing(activity=activity, quality=quality, usual=PRACTICE_QUALITY)

    return asks


def _given(
    asking: Asking, name: ActivityName, planner: Planner | None, began: Began | None
) -> int | None:
    """The Source Quality given for the season: as the storyguide who asks answers
    it, which they are asked after this, or else as it was given before."""
    if planner is None or began is None:
        return None
    if planner.found.standing == "storyguide":
        first = began.source_quality or RULED_QUALITY[name][0]
        return number(asking.given, quality_key(name), first)
    return began.source_quality if began.keeps else None


# --- Adventure --------------------------------------------------------------------


def _adventure(_: SagaReads, planner: Planner, began: Began) -> Asks:
    context = planner.found.context
    had = began.activity.subjects if began.activity else ()
    subjects = learnable(context, had)
    has_arts = any(each.art for each in subjects.values())
    sharing = _Sharing(
        name="adventure",
        was=began.activity,
        subjects=subjects,
        listed=subjects_listed(context, subjects),
        unmade=_ANY if has_arts else _ABILITY,
        most=MOST_EACH,
    )
    rules = planner.found.standing == "storyguide"

    def asks(asking: Asking, _: SeasonYear) -> Doing:
        quality = _given(asking, "adventure", planner, began)
        if quality is None:
            waiting = Activity(name="adventure")
            return Doing(activity=waiting, tables=(_NOT_GIVEN,), may_last=False)

        def note(whole: int, _: bool) -> str:
            if rules:
                return f"{whole} to spend, no more than {MOST_EACH} on one."
            return (
                f"Source Quality {quality}, given by the storyguide.{_more(quality, whole)} "
                f"No more than {MOST_EACH} on one."
            )

        activity = sharing.asked(asking, quality, note)
        return Doing(activity=activity, quality=quality, may_last=False)

    return asks


#: What a player is told while nobody has said what an Adventure is worth.
_NOT_GIVEN: Final = SectionView(
    key="source_quality",
    title="Source Quality",
    columns=("Given by", "Source Quality"),
    numeric_columns=("Source Quality",),
    entries=(Entry(key="storyguide", cells=("The storyguide", "Not yet given")),),
)


def _more(given: int, whole: int) -> str:
    """What their Virtues and Flaws make of what was given, if anything."""
    return "" if whole == given else f" Their Virtues and Flaws make it {whole}."


# --- Worship ----------------------------------------------------------------------


def _worship(saga: SagaReads, planner: Planner, began: Began) -> Asks:
    viewer, found = planner.viewer, planner.found
    places = [each.record for each in saga.find(Place)]
    places.sort(key=lambda each: each.name.casefold())
    worth = ((each.id, church_quality(each.id, saga, viewer)) for each in places)
    churches = {id: quality for id, quality in worth if quality is not None}
    if (before := planner.before) is not None:
        # Of those, the ones whoever plays them knows of, for what they know.
        known = ((id, before.church(id)) for id in churches)
        churches = {id: quality for id, quality in known if quality is not None}
    first = (
        began.place_id if began.activity else home_place(viewer, saga, found.character)
    )
    if first not in churches:
        # Where they worshipped and no longer can, somebody picks another.
        first = "" if began.keeps else next(iter(churches), "")
    subjects = _learned_in_worship(
        found.context, began.activity.subjects if began.activity else ()
    )
    sharing = _Sharing(
        name="worship",
        was=began.activity,
        subjects=subjects,
        listed=subjects_listed(found.context, subjects),
    )

    def asks(asking: Asking, _: SeasonYear) -> Doing:
        if not churches:
            asking.wrong(NO_CHURCH.words)
            return Doing()
        quality = churches.get(text(asking.given, CHURCH, first))
        doing = Doing(churches=churches, church=first)
        if quality is None:
            return doing

        def note(whole: int, several: bool) -> str:
            said = _split(f"The Divine aura there, {quality}", several)
            return said + _more(quality, whole)

        return replace(doing, activity=sharing.asked(asking, quality, note))

    return asks


#: What the Place to worship at is picked under.
CHURCH: Final = "church"


def _learned_in_worship(
    context: RuleContext, had: tuple[PlanSubject, ...]
) -> dict[str, PlanSubject]:
    """All that Worship teaches them, and whatever they `had`."""
    known = [
        each
        for each in learnable(context, ()).values()
        if is_learned_in_worship(context, each)
    ]
    held = {each.ability_id for each in known}
    more = [
        PlanSubject(ability_id=each.id, detail=each.worship_detail)
        for each in context.catalog.entries.values()
        if isinstance(each, Ability) and each.is_worship and each.id not in held
    ]
    new = (each for each in more if is_open(context, each))
    return {subject_key(each): each for each in (*had, *known, *new)}


# --- Other work -------------------------------------------------------------------


def _other(_: SagaReads, planner: Planner, began: Began) -> Asks:
    context = planner.found.context
    subjects = learnable(context, began.activity.subjects if began.activity else ())
    return _other_to(began.activity, subjects, subjects_listed(context, subjects))


def _usual_other(context: RuleContext, was: Activity | None) -> Asks:
    arts = context.character.type == "magus"
    every, listed = anyones_subjects(context, was.subjects if was else (), arts=arts)
    return _other_to(was, every, listed)


def _other_to(
    was: Activity | None, subjects: Mapping[str, PlanSubject], listed: SectionView
) -> Asks:
    def asks(asking: Asking, _: SeasonYear) -> Doing:
        before = was.what if was else ""
        what = asking.words("what", "What they do", before, "Say what they do.")
        had = was.subjects if was else ()
        made = asked_exposure(asking, had, subjects, listed, "Experience in")
        if len(what) > MOST_WORK_WORDS:
            asking.wrong(f"Say it in {MOST_WORK_WORDS} letters or fewer.")
        elif what and made:
            return Doing(
                activity=Activity(name="other", subjects=made, what=one_line(what))
            )
        return Doing()

    return asks


SHARED_OFFERED: Final[Mapping[ActivityName, Offered]] = {
    "practice": Offered(
        about="A season of practice gives 4 experience in an Ability, or shared "
        "among several. It never teaches an Art.",
        reads=_practice,
        usual=_usual_practice,
    ),
    "adventure": Offered(
        about="A season with an adventure in it. The storyguide says how much "
        "experience it gives, from 5 to 10, and it goes to what was used in it, "
        "no more than 5 to one Art or Ability.",
        reads=_adventure,
    ),
    "worship": Offered(
        about="A season of worship where the Divine holds sway gives as much "
        "experience as its aura, in Church Lore, Concentration, Music or a "
        "Supernatural Ability of the Divine.",
        reads=_worship,
    ),
    "other": Offered(
        about="A season of any other work, in your own words. It counts as work, "
        "and teaches as Exposure does.",
        reads=_other,
        usual=_usual_other,
    ),
}
