"""What a new saga is asked for before its file is made."""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Final

from ..records import SEASONS, SagaInfo
from .forms import Answer, Asked, Choice, FormRequest, Question

#: The longest name and description someone may give a saga here, in
#: characters. They hold for what is asked, never for what is read.
NAME_LIMIT: Final = 100
DESCRIPTION_LIMIT: Final = 2_000


def new_saga_form() -> FormRequest[SagaInfo]:
    """The form for a saga of its own, so it reads no other."""
    questions = (
        Question(
            key="name", label="Name", kind="text", now="", example="e.g. Dammerstein"
        ),
        Question(
            key="storyguide",
            label="Storyguide",
            kind="text",
            now="",
            example="e.g. Alex",
        ),
        Question(key="year", label="Start Year", kind="text", now="1220"),
        Question(
            key="season",
            label="Start Season",
            kind="pick",
            now="Spring",
            choices=tuple(Choice(value=each, label=each) for each in SEASONS),
        ),
        Question(
            key="description",
            label="Description",
            kind="text",
            now="",
            example="A one-line premise for the saga",
        ),
    )
    return FormRequest(
        title="Create a New Saga",
        confirm="Start",
        asks=lambda given: Asked(questions=questions, problem=_problem(given)),
        build=_info,
    )


def _problem(given: Mapping[str, Answer]) -> str:
    """What is wrong with the answers `given`. One not given yet is not wrong
    yet."""
    if not _line(given.get("name", "unanswered")):
        return "Name: give the saga one."
    if not re.fullmatch(r"[0-9]{1,4}", str(given.get("year", "1220")).strip()):
        return "Start Year: a year such as 1220."
    lengths = (
        ("Name", _line(given.get("name", "")), NAME_LIMIT),
        ("Storyguide", _line(given.get("storyguide", "")), NAME_LIMIT),
        ("Description", _words(given.get("description", "")), DESCRIPTION_LIMIT),
    )
    for label, said, limit in lengths:
        if len(said) > limit:
            return f"{label}: {limit:,} characters at most. This has {len(said):,}."
    return ""


def _line(answer: Answer) -> str:
    """An answer kept as one line, however it was pasted."""
    return " ".join(str(answer).split())


def _words(answer: Answer) -> str:
    return str(answer).strip()


def _info(answers: Mapping[str, Answer]) -> SagaInfo:
    return SagaInfo(
        name=_line(answers["name"]),
        year=int(_words(answers["year"])),
        season=next(each for each in SEASONS if each == answers["season"]),
        storyguide=_line(answers["storyguide"]),
        description=_words(answers["description"]),
    )
