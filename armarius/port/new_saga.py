"""What a new saga is asked for before its file is made."""

from __future__ import annotations

import re
from collections.abc import Mapping

from ..calendarium import SeasonYear, first_morning
from ..commands import clean_saga_line, saga_details_problem
from ..records import FIRST_YEAR, SEASONS, SagaInfo, Season
from ..settings import SavedSagaSettings, apply_saved_saga_settings
from .forms import Answer, Asked, Choice, FormRequest, Question


def new_saga_form(preset: SavedSagaSettings | None = None) -> FormRequest[SagaInfo]:
    """The form for a saga of its own, so it reads no other. Given `preset`,
    the new saga starts with those saved medallion style and rule choices."""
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

    def build(answers: Mapping[str, Answer]) -> SagaInfo:
        season: Season = next(each for each in SEASONS if each == answers["season"])
        info = SagaInfo(
            name=clean_saga_line(str(answers["name"])),
            date=first_morning(SeasonYear(season, int(str(answers["year"]).strip()))),
            storyguide=clean_saga_line(str(answers["storyguide"])),
            description=str(answers["description"]).strip(),
        )
        return apply_saved_saga_settings(info, preset) if preset is not None else info

    return FormRequest(
        title="Create a New Saga",
        confirm="Start",
        asks=lambda given: Asked(questions=questions, problem=_problem(given)),
        build=build,
    )


def _problem(given: Mapping[str, Answer]) -> str:
    """What is wrong with the answers `given`, in form order. One not given
    yet is not wrong yet."""
    if problem := saga_details_problem(
        str(given.get("name", "unanswered")),
        str(given.get("storyguide", "")),
        "",
    ):
        return problem
    year = str(given.get("year", "1220")).strip()
    if not re.fullmatch(r"[0-9]{1,4}", year) or int(year) < FIRST_YEAR:
        return "Start Year: a year such as 1220."
    return saga_details_problem("ok", "", str(given.get("description", "")))
