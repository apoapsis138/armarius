"""The dice a season's work throws, entered at the host's desktop in one window
for everyone whose die it is (DE p. 378)."""

from __future__ import annotations

from ..catalog import Catalog
from ..commands import SeasonFaces, VisThrow, enters_dice_for, season_dice_due
from ..records import UNNAMED
from ..rules import pawns_in_words, subject_label
from ..seats import Viewer
from ..store import SagaReads
from .entered_dice import FACE_SHOWN, faces_of_each
from .forms import Asked, Given


def dice_awaited(
    saga: SagaReads, viewer: Viewer, catalog: Catalog
) -> tuple[VisThrow, ...]:
    """Each die of the season's work that the date rests at and `viewer` may enter;
    none for anyone but the host's own desktop."""
    with saga.snapshot():
        if not enters_dice_for(viewer, saga.info(), asked=True):
            return ()
        return season_dice_due(saga, viewer, catalog)


def asks_faces(throws: tuple[VisThrow, ...], given: Given) -> Asked:
    questions, _, problem = faces_of_each(_noted(throws), given)
    about = "\n".join(map(_about, throws))
    return Asked(questions=questions, about=about, problem=problem)


def faces_given(throws: tuple[VisThrow, ...], given: Given) -> tuple[SeasonFaces, ...]:
    _, faces, problem = faces_of_each(_noted(throws), given)
    if faces is None:
        raise ValueError(problem or "Type each die face first.")
    return tuple(
        SeasonFaces(throw.who.id, its) for throw, its in zip(throws, faces, strict=True)
    )


def _noted(throws: tuple[VisThrow, ...]) -> list[tuple[VisThrow, str]]:
    return [(each, f"{named(each)}: {FACE_SHOWN}") for each in throws]


def _about(throw: VisThrow) -> str:
    doing = throw.activity
    art = subject_label(throw.context, doing.subjects[0])
    pawns = pawns_in_words(doing.pawns_of_vis)
    return f"{named(throw)} studies {art} from {pawns} of raw vis."


def named(throw: VisThrow) -> str:
    return throw.who.name or UNNAMED
