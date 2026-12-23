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


@dataclass(frozen=True, slots=True, kw_only=True)
class FormRequest:
    """A change waiting on its answers. Whatever it read of the saga is in
    the Command that `build` makes, so the writer refuses a stale one."""

    title: str
    questions: tuple[Question, ...]
    build: Callable[[Mapping[str, Answer]], Command]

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
    return FormRequest(
        title=name,
        questions=(
            Question(
                key="on", label=f"Use {name}", kind="yes_no", now=is_on(info, key)
            ),
        ),
        build=lambda answers: SwitchRule(actor=actor, key=key, on=bool(answers["on"])),
    )
