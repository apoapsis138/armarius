"""Whether to spend Confidence on a roll already made (DE p. 29): one that a move
of the date or a wound waits on, or one whose answer a Remote seat never got."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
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
from .forms import (
    ActForm,
    ActRequest,
    Answer,
    Asked,
    FormRequest,
    Question,
    Told,
    nothing_next,
)
from .rolls import summed
from .sheet import Passage
from .subject import Subject, subject

TITLE: Final = "Your Roll Came Back"
_SPEND: Final = "Spend Confidence"


@dataclass(frozen=True, slots=True, kw_only=True)
class RecoveredRoll:
    """Whether to keep each roll of theirs as it fell, one after another."""

    character_id: str
    #: Each throw with its id, in the order they were made.
    rolls: tuple[tuple[str, Roll], ...]
    #: Whether the answer was lost, so that how it fell is still to be told.
    lost: bool = True
    #: What to ask once each is settled.
    then: ActForm | None = None

    def told(self, saga: SagaReads, viewer: Viewer, catalog: Catalog) -> Told | None:
        """How they fell, where no Confidence can be spent on any; None if
        `viewer` may no longer act for them."""
        found = _found(saga, viewer, self, catalog)
        if found is None:
            return None
        sums = (summed(roll) for _, roll in self.rolls)
        return Told(title=TITLE, words="\n\n".join((self._about(found), *sums)))

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> ActRequest | None:
        """What comes after them if no Confidence can be spent on any."""
        with saga.snapshot():
            found = _found(saga, viewer, self, catalog)
            most = [_most(found, roll) if found else 0 for _, roll in self.rolls]
            at = next((at for at, each in enumerate(most) if each), None)
            if found is None or at is None:
                after = self.then
                return after.request(saga, viewer, catalog) if after else None
        left = _points(confidence_points(found.context).total)
        offer = f"Confidence: {left}. Each spent adds {CONFIDENCE_BONUS}."
        asked = Asked(
            questions=(),
            about=self._about(found),
            passages=tuple(
                Passage(
                    title=summed(roll),
                    lines=(offer,) if place == at else (),
                    figure=True,
                )
                for place, (_, roll) in enumerate(self.rolls)
            ),
        )
        this = replace(self, rolls=self.rolls[at:])

        def build(_: Mapping[str, Answer]) -> Command | ActForm:
            return _spend(found, this, 1) if most[at] == 1 else _HowMany(made=this)

        return FormRequest[Command | ActForm](
            title=TITLE if self.lost else f"{_SPEND}?",
            asks=lambda _: asked,
            build=build,
            confirm=_SPEND,
            cancel="Keep the Roll",
            done=this.spent,
            then=this.after(),
            left=this.after()(None),
        )

    def _about(self, found: Subject) -> str:
        several = len(self.rolls) > 1
        if not self.lost:
            return f"{'Rolls' if several else 'A roll'} for {called(found.seen)}:"
        rolls, them = ("rolls", "them") if several else ("roll", "it")
        return (
            f"The connection dropped before the answer to your {rolls} arrived. "
            f"The host made {them} for {called(found.seen)}:"
        )

    def spent(self, _: Mapping[str, Answer], applied: Applied) -> Told:
        return Told(title=_SPEND, words="\n\n".join(map(summed, applied.rolls)))

    def after(self) -> Callable[[Applied | None], ActForm | None]:
        """What to ask once the first is settled, by what was made of it: a later
        throw may have been judged again."""

        def then(applied: Applied | None) -> ActForm | None:
            again = (
                dict(zip(applied.roll_ids, applied.rolls, strict=True))
                if applied
                else {}
            )
            rest = tuple((name, again.get(name, roll)) for name, roll in self.rolls[1:])
            return replace(self, rolls=rest) if rest else self.then

        return then


def offering_confidence(
    character_id: str, after: Callable[[Applied], ActForm | None] = nothing_next
) -> Callable[[Applied], ActForm | None]:
    """What to ask once rolls of theirs are made: whether to spend Confidence on
    each, and then what comes `after` them."""

    def then(applied: Applied) -> ActForm | None:
        return RecoveredRoll(
            character_id=character_id,
            rolls=tuple(zip(applied.roll_ids, applied.rolls, strict=True)),
            lost=False,
            then=after(applied),
        )

    return then


@dataclass(frozen=True, slots=True, kw_only=True)
class _HowMany:
    """How many Confidence Points to spend on the first of them."""

    made: RecoveredRoll

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = _found(saga, viewer, self.made, catalog)
        if found is None or not (most := _most(found, self.made.rolls[0][1])):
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
            done=self.made.spent,
            then=self.made.after(),
            left=self.made.after()(None),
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
        roll_id=made.rolls[0][0],
        points=points,
    )


def _points(points: int) -> str:
    return f"{points} point{'' if points == 1 else 's'}"
