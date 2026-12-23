"""What a change asks before it is made: a `FormRequest` names its
questions, a front-end gathers every answer, and the answers become one
frozen Command for the single writer (DESIGN.md section 3, "Gather, then
submit"). Nothing here mutates a saga, and no question says how it is drawn.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Final, Literal

from ..commands import Actor, Command, SwitchRule
from ..records import SagaInfo
from ..rules import OPTIONS, RuleKey, is_on

Answer = str | int | bool
AnswerKind = Literal["text", "number", "yes_no"]
_TYPES: Final[Mapping[AnswerKind, type]] = {"text": str, "number": int, "yes_no": bool}


@dataclass(frozen=True, slots=True, kw_only=True)
class Question:
    #: The name its answer is given under.
    key: str
    label: str
    kind: AnswerKind
    #: The answer as the saga has it now, for the front-end to start from.
    now: Answer

    def __post_init__(self) -> None:
        if type(self.now) is not _TYPES[self.kind]:
            raise ValueError(f"{self.label} starts from an answer of another kind.")


@dataclass(frozen=True, slots=True, kw_only=True)
class FormRequest:
    """A change waiting on its answers. Its questions may be stale by the
    time they are answered: a Command that names what it read is refused by
    the writer then, and one that reads nothing, as `SwitchRule` does, is
    applied as asked. Who is asking, and under which admission, is said when
    the Command is submitted."""

    title: str
    questions: tuple[Question, ...]
    #: The Command for answers `command` has checked.
    build: Callable[[Mapping[str, Answer]], Command]

    def __post_init__(self) -> None:
        keys = [question.key for question in self.questions]
        if len(set(keys)) != len(keys):
            raise ValueError(f"{self.title} asks two questions under one key.")

    def command(self, answers: Mapping[str, Answer]) -> Command:
        """The Command for `answers`; ValueError unless there is one for
        each question and no other, each of its question's kind."""
        kinds = {question.key: _TYPES[question.kind] for question in self.questions}
        if answers.keys() != kinds.keys() or any(
            type(answer) is not kinds[key] for key, answer in answers.items()
        ):
            raise ValueError(f"{self.title} wasn't given an answer to each question.")
        return self.build(answers)


def switch_rule(info: SagaInfo, key: RuleKey, actor: Actor) -> FormRequest:
    """Ask whether the saga uses the rule (ADR 0046)."""
    name = OPTIONS[key].name

    def build(answers: Mapping[str, Answer]) -> Command:
        on = answers.get("on")
        if not isinstance(on, bool):
            raise ValueError(f"{name} is used or it isn't.")
        return SwitchRule(actor=actor, key=key, on=on)

    return FormRequest(
        title=name,
        questions=(
            Question(
                key="on", label=f"Use {name}", kind="yes_no", now=is_on(info, key)
            ),
        ),
        build=build,
    )
