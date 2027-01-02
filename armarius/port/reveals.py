"""What a change would make known by name, as its form warns of it."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

from ..commands import AgreedNames, Reveal, agreed_names
from ..records import TROUPE, UNNAMED, Character


def reveal_told(told: Reveal, *, joining: bool = False) -> str:
    """The warning, where `joining` says that whoever comes to the lesson later
    will know them too."""
    name = told.hidden.name or UNNAMED
    sharer = told.shared_with
    whose = f"{sharer.name or UNNAMED}'s player"
    if sharer.owner == TROUPE:
        whose = "Every player"
    later = ", and so will anyone who joins this lesson" if joining else ""
    return (
        f"☞ {whose} will know {name} by name{later}. Nothing else of theirs is shown."
    )


@dataclass(frozen=True, slots=True)
class Exposed:
    """Hidden characters whose names a lesson tells."""

    #: To those who are in it already.
    now: tuple[Reveal, ...] = ()
    #: To nobody who is in it, but to whoever joins it.
    later: tuple[Character, ...] = ()
    #: Whether anyone else may join it.
    is_open: bool = False


def _told_to_joiners(lessons: Iterable[Exposed]) -> set[str]:
    """Whoever is known by name to anyone who joins one of them, by id."""
    return {
        who.id
        for one in lessons
        for who in (*one.later, *(each.hidden for each in one.now if one.is_open))
    }


def agreed_by_lessons(lessons: Iterable[Exposed]) -> AgreedNames:
    """What is agreed to by going on after `told_by_lessons`. One who joins while
    the form is open is among those it warned of."""
    every = tuple(lessons)
    now = agreed_names(each for one in every for each in one.now)
    return now | {(each, TROUPE) for each in _told_to_joiners(every)}


def told_by_lessons(lessons: Iterable[Exposed]) -> tuple[str, ...]:
    """The warnings of all those lessons, each once. One of somebody told of now
    speaks of whoever may join too."""
    every = tuple(lessons)
    now = {each.hidden.id for one in every for each in one.now}
    more = _told_to_joiners(every)
    said = [
        reveal_told(each, joining=each.hidden.id in more)
        for one in every
        for each in one.now
    ]
    said += [
        f"☞ The player of anyone who joins this lesson will know "
        f"{who.name or UNNAMED} by name. Nothing else of theirs is shown."
        for one in every
        for who in one.later
        if who.id not in now
    ]
    return tuple(dict.fromkeys(said))
