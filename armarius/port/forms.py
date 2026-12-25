"""What a change asks before it is made: a `FormRequest` names its
questions, a front-end gathers every answer, and the answers become one
frozen Command for the single writer (DESIGN.md section 3, "Gather, then
submit"). Nothing here mutates a saga, and no question says how it is drawn.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from typing import Final, Literal, Protocol

from ..catalog import Catalog
from ..commands import Actor, Command, Desk, Refused, Seat, SwitchRule
from ..records import SagaInfo
from ..rules import OPTIONS, RuleKey, is_on
from ..seats import DESKTOP, Viewer
from ..store import SagaReads

Answer = str | int | bool
AnswerKind = Literal["text", "number", "yes_no", "pick"]
_TYPES: Final[Mapping[AnswerKind, type]] = {
    "text": str,
    "number": int,
    "yes_no": bool,
    "pick": str,
}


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
    #: An example of an answer, for one not given yet.
    example: str = ""
    #: What to know before answering it.
    note: str = ""

    def __post_init__(self) -> None:
        if not self.fits(self.now) and not (self.kind == "pick" and self.now == ""):
            raise ValueError(f"{self.label} starts from an answer of another kind.")

    def fits(self, answer: Answer) -> bool:
        """Whether `answer` is of the question's kind and, for a pick, one of
        its choices."""
        if type(answer) is not _TYPES[self.kind]:
            return False
        return self.kind != "pick" or any(each.value == answer for each in self.choices)


@dataclass(frozen=True, slots=True, kw_only=True)
class Asked:
    """What a form asks, given the answers so far."""

    questions: tuple[Question, ...]
    #: What these answers would do.
    says: str = ""
    #: Why they can't be submitted yet; empty once they can.
    problem: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class Told:
    """Something said to whoever asked, which they can only agree to."""

    title: str
    words: str


def _nothing_more(_: Refused) -> Told | None:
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
    nothing to say is a change to make at once. One with no question and nothing to say is a
    change to make at once. A form may also gather something other than a
    Command, for a page that keeps it until its own change is submitted."""

    title: str
    #: Which questions there are and what each is picked from, which may
    #: hang on the answers given to earlier ones.
    asks: Callable[[Mapping[str, Answer]], Asked]
    #: What answers `command` has checked become: for most forms, a Command.
    build: Callable[[Mapping[str, Answer]], Built]
    #: What agreeing to it is called.
    confirm: str = "OK"
    #: What to say of a refusal in place of its own words; None to leave them.
    refused: Callable[[Refused], Told | None] = _nothing_more

    def asked(self, given: Mapping[str, Answer] | None = None) -> Asked:
        """What the form asks of someone who has answered `given`, each
        question holding its answer there if that still fits it; a pick whose
        answer is no longer among its choices is made again. A pick not yet
        made is a problem even if the form names none."""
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
                if each.kind == "pick" and each.now == ""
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
            question.fits(answers[question.key]) for question in asked.questions
        ):
            raise ValueError(f"{self.title} wasn't given an answer to each question.")
        if asked.problem:
            raise ValueError(asked.problem)
        return self.build(answers)


def _answered(question: Question, given: Mapping[str, Answer]) -> Question:
    if question.key not in given:
        return question
    if question.fits(given[question.key]):
        return replace(question, now=given[question.key])
    return replace(question, now="") if question.kind == "pick" else question


class ActForm(Protocol):
    """Which form an act asks: a frozen dataclass of only the ids and numbers
    the page was made from."""

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        """The form as the saga now stands; None if `viewer` may not be asked
        it, or there is nothing left to ask."""
        ...


@dataclass(frozen=True, slots=True, kw_only=True)
class Act:
    """One thing a page's viewer may do there, handed to them with the view.
    A view holds only the acts open to its viewer, so a page shows each one it
    is given and decides nothing.

    Pattern: Command, one step before the writer's own: the form it names
    gathers the answers and builds that one.
    """

    label: str
    form: ActForm
    #: The label for someone who can't see what it is beside; empty if the
    #: label says it all.
    in_full: str = ""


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
