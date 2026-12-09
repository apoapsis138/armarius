"""A saga as one reader may have it: what leaves the host for a Remote seat,
and what a player's export carries.

The pages hide a great deal from a player as they are drawn (viewing.py):
records the players don't know of, Secrets not revealed, a threat's stages
still to come and its clock, a place's Roll Tables, Diary lines about
unknown records, a season record's lines of them, secret pins, a hidden
research target. That is enough while the copy a player reads runs on the
storyguide's computer. A Remote seat is handed data, and a player who
controls their own copy could read whatever is only hidden on screen, so
`seat_view` takes it out of the data itself, by the same rules (viewing.py's
functions, asked with the reader as the viewer): one rule for the screen and
the data, not two.

What it keeps, it keeps whole: drawn as the same reader, the copy shows
exactly what the full saga shows. tests/test_seat_view.py seeds a marked
word in every place the pages hide something and checks none reaches the
copy. The Players stay as names and roles only, so "Played by" still
reads; their passcode hashes never leave.

Pattern: Protection Proxy, at the data's edge rather than the page's.
"""

from __future__ import annotations

import copy
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import replace

from . import (
    chronicle,
    evening,
    handout_access,
    handout_list,
    memberships,
    references,
    stories,
    tribunal_packages,
    viewing,
    world,
)
from .models import Meeting, Pin, Player, Saga
from .paths import PORTRAITS
from .place_events import diary as place_diary
from .place_events import tables as place_tables
from .references import Ref

#: The record lists a Secret can sit on.
_WITH_SECRETS = ("characters", "covenants", "neighbours", "creatures", "tribunals")
#: The record lists with links to other records.
_WITH_LINKS = ("characters", "covenants", "neighbours", "creatures")


@contextmanager
def looking_as(viewer: viewing.Viewer, saga: Saga) -> Iterator[None]:
    """Ask viewing.py's questions as `viewer` reading `saga`, then put
    back whoever was looking."""
    before, before_saga = viewing.current(), viewing.in_use_saga()
    viewing.use(viewer, saga)
    try:
        yield
    finally:
        viewing.use(before, before_saga)


def seat_view(saga: Saga, viewer: viewing.Viewer) -> Saga:
    """A copy of `saga` holding only what `viewer` may read. The
    storyguide's is the whole saga, less the passcode hashes; among
    several storyguides, a record another runs is as the players have it
    (ADR 0015)."""
    view = copy.deepcopy(saga)
    view.players = [_name_only(p) for p in saga.players]
    # A storyguide who reads every record is a player at another's Session.
    _hide_account_lines(view, viewer)
    if viewing.reads_everything(viewer, view):
        return view
    with looking_as(viewer, view):
        held = _held(view, viewer)
        _hide_lines(view, viewer)
        _hide_threat_futures(view, held)
        _hide_secrets(view, held)
        _hide_tables_and_targets(view, held)
        _hide_private(view, viewer)
        _hide_proxies(view, viewer, held)
        _hide_handouts(view, viewer)
        _hide_unknown(view, viewer)
        _hide_scenes(view, viewer)
    return view


def _hide_account_lines(view: Saga, viewer: viewing.Viewer) -> None:
    """Each played Session's account as `viewer` may read it, for every
    viewer: a Blind line only for the Session's storyguide, a Private one
    for its Players and the storyguide, naming no other Player's id
    (evening.as_sent)."""
    who = chronicle.person(viewer)
    for session in view.sessions:
        session.account = evening.as_sent(view, session, who)


def _hide_handouts(view: Saga, viewer: viewing.Viewer) -> None:
    """The Handouts the reader doesn't read, gone (handout_access); of
    another's, the grants but the reader's own; and in each, any record the
    reader doesn't know of (a link, its finder, place, Story or who it is
    about), names and all. Runs before _hide_unknown, while those records
    are still there to ask about."""
    me = viewer.player.id if viewer.player is not None else ""
    view.handouts = handout_access.readable(viewer, view)
    for handout in view.handouts:
        if not handout_access.owns(viewer, handout):
            handout.grants = {k: v for k, v in handout.grants.items() if k == me}
            # Only the Shows that reached the reader, naming no one else.
            handout.shows = [s for s in handout.shows if me in s.to]
            for shown in handout.shows:
                shown.to = [me]
                shown.granted = [p for p in shown.granted if p == me]
        handout.links = [k for k in handout.links if _knows_key(view, viewer, k)]
        if not _knows(view, viewer, view.character(handout.found_by_id)):
            handout.found_by_id, handout.found_by = "", ""
        if not _knows(view, viewer, view.neighbour(handout.place_id)):
            handout.place_id, handout.place_name = "", ""
        if not _knows_story(view, viewer, handout.story_id):
            handout.story_id = ""
        if not _knows(view, viewer, view.character(handout.about)):
            handout.about = ""
        if handout_list.kind_of(handout) == handout_list.PICTURE:
            for picture in handout.pictures:
                if picture.folder == PORTRAITS and not knows_character(
                    view, viewer, picture.holder_id
                ):
                    picture.holder_id = ""


