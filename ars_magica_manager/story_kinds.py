"""A story's kind and its movement, and the move of older saves' threats
into stories.

A story is a neighbour record of the kind "story" (ADR 0037). Its kind
(Tale, Threat or Opportunity) sorts it and gives its stages their words:
what follows each outcome, and the outcomes a stage can have. Its
movement says how its stages come: it waits for the troupe, or moves on
its own by dates, along a track or by an omen count.

Pattern: Strategy reduced to a dict (KINDS), as neighbours.KINDS is: a
kind is one entry of labels and words, with no class per kind. Movement
is a State kept on the record, so a waiting story that starts to move is
the same record with its movement changed.

Kept in Neighbour.details: "story_kind", "movement" and "lead" ("kind:id"
of a record, or a name typed), beside the stages (stories.py)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

#: The neighbour kind every story is, and the kind threats were before.
STORY = "story"
OLD_THREAT = "threat"

TALE, THREAT, OPPORTUNITY = "Tale", "Threat", "Opportunity"


@dataclass(frozen=True)
class StoryKind:
    """One kind of story: its name, what its lead is called, and its
    stages' words. `words` are the fields saying what follows a stage,
    as (key, label); `outcomes` are what can become of a stage, each
    with the field saying what follows it, the first being the stage
    coming of itself."""

    name: str
    blurb: str
    lead: str
    words: tuple[tuple[str, str], ...]
    outcomes: tuple[tuple[str, str], ...]

    @property
    def came(self) -> str:
        """The outcome of a stage that came of itself."""
        return self.outcomes[0][0]

    def consequence(self, outcome: str) -> str | None:
        """The field saying what follows `outcome`, or None."""
        return dict(self.outcomes).get(outcome)


#: The kinds, in the order the forms offer them.
KINDS: dict[str, StoryKind] = {
    k.name: k
    for k in (
        StoryKind(
            TALE,
            "a story the troupe takes part in",
            "Who",
            (("happened", "If it happens"), ("otherwise", "If resolved otherwise")),
            (("Happened", "happened"), ("Resolved otherwise", "otherwise")),
        ),
        StoryKind(
            THREAT,
            "a story that grows if left alone",
            "Antagonist",
            (
                ("ignored", "If ignored"),
                ("stopped", "If stopped"),
                ("turned", "If turned"),
            ),
            (("Happened", "ignored"), ("Stopped", "stopped"), ("Turned", "turned")),
        ),
        StoryKind(
            OPPORTUNITY,
            "a chance that closes if it is not taken",
            "Offered by",
            (("missed", "If missed"), ("taken", "If taken")),
            (("Missed", "missed"), ("Taken", "taken")),
        ),
    )
}

#: The outcomes that mean a stage came of itself, whatever the kind: a
#: stage keeps its outcome when its story's kind changes.
CAME: frozenset[str] = frozenset(k.came for k in KINDS.values())

#: How a story's stages come: it waits for the troupe, or moves on its own.
WAITS = "Waits for the troupe"
BY_DATES = "By dates"
ALONG_A_TRACK = "Along a track"
BY_OMENS = "By an omen count"
MOVEMENTS: tuple[str, ...] = (WAITS, BY_DATES, ALONG_A_TRACK, BY_OMENS)

#: How a story stands, as the Stories chapter's list shows and filters it:
#: waiting for the troupe, moving on its own, not yet begun, or told
#: (resolved: off the list unless its filter asks for it).
WAITING, MOVING, DORMANT_STATE, TOLD_STATE = "Waiting", "Moving", "Dormant", "Told"
STATES: tuple[str, ...] = (WAITING, MOVING, DORMANT_STATE, TOLD_STATE)

#: A threat's "moves" before it was a story, as a movement.
OLD_MOVES: dict[str, str] = {
    "Fixed dates": BY_DATES,
    "A track": ALONG_A_TRACK,
    "An omen count": BY_OMENS,
}


def kind_named(name: Any) -> StoryKind:
    """The kind called `name`; a Tale for one not known."""
    return KINDS.get(name) or KINDS[TALE]


def counterparts(old: StoryKind, new: StoryKind) -> dict[str, str]:
    """Each of `old`'s stage-text keys with `new`'s of the same role: by
    position, what follows if it came by itself (ignored, happened,
    missed), then if the troupe acted (stopped, otherwise, taken). A key
    with no counterpart (a Threat's turned) is left out."""
    return {
        was: now for (was, _old), (now, _new) in zip(old.words, new.words, strict=False)
    }


def moved_threat(data: dict[str, Any]) -> dict[str, Any]:
    """A neighbour's saved data with an older save's threat made a story
    of kind Threat: its "moves" a movement (by dates if it had none), its
    "antagonist" the lead. Anything else comes back as it was, so a
    story already moved is left alone."""
    if data.get("kind") != OLD_THREAT:
        return data
    details = dict(data.get("details") or {})
    moves = details.pop("moves", None)
    antagonist = details.pop("antagonist", None)
    details.setdefault("story_kind", THREAT)
    details.setdefault("movement", OLD_MOVES.get(str(moves), BY_DATES))
    if antagonist:
        details.setdefault("lead", antagonist)
    return {**data, "kind": STORY, "details": details}


def old_threat_ids(neighbours: object) -> set[str]:
    """The ids of the threats among a save's raw neighbours: the ones
    saved before stories were records."""
    if not isinstance(neighbours, list):
        return set()
    return {
        str(n.get("id"))
        for n in neighbours
        if isinstance(n, dict) and n.get("kind") == OLD_THREAT
    }


def place_involved(data: dict[str, Any]) -> dict[str, Any]:
    """A story's saved data with the place it had (as a threat had one)
    made a place it Involves: a Link to the place, once, and its own
    place cleared, since a story is not placed. Anything else comes back
    as it was, so the move is made once."""
    place_id = data.get("place_id")
    if data.get("kind") != STORY or not place_id:
        return data
    links = list(data.get("links") or [])
    if not any(
        isinstance(x, dict)
        and x.get("target_id") == place_id
        and x.get("kind") in ("places", "neighbours")
        for x in links
    ):
        links.append({"kind": "places", "target_id": place_id, "note": ""})
    return {**data, "links": links, "place_id": None, "place_level": 0}
