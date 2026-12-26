"""What a change asks before it is made: a `FormRequest` names its
questions, a front-end gathers every answer, and the answers become one
frozen Command for the single writer (DESIGN.md section 3, "Gather, then
submit"). Nothing here mutates a saga, and no question says how it is drawn.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from itertools import chain
from typing import TYPE_CHECKING, Any, Final, Literal, Protocol

from ..catalog import Catalog
from ..commands import (
    Actor,
    Applied,
    Command,
    Desk,
    NeedsConfirmation,
    Refused,
    Seat,
    SwitchRule,
)
from ..records import SagaInfo
from ..rules import OPTIONS, RuleKey, is_on
from ..seats import DESKTOP, Viewer
from ..store import SagaReads

if TYPE_CHECKING:
    from .sheet import SectionView


@dataclass(frozen=True, slots=True, kw_only=True)
class Ticked:
    """One thing ticked in a list, with what was answered as it was."""

    value: str
    answers: tuple[tuple[str, Answer], ...] = ()


Answer = str | int | bool | tuple[Ticked, ...]
AnswerKind = Literal["text", "long_text", "number", "yes_no", "pick", "several"]
_TYPES: Final[Mapping[AnswerKind, type]] = {
    "text": str,
    "long_text": str,
    "number": int,
    "yes_no": bool,
    "pick": str,
    "several": tuple,
}
#: What an answer is while nothing is picked or ticked, which leaves the
#: question open.
_UNMADE: Final[Mapping[AnswerKind, Answer]] = {"pick": "", "several": ()}
#: What is said of a change to something changed since it was asked about.
OUT_OF_DATE: Final = "This has changed since it was opened, so nothing was saved."


@dataclass(frozen=True, slots=True, kw_only=True)
class Choice:
    """One answer a pick may be given."""

    value: str
    label: str

    def __post_init__(self) -> None:
        if not self.value:
            raise ValueError(f"{self.label} has no value to give.")


@dataclass(frozen=True, slots=True, kw_only=True)
class Question:
    #: The name its answer is given under.
    key: str
    label: str
    kind: AnswerKind
    #: The answer as it stands: the one given, or else the one to start from.
    now: Answer
    #: What a pick is made from. None is picked while `now` is empty.
    choices: tuple[Choice, ...] = ()
    #: What it is made from in place of `choices`, for a long list to search:
    #: each entry's key is the value picked or ticked.
    listing: SectionView | None = None
    #: What ticking the entry with that key asks first, beside what is ticked
    #: already. One with no question and a problem says why it can't be.
    tick: Callable[[str, tuple[Ticked, ...]], FormRequest[Ticked]] | None = None
    #: The keys of the entries that may be ticked once more, beside what is
    #: ticked already.
    again: frozenset[str] = frozenset()
    #: An example of an answer, for one not given yet; for a pick, what is
    #: said while none is picked.
    example: str = ""
    #: What the box a long list opens in is titled, beside other questions.
    opens: str = ""
    #: What is ticked in it, in words.
    ticked: str = ""
    #: What to know before answering it.
    note: str = ""

    def __post_init__(self) -> None:
        if not self.fits(self.now) and not self.unmade:
            raise ValueError(f"{self.label} starts from an answer of another kind.")
        if (self.kind == "several") != (self.tick is not None and bool(self.listing)):
            raise ValueError(f"{self.label} can't be ticked as it stands.")

    @property
    def unmade(self) -> bool:
        """Whether nothing is picked or ticked yet."""
        return self.now == _UNMADE.get(self.kind)

    @property
    def values(self) -> frozenset[str]:
        """What may be picked or ticked."""
        listed = self.listing.entries if self.listing else ()
        return frozenset(each.value for each in self.choices) | {
            entry.key for entry in listed
        }

    def fits(self, answer: Answer) -> bool:
        """Whether `answer` is of the question's kind and among what may be
        picked or ticked."""
        if type(answer) is not _TYPES[self.kind]:
            return False
        if isinstance(answer, tuple):
            return bool(answer) and self.values.issuperset(t.value for t in answer)
        return self.kind != "pick" or answer in self.values


@dataclass(frozen=True, slots=True, kw_only=True)
class Asked:
    """What a form asks, given the answers so far."""

    questions: tuple[Question, ...]
    #: What these answers would do.
    says: str = ""
    #: Why they can't be submitted yet; empty once they can.
    problem: str = ""
    #: What agreeing to these answers is called, in place of the form's own.
    confirm: str = ""
    #: What to beware of, whatever the answers.
    advice: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class Told:
    """Something said to whoever asked, which they can only agree to."""

    title: str
    words: str


def _nothing_more(_: Refused) -> Told | None:
    return None


def _made(_answers: Mapping[str, Answer], _: Applied) -> Told | None:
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
    #: It may read the saga as it is by then, so raise a StoreError.
    build: Callable[[Mapping[str, Answer]], Built]
    #: What agreeing to it is called.
    confirm: str = "OK"
    #: What to say of a refusal in place of its own words; None to leave them.
    refused: Callable[[Refused], Told | None] = _nothing_more
    #: What to say once a Command built from the answers is applied, such as
    #: how a roll fell; None to say nothing.
    done: Callable[[Mapping[str, Answer], Applied], Told | None] = _made

    def asked(self, given: Mapping[str, Answer] | None = None) -> Asked:
        """What the form asks of someone who has answered `given`, each
        question holding its answer there if that still fits it; a pick whose
        answer is no longer among its choices is made again. What is ticked is
        what the form let stand of what was. A pick not yet made is a problem
        even if the form names none."""
        given = given or {}
        asked = self.asks(given)
        keys = [question.key for question in asked.questions]
        if len(set(keys)) != len(keys):
            raise ValueError(f"{self.title} asks two questions under one key.")
        questions = tuple(_answered(question, given) for question in asked.questions)
        unmade = next(
            (
                f"{each.label}: choose one."
                for each in questions
                if each.kind == "pick" and each.unmade
            ),
            "",
        )
        return replace(asked, questions=questions, problem=asked.problem or unmade)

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
        if asked.problem:
            raise ValueError(asked.problem)
        return self.build(answers)


def still_answered(
    form: FormRequest[Any], given: Mapping[str, Answer]
) -> dict[str, Answer]:
    """Those of the answers `given` to questions `form` still asks, as far as
    each can still be given there. What is wrong with them the form says."""
    return {
        each.key: each.now
        for each in form.asked(given).questions
        if each.key in given and not each.unmade
    }


def _starts_from(
    form: FormRequest[Any], given: Mapping[str, Answer], key: str
) -> Answer | None:
    """What the question under `key` starts from beside the other answers
    `given`; None if it isn't asked."""
    others = {name: answer for name, answer in given.items() if name != key}
    asked = form.asked(others).questions
    return next((each.now for each in asked if each.key == key), None)


