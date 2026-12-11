"""A story in detail: a neighbour record of the kind "story" (ADR 0037),
of a kind (a Tale, a Threat or an Opportunity, story_kinds.KINDS) with
an optional lead (its Antagonist, who it is Offered by, or Who) and an
ordered list of stages, each with when it comes, the clues that warn of
it, and what follows each of its outcomes in its kind's words (a
Threat's if ignored, stopped or turned; an Opportunity's if missed or
taken; a Tale's if it happens or is resolved otherwise). Threats keep
the stages of the core rules and Dies Irae.

A story waits for the troupe (its stages come only as the storyguide
marks them), or moves on its own: by dates (each stage has its season
and year), or along a track or an omen count (each stage comes at a
number, and the storyguide moves the story's position). A stage kept
from coming (a threat stopped or turned, an opportunity taken) no longer
comes; one marked as come (happened, missed) has come whatever the date.

A story moving by dates can be delayed (or hastened) by a number of
seasons held on the story, which moves every stage still to come
without editing each one: the dates typed stay as they are. One moving
along a track can be tied to a place's trigger (place_events), whose
answer each time it comes moves the story on or leaves it.

Either way its clock shows how far it has come: a segment for each
stage of a dated story, filled as each comes, or one for each step of
a track up to its last stage, filled to its position.

A story can be dormant: one the storyguide hasn't begun (one left
unticked when its pack was imported). It has reached no stage, nothing
of it comes due, and Begin This Story starts it, its first stage due
next season at the soonest.

A story is open until it is told: Resolve (story_chapters) asks how it
ended and marks it Told, and a told story waits and moves no more.

Kept in Neighbour.details: "story_kind", "movement", "lead",
"position", "delay" (seasons), "dormant", "told" ({"year", "season"}),
"concerns", "covenant" (see CONCERNS), "diary" (as a place's) and
"stages" (each {"title", "year", "season", "at", "clues", its kind's
words, "outcome"}).

Pattern: State, Open or Told held on the one record."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal, Required, TypedDict, TypeIs, cast

from . import diaries, references, revealing, tied_lines, viewing, world
from .catalog_filters import KIND as KIND_FACET
from .commands import (
    Choice,
    Choose,
    Confirm,
    Form,
    Picked,
    PickerKind,
    SectionOps,
    notes,
)
from .form_spec import DialogField, ListEditor, pairs
from .grids import Grid
from .markup import escape
from .models import (
    CHAPTER,
    SEASONS,
    Covenant,
    CovenantDiaryEntry,
    Link,
    Neighbour,
    Saga,
    Season,
    Secret,
    details_list,
    season_or,
    season_order,
)
from .models.common import is_one_of
from .models.world import LINK_KINDS, LinkKind
from .neighbour_lists import KindList, KindTab, list_ops
from .record_links import LEADS
from .references import Fact
from .rules import sites
from .sections import STAGES_SECTION
from .story_kinds import (
    ALONG_A_TRACK,
    BY_DATES,
    BY_OMENS,
    CAME,
    DORMANT_STATE,
    KINDS,
    MOVEMENTS,
    MOVING,
    STORY,
    TOLD_STATE,
    WAITING,
    WAITS,
    StoryKind,
    counterparts,
    kind_named,
)

#: The mark of a story not yet begun.
DORMANT = "dormant"

#: When a story was told (Told), kept on the story once it is.
TOLD = "told"

#: A stage's mark that it has come, set only on a seat's copy
#: (seat_view), which holds no movement to work it out from.
REACHED = "reached"

#: Who the story is about (each "covenants:<id>", "characters:<id>",
#: "laboratories:<id>" or "region"), as its Story Event line said before
#: stories were records, or its maker says; the covenant whose Diary
#: started it ("covenant"), whose chapter carries who went.
CONCERNS = "concerns"
HOME = "covenant"

#: Its lead: "kind:id" of a record (record_links.LEADS), as a
#: neighbour's ruler is a record's id, or a name typed for one the saga
#: has no record of; deleting the record leaves its name (record_links).
LEAD = "lead"

#: A stage still to come; its kind's outcomes say what became of it.
PENDING = "Pending"

#: The Secrets a stage Gives away, by id (Secret.id): Secrets of the
#: records its story Involves, each tied to the story (Part of) as it is
#: picked; recording the stage's outcome offers to Reveal them.
GIVES_AWAY = "gives_away"
GIVES_AWAY_LABEL = "Gives away"
#: The stage form's tick to Reveal one given away, by the Secret's id;
#: read on Save and never kept on the stage.
REVEAL = "reveal_"


@dataclass(frozen=True)
class Reached:
    """The stage a story has reached (None before its first) and the
    next one still to come (None after its last)."""

    current: Stage | None
    next: Stage | None


# -- the record --


def is_story(record: object) -> TypeIs[Neighbour]:
    return isinstance(record, Neighbour) and record.kind == STORY


def kind(neighbour: Neighbour) -> StoryKind:
    """The story's kind: a Tale unless it says otherwise."""
    return kind_named(neighbour.details.get("story_kind"))


def movement(neighbour: Neighbour) -> str:
    """How its stages come: waiting for the troupe unless it says
    otherwise."""
    found = neighbour.details.get("movement")
    return found if found in MOVEMENTS else WAITS


def by_date(neighbour: Neighbour) -> bool:
    return movement(neighbour) == BY_DATES


def moves_on_its_own(neighbour: Neighbour) -> bool:
    """Whether its stages come by themselves (by dates, along a track or
    by an omen count) rather than waiting for the troupe."""
    return movement(neighbour) != WAITS


