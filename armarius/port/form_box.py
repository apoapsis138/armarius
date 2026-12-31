"""The builder every form that writes a House rule asks its questions with.

It sits below those forms, so each of them can import it.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Mapping
from dataclasses import dataclass, field, replace
from typing import Final

from ..catalog import LONG_TEXT
from ..commands import Draft
from ..records import ARTS, TECHNIQUES, Art
from .forms import Answer, AnswerKind, Asked, Choice, FormRequest, Question, Ticked
from .sheet import Entry, SectionView

#: The answer that asks for words of its own.
OTHER: Final = "other"


@dataclass(slots=True)
class Box:
    """The questions a box asks, given its answers so far.

    Pattern: Builder. Each method asks one thing and gives its answer.
    """

    given: Mapping[str, Answer]
    questions: list[Question] = field(default_factory=list[Question])
    #: The first thing wrong with the answers; empty while nothing is.
    problem: str = ""

    def words(
        self,
        key: str,
        label: str,
        start: str,
        kind: AnswerKind = "text",
        *,
        example: str = "",
        note: str = "",
        beside: str = "",
        missing: str = "",
    ) -> str:
        """What is typed. `missing` is what is wrong with nothing."""
        answer = self.given.get(key, start)
        said = answer if isinstance(answer, str) else start
        self.questions.append(
            Question(
                key=key,
                label=label,
                kind=kind,
                now=said,
                example=example,
                note=note,
                beside=beside,
            )
        )
        if key in self.given and missing and not said.strip():
            self.wrong(missing)
        return said.strip()

    def yes(self, key: str, label: str, start: bool, note: str = "") -> bool:
        now = self.given.get(key, start) is True
        self.questions.append(
            Question(key=key, label=label, kind="yes_no", now=now, note=note)
        )
        return now

    def pick[K: str](
        self,
        key: str,
        label: str,
        names: Mapping[K, str],
        start: str = "",
        *,
        note: str = "",
    ) -> str:
        """The key of `names` picked, or nothing until one is."""
        answer = self.given.get(key, start)
        choices = tuple(Choice(value=k, label=name) for k, name in names.items())
        valid = {k for k in names}
        now = answer if isinstance(answer, str) and answer in valid else ""
        self.questions.append(
            Question(
                key=key,
                label=label,
                kind="pick",
                now=now,
                choices=choices,
                note=note,
            )
        )
        return now

    def number(self, key: str, label: str, start: int, *, note: str = "") -> int:
        answer = self.given.get(key, start)
        now = answer if type(answer) is int else start
        self.questions.append(
            Question(key=key, label=label, kind="number", now=now, note=note)
        )
        return now

    def level(self, start: int) -> int:
        answer = self.given.get("level", start)
        now = answer if type(answer) is int else start
        self.questions.append(
            Question(key="level", label="Level", kind="number", now=now)
        )
        if now < 1:
            self.wrong("Level is 1 or more.")
        return now

    def requisites(
        self, start: tuple[Art, ...], own: Collection[str]
    ) -> tuple[Art, ...]:
        """The Arts ticked, none of them one of the spell's `own`. Those of
        `start` keep their order."""
        answer = self.given.get("requisites", tuple(Ticked(value=a) for a in start))
        ticks = answer if isinstance(answer, tuple) else ()
        left: list[Art] = [art for art in ARTS if art not in own]
        ticks = tuple(tick for tick in ticks if tick.value in left)
        chosen = {tick.value for tick in ticks}
        arts: tuple[Art, ...] = tuple(
            art for art in dict.fromkeys((*start, *left)) if art in chosen
        )
        rows = tuple(
            Entry(
                key=art,
                cells=(art.capitalize(), "Technique" if art in TECHNIQUES else "Form"),
            )
            for art in left
        )
        self.questions.append(
            Question(
                key="requisites",
                label="Requisites",
                kind="several",
                now=ticks,
                listing=SectionView(
                    key="requisites",
                    title="Requisites",
                    columns=("Name", "Sort"),
                    entries=rows,
                ),
                may_be_empty=True,
                opens="Choose Requisites",
                example="None",
                ticked=", ".join(map(str.capitalize, arts)),
            )
        )
        return arts

    def one_of(self, key: str, label: str, usual: tuple[str, ...], start: str) -> str:
        """One of the `usual`, or words of the spell's own."""
        names = {**{each: each for each in usual}, OTHER: "Other…"}
        own = "" if start in usual else start
        picked = self.pick(key, label, names, OTHER if own else start)
        if picked != OTHER:
            return picked
        return self.words(
            f"{key}_words",
            f"Which {label}",
            own,
            example="As the spell says it",
            missing=f"Say which {label}.",
        )

    def described(
        self, was: Draft | None, *, example: str = ""
    ) -> tuple[int | None, str, str]:
        """Its page, its text, and the summary of a long one."""
        start = str(was.page) if was and was.page else ""
        beside = "Only if it is printed somewhere."
        said = self.words("page", "Page", start, "short_text", beside=beside)
        page = int(said) if said.isascii() and said.isdigit() else None
        if said and not page:
            self.wrong("Page is a whole number, or nothing.")
        text = self.words(
            "text", "Description", was.text if was else "", "long_text", example=example
        )
        if len(text) <= LONG_TEXT:
            return page, text, ""
        summary = self.words(
            "summary",
            "Summary",
            was.summary if was else "",
            "long_text",
            note=f"The description is {len(text)} characters. Past {LONG_TEXT}, "
            "this shows first, with the whole text under More.",
            missing="Write a Summary.",
        )
        if len(summary) > LONG_TEXT:
            self.wrong(
                f"The Summary is {len(summary)} characters. Keep it to {LONG_TEXT}."
            )
        return page, text, summary

    def wrong(self, why: str) -> None:
        self.problem = self.problem or f"✘ {why}"


def ticking(value: str) -> FormRequest[Ticked]:
    return FormRequest(
        title=value.capitalize(),
        asks=lambda _: Asked(questions=()),
        build=lambda _: Ticked(value=value),
    )


def box_request[Built](
    title: str,
    asks: Callable[[Box], Built | None],
    said: Callable[[Box], Asked],
    tick: Callable[
        [Mapping[str, Answer], str, str, tuple[Ticked, ...]], FormRequest[Ticked]
    ]
    | None = None,
) -> FormRequest[Built]:
    """A box that asks what `asks` does and makes the Command or next form it
    gives, saying what `said` has beside the questions."""

    def asked(given: Mapping[str, Answer]) -> Asked:
        box = Box(given)
        asks(box)
        beside = said(box)
        return replace(beside, questions=tuple(box.questions), problem=box.problem)

    def build(answers: Mapping[str, Answer]) -> Built:
        built = asks(Box(answers))
        if built is None:
            raise ValueError("What to write is still to be picked.")
        return built

    return FormRequest(
        title=title,
        asks=asked,
        build=build,
        tick=tick or (lambda _given, _key, value, _others: ticking(value)),
        confirm="Save",
    )