def altered(form: FormRequest[Any], given: Mapping[str, Answer]) -> frozenset[str]:
    """The keys of the answers `given` that aren't what `form` started from."""
    return frozenset(
        key for key, answer in given.items() if _starts_from(form, given, key) != answer
    )


def refused_words(
    result: Refused | NeedsConfirmation,
    since: Mapping[str, Sequence[FormRequest[Any]]],
    newer: FormRequest[Any] | None,
    given: Mapping[str, Answer],
) -> str:
    """What to say of a refusal over a form answered with `given`, which is
    `newer` now, or None with nothing left to ask. `since` has, under an answer's
    key, every form it has stood in from the one it was first given to. Out of
    date, it says which of those answers can't be kept, and which would replace
    what has been saved meanwhile."""
    if not isinstance(result, Refused) or result.reason != "stale":
        return result.words
    if newer is None:
        return f"{OUT_OF_DATE} There is nothing left here to change."
    kept = still_answered(newer, given)
    labels = {
        each.key: each.label
        for form in (*chain.from_iterable(since.values()), newer)
        for each in form.asked(given).questions
    }
    lost = [labels[key] for key in given if key in labels and key not in kept]
    # What was ticked may be kept in part.
    part = [labels[key] for key in kept if kept[key] != given[key]]
    now = {key: _starts_from(newer, kept, key) for key in altered(newer, kept)}
    both = [
        labels[key]
        for key in kept
        if key in now
        and any(_starts_from(form, given, key) != now[key] for form in since[key])
    ]
    said = [OUT_OF_DATE]
    if lost:
        said.append(f"Your answer for {', '.join(lost)} can't be kept.")
    if part:
        said.append(f"Part of your answer for {', '.join(part)} can't be kept.")
    if kept:
        rest = "The rest of what" if lost or part else "What"
        said.append(f"{rest} you answered is still here.")
    if both:
        said.append(f"It would replace what is now saved for {', '.join(both)}.")
    asked = newer.asked(kept)
    if (kept or not lost) and not asked.problem:
        confirm = asked.confirm or newer.confirm
        said.append(f"Press {confirm} again if it is still right.")
    return " ".join(said)


def _answered(question: Question, given: Mapping[str, Answer]) -> Question:
    # Only the form knows which ticks still do, so it says what is ticked.
    if question.key not in given or question.kind == "several":
        return question
    answer = given[question.key]
    if question.fits(answer):
        return replace(question, now=answer)
    return replace(question, now="") if question.kind == "pick" else question


class ActForm(Protocol):
    """Which form an act asks: a frozen dataclass of only the ids and values
    the page was made from."""

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | FormRequest[ActForm] | None:
        """The form as the saga now stands; None if `viewer` may not be asked
        it, or there is nothing left to ask. One whose answers settle what to
        ask next becomes that form in place of a Command."""
        ...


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
    intent: ActIntent = "change"


def actor_for(viewer: Viewer) -> Actor:
    """Whom a Command built from `viewer`'s answers is from."""
    return Desk() if viewer == DESKTOP else Seat(viewer.id)


def switch_rule(info: SagaInfo, key: RuleKey, actor: Actor) -> FormRequest:
    """Ask whether the saga uses the rule (ADR 0053)."""
    name = OPTIONS[key].name

    def build(answers: Mapping[str, Answer]) -> Command:
        on = answers.get("on")
        if not isinstance(on, bool):
            raise ValueError(f"{name} is used or it isn't.")
        return SwitchRule(actor=actor, key=key, on=on)

    question = Question(
        key="on", label=f"Use {name}", kind="yes_no", now=is_on(info, key)
    )
    return FormRequest(
        title=name, asks=lambda _: Asked(questions=(question,)), build=build
    )
