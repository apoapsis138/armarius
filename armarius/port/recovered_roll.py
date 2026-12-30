"""A roll whose answer a Remote seat never got, read back: how it fell, and
whether to spend Confidence on it (DE p. 29)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from ..catalog import Catalog
from ..commands import Applied, Command, SpendConfidence
from ..rules import (
    CONFIDENCE_BONUS,
    Roll,
    confidence_points,
    confidence_score,
    no_confidence,
)
from ..seats import Viewer
from ..store import SagaReads
from .creation import called, number
from .forms import ActForm, Answer, Asked, FormRequest, Question, Told
from .rolls import summed
from .sheet import Passage
from .subject import Subject, subject

TITLE: Final = "Your Roll Came Back"
_SPEND: Final = "Spend Confidence"


@dataclass(frozen=True, slots=True, kw_only=True)
class RecoveredRoll:
    """Whether to keep a roll of theirs as it fell."""

    character_id: str
    roll_id: str
    roll: Roll

    def told(self, saga: SagaReads, viewer: Viewer, catalog: Catalog) -> Told | None:
        """How it fell, for one no Confidence can be spent on; None if `viewer`
        may no longer act for them."""
        found = _found(saga, viewer, self, catalog)
        if found is None:
            return None
        return Told(title=TITLE, words=f"{_came_back(found)}\n\n{summed(self.roll)}")

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest[Command | ActForm] | None:
        """None if no Confidence can be spent on it."""
        found = _found(saga, viewer, self, catalog)
        if found is None or not (most := _most(found, self.roll)):
            return None
        left = _points(confidence_points(found.context).total)
        asked = Asked(
            questions=(),
            about=_came_back(found),
            passages=(
                Passage(
                    title=summed(self.roll),
                    lines=(f"Confidence: {left}. Each spent adds {CONFIDENCE_BONUS}.",),
                    figure=True,
                ),
            ),
        )

        def build(_: Mapping[str, Answer]) -> Command | ActForm:
            return _spend(found, self, 1) if most == 1 else _HowMany(made=self)

        return FormRequest[Command | ActForm](
            title=TITLE,
            asks=lambda _: asked,
            build=build,
            confirm=_SPEND,
            cancel="Keep the Roll",
            done=_spent,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class _HowMany:
    """How many Confidence Points to spend on it."""

    made: RecoveredRoll

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = _found(saga, viewer, self.made, catalog)
        if found is None or not (most := _most(found, self.made.roll)):
            return None
        score = confidence_score(found.context).total
        left = _points(confidence_points(found.context).total)

        def asks(given: Mapping[str, Answer]) -> Asked:
            points = number(given, "points", 1)
            return Asked(
                questions=(
                    Question(
                        key="points",
                        label="Points",
                        kind="number",
                        now=points,
                        note=f"Each adds +{CONFIDENCE_BONUS} to the total.",
                    ),
                ),
                about=f"{called(found.seen)}: Confidence Score {score}, {left} left.",
                problem=""
                if 1 <= points <= most
                else f"From 1 to {most} may be spent on this roll.",
            )

        return FormRequest(
            title=_SPEND,
            asks=asks,
            build=lambda given: _spend(found, self.made, number(given, "points", 1)),
            confirm="Spend",
            done=_spent,
        )


def _found(
    saga: SagaReads, viewer: Viewer, made: RecoveredRoll, catalog: Catalog
) -> Subject | None:
    return subject(saga, viewer, made.character_id, catalog, play_state=None)


def _most(found: Subject, roll: Roll) -> int:
    """How many Confidence Points `roll` takes now."""
    if roll.botched or roll.whole_season or no_confidence(found.context):
        return 0
    room = confidence_score(found.context).total - roll.confidence_points
    return max(0, min(room, confidence_points(found.context).total))


def _spend(found: Subject, made: RecoveredRoll, points: int) -> SpendConfidence:
    return SpendConfidence(
        actor=found.actor,
        read=found.read,
        character_id=made.character_id,
        roll_id=made.roll_id,
        points=points,
    )


def _spent(_: Mapping[str, Answer], applied: Applied) -> Told:
    return Told(title=_SPEND, words=summed(applied.rolls[0]))


def _came_back(found: Subject) -> str:
    return (
        "The connection dropped before the answer to your roll arrived. "
        f"The host made it for {called(found.seen)}:"
    )


def _points(points: int) -> str:
    return f"{points} point{'' if points == 1 else 's'}"
