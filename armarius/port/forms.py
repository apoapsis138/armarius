"""What a change asks before it is made: a `FormRequest` names its
questions, a front-end gathers every answer, and the answers become one
frozen Command for the single writer (DESIGN.md section 3, "Gather, then
submit"). Nothing here mutates a saga, and no question says how it is drawn.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Final, Literal, Protocol, runtime_checkable

from ..calendarium import season_before, season_of
from ..catalog import Catalog
from ..commands import (
    Actor,
    Applied,
    Command,
    Desk,
    Refused,
    Seat,
    Stopped,
)
from ..records import SagaDate, SeasonYear
from ..seats import DESKTOP, Viewer
from ..store import SagaReads

if TYPE_CHECKING:
    from ..commands import UndoAdvance
    from .almanac import SmallCalendar
    from .sheet import Fact, Passage, SectionView, Summary

#: What is said of a change to something changed since it was asked about.
OUT_OF_DATE: Final = "This has changed since it was opened, so nothing was saved."


@dataclass(frozen=True, slots=True, kw_only=True)
class Ticked:
    """One thing ticked in a list, or one block of a question asked in blocks,
    with what was answered of it."""

    value: str
    answers: tuple[tuple[str, Answer], ...] = ()

    def says(self, key: str) -> bool:
        """Whether a yes or no asked of it was answered yes."""
        return dict(self.answers).get(key) is True

    def saying(self, key: str, *, yes: bool) -> Ticked:
        """It with a yes or no answered."""
        rest = tuple(each for each in self.answers if each[0] != key)
        return replace(self, answers=(*rest, (key, True)) if yes else rest)


Answer = str | int | bool | tuple[Ticked, ...]

#: What a form has been answered so far, by question.
type Given = Mapping[str, Answer]


@dataclass(frozen=True, slots=True, kw_only=True)
class AlsoAsked:
    """A yes or no asked of each thing ticked in a long list. It is answered in
    that thing's own `Ticked`, so it goes when it does."""

    #: The name it is answered under in `Ticked.answers`.
    key: str
    #: What is asked of them all.
    heading: str
    #: What each one ticked is called, by its value.
    names: Mapping[str, str]


AnswerKind = Literal[
    "text",
    "short_text",
    "long_text",
    "number",
    "yes_no",
    "pick",
    "several",
    #: Ticked in the form itself, in the first column of its table.
    "ticks",
    "blocks",
    "date",
]
_TYPES: Final[Mapping[AnswerKind, type]] = {
    "text": str,
    "short_text": str,
    "long_text": str,
    "number": int,
    "yes_no": bool,
    "pick": str,
    "several": tuple,
    "ticks": tuple,
    "blocks": tuple,
    "date": str,
}
#: What an answer is while nothing is picked or ticked, which leaves the
#: question open.
_UNMADE: Final[Mapping[AnswerKind, Answer]] = {"pick": "", "several": (), "ticks": ()}
#: What an answer to an age starts with if it is no age: the words follow it.
NO_AGE: Final = "?"


@dataclass(frozen=True, slots=True, kw_only=True)
class Choice:
    """One answer a pick may be given."""

    value: str
    label: str

    def __post_init__(self) -> None:
        if not self.value:
            raise ValueError(f"{self.label} has no value to give.")


@dataclass(frozen=True, slots=True, kw_only=True)
class Block:
    """The same few questions asked of one more thing, such as each aura of a
    Place. A question here has its key among the block's own."""

    #: What tells it from the other blocks, for as long as the form is open.
    value: str
    #: What it is where nothing beside it says which one it is.
    name: str
    questions: tuple[Question, ...]
    #: What else to say of it where it is a line in a list.
    note: str = ""

    @property
    def answer(self) -> Ticked:
        said = tuple((q.key, q.now) for q in self.questions if not q.fills)
        return Ticked(value=self.value, answers=said)