def lead_value(neighbour: Neighbour) -> str:
    """Its lead as kept: "kind:id" of a record, or a name typed; "" for
    none."""
    found = neighbour.details.get(LEAD)
    return found.strip() if isinstance(found, str) else ""


def _lead_ref(record: Any) -> str:
    """How a lead naming `record` is kept: "kind:id"."""
    return f"{references.KINDS[type(record)]}:{record.id}"


def _named(saga: Saga, value: str) -> Any | None:
    """The record a lead's `value` names ("kind:id"); None for a name
    typed or a record gone."""
    kind_word, _, record_id = value.partition(":")
    return references.find(saga, kind_word, record_id) if kind_word in LEADS else None


def _lead_text(saga: Saga, value: str) -> str:
    """A lead's `value` as shown: the record's name, else the value as
    kept (a name typed; a deleted record's name is kept in its place)."""
    found = _named(saga, value)
    return str(found.name) if found is not None else value


def lead_record(saga: Saga, neighbour: Neighbour) -> Any | None:
    """The record its lead names (a character, covenant, laboratory,
    familiar, neighbour or creature); None for a name typed."""
    found = _named(saga, lead_value(neighbour))
    return found if found is not neighbour else None


def lead(saga: Saga, neighbour: Neighbour) -> str:
    """Its lead (Antagonist, Offered by, Who) as a page shows it: the
    record's name, or the name typed; "" for none."""
    return _lead_text(saga, lead_value(neighbour))


def lead_fact(saga: Saga, neighbour: Neighbour) -> Fact:
    """Its lead under its kind's label, linked to its record when it has
    one."""
    return Fact(
        kind(neighbour).lead,
        lead(saga, neighbour),
        references.refs(lead_record(saga, neighbour)),
    )


def involve(story: Neighbour, link_kind: LinkKind, record_id: str) -> None:
    """The story Involves the record (`link_kind`, a models.LINK_KINDS
    word, and its id): a Link added unless one to that record is there
    already (a place's as "places" or "neighbours")."""
    target = references.page_kind(link_kind)
    if not any(
        references.page_kind(link.kind) == target and link.target_id == record_id
        for link in story.links
    ):
        story.links.append(Link(link_kind, record_id))


def involve_record(story: Neighbour, record: Any) -> None:
    """The story Involves `record`, linked as its kind (a place as
    "places")."""
    involve(story, _link_kind(record), record.id)


def _link_kind(record: Any) -> LinkKind:
    """The kind a Link to `record` has: a place is "places"."""
    if isinstance(record, Neighbour) and sites.is_place(record):
        return "places"
    kind = references.KINDS[type(record)]
    if not is_one_of(kind, LINK_KINDS):
        raise ValueError(f"A story can't involve {kind}.")
    return kind


def link_typed_lead(saga: Saga, story: Neighbour) -> None:
    """A lead typed as the name of exactly one record it could name (not
    a story) becomes that record, and the story Involves it; a name no
    record has, or more than one has, stays as typed."""
    value = lead_value(story)
    if not value or _named(saga, value) is not None:
        return
    named = [
        record
        for kind_word in LEADS
        for record in getattr(saga, kind_word)
        if record.name.strip() == value and not is_story(record)
    ]
    if len(named) != 1:
        return
    [record] = named
    lead_by(story, record)


def lead_by(story: Neighbour, record: Any) -> None:
    """The story's lead is `record`, which it Involves."""
    story.details[LEAD] = _lead_ref(record)
    involve_record(story, record)


def is_dormant(record: object) -> bool:
    """A story not yet begun."""
    return is_story(record) and bool(record.details.get(DORMANT))


class Told(TypedDict):
    """When a story was told (resolved): kept on the story."""

    year: int
    season: Season | Literal[""]


def told(record: object) -> Told | None:
    """When the story was told; None while it is open."""
    if not is_story(record):
        return None
    found = record.details.get(TOLD)
    if not isinstance(found, dict):
        return None
    year, season = found.get("year"), found.get("season")
    if not isinstance(year, int) or not isinstance(season, str):
        return None
    return Told(year=year, season=season_or(season, ""))


def is_told(record: object) -> bool:
    """A story told (resolved): it no longer waits or moves."""
    return told(record) is not None


def is_under_way(record: object) -> bool:
    """A story begun and not yet told: the only kind that moves, comes
    due or is taken up."""
    return is_story(record) and not (is_dormant(record) or is_told(record))


def tell(neighbour: Neighbour, year: int, season: Season) -> None:
    """Mark the story told in `season` of `year`."""
    neighbour.details[TOLD] = Told(year=year, season=season)


def state(neighbour: Neighbour) -> str:
    """ "Waiting", "Moving", "Dormant" or "Told": how it stands, for the
    Stories chapter's list. The players never see what is still to come,
    so to them each open story waits."""
    if is_told(neighbour):
        return TOLD_STATE
    if not viewing.storyguide_reads(neighbour):
        return WAITING
    if is_dormant(neighbour):
        return DORMANT_STATE
    return MOVING if moves_on_its_own(neighbour) else WAITING


def counts(saga: Saga) -> tuple[int, int]:
    """How many of the saga's untold stories are under way, and how many
    dormant: of those whoever is looking reads whole, as only their
    storyguide knows whether a story has begun."""
    found = [
        n
        for n in saga.neighbours
        if is_story(n) and not is_told(n) and viewing.storyguide_reads(n)
    ]
    dormant = sum(1 for n in found if is_dormant(n))
    return len(found) - dormant, dormant


