"""Who may read and change each field of everything the saga keeps.

Pattern: a declarative table, so what a seat may never see is one thing to
read and one thing to test. It fails closed: a kind or field with no entry
here is read and changed by nobody.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from typing import Never, cast

from ..records import (
    CHARACTERISTICS,
    AbilityXp,
    Activity,
    ArtXp,
    Aura,
    AuraChange,
    Book,
    BookWork,
    BoundCheck,
    CalendarEntry,
    Character,
    Chosen,
    Condition,
    Covenant,
    CreationSpend,
    DayRating,
    DaysHurt,
    DefaultPlans,
    GearItem,
    Goal,
    Grant,
    Kept,
    LabSeasons,
    MagicalAid,
    Medic,
    NewBook,
    PersonalityTrait,
    Place,
    PlanGain,
    PlanSubject,
    Record,
    Recurrence,
    Reputation,
    RuleChoice,
    SagaDate,
    SagaInfo,
    SagaSource,
    ScoresThen,
    ScoreThen,
    SeasonPlan,
    SeasonYear,
    Secret,
    SourceEntry,
    TaintedVisUsed,
    TakenEntry,
    TeachingRequest,
    TypedBook,
    TypedLabTotal,
    TypedTeacher,
    VisHunger,
    VisLot,
    VisPawns,
    Wound,
)
from .viewer import Standing, Viewer

_RANK: Mapping[Standing, int] = {"anyone": 0, "player": 1, "storyguide": 2}


def reaches(standing: Standing, needed: Standing | None) -> bool:
    return needed is not None and _RANK[standing] >= _RANK[needed]


@dataclass(frozen=True, slots=True)
class Field:
    #: The least a viewer must be to the record to read it, and to change it
    #: by an edit; None if nobody is told it, and if no edit may change it, only
    #: a Command of its own.
    read: Standing | None
    change: Standing | None = "storyguide"
    #: Whether it holds another record's id, by itself or as who a `Medic` is, or
    #: None. It is read as None by who can't read that record. One with several
    #: ids is read without those of the records they can't.
    link: bool = False
    #: Whether it names a kept Picture (or None), which only someone whose
    #: view already shows that Picture may choose.
    picture: bool = False
    #: Whether, for the record as the saga has it, an edit that alters this is
    #: refused to all but its storyguide, `change` notwithstanding. For what a
    #: Command of its own changes. The refusal says that the value differs from
    #: the one its sender was shown, never from what was withheld inside it, so
    #: only a field every reader reads may have one.
    closed: Callable[[Never], bool] | None = None
    #: The part of its value, for the record as the saga has it, that an edit
    #: by anyone but the record's storyguide may not alter, refused as an edit
    #: of a closed field is.
    fixed: Callable[[Never, Never], object] | None = None
    #: What it may be in a new record though it is closed: `closed` alone gives
    #: way, and every other rule here still holds. Where there are any, a new
    #: record from anyone but its storyguide must have one of them, and its
    #: default isn't one by itself. So its player must be let set it.
    starts: tuple[str, ...] = ()
    #: Another field of the same record that must hold something its viewer may
    #: read before they are told this one, which reads as its default until then.
    #: For what would say that the other holds something hidden. The record's own
    #: storyguide, whom nothing in it is hidden from, is told it whatever the
    #: other holds.
    told_with: str = ""

    def __post_init__(self) -> None:
        says_it_differs = self.closed or self.fixed
        if says_it_differs and (self.read != "anyone" or self.link or self.picture):
            raise ValueError("Only a field every reader reads may be closed.")
        if self.starts and self.change != "player":
            raise ValueError("Only a field its player sets may say how it starts.")

    # Each rule takes its own kind of record; the table pairs them by that kind.
    def is_closed(self, record: Kept) -> bool:
        closed = cast("Callable[[Kept], bool] | None", self.closed)
        return closed is not None and closed(record)

    def fixed_part(self, record: Kept, value: object) -> object:
        """What of `value` `fixed` holds still; None where nothing does."""
        fixed = cast("Callable[[Kept, object], object] | None", self.fixed)
        return None if fixed is None else fixed(record, value)


@dataclass(frozen=True, slots=True)
class Shape:
    fields: Mapping[str, Field]
    #: Whether someone who doesn't run the record may know this exists.
    shown: Callable[[Never], bool]
    #: The least a viewer must be to the record to be told of one not `shown`, for
    #: what is kept within a record.
    told_to: Standing = "storyguide"

    def shows(self, kept: Kept) -> bool:
        return cast("Callable[[Kept], bool]", self.shown)(kept)


Table = Mapping[type[Kept], Shape]


def _always(_: Kept) -> bool:
    return True


def _never(_: Kept) -> bool:
    return False


def _known(record: Record) -> bool:
    return record.known


def _known_or_played(character: Character) -> bool:
    return character.known or character.owner != ""


def _revealed(secret: Secret) -> bool:
    return secret.revealed is not None


def _shared(goal: Goal) -> bool:
    return goal.shared


def _known_aura(aura: Aura) -> bool:
    """One of 0 would say that it has a rating of its own for some day."""
    return aura.known and aura.rating > 0


def _in_play(character: Character) -> bool:
    return character.play_state == "In Play"


def _counted_spells(character: Character, held: tuple[TakenEntry, ...]) -> object:
    """In Creation all of them, since a Command takes each; In Play only what
    was given. Their order says nothing, and whether one is within their Magical
    Focus is theirs to say."""
    creating = character.play_state == "In Creation"
    return Counter(
        replace(entry, within_focus=False) for entry in held if creating or entry.grant
    )


def _counted_arts(_: Character, held: tuple[ArtXp, ...]) -> object:
    """All of them, since a Command spends experience In Creation and the end of
    a season gives it In Play. Their order says nothing."""
    return Counter(held)


def _counted_xp(_: Character, held: tuple[AbilityXp, ...]) -> object:
    """The Abilities and their experience, in any order, but not their
    specialties."""
    return Counter(replace(ability, specialty="") for ability in held)


def _open(*names: str) -> Shape:
    """These fields read by anyone who can read what holds them."""
    return Shape({name: Field("anyone") for name in names}, shown=_always)


FIELDS: Table = {
    SagaDate: _open("year", "month", "day", "night"),
    Recurrence: _open(
        "recurs",
        "year",
        "month",
        "day",
        "weekday",
        "which",
        "easter_offset",
        "first_year",
        "last_year",
    ),
    SagaInfo: Shape(
        {
            "name": Field("anyone"),
            "date": Field("anyone"),
            "storyguide": Field("anyone"),
            "description": Field("anyone"),
            "medallions": Field("anyone"),
            "who_rolls": Field("anyone"),
            "rule_choices": Field("anyone"),
            "unoffered_traditions": Field("anyone"),
            "aura_changes": Field("storyguide"),
            # It names nobody, and a character's own is read by whoever reads them.
            "default_plans": Field("anyone"),
        },
        shown=_always,
    ),
    AuraChange: _open("realm", "day_kind", "amount"),
    RuleChoice: _open("key", "on"),
    SagaSource: Shape(
        {
            "id": Field("anyone"),
            "prefix": Field("anyone"),
            "title": Field("anyone"),
            "abbreviation": Field("anyone"),
            "in_play": Field("anyone"),
            "entries": Field("anyone"),
            "deleted_ids": Field("storyguide"),
        },
        shown=_always,
    ),
    SourceEntry: Shape(
        {
            "id": Field("anyone"),
            "entry": Field("anyone"),
            "delivered": Field("storyguide"),
        },
        shown=_always,
    ),
    Secret: Shape(
        {
            "id": Field("anyone"),
            "title": Field("anyone"),
            "text": Field("anyone"),
            "revealed": Field("anyone"),
        },
        shown=_revealed,
    ),
    Covenant: Shape(
        {
            "id": Field("anyone"),
            "name": Field("anyone"),
            "known": Field("storyguide"),
            "storyguide_id": Field("storyguide"),
            "secrets": Field("anyone"),
            "place_id": Field("anyone", None, link=True),
        },
        shown=_known,
    ),
    Place: Shape(
        {
            "id": Field("anyone", None),
            "name": Field("anyone", None),
            "parent_id": Field("anyone", None, link=True),
            # A regio has an aura, so one seen with none has a hidden one.
            "relation": Field("anyone", None, told_with="auras"),
            "auras": Field("anyone", None),
            "mundane": Field("anyone", None),
            "known": Field("storyguide", None),
            "storyguide_id": Field("storyguide", None),
        },
        shown=_known,
    ),
    Aura: Shape(
        {
            "realm": Field("anyone", None),
            "rating": Field("anyone", None),
            "known": Field("storyguide", None),
            "day_ratings": Field("storyguide", None),
        },
        shown=_known_aura,
    ),
    DayRating: Shape(
        {
            "rating": Field("storyguide", None),
            "day_kind": Field("storyguide", None),
            "entry_id": Field("storyguide", None),
            "event": Field("storyguide", None),
        },
        shown=_never,
    ),
    CalendarEntry: Shape(
        {
            "id": Field("anyone", None),
            "name": Field("anyone", None),
            "recurrence": Field("anyone", None),
            "day_kind": Field("anyone", None),
            "known": Field("storyguide", None),
            "storyguide_id": Field("storyguide", None),
        },
        shown=_known,
    ),
    PlanSubject: _open("art", "ability_id", "detail"),
    Activity: _open(
        "name",
        "subjects",
        "exposure",
        "with_specialty",
        "in_their_subject",
        "shares",
        "what",
        "secondary_insight_arts",
        "in_presence_of_art",
        "vis",
        "spells",
    ),
    VisPawns: _open("lot_id", "pawns"),
    NewBook: _open("title", "kind", "subject", "level", "language", "in_their_subject"),
    TypedTeacher: _open(
        "name",
        "score",
        "communication",
        "teaching",
        "has_parma",
        "below_five",
        "lab_totals",
    ),
    TypedLabTotal: _open("technique", "form", "total"),
    ScoresThen: _open("year", "scores"),
    ScoreThen: _open("subject", "score"),
    TypedBook: _open("title", "kind", "quality", "level"),
    BookWork: _open("exposure", "begins", "goes_on", "quickly", "until_done"),
    DefaultPlans: _open("magi", "companions", "grogs"),
    PlanGain: _open("subject", "xp"),
    DaysHurt: _open("until", "moderate", "severe"),
    # Who may read one is its holder's to settle (`reads`), so a book alone is
    # shown to nobody.
    Book: Shape(
        {
            **{
                name: Field("anyone", None)
                for name in (
                    "id",
                    "title",
                    "kind",
                    "subject",
                    "quality",
                    "level",
                    "language",
                    "author",
                    "corrupted",
                    "points",
                )
            },
            # Having none under a name somebody goes by would say that another,
            # hidden, goes by it too.
            "author_id": Field(None, None),
            "maker_id": Field(None, None),
            "is_copy": Field(None, None),
            "character_id": Field("anyone", None),
            "covenant_id": Field("anyone", None),
            "known": Field("storyguide", None),
            "storyguide_id": Field("storyguide", None),
        },
        shown=_never,
    ),
    # Who may read one is its character's to settle (`reads`), so a plan
    # alone is shown to nobody.
    SeasonPlan: Shape(
        {
            **{
                name: Field("anyone", None)
                for name in (
                    "id",
                    "character_id",
                    "year",
                    "season",
                    "activity",
                    "run_id",
                    "goal",
                    "applied",
                    "missed",
                    "gains",
                    "days_away",
                    "days_away_settled",
                    "work_excused",
                    "parma_covers_students",
                    "book_shared",
                    "source_quality",
                    "limit_lifted",
                    "typed_teacher",
                    "typed_book",
                    "stress_die",
                    "botched",
                    "gains_kept",
                )
            },
            "place_id": Field("anyone", None, link=True),
            "teacher_id": Field("anyone", None, link=True),
            "book_id": Field("anyone", None, link=True),
            # What is being written or copied is its maker's alone until then.
            "making_id": Field("player", None, link=True),
            "source_ids": Field("player", None, link=True),
            "work": Field("player", None),
            "known": Field("storyguide", None),
            "storyguide_id": Field("storyguide", None),
        },
        shown=_never,
    ),
    # Who may read one is asked of both its characters (`reads`), so a request
    # alone is shown to nobody.
    TeachingRequest: Shape(
        {
            **{
                name: Field("anyone", None)
                for name in ("id", "student_id", "year", "season", "activity", "status")
            },
            "teacher_id": Field("anyone", None, link=True),
            "known": Field("storyguide", None),
            "storyguide_id": Field("storyguide", None),
        },
        shown=_never,
    ),
    Grant: _open(
        "by",
        "by_house",
        "by_kind",
        "by_tradition",
        "by_copy",
        "choice",
        "gained",
        "reason",
        "book",
        "page",
    ),
    Chosen: _open("blank", "value", "detail"),
    TakenEntry: _open(
        "id", "detail", "choices", "grant", "copy_id", "realm", "within_focus"
    ),
    ArtXp: _open("art", "xp"),
    AbilityXp: _open("id", "detail", "xp", "specialty", "granted_xp", "grants"),
    CreationSpend: _open("budget", "buys", "target", "detail", "amount", "age", "note"),
    LabSeasons: _open("budget", "age", "seasons"),
    GearItem: _open(
        "id",
        "entry",
        "name",
        "load",
        "quantity",
        "description",
        "place",
        "coverage",
    ),
    Wound: _open(
        "id",
        "level",
        "cause",
        "day_taken",
        "interval_from",
        "bonus",
    ),
    Medic: _open("character_id", "name", "score", "specialization_fits"),
    MagicalAid: _open("name", "bonus", "first_day", "last_day"),
    BoundCheck: _open("season", "year", "failed"),
    PersonalityTrait: _open("name", "score"),
    Condition: _open("id", "name", "note", "last_day"),
    Goal: Shape(
        {
            name: Field("anyone", None)
            for name in (
                "id",
                "words",
                "shared",
                "subject",
                "target_score",
                "target_year",
            )
        },
        _shared,
        told_to="player",
    ),
    VisLot: Shape(
        {
            **{
                name: Field("anyone", None)
                for name in ("id", "art", "pawns", "words", "taint_known")
            },
            "taint": Field("anyone", None, told_with="taint_known"),
        },
        _always,
    ),
    TaintedVisUsed: Shape(
        {
            "taint": Field("storyguide", None),
            "pawns": Field("storyguide", None),
        },
        shown=_never,
    ),
    SeasonYear: _open("season", "year"),
    VisHunger: _open(
        "form", "last_season_covered", "last_season_hungry", "levels_lost"
    ),
    Reputation: _open(
        "content", "type", "bad", "xp", "reach", "replaces", "replaces_type"
    ),
    Character: Shape(
        {
            # A player names the owner of a character they make, themself or
            # the troupe; the rule for `Put` keeps it from changing after.
            "id": Field("anyone", change="player"),
            "name": Field("anyone", change="player"),
            "covenant_id": Field("anyone", change="player", link=True),
            "owner": Field("anyone", change="player"),
            "portrait": Field("anyone", change="player", picture=True),
            "concept": Field("anyone", change="player"),
            "type": Field("anyone", change="player", closed=_in_play),
            # Choosing one of these gives and takes other things, so a
            # storyguide's edit keeps the saga's too.
            "house": Field("anyone", change=None, closed=_always),
            "tradition_id": Field("anyone", change=None, closed=_always),
            "tradition_name": Field("anyone", change=None, closed=_always),
            "mythic_kind": Field("anyone", change=None, closed=_always),
            "year_of_birth": Field("anyone", change="player", closed=_in_play),
            "apprenticed_at": Field("anyone", change="player", closed=_in_play),
            "abandoned_at": Field("anyone", change="player", closed=_in_play),
            # Setting it takes back what stages paid for, and drops plans.
            "seasons_start_age": Field("anyone", change=None, closed=_always),
            # As their Arts and Abilities are, of which they are part.
            "scores_then": Field("anyone", change=None),
            "play_state": Field(
                "anyone", change="player", closed=_always, starts=("In Creation",)
            ),
            **{name: Field("anyone", closed=_always) for name in CHARACTERISTICS},
            "gear": Field("anyone", change="player"),
            "arts": Field("anyone", change="player", fixed=_counted_arts),
            "abilities": Field("anyone", change="player", fixed=_counted_xp),
            "creation_ledger": Field("anyone", change=None),
            "spells": Field("anyone", change="player", fixed=_counted_spells),
            "virtues_and_flaws": Field("anyone", closed=_always),
            "sigil_holder_id": Field("anyone", link=True),
            "wizard_sigil": Field("anyone", change="player"),
            # A name may be that of a magus the other players don't know of.
            "parens_id": Field("anyone", change=None, link=True),
            "parens_name": Field("player", change=None),
            "parens_house": Field("player", change=None),
            "confidence_gained": Field("anyone", change=None),
            "confidence_spent": Field("anyone", change=None),
            "confidence_raises": Field("anyone", change=None),
            **{
                name: Field("anyone", change=None)
                for name in (
                    "short_term_fatigue",
                    "long_term_fatigue",
                    "not_resting",
                    "travelling_hard",
                    "travelling_on_foot",
                    "baneful_circumstances",
                    "fatigue_counts_from",
                    "tonights_sleep",
                    "night_terrors_sleeping_until",
                    "reserves_on",
                    "reserves_used_on",
                    "wounds",
                    "magical_aid",
                    "lingering_injury_aggravated",
                    "incapacitated_penalty",
                    "dead_on",
                    "death_cause",
                    "death_past_soak",
                    "epitaph",
                )
            },
            # A medic the reader doesn't know of is as nobody.
            "chirurgeon": Field("anyone", change=None, link=True),
            "physician": Field("anyone", change=None, link=True),
            # Whether they can now be killed is the storyguide's to let be seen.
            "death_prophecy_met": Field("storyguide", change=None),
            # That they rolled says their Place fell short, its aura hidden or not.
            "last_bound_check": Field("storyguide", change=None),
            "personality_traits": Field("anyone", change="player"),
            "reputations": Field("anyone", closed=_always),
            "states": Field("anyone", change="player"),
            # A list of its own Commands' making, so no edit writes over one that
            # was added, or cleared by the date, since it was read.
            "conditions": Field("anyone", change=None, closed=_always),
            "default_plan": Field("anyone", change=None),
            "days_hurt": Field("anyone", change=None),
            # As Conditions are. What a player isn't told of a lot they are shown
            # as no Taint at all.
            "raw_vis": Field("anyone", change=None, closed=_always),
            # That there is a count at all says that they used some.
            "tainted_vis_used": Field("storyguide", change=None),
            "vis_hungers": Field("anyone", change=None, closed=_always),
            "known": Field("storyguide"),
            "storyguide_id": Field("storyguide"),
            "secrets": Field("anyone"),
            "private_notes": Field("player", change="player"),
            "goals": Field("anyone", change=None, closed=_always),
            **{
                name: Field("anyone", change="player")
                for name in (
                    "player_name",
                    "birth_name",
                    "race_nationality",
                    "place_of_origin",
                    "religion",
                    "title_profession",
                    "height",
                    "weight",
                    "hair",
                    "eyes",
                    "handedness",
                    "appearance",
                    "biography",
                )
            },
        },
        shown=_known_or_played,
    ),
}


def can_read(viewer: Viewer, record: Record, table: Table = FIELDS) -> bool:
    """Whether `viewer` may know that `record` exists."""
    shape = table.get(type(record))
    return shape is not None and (viewer.runs(record) or shape.shows(record))