@dataclass(frozen=True, slots=True, kw_only=True)
class Question:
    #: The name its answer is given under.
    key: str
    label: str
    kind: AnswerKind
    #: The answer as it stands: the one given, or else the one to start from.
    now: Answer
    #: What it is asked of, in a form that asks the same of several: a table,
    #: with a row for each of these and a column for each `label`.
    of: str = ""
    #: The heading the rows of a table are under, for one in groups.
    group: str = ""
    #: What the table's row changes, by the name a front-end may keep it by to
    #: offer it away from the form; empty for what is never offered so.
    quick: str = ""
    #: Why its answer can't be changed, in a few words; empty if it can.
    fixed: str = ""
    #: What a pick is made from. None is picked while `now` is empty.
    choices: tuple[Choice, ...] = ()
    #: What it is made from in place of `choices`, for a long list to search:
    #: each entry's key is the value picked or ticked.
    listing: SectionView | None = None
    #: The keys of the entries that may be ticked once more, beside what is
    #: ticked already.
    again: frozenset[str] = frozenset()
    #: An example of an answer, for one not given yet; for a pick, what is
    #: said while none is picked.
    example: str = ""
    #: What the box a long list opens in is titled, beside other questions; for
    #: blocks listed a line each, the box one is added in.
    opens: str = ""
    #: What is ticked in it, in words.
    ticked: str = ""
    #: What is asked of each one ticked, while any is.
    also: AlsoAsked | None = None
    #: Whether nothing ticked is an answer too.
    may_be_empty: bool = False
    #: What to know before answering it.
    note: str = ""
    #: What the answer to a short text or a date comes to, said with it.
    beside: str = ""
    #: What the field of a short text says; None if that is the answer itself.
    shown: str | None = None
    #: When set, words typed in this short text are read as an age in this saga
    #: year and stored as a year of birth; None keeps the words as typed.
    age_year: int | None = None
    #: The heading it and those after it are under, in a form asked in parts.
    heading: str = ""
    #: Whether it is short enough to go on the line of the question before it.
    runs_on: bool = False
    #: In a block, the key of the number that picking one of its choices fills
    #: in. The pick itself is no answer, and is never kept.
    fills: str = ""
    #: What it is asked of, for one asked in blocks, in their order.
    blocks: tuple[Block, ...] = ()
    #: What adding a block is called.
    adds: str = ""
    #: The block that would be added; None while there can be no more.
    new: Ticked | None = None
    #: Whether the order of the blocks matters, and so may be changed.
    ordered: bool = False
    #: The calendar a date may be picked on, which gives the words to be typed.
    calendar: SmallCalendar | None = None

    def __post_init__(self) -> None:
        if self.kind == "blocks" and self.now != tuple(b.answer for b in self.blocks):
            raise ValueError(f"{self.label} isn't what its blocks say.")
        if not self.fits(self.now) and not self.unmade:
            raise ValueError(f"{self.label} starts from an answer of another kind.")
        if self.kind in ("several", "ticks") and not self.listing:
            raise ValueError(f"{self.label} can't be ticked as it stands.")

    def reads(self, words: str) -> str:
        """The answer that words typed in a short text field give."""
        if self.age_year is None:
            return words
        said = words.strip()
        if whole := re.fullmatch(r"0*([0-9]{1,6})", said):
            return str(self.age_year - int(whole[1]))
        return f"{NO_AGE}{said}" if said else ""

    @property
    def named(self) -> str:
        """What it is called away from its table: "Divine, Sunday"."""
        return f"{self.of}, {self.label}" if self.of else self.label

    @property
    def unmade(self) -> bool:
        """Whether something is still to be picked or ticked."""
        return not self.may_be_empty and self.now == _UNMADE.get(self.kind)

    @property
    def values(self) -> frozenset[str]:
        """What may be picked or ticked, or the blocks there are."""
        listed = self.listing.entries if self.listing else ()
        return frozenset(each.value for each in (*self.choices, *self.blocks)) | {
            entry.key for entry in listed
        }

    def fits(self, answer: Answer) -> bool:
        """Whether `answer` is of the question's kind and among what may be
        picked or ticked."""
        if type(answer) is not _TYPES[self.kind]:
            return False
        if isinstance(answer, tuple):
            some = bool(answer) or self.may_be_empty or self.kind == "blocks"
            return some and self.values.issuperset(t.value for t in answer)
        return self.kind != "pick" or answer in self.values