def stories_text(saga: Saga) -> str:
    """ "3 under way, 2 dormant": the Tribunal sheet's Stories."""
    active, dormant = counts(saga)
    return f"{active} under way, {dormant} dormant"


def begin(saga: Saga, neighbour: Neighbour) -> None:
    """Begin a dormant story: dated stages move later together, so the
    first still to come is due next season at the soonest; a track or
    omen count starts where it stands, and a waiting story waits on."""
    neighbour.details.pop(DORMANT, None)
    if not by_date(neighbour):
        return
    pending = [
        when
        for s in stages(neighbour)
        if outcome_of(s) == PENDING and (when := stage_when(neighbour, s)) is not None
    ]
    if not pending:
        return
    shift = max(0, _now(saga) + 1 - min(pending))
    if not shift:
        return
    for stage in stages(neighbour):
        when = stage_order(stage)
        if when is None:
            continue
        year, index = divmod(when + shift, len(SEASONS))
        if stage.get("season") in SEASONS:
            stage["year"], stage["season"] = year, SEASONS[index]
        else:
            # A stage dated by its year alone comes at the year's start.
            stage["year"] = year + (1 if index else 0)


def begin_command(saga: Saga, neighbour: Neighbour) -> Confirm:
    """More's Begin This Story on a dormant story."""

    def apply() -> list[str]:
        begin(saga, neighbour)
        upcoming = reached(saga, neighbour).next
        line = f"{neighbour.name} has begun."
        if upcoming is not None and (when := when_text(neighbour, upcoming)):
            line = f"{neighbour.name} has begun: {upcoming['title']} comes {when}."
        return notes(escape(line))

    return Confirm(
        f"Begin {escape(neighbour.name)}? Its stages start to come: a dated "
        "first stage already past moves to next season, and the rest move "
        "with it.",
        apply,
        yes_label="Begin",
        title="Begin This Story",
    )


DELAY_TITLE = "Delay or Hasten"


def delay_form(saga: Saga, neighbour: Neighbour) -> Form:
    """More's Delay or Hasten on a story moving on its own: something the
    troupe did (or failed to do) pushes it later or brings it sooner. A
    dated story's stages still to come move by the seasons given; a
    track's position moves back or on by the steps given. The reason
    goes into the story's Diary."""
    dated = by_date(neighbour)
    unit = "Seasons" if dated else "Steps"

    def fields() -> list[DialogField]:
        return [
            DialogField(
                "_now",
                "",
                "info",
                f"Delayed {delay_text(delay(neighbour))} so far."
                if dated and delay(neighbour)
                else f"At {position(neighbour)} on its track."
                if not dated
                else "Not delayed so far.",
            ),
            DialogField(
                "by",
                f"{unit} later" if dated else f"{unit} back",
                "int",
                1,
                required=True,
                hint="Every stage still to come moves this many seasons later "
                "(below 0: sooner)."
                if dated
                else "The story moves back this many steps (below 0: on).",
            ),
            DialogField(
                "reason",
                "Why",
                "text",
                "",
                required=True,
                placeholder="e.g. the bridge was burned",
            ),
        ]

    def problem(values: dict[str, Any]) -> str | None:
        if not values.get("by"):
            return f"Say how many {unit.lower()} it moves."
        if not dated and position(neighbour) - (values.get("by") or 0) < 0:
            return "Its position can't go below 0."
        return None

    def apply(values: dict[str, Any]) -> list[str]:
        line = move(saga, neighbour, int(values["by"]), values["reason"].strip())
        return notes(escape(line))

    return Form(
        DELAY_TITLE,
        fields,
        apply,
        validate=problem,
        save_label="Apply",
        help_id="threat-delay",
    )


def move(saga: Saga, neighbour: Neighbour, by: int, reason: str) -> str:
    """Push a story later by `by` (seasons on its dates, or steps back on
    its track; below 0 sooner, or on), with a line in its Diary saying
    why. Returns the line."""
    if by_date(neighbour):
        neighbour.details["delay"] = delay(neighbour) + by
        count = abs(by)
        what = f"{'Delayed' if by > 0 else 'Hastened'} {count} season" + (
            "" if count == 1 else "s"
        )
    else:
        before = position(neighbour)
        neighbour.details["position"] = before - by
        what = f"Moved {'back' if by > 0 else 'on'} from {before} to {before - by}"
    text = f"{what}: {reason}" if reason else what
    diaries.write(
        saga.current_year,
        saga.current_season,
        neighbour.name,
        text,
        neighbours=[neighbour],
    )
    return f"{neighbour.name}: {text}."


def position(neighbour: Neighbour) -> int:
    return int(neighbour.details.get("position") or 0)


def delay(neighbour: Neighbour) -> int:
    """The seasons a dated story's stages still to come are pushed later
    (below 0: brought sooner)."""
    return int(neighbour.details.get("delay") or 0)


def tied(neighbour: Neighbour) -> bool:
    """Whether a place's trigger can move the story: one not told, moving
    along a track or an omen count."""
    return (
        is_story(neighbour)
        and not is_told(neighbour)
        and moves_on_its_own(neighbour)
        and not by_date(neighbour)
    )


class Stage(TypedDict, total=False):
    """A stage of a story: its title, the clues it leaves, what follows
    each of its outcomes in its kind's words, how it came out, and when
    it comes (a date, or the story's position it is reached at), and the
    Secrets it Gives away (GIVES_AWAY). `chapter` is the form's word on
    what the troupe did, written as a chapter and never kept on the
    stage, as the reveal ticks (REVEAL) aren't. `reached` marks one that
    has come, on a seat's copy only (REACHED)."""

    title: Required[str]
    clues: str
    ignored: str
    stopped: str
    turned: str
    missed: str
    taken: str
    happened: str
    otherwise: str
    outcome: str
    year: int | None
    season: Season | Literal[""]
    at: int | None
    chapter: str
    reached: bool
    gives_away: list[str]


