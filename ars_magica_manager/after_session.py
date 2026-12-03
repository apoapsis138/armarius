"""What follows End Session: one run of offers, each taken or skipped in
turn. First Close the Chapter for each Chapter played at the Session and
not yet closed (story_aftermath.py), then Confidence for the Evening for
each character cast that evening (session_end.py), its "played" tick
started from who was there: present in a Scene played, or the whole cast
when no Scene was played (DE p. 29: the storyguide still judges the
contribution).

Each finished offer is kept before the next is asked (commands.Then), and
what it did is said atop the next, so backing out part way keeps what was
done and loses none of what it said. Skip, or Enter, goes on to the next.

Pattern: a plain sequence of the existing commands steps (Close the
Chapter's forms, Confidence for the Evening's form), each behind a
question with a Skip answer, chained with commands.after_ending; no new
pattern."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, NamedTuple

from . import record_links, scenes, session_end, story_aftermath
from .commands import Answer, Confirm, Then, after_ending, notes
from .markup import escape
from .models import Saga, Session

TITLE = "After the Session"
SKIP = "Skip"


class Offer(NamedTuple):
    """One offer: the question's words, its main answer, and the first
    step that answer runs."""

    question: str
    label: str
    start: Callable[[], Any]


def was_there(session: Session, character_id: str) -> bool:
    """Whether the character was present in any Scene played at `session`;
    with no Scene played, everyone cast counts as there."""
    played = [
        use for use in session.scenes if scenes.state(session, use) == scenes.ENDED
    ]
    if not played:
        return True
    actor = scenes.ref_of(record_links.CHARACTERS, character_id)
    return any(actor in use.present for use in played)


def offers(saga: Saga, session: Session) -> list[Offer]:
    """Each Chapter played at `session` still open, then each character
    cast that evening still in the saga, in the order they were cast."""
    found: list[Offer] = []
    for covenant, chapter in story_aftermath.open_chapters(saga):
        if chapter.session_id != session.id:
            continue
        found.append(
            Offer(
                f"Close the Chapter {escape(chapter.name or '(unnamed)')}, played "
                "this evening? Its cast are asked what the story gave them.",
                story_aftermath.TITLE,
                lambda covenant=covenant, chapter=chapter: (
                    story_aftermath.close_chapter(saga, covenant, chapter)
                ),
            )
        )
    cast = dict.fromkeys(c.character_id for c in session.castings)
    for character_id in cast:
        character = saga.character(character_id)
        if character is None:
            continue
        found.append(
            Offer(
                f"{session_end.TITLE} for {escape(character.name)}: the "
                "Confidence Points and noteworthy deeds the evening gave them.",
                session_end.TITLE,
                lambda character=character: session_end.end_session_form(
                    saga, character, played=was_there(session, character.id)
                ),
            )
        )
    return found


def first_offer(saga: Saga, session: Session) -> Confirm | None:
    """The first offer, each leading to the next; None for none."""
    return _offer(offers(saga, session), 0, [])


def _offer(run: list[Offer], index: int, last_said: list[str]) -> Any:
    """Offer `index` of `run`, headed by what the one before it said
    (`last_said`); past the last, those notes end the run."""
    if index >= len(run):
        return notes(*last_said)
    offer = run[index]

    def next_offer(said: list[str]) -> Any:
        following = _offer(run, index + 1, said)
        return Then(following) if isinstance(following, Confirm) else following

    question = f"{offer.question} ({index + 1} of {len(run)})"
    return Confirm(
        "\n".join([*last_said, "", question]) if last_said else question,
        lambda: after_ending(offer.start(), next_offer),
        yes_label=offer.label,
        title=TITLE,
        others=(Answer(SKIP, lambda: next_offer([]), safe=True),),
        default=SKIP,
    )