@dataclass(frozen=True, slots=True, kw_only=True)
class Asked:
    """What a form asks, given the answers so far."""

    questions: tuple[Question, ...]
    #: What to know before answering any of them, said over them all.
    intro: str = ""
    #: What they are asked for, said under a `problem` and over what it `says`.
    about: str = ""
    #: What these answers would do.
    says: str = ""
    #: Why they can't be submitted yet; empty once they can.
    problem: str = ""
    #: What agreeing to these answers is called, in place of the form's own.
    confirm: str = ""
    #: What to beware of, whatever the answers.
    advice: str = ""
    #: What else to know before agreeing, each part under its title.
    passages: tuple[Passage, ...] = ()
    #: What the answers come to, each table under its title after the questions.
    tables: tuple[SectionView, ...] = ()
    #: What is to be settled first, each by an act of its own. The form can't be
    #: agreed to while this lists any, and is asked afresh after each.
    to_settle: SectionView | None = None
    #: What else they come to, said after the tables.
    facts: tuple[Fact, ...] = ()
    #: Optional secondary action shown on the opposite side of the button bar.
    aside: Act | None = None
    #: Whether the form stays open once that is done, and asks itself afresh.
    aside_returns: bool = False

    @property
    def is_silent(self) -> bool:
        """Whether it has nothing to ask and nothing to say before it is agreed to."""
        return not (
            self.questions or self.says or self.advice or self.problem or self.passages
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class DowntimeRun:
    """What a run of downtime came to, for whoever asked for it."""

    until: SeasonYear
    began: SagaDate
    reached: SagaDate
    stopped: Stopped
    #: The last move of the date there was then; 0 for none.
    moved_at: int

    @property
    def last_played(self) -> SeasonYear | None:
        """The last season it finished, if it finished any."""
        reached = season_of(self.reached)
        return None if reached == season_of(self.began) else season_before(reached)


@dataclass(frozen=True, slots=True, kw_only=True)
class Told:
    """Something said to whoever asked, which they can only agree to."""

    title: str
    words: str
    #: What follows the words, each under its own title.
    passages: tuple[Passage, ...] = ()
    #: The Help topic it offers to open; empty for none.
    help: str = ""
    #: What the page's Inspector says of it, in place of a notice.
    shown: Summary | None = None
    #: The change it tells of, where that was a move of the date.
    moved_at: int | None = None
    #: The run of downtime it tells of, for the page to go on saying where that
    #: stopped.
    downtime: DowntimeRun | None = None


def _nothing_more(_: Refused) -> Told | None:
    return None


def _made(_answers: Mapping[str, Answer], _: Applied) -> Told | None:
    return None


def nothing_next(_: Applied) -> ActForm | None:
    return None


@dataclass(frozen=True, slots=True, kw_only=True)
class FormRequest[Built = Command]:
    """A change waiting on its answers. They become a Command for the single
    writer; what a new saga is made from (`new_saga.py`), which has no writer
    yet; or something a page keeps until its own change is submitted. Its
    questions may be stale by the time they are answered: a Command that names
    what it read is refused by the writer then, and one that reads nothing, as
    `SwitchRule` does, is applied as asked. Who is asking, and under which
    admission, is said when the Command is submitted. One with no question and
    nothing to say is a change to make at once."""

    title: str
    #: Which questions there are and what each is picked from, which may
    #: hang on the answers given to earlier ones.
    asks: Callable[[Mapping[str, Answer]], Asked]
    #: What answers `command` has checked become: for most forms, a Command.
    #: It reads no saga, only what the form was made from.
    build: Callable[[Mapping[str, Answer]], Built]
    #: What ticking an entry in a `several` question asks first, given the
    #: form's answers so far, the question's key, the entry's key, and what is
    #: ticked already.
    tick: (
        Callable[
            [Mapping[str, Answer], str, str, tuple[Ticked, ...]],
            FormRequest[Ticked],
        ]
        | None
    ) = None
    #: What agreeing to it is called.
    confirm: str = "OK"
    #: What leaving it is called; empty for no button, as the window closes.
    cancel: str = "Cancel"
    #: What kind of caution it is, for one that may be turned off; None for one
    #: that always asks.
    caution: Caution | None = None
    #: What to say of a refusal in place of its own words; None to leave them.
    refused: Callable[[Refused], Told | None] = _nothing_more
    #: What to say once a Command built from the answers is applied, such as
    #: how a roll fell; None to say nothing.
    done: Callable[[Mapping[str, Answer], Applied], Told | None] = _made
    #: What to ask next once it is applied, if that leads to anything. It reads
    #: the saga as the change left it, so it may find nothing to ask.
    then: Callable[[Applied], ActForm | None] = nothing_next
    #: What to ask next if it is left.
    left: ActForm | None = None
    #: Whether the change may take many seconds to make.
    takes_long: bool = False
    #: Whether a pick that an earlier answer took the choice from goes back to what
    #: the form would pick, for one that shows what each pick is as it stands.
    repicks: bool = False

    def asked(self, given: Mapping[str, Answer] | None = None) -> Asked:
        """What the form asks of someone who has answered `given`, each
        question holding its answer there if that still fits it; a pick whose
        answer is no longer among its choices is made again, by the form itself
        if it `repicks`. What is ticked is
        what the form let stand of what was. A pick not yet made is a problem
        even if the form names none."""
        given = given or {}
        asked = self.asks(given)
        keys = [question.key for question in asked.questions]
        if len(set(keys)) != len(keys):
            raise ValueError(f"{self.title} asks two questions under one key.")
        in_rows = (q for q in asked.questions if q.kind != "blocks")
        if len({bool(question.of) for question in in_rows}) > 1:
            raise ValueError(f"{self.title} asks only some of it in a table.")
        if self.tick is None and any(q.kind == "several" for q in asked.questions):
            raise ValueError(f"{self.title} has nothing to tick.")
        questions = tuple(
            _answered(question, given, repicks=self.repicks)
            for question in asked.questions
        )
        unmade = next(
            (
                f"{each.label}: choose one."
                for each in questions
                if each.kind == "pick" and each.unmade
            ),
            "",
        )
        return replace(asked, questions=questions, problem=asked.problem or unmade)

    def tick_request(
        self,
        given: Mapping[str, Answer],
        key: str,
        value: str,
        others: tuple[Ticked, ...],
    ) -> FormRequest[Ticked]:
        """What ticking `value` in question `key` asks first, beside `others`."""
        if self.tick is None:
            raise ValueError(f"{self.title} has nothing to tick.")
        return self.tick(given, key, value, others)

    def command(self, answers: Mapping[str, Answer]) -> Built:
        """What `build` makes of `answers`; ValueError unless there is one for
        each question and no other, each fits its question, and nothing is
        wrong with them together."""
        asked = self.asked(answers)
        keys = {question.key for question in asked.questions}
        if set(answers) != keys or not all(
            question.fits(answers[question.key])
            and question.now == answers[question.key]
            for question in asked.questions
        ):
            raise ValueError(f"{self.title} wasn't given an answer to each question.")
        if asked.problem or asked.to_settle:
            raise ValueError(asked.problem or asked.intro)
        # `True` is equal to 1, and what was asked is of the right kind.
        return self.build({question.key: question.now for question in asked.questions})


def _answered(
    question: Question, given: Mapping[str, Answer], *, repicks: bool
) -> Question:
    # Only the form knows which ticks and blocks still do, so it says which.
    if (
        question.key not in given
        or question.fixed
        or question.kind in ("several", "ticks", "blocks")
    ):
        return question
    answer = given[question.key]
    if question.fits(answer):
        return replace(question, now=answer)
    if question.kind != "pick" or repicks:
        return question
    return replace(question, now="")


type ActRequest = (
    FormRequest
    | FormRequest[UndoAdvance]
    | FormRequest[ActForm]
    | FormRequest[Command | ActForm]
)

#: A kind of "are you sure" that someone may ask not to be asked again. Each is
#: turned off by itself: no kind speaks for another.
Caution = Literal["advance"]


class ActForm(Protocol):
    """Which form an act asks: a frozen dataclass of only the ids and values
    the page was made from."""

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> ActRequest | None:
        """The form as the saga now stands; None if `viewer` may not be asked
        it, or there is nothing left to ask. One whose answers settle what to
        ask next becomes that form in place of a Command."""
        ...


@runtime_checkable
class CheckedForm(Protocol):
    """An `ActForm` that builds its `FormRequest` or returns `Refused` inside
    one snapshot before the previous window closes."""

    title: str

    def prepare(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> ActRequest | Refused: ...


@dataclass(frozen=True, slots=True)
class PreparedForm:
    """An `ActForm` paired with the `FormRequest` already prepared from one
    snapshot, so opening it does not re-read the saga."""

    form: ActForm
    request: ActRequest | None = None


def prepare_next(
    form: ActForm, saga: SagaReads, viewer: Viewer, catalog: Catalog
) -> PreparedForm | Refused:
    """Prepare `form` in one snapshot, returning `PreparedForm` or `Refused`."""
    if isinstance(form, CheckedForm):
        with saga.snapshot():
            made = form.prepare(saga, viewer, catalog)
        if isinstance(made, Refused):
            if made.reason == "stale":
                return replace(made, words=OUT_OF_DATE)
            return made
        return PreparedForm(form=form, request=made)
    return PreparedForm(form=form)


#: What an act does, for a front-end that shows some of them its own way: moves
#: its character to In Play, takes a thing off them, or makes any other change.
ActIntent = Literal["change", "move_to_play", "take_off"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Act:
    """One thing a page's viewer may do there, handed to them with the view.
    A view holds only the acts open to its viewer, so a page shows each one it
    is given and decides nothing: how one looks goes by its `intent`, never by
    which form it asks.

    Pattern: Command, one step before the writer's own: the form it names
    gathers the answers and builds that one.
    """

    label: str
    form: ActForm
    #: The label for someone who can't see what it is beside; empty if the
    #: label says it all.
    in_full: str = ""
    #: What a row's menu calls it among the row's own acts; empty for the label.
    in_menu: str = ""
    intent: ActIntent = "change"
    #: Whether it moves the Saga date.
    moves_date: bool = False
    #: Why it can't be done as things stand, in a few words: its control keeps
    #: its place, greyed out, and says so. Empty if it can.
    why_not: str = ""
    #: Whether it may be done only so often, and has been.
    is_spent: bool = False


def actor_for(viewer: Viewer) -> Actor:
    """Whom a Command built from `viewer`'s answers is from."""
    return Desk() if viewer == DESKTOP else Seat(viewer.id)