def stages(neighbour: Neighbour) -> list[Stage]:
    return cast(list[Stage], details_list(neighbour, "stages"))


def outcome_of(stage: Mapping[str, object]) -> str:
    """What became of a stage (or the stage form's values): PENDING
    while it is still to come."""
    return str(stage.get("outcome") or PENDING)


# -- worked out --


def stage_order(stage: Stage) -> int | None:
    """A dated stage's season, as a number that sorts by date."""
    year = stage.get("year")
    if year is None:
        return None
    return season_order(season=stage.get("season"), year=year)


def stage_when(neighbour: Neighbour, stage: Stage) -> int | None:
    """When a dated stage comes, its story's delay counted: a stage
    still to come moves with the delay, one already settled stays."""
    when = stage_order(stage)
    if when is None or outcome_of(stage) != PENDING:
        return when
    return when + delay(neighbour)


def comes(neighbour: Neighbour, stage: Stage) -> int | None:
    """The season a dated stage comes, as a number that sorts by date:
    stage_when, with a stage given only a year coming in its Winter
    unless the delay has moved it."""
    when = stage_when(neighbour, stage)
    if when is None or delay(neighbour):
        return when
    season = stage.get("season") or SEASONS[-1]
    return season_order(season=season, year=when // len(SEASONS))


def _now(saga: Saga) -> int:
    return season_order(season=saga.current_season, year=saga.current_year)


def has_come(saga: Saga, neighbour: Neighbour, stage: Stage) -> bool:
    """Whether `stage` has come: marked as come (happened, missed), or
    (still pending, on a story moving on its own) its date or its place
    on the track reached."""
    outcome = outcome_of(stage)
    if outcome != PENDING:
        return outcome in CAME
    if stage.get(REACHED):
        return True
    if not is_under_way(neighbour) or not moves_on_its_own(neighbour):
        return False
    if by_date(neighbour):
        when = stage_when(neighbour, stage)
        return when is not None and when <= _now(saga)
    at = stage.get("at")
    return at is not None and at <= position(neighbour)


def reached(saga: Saga, neighbour: Neighbour) -> Reached:
    """The last stage that has come, and the first still to come; none
    of either while it is dormant."""
    if is_dormant(neighbour):
        return Reached(None, None)
    current = None
    upcoming = None
    for stage in stages(neighbour):
        if has_come(saga, neighbour, stage):
            current = stage
        elif upcoming is None and outcome_of(stage) == PENDING:
            upcoming = stage
    return Reached(current, upcoming)


def when_text(neighbour: Neighbour, stage: Stage) -> str:
    """ "Winter 1220", or "at 3" on a track; "" when not set, for a story
    waiting for the troupe, and for the players, who never learn how a
    story moves."""
    if not moves_on_its_own(neighbour) or not viewing.storyguide_reads(neighbour):
        return ""
    if by_date(neighbour):
        year = stage.get("year")
        if year is None:
            return ""
        when = stage_when(neighbour, stage)
        if when is not None and when != stage_order(stage):
            year, index = divmod(when, len(SEASONS))
            return f"{SEASONS[index]} {year}"
        season = stage.get("season")
        return f"{season} {year}" if season else str(year)
    at = stage.get("at")
    return "" if at is None else f"at {at}"


def due(saga: Saga, neighbour: Neighbour) -> tuple[int, str] | None:
    """The next dated stage's date (sortable) and "Title, Winter 1220",
    for the Stories chapter's Story due; None if no dated stage is to come, and
    for a story not under way (dormant or told), and for the players, who
    never see what is still to come."""
    if not is_under_way(neighbour) or not viewing.storyguide_reads(neighbour):
        return None
    upcoming = reached(saga, neighbour).next
    if upcoming is None or not by_date(neighbour):
        return None
    when = stage_when(neighbour, upcoming)
    if when is None:
        return None
    return when, f"{neighbour.name}, {when_text(neighbour, upcoming)}"


def next_text(saga: Saga, neighbour: Neighbour) -> str:
    """Its next stage and when it comes, "The ford floods, Winter 1220",
    the title alone for a story waiting for the troupe; "" with none to
    come, and for the players."""
    if not viewing.storyguide_reads(neighbour):
        return ""
    upcoming = reached(saga, neighbour).next
    if upcoming is None:
        return ""
    return f"{upcoming['title']}, {when_text(neighbour, upcoming)}".rstrip(", ")


def facts(saga: Saga, neighbour: Neighbour) -> list[Fact]:
    at = reached(saga, neighbour)
    own = kind(neighbour)
    if not viewing.storyguide_reads(neighbour):
        # The players learn of a story's stages as they come, never of
        # its clock or what is still to come (viewing.py).
        return [
            Fact("Kind", own.name),
            Fact(
                "Stage reached",
                "none yet" if at.current is None else at.current["title"],
            ),
        ]
    found = [
        Fact("Kind", own.name),
        lead_fact(saga, neighbour),
        Fact("Movement", movement(neighbour).lower()),
    ]
    if is_dormant(neighbour):
        return [*found, Fact("Dormant", "not begun: Begin This Story starts it")]
    if moves_on_its_own(neighbour) and not by_date(neighbour):
        found.append(Fact("Position", str(position(neighbour))))
    elif by_date(neighbour) and delay(neighbour):
        found.append(Fact("Delayed", delay_text(delay(neighbour))))
    if words := clock_text(saga, neighbour):
        found.append(Fact("Clock", words))
    found += [
        Fact(
            "Stage reached",
            "none yet" if at.current is None else at.current["title"],
        ),
        Fact("Next", next_text(saga, neighbour) or "none to come"),
    ]
    return found


def delay_text(seasons: int) -> str:
    """ "2 seasons later", "1 season sooner"."""
    count = abs(seasons)
    return f"{count} season{'' if count == 1 else 's'} " + (
        "later" if seasons > 0 else "sooner"
    )


#: A clock's segments, filled and empty.
FILLED, EMPTY = "■", "□"


def clock(saga: Saga, neighbour: Neighbour) -> tuple[int, int] | None:
    """How far the story has come, as (filled, segments): a dated
    story's stages come, or a track's position up to its last stage.
    None while it is dormant, waits for the troupe or has nothing to
    count, and for the players, who never see a story's clock
    (viewing.py)."""
    if (
        is_dormant(neighbour)
        or not moves_on_its_own(neighbour)
        or not viewing.storyguide_reads(neighbour)
    ):
        return None
    every = stages(neighbour)
    if by_date(neighbour):
        total = len(every)
        filled = sum(1 for s in every if has_come(saga, neighbour, s))
    else:
        total = max((s.get("at") or 0 for s in every), default=0)
        filled = min(max(position(neighbour), 0), total)
    if total <= 0:
        return None
    return filled, total


def clock_squares(saga: Saga, neighbour: Neighbour) -> str:
    """ "■■□□", the clock alone, for a line with little room
    (Ahead); "" with no clock."""
    found = clock(saga, neighbour)
    if found is None:
        return ""
    filled, total = found
    return FILLED * filled + EMPTY * (total - filled)


def clock_text(saga: Saga, neighbour: Neighbour) -> str:
    """ "■■□□ 2 of 4"; "" with no clock."""
    found = clock(saga, neighbour)
    if found is None:
        return ""
    filled, total = found
    return f"{FILLED * filled}{EMPTY * (total - filled)} {filled} of {total}"


# -- the form --


#: The Lead chooser's entry that types a name instead.
TYPE_A_NAME = "\0name"


def involved(saga: Saga, neighbour: Neighbour) -> list[Any]:
    """The records the story Involves (its Links) that a page can open,
    each once, as linked."""
    found: list[Any] = []
    for link in neighbour.links:
        record = references.find(saga, references.page_kind(link.kind), link.target_id)
        if record is not None and record is not neighbour and record not in found:
            found.append(record)
    return found


def choose_lead(saga: Saga, neighbour: Neighbour | None, current: Any) -> Choose:
    """Lead's chooser: a record the story Involves, or a name typed for
    one it doesn't (or the saga has no record of)."""

    def choices() -> list[Choice]:
        found = [
            Choice(
                "Type a name...",
                TYPE_A_NAME,
                "A lead the story doesn't Involve: their name only.",
                action=True,
            )
        ]
        for record in involved(saga, neighbour) if neighbour is not None else []:
            found.append(
                Choice(
                    escape(record.name),
                    _lead_ref(record),
                    escape(references.kind_word(record)),
                    facets=((KIND_FACET, references.kind_word(record)),),
                )
            )
        return found

    def apply(value: Any) -> Any:
        if value != TYPE_A_NAME:
            return Picked(value)
        typed = "" if _named(saga, str(current or "")) is not None else current
        return Form(
            "Lead",
            lambda: [
                DialogField(
                    "name",
                    "Name",
                    "text",
                    typed or "",
                    required=True,
                    placeholder="e.g. The Huntsman",
                )
            ],
            lambda values: Picked((values.get("name") or "").strip()),
        )

    return Choose(
        "Lead",
        choices,
        apply,
        help_id="tab-nb-story",
        kind=PickerKind.RECORD,
        picker="story_lead",
    )


def fields(saga: Saga, neighbour: Neighbour | None) -> list[DialogField]:
    """What New Story and Edit Story keep in the story's details: its
    kind, movement, lead, and where it stands on its track or how far
    its dates are delayed."""
    d = neighbour.details if neighbour is not None else {}
    leads = ", ".join(f"{k.lead} ({k.name.lower()})" for k in KINDS.values())
    return [
        DialogField(
            "story_kind",
            "Kind",
            "select",
            kind_named(d.get("story_kind")).name,
            options=pairs(tuple(KINDS)),
            required=True,
            hint="; ".join(f"{k.name}: {k.blurb}" for k in KINDS.values()) + ".",
        ),
        DialogField(
            "movement",
            "Movement",
            "select",
            movement(neighbour) if neighbour is not None else WAITS,
            options=pairs(MOVEMENTS),
            required=True,
            hint="It waits until you mark its stages, or each stage comes "
            "on its date, or at a number on a track or an omen count.",
        ),
        DialogField(
            LEAD,
            "Lead",
            "picker",
            (lead_value(neighbour) if neighbour is not None else "") or None,
            allow_blank=True,
            placeholder="(none)",
            hint=f"Optional, as its kind calls it: {leads}. A record the story "
            "Involves, or a name.",
            choose=lambda current: choose_lead(saga, neighbour, current),
            display=lambda value: _lead_text(saga, str(value or "")),
        ),
        DialogField(
            "position",
            "Position on its track",
            "int",
            d.get("position", 0),
            hint="Where it stands now on its track or omen count.",
            show_if=lambda v: v.get("movement") in (ALONG_A_TRACK, BY_OMENS),
        ),
        DialogField(
            "delay",
            "Delayed by (seasons)",
            "int",
            d.get("delay", 0),
            hint="How many seasons later every stage still to come arrives "
            "(below 0: sooner). The dates entered stay as they are.",
            show_if=lambda v: v.get("movement") == BY_DATES,
        ),
    ]


def problem(values: dict[str, Any]) -> str | None:
    if (values.get("position") or 0) < 0:
        return "Its position can't be below 0."
    return None


# -- the stages --


def shows_stage(saga: Saga, neighbour: Neighbour, stage: Stage) -> bool:
    """Whether whoever is looking may read `stage`: the storyguide any; the
    players one once it has come or been marked (viewing.py)."""
    return viewing.storyguide_reads(neighbour) or (
        outcome_of(stage) != PENDING or has_come(saga, neighbour, stage)
    )


def stages_title(saga: Saga, neighbour: Neighbour) -> str:
    shown = [s for s in stages(neighbour) if shows_stage(saga, neighbour, s)]
    return f"Stages ({len(shown)})"


def state_text(saga: Saga, neighbour: Neighbour, stage: Stage) -> str:
    """What became of `stage`: its outcome, or for one still pending
    whether it has been reached."""
    outcome = outcome_of(stage)
    if outcome != PENDING:
        return outcome
    return "Reached" if has_come(saga, neighbour, stage) else "To come"


def stages_grid(saga: Saga, neighbour: Neighbour) -> Grid:
    """Each stage in order: when it comes, what became of it, and what
    follows if it comes of itself, in its kind's words. The stage
    reached is marked."""
    at = reached(saga, neighbour)
    key, label = kind(neighbour).words[0]
    rows = []
    indices: list[int | None] = []
    styles: dict[tuple[int, int], str] = {}
    for index, stage in enumerate(stages(neighbour)):
        if not shows_stage(saga, neighbour, stage):
            continue
        indices.append(index)
        index = len(rows)
        if stage is at.current:
            styles[(index, 0)] = "b"
            styles[(index, 2)] = "$text-warning"
        rows.append(
            [
                stage["title"],
                when_text(neighbour, stage),
                state_text(saga, neighbour, stage),
                str(stage.get(key) or ""),
            ]
        )
    return Grid(
        ["Stage", "When", "Now", label],
        rows,
        indices,
        "No stages yet: add each step the story takes, in order.",
        styles,
        caps=[24, 12, 9, 0],
        stretch=3,
    )


def _words(neighbour: Neighbour, stage: Stage | None) -> list[tuple[str, str]]:
    """What follows each outcome, by key: its kind's words, then any of
    another kind's the stage still holds (kept when its kind changed,
    such as a Threat's "If turned" on a Tale), while filled."""
    found = list(kind(neighbour).words)
    if stage is None:
        return found
    for other in KINDS.values():
        for key, label in other.words:
            if str(stage.get(key) or "").strip() and all(
                key != k for k, _label in found
            ):
                found.append((key, label))
    return found


def rekind(neighbour: Neighbour, name: str) -> None:
    """Make the story of the kind called `name`, its stages' words kept
    by role: what follows if it came by itself (ignored, happened,
    missed), and if the troupe acted (stopped, otherwise, taken). Words
    with no counterpart (a Threat's turned) stay where they are."""
    new = kind_named(name)
    moves = counterparts(kind(neighbour), new)
    for stage in stages(neighbour):
        for was, now in moves.items():
            if was != now and stage.get(was) and not stage.get(now):
                stage[now] = stage.pop(was)
    neighbour.details["story_kind"] = new.name


def stage_words(
    neighbour: Neighbour, stage: Stage | None = None
) -> tuple[tuple[str, str], ...]:
    """A stage's words, by key, as the inspector titles them: its clues,
    then what follows each outcome in its kind's words (and another
    kind's it still holds)."""
    return (("clues", "Clues"), *_words(neighbour, stage))


def stage_text(saga: Saga, neighbour: Neighbour, index: int) -> str:
    """The stage at `index` in full, for the desktop's inspector: when it
    comes and what became of it, then its clues and what follows each
    outcome, each it has; "" for no such stage."""
    every = stages(neighbour)
    if not 0 <= index < len(every):
        return ""
    stage = every[index]
    lines = []
    if moves_on_its_own(neighbour):
        lines.append(
            f"[$label]When:[/] {escape(when_text(neighbour, stage) or 'not set')}"
        )
    lines.append(f"[$label]Now:[/] {escape(state_text(saga, neighbour, stage))}")
    lines += [
        f"[$label]{title}:[/] {escape(words)}"
        for key, title in stage_words(neighbour, stage)
        if (words := str(stage.get(key) or "").strip())
    ]
    if given := held_given(saga, neighbour, stage, viewing.current()):
        named = ", ".join(revealing.secret_name(r, s) for r, s in given)
        lines.append(f"[$label]{GIVES_AWAY_LABEL}:[/] {escape(named)}")
    return "\n".join(lines)


def outcomes(neighbour: Neighbour, current: str = "") -> tuple[str, ...]:
    """What can become of one of its stages: still to come, or its kind's
    outcomes; and `current` too, kept from before its kind changed."""
    found = (PENDING, *(o for o, _key in kind(neighbour).outcomes))
    return found if not current or current in found else (*found, current)


def given_away(stage: Stage) -> list[str]:
    """The ids of the Secrets `stage` gives away, as saved."""
    found = stage.get(GIVES_AWAY)
    if not isinstance(found, list):
        return []
    return [i for i in cast(list[object], found) if isinstance(i, str) and i]


def givable(
    saga: Saga, story: Neighbour, viewer: viewing.Viewer
) -> list[tuple[Any, Secret]]:
    """The Secrets `viewer` may have a stage of `story` give away, each
    with its record: those of the records the story Involves that
    `viewer` runs as storyguide (another storyguide's are never offered)."""
    return [
        (record, secret)
        for record in involved(saga, story)
        if viewing.holds(viewer, record, saga)
        for secret in getattr(record, "secrets", ())
    ]


def secret_given(
    saga: Saga, story: Neighbour, secret_id: str
) -> tuple[Any, Secret] | None:
    """The Secret a stage of `story` gives away, with the record keeping
    it: one Part of the story first (an older save's Secrets are named
    within their record, so two records could share an id), else any."""
    found = [
        (record, secret)
        for record in tied_lines.keepers(saga)
        for secret in record.secrets
        if secret.id == secret_id
    ]
    return next((f for f in found if story.id in f[1].part_of), next(iter(found), None))


def _gives_away_field(saga: Saga, story: Neighbour, stage: Stage | None) -> DialogField:
    viewer = viewing.current()
    # Those it gives away already stay pickable (and can be taken off)
    # though their record is no longer involved.
    held = held_given(saga, story, stage, viewer) if stage else []
    offered = {s.id: (r, s) for r, s in [*givable(saga, story, viewer), *held]}

    def name(secret_id: Any) -> str:
        found = offered.get(str(secret_id))
        return revealing.secret_name(*found) if found is not None else str(secret_id)

    def choose(_current: Any = None) -> Choose:
        return Choose(
            GIVES_AWAY_LABEL,
            lambda: [Choice(escape(name(i)), i) for i in offered],
            Picked,
            empty="No Secrets to give away: Involve a record and write its "
            "Secrets first.",
            kind=PickerKind.RECORD,
            picker="stage_gives_away",
        )

    chosen = [i for i in given_away(stage) if i in offered] if stage else []
    return DialogField(
        GIVES_AWAY,
        GIVES_AWAY_LABEL,
        "picker",
        chosen,
        display=lambda picked: "; ".join(name(c) for c in picked or []) or "(none)",
        items=ListEditor(name, choose, GIVES_AWAY_LABEL),
        hint="Secrets of the records this story Involves that this stage "
        "reveals: each becomes a tied line of the story.",
    )


def held_given(
    saga: Saga, story: Neighbour, stage: Stage, viewer: viewing.Viewer
) -> list[tuple[Any, Secret]]:
    """The Secrets `stage` gives away of records `viewer` runs as
    storyguide, each with its record; another storyguide's are left out."""
    found = (secret_given(saga, story, i) for i in given_away(stage))
    return [
        (record, secret)
        for record, secret in (f for f in found if f is not None)
        if viewing.holds(viewer, record, saga)
    ]


def to_reveal(
    saga: Saga, story: Neighbour, stage: Stage, viewer: viewing.Viewer
) -> list[tuple[Any, Secret]]:
    """What recording `stage`'s outcome offers to Reveal: the Secrets it
    gives away not revealed yet, of records `viewer` runs as storyguide."""
    return [
        (record, secret)
        for record, secret in held_given(saga, story, stage, viewer)
        if not secret.revealed
    ]


def _reveal_fields(
    saga: Saga, story: Neighbour, stage: Stage | None
) -> list[DialogField]:
    """The ticked list of what the stage gives away, shown once an outcome
    other than Pending is chosen for a stage still pending."""
    if stage is None or outcome_of(stage) != PENDING:
        return []
    return [
        DialogField(
            f"{REVEAL}{secret.id}",
            f"Reveal {revealing.secret_name(record, secret)}",
            "check",
            True,
            hint="Revealed on Save, with a line in the troupe's Diary.",
            show_if=lambda v: outcome_of(v) != PENDING,
        )
        for record, secret in to_reveal(saga, story, stage, viewing.current())
    ]


def stage_fields(
    saga: Saga, neighbour: Neighbour, stage: Stage | None
) -> list[DialogField]:
    s = stage or {}
    found = [
        DialogField("title", "Stage", "text", s.get("title", ""), required=True),
    ]
    if by_date(neighbour):
        found += [
            DialogField("year", "Year", "optint", s.get("year")),
            DialogField(
                "season",
                "Season",
                "select",
                s.get("season") or None,
                options=pairs(SEASONS),
                allow_blank=True,
                placeholder="(any)",
            ),
        ]
    elif moves_on_its_own(neighbour):
        found.append(
            DialogField(
                "at",
                "Comes at",
                "optint",
                s.get("at"),
                hint="The place on the track, or the omen count, it comes at.",
            )
        )
    found.append(DialogField("clues", "Clues", "text", s.get("clues", "")))
    found += [
        DialogField(key, label, "text", str(s.get(key) or ""))
        for key, label in _words(neighbour, stage)
    ]
    found.append(_gives_away_field(saga, neighbour, stage))
    outcome = outcome_of(s)
    found += [
        DialogField(
            "outcome",
            "What became of it",
            "select",
            outcome,
            options=pairs(outcomes(neighbour, outcome)),
            required=True,
            hint="Pending comes on its date (or waits for you); the others "
            "say it came or was kept from coming."
            if moves_on_its_own(neighbour)
            else "Pending waits for you; the others say it came or was kept "
            "from coming.",
        ),
        *_reveal_fields(saga, neighbour, stage),
        DialogField(
            "chapter",
            "What the troupe did",
            "area",
            "",
            hint="Optional: written in its Diary and the troupe's as a chapter "
            "of the tale.",
        ),
    ]
    return found


def consequence(neighbour: Neighbour, outcome: str) -> str | None:
    """The stage field saying what follows `outcome`: its kind's, or for
    an outcome kept from before its kind changed, its kind's field of the
    same role (rekind), else the field of the kind it came from."""
    own = kind(neighbour)
    if (key := own.consequence(outcome)) is not None:
        return key
    for other in KINDS.values():
        if (key := other.consequence(outcome)) is not None:
            return counterparts(other, own).get(key, key)
    return None


def _give_away(
    saga: Saga,
    story: Neighbour,
    stage: Stage,
    was: list[str],
    offered: dict[str, tuple[Any, Secret]],
) -> None:
    """After the stage form: its Gives away as picked, keeping those it
    held that the reader doesn't run (another storyguide's); each picked
    Secret is tied to the story, the one the form offered first."""
    viewer = viewing.current()
    picked = given_away(stage)
    kept = [
        i
        for i in was
        if (found := secret_given(saga, story, i)) is not None
        and not viewing.holds(viewer, found[0], saga)
    ]
    every = list(dict.fromkeys([*picked, *kept]))
    if every:
        stage[GIVES_AWAY] = every
    else:
        stage.pop(GIVES_AWAY, None)
    for secret_id in picked:
        found = offered.get(secret_id) or secret_given(saga, story, secret_id)
        if found is not None and story.id not in found[1].part_of:
            found[1].part_of.append(story.id)


def _reveal_ticked(saga: Saga, story: Neighbour, stage: Stage) -> None:
    """After the stage form: Reveal each Secret ticked in its reveal list
    that it still gives away (each its own record's Reveal, Diary line
    and all), once an outcome other than Pending is recorded; the ticks
    themselves are never kept."""
    keys = [k for k in stage if k.startswith(REVEAL)]
    ticked = {k.removeprefix(REVEAL) for k in keys if stage.get(k)}
    for key in keys:
        stage.pop(key, None)
    if outcome_of(stage) == PENDING:
        return
    for record, secret in to_reveal(saga, story, stage, viewing.current()):
        if secret.id in ticked:
            revealing.set_revealed(saga, record, secret, True)


def stage_ops(saga: Saga, neighbour: Neighbour) -> SectionOps:
    before = {id(s): outcome_of(s) for s in stages(neighbour)}
    given = {id(s): given_away(s) for s in stages(neighbour)}
    offered = {s.id: (r, s) for r, s in givable(saga, neighbour, viewing.current())}

    def after() -> None:
        for stage in stages(neighbour):
            _give_away(saga, neighbour, stage, given.get(id(stage), []), offered)
            _reveal_ticked(saga, neighbour, stage)
            words = (stage.pop("chapter", "") or "").strip()
            if words:
                write_chapter(
                    saga,
                    neighbour,
                    saga.current_year,
                    saga.current_season,
                    f"{stage['title']}: {words}",
                )
            outcome = outcome_of(stage)
            if outcome != PENDING and before.get(id(stage), PENDING) == PENDING:
                record_outcome(saga, neighbour, stage)

    return list_ops(
        saga,
        neighbour,
        "stages",
        "Stage",
        stage_fields,
        lambda s: s["title"],
        after=after,
    )


def record_outcome(saga: Saga, neighbour: Neighbour, stage: Stage) -> str:
    """What a stage marked as come (or kept from coming) does: its
    consequence, as the stage says it, written in the story's Diary and
    each troupe covenant's, so the troupe sees what follows. Returns it."""
    outcome = outcome_of(stage)
    key = consequence(neighbour, outcome)
    words = str(stage.get(key) or "").strip() if key else ""
    if not words:
        return ""
    text = f"{stage['title']} ({outcome.lower()}): {words}"
    diaries.write(
        saga.current_year,
        saga.current_season,
        neighbour.name,
        text,
        covenants=world.player_covenants(saga),
        neighbours=[neighbour],
    )
    return text


def home(saga: Saga, neighbour: Neighbour) -> Covenant | None:
    """The troupe covenant whose chapters carry who went: the one whose
    Diary started the story, else the first of the troupe's."""
    troupe = world.player_covenants(saga)
    wanted = neighbour.details.get(HOME)
    return next((c for c in troupe if c.id == wanted), None) or next(iter(troupe), None)


def write_chapter(
    saga: Saga,
    neighbour: Neighbour,
    year: int,
    season: Season,
    words: str,
    *,
    went: list[str] | None = None,
    days: int | None = None,
    session_id: str = "",
) -> CovenantDiaryEntry | None:
    """A chapter of the story's tale, what the troupe did: in its Diary,
    marked a chapter, and each troupe covenant's as a Chapter naming it.
    Who went, the days it took and the Session it was played at go on the
    home covenant's chapter alone (home), so its aftermath is asked once;
    that chapter is returned (None with no troupe covenant)."""
    details_list(neighbour, "diary").append(
        {"year": year, "season": season, "text": words, "chapter": True}
    )
    keeper = home(saga, neighbour)
    kept = None
    for covenant in world.player_covenants(saga):
        chapter = CovenantDiaryEntry(
            year,
            season,
            neighbour.name,
            words,
            category=CHAPTER,
            story_id=neighbour.id,
        )
        if covenant is keeper:
            chapter.cast = list(went or [])
            chapter.days = days
            chapter.session_id = session_id
            kept = chapter
        covenant.diary.append(chapter)
    return kept


TAB = KindTab(
    "Stages",
    "tab-nb-story",
    (KindList(STAGES_SECTION, stages_title, stages_grid, stage_ops, stage_text),),
)