def _knows(view: Saga, viewer: viewing.Viewer, record: object) -> bool:
    """Whether the reader may read `record`: None (none named, or gone) is
    nothing to hide."""
    return record is None or viewing.readable(viewer, record, view)


def _found_readable(view: Saga, viewer: viewing.Viewer, found: object) -> bool:
    """Whether a record looked up is there and the reader may read it."""
    return found is not None and viewing.readable(viewer, found, view)


def _knows_key(view: Saga, viewer: viewing.Viewer, kept: str) -> bool:
    kind, _, record_id = kept.partition(":")
    return _found_readable(view, viewer, references.find(view, kind, record_id))


def knows_character(view: Saga, viewer: viewing.Viewer, character_id: str) -> bool:
    """Whether `viewer` may read the character `character_id` names."""
    return _found_readable(view, viewer, view.character(character_id))


def _knows_story(view: Saga, viewer: viewing.Viewer, story_id: str) -> bool:
    """Whether the reader knows the Story `story_id` names: a story record,
    or a line told before stories were records."""
    if not story_id:
        return True
    story = view.neighbour(story_id)
    if story is not None:
        return viewing.readable(viewer, story, view)
    return all(
        viewing.diary_readable(view, entry, viewer)
        for covenant in view.covenants
        for entry in covenant.diary
        if entry.id == story_id
    )


def _hide_scenes(view: Saga, viewer: viewing.Viewer) -> None:
    """The Scenes library and each Session's Scenes, the storyguide's prep
    (its notes, who is there, an aura kept from the table), for anyone but
    a storyguide: a player learns a Scene from its banner (scene_play.py)."""
    if viewer.is_storyguide:
        return
    view.scenes = []
    for session in view.sessions:
        session.scenes = []


def _hide_private(view: Saga, viewer: viewing.Viewer) -> None:
    """A character's private notes and unshared goals, for anyone but its
    players, Steward and storyguide: not even that they exist."""
    for character in view.characters:
        if not viewing.reads_private(viewer, character, view):
            character.private_notes = ""
            character.goals = [g for g in character.goals if g.shared]


def _hide_proxies(view: Saga, viewer: viewing.Viewer, held: set[int]) -> None:
    """How a sigil is to be cast (HoH: TL p. 48): a magus's directions to
    their proxy only for those who read the magus's private notes, as its
    players do; a standing leaning, the meeting's betrayal marks and the
    notes on a bloc's stance only for the storyguide who holds the record;
    a minutes entry's free proxies only of magi the reader reads so. Runs
    before _hide_unknown, while the owners are still there to ask about."""
    owns = {c.id for c in view.characters if viewing.reads_private(viewer, c, view)}
    for character in view.characters:
        if character.id not in owns:
            character.hermetic.proxy_directions = {}
        if id(character) not in held:
            character.hermetic.standing_leanings = {}
    for tribunal in view.tribunals:
        if id(tribunal) not in held and tribunal.meeting is not None:
            tribunal.meeting.pop("betray", None)
            tribunal.meeting.pop("stance_notes", None)
            if tribunal_packages.secret_ballot(tribunal):
                _hide_casts(tribunal.meeting)
        for entry in tribunal.diary:
            entry.free_proxies = {
                k: v for k, v in entry.free_proxies.items() if k in owns
            }


#: What a vote keeps of how each covenant leaned and each seat was cast
#: (meeting.Vote): under a secret ballot the seats read only the counts.
_CASTS = ("leanings", "casts", "swayed")


def _hide_casts(meeting: Meeting) -> None:
    """A secret ballot's casts, and the storyguide's flips of single seats
    (vote_fixes), leaving each vote's counts."""
    meeting.pop("fixes", None)
    meeting["votes"] = {
        case_id: {k: v for k, v in kept.items() if k not in _CASTS}
        for case_id, kept in meeting.get("votes", {}).items()
    }


def _held(view: Saga, viewer: viewing.Viewer) -> set[int]:
    """The records `viewer` reads whole, by identity, asked once before
    any is changed."""
    return {
        id(record)
        for kind in _WITH_SECRETS
        for record in getattr(view, kind)
        if viewing.holds(viewer, record, view)
    }


def _name_only(player: Player) -> Player:
    return Player(id=player.id, name=player.name, role=player.role)


