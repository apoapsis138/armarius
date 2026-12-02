"""The verbs on the Chronicle pane's Now playing strip (the Virtual
Tabletop preview): Set Scene, Load another…, Show, Start a Fight, End
Scene and End Session, for the Session's storyguide while it is Under way.

Which verbs, and in what order, is the More action registry's: those it
places on Now playing (forms/more/saga.py). Each is offered while whoever
uses this copy may run it now, asked of the same rule its step asks, so a
storyguide at a Remote seat is offered what the host would be (the
registry's own section rules ask for the preview, which a seat doesn't
need). Load another… sits beside Set Scene: the Session's Scenes' own Load
a Scene, for a Scene the evening didn't plan.

Pattern: the registry's `places` as the surface each verb is drawn on, as
the saga page's chapters read theirs (ADR 0030)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from .. import chronicle, seat, viewing
from ..actions import NodeKind
from ..commands import Command
from ..models import Saga, Session
from ..sections import SESSION_SCENES_SECTION
from . import menu, scene_fight, scene_verbs, show
from . import scenes as scene_forms
from .more import LABELS, PLACES, STEPS
from .more.saga import NOW_PLAYING
from .page import Page

LOAD_ANOTHER = "Load another…"


def _why_not_end_session(saga: Saga, session: Session) -> str | None:
    if not viewing.offers("close_session"):
        return "Only the host ends a Session."
    return chronicle.why_not_end(session, chronicle.here(), saga)


#: Why whoever uses this copy can't run each verb now, or None.
_WHY_NOT: dict[str, Callable[[Saga, Session], str | None]] = {
    "set_scene": scene_verbs.why_not_set_here,
    "show_at_session": show.why_not_here,
    "start_fight": scene_fight.why_not_here,
    "end_scene": scene_verbs.why_not_end_here,
    "close_session": _why_not_end_session,
}

#: The verbs whose steps change the saga, not only the Chronicle (Show's
#: Also reveal marks a record known; Start a Fight adds a Fight).
_WRITE_SAGA = frozenset(
    {"close_session", "show_at_session", "start_fight", LOAD_ANOTHER}
)


@dataclass(frozen=True)
class NowVerb:
    """One verb on Now playing: its label, its first step, and whether
    that step changes the saga (so the saga is saved and drawn again)."""

    action: str
    label: str
    step: Callable[[], Command]
    writes_saga: bool


def _placed() -> list[str]:
    return [a for a in PLACES if menu.lives_at(a, NodeKind.SESSION, NOW_PLAYING)]


def verb(saga: Saga, session: Session, action: str) -> NowVerb | str:
    """Now playing's verb `action` at `session`, or why it isn't offered
    (the step's own rule), for a Chronicle command that opens it."""
    found = next((v for v in verbs(saga, session) if v.action == action), None)
    return found or _WHY_NOT[action](saga, session) or "It isn't offered here."


def verbs(saga: Saga, session: Session) -> list[NowVerb]:
    """The verbs Now playing offers at `session` now, in the registry's
    order, with Load another… after Set Scene."""
    page = Page(saga, NodeKind.SESSION, session=session)
    # Show's rule is the bare one: the Session's storyguide, Under way.
    leads = show.why_not_here(saga, session) is None
    found: list[NowVerb] = []
    for action in _placed():
        if _WHY_NOT[action](saga, session) is None:
            step = STEPS[action]
            found.append(
                NowVerb(
                    action,
                    LABELS[action],
                    lambda step=step: step(page),
                    action in _WRITE_SAGA,
                )
            )
        # Asked of the Session, as its own page's Load a Scene is, not of
        # whatever page is on show.
        if (
            action == "set_scene"
            and leads
            and viewing.reads(session, part=SESSION_SCENES_SECTION)
            and seat.may_change(saga, session)
        ):
            found.append(
                NowVerb(
                    LOAD_ANOTHER,
                    LOAD_ANOTHER,
                    lambda: scene_forms.load_scene(saga, session),
                    True,
                )
            )
    return found