def _hide_lines(view: Saga, viewer: viewing.Viewer) -> None:
    """Diary lines, links, members and Secrets' ties that name a record
    the reader doesn't know of. Asked before those records go, while they can still
    be found."""
    for covenant in view.covenants:
        covenant.diary = [
            e for e in covenant.diary if viewing.diary_readable(view, e, viewer)
        ]
        # A participant in its Aegis they don't know of goes, as does an
        # invitation of someone they don't know of; a giver they don't know
        # of is blanked.
        covenant.aegis_participant_ids = [
            p
            for p in covenant.aegis_participant_ids
            if knows_character(view, viewer, p)
        ]
        covenant.aegis_invited = [
            replace(i, giver_id="")
            if i.giver_id and not knows_character(view, viewer, i.giver_id)
            else i
            for i in covenant.aegis_invited
            if knows_character(view, viewer, i.character_id)
        ]
    for neighbour in view.neighbours:
        lines = place_diary(neighbour)
        lines[:] = [
            line for line in lines if viewing.line_readable(view, dict(line), viewer)
        ]
        if "roster" in neighbour.details:
            roster = memberships.roster(neighbour)
            roster[:] = [
                m
                for m in roster
                if (found := memberships.record_of(view, m)) is None
                or viewing.may_read(viewer, found)
            ]
    for kind in _WITH_LINKS:
        for record in getattr(view, kind):
            record.links = [
                link
                for link in record.links
                if (target := world.link_target(view, link)) is None
                or viewing.may_read(viewer, target)
            ]
    # A Secret's ties name their stories by id, made from the story's name.
    for kind in _WITH_SECRETS:
        for record in getattr(view, kind):
            for secret in record.secrets:
                secret.part_of = [
                    story_id
                    for story_id in secret.part_of
                    if (story := view.neighbour(story_id)) is None
                    or viewing.may_read(viewer, story)
                ]

    def pin_kept(pin: Pin) -> bool:
        found = Ref(pin.kind, pin.record_id, "")
        if viewing.ref_held(view, found, viewer):
            return True
        return not pin.secret and not pin.hidden and viewing.ref_known(view, found)

    view.pins = [pin for pin in view.pins if pin_kept(pin)]
    # A season's line of a record the reader may not read, and a season
    # only of such lines; asked here, while those records can be found.
    view.season_records = viewing.season_records(view, viewer)
    for record in view.season_records:
        record.lines = viewing.record_lines(view, record, viewer)


def _hide_threat_futures(view: Saga, held: set[int]) -> None:
    """A story as the players learn of it: the stages that have come or
    been marked, never its lead, whom it concerns, its clock, what is
    still to come or the Secrets a stage gives away, nor whether it moves
    on its own, is delayed or has begun: to the players each open story
    waits for them."""
    for neighbour in view.neighbours:
        if not stories.is_story(neighbour) or id(neighbour) in held:
            continue
        stages = stories.stages(neighbour)
        stages[:] = [s for s in stages if stories.shows_stage(view, neighbour, s)]
        details = neighbour.details
        details.pop("lead", None)
        if not stories.by_date(neighbour):
            # Its position up to the last stage shown, so what has come
            # still has, and no further.
            reached = [s.get("at") or 0 for s in stages]
            details["position"] = min(
                stories.position(neighbour), max(reached, default=0)
            )
        # Each stage shown has come; marked so, since what worked that
        # out goes.
        for stage in stages:
            if stories.has_come(view, neighbour, stage):
                stage[stories.REACHED] = True
            stage.pop(stories.GIVES_AWAY, None)
        for key in ("movement", "delay", stories.DORMANT, stories.CONCERNS):
            details.pop(key, None)


def _hide_secrets(view: Saga, held: set[int]) -> None:
    for kind in _WITH_SECRETS:
        for record in getattr(view, kind):
            if id(record) not in held:
                record.secrets = [
                    s for s in record.secrets if s.revealed_year is not None
                ]


def _hide_tables_and_targets(view: Saga, held: set[int]) -> None:
    """A place's Roll Tables are the storyguide's; so is a research
    target kept hidden until it is reached."""
    for neighbour in view.neighbours:
        if "tables" in neighbour.details and id(neighbour) not in held:
            place_tables(neighbour).clear()
    for character in view.characters:
        if id(character) in held:
            continue
        for goal in character.breakthroughs:
            if goal.hidden_target and not goal.reached:
                goal.target = 0


def _hide_unknown(view: Saga, viewer: viewing.Viewer) -> None:
    """The records the reader doesn't know of, gone; but a record a Show
    made a Handout of, which the reader reads (_hide_handouts has left
    only those), stays, for the Handout to be drawn from."""
    shown = handout_access.shown(viewer, view)

    def kept(record: object) -> bool:
        return handout_access.in_view(viewer, record, view, shown)

    view.characters = [c for c in view.characters if kept(c)]
    view.covenants = [c for c in view.covenants if kept(c)]
    view.neighbours = [n for n in view.neighbours if kept(n)]
    view.creatures = [c for c in view.creatures if kept(c)]
