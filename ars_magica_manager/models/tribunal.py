"""A Tribunal: the record of a region's magi in council, its cases, its
Peripheral Code, its treasury and its diary, and the meeting being held.
Most of its sheet is worked out from the covenants that belong to it
(tribunals.py); only what belongs to the Tribunal itself is kept here."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Final, Literal, TypedDict, cast, get_args

from ..arts import Art
from .atlas import AtlasMap
from .common import Change, Season, Secret, known_fields, move_secrets
from .polemic import Argument
from .traits import new_instance_id

#: The Tribunal package every saga has: the Definitive Edition's rules,
#: with no regional customs.
CORE_PACKAGE = "core"

#: How often a Tribunal meets, in years, unless its package says otherwise.
MEETS_EVERY = 7

#: The Halls a Tribunal can meet in (hall.LAYOUTS draws each), the first
#: the default: an amphitheatre, horseshoes round a dais, a ring of
#: chairs in a walled courtyard, tables before a platform and a ring-fort.
HallLayout = Literal["amphitheatre", "horseshoe", "ring", "tables", "ringfort"]
HALL_LAYOUTS: tuple[HallLayout, ...] = get_args(HallLayout)

#: The kinds of case any Tribunal hears: a charge, a motion, an appeal.
DocketKind = Literal["charge", "motion", "appeal"]
DOCKET_KINDS: tuple[DocketKind, ...] = get_args(DocketKind)
#: The kinds of case Hermetic law adds to the docket (rules/hermetic_law.py
#: KINDS says what each is): a Wizard's War and a Wizard's March.
LawCaseKind = Literal["war", "march"]
LAW_CASE_KINDS: tuple[LawCaseKind, ...] = get_args(LawCaseKind)
#: Every kind a case on the docket may be.
CaseKind = Literal[DocketKind, LawCaseKind]
CASE_KINDS: tuple[CaseKind, ...] = (*DOCKET_KINDS, *LAW_CASE_KINDS)

#: A case's status: still to be heard, decided at a meeting, or withdrawn.
CASE_OPEN: Final = "open"
CASE_DECIDED: Final = "decided"
CASE_WITHDRAWN: Final = "withdrawn"
CaseStatus = Literal["open", "decided", "withdrawn"]
CASE_STATUSES: tuple[CaseStatus, ...] = get_args(CaseStatus)

#: What a treasury entry is. A Tribunal package adds its own
#: (TribunalPackage.treasury_kinds), so TreasuryEntry.kind stays str.
TREASURY_KINDS: tuple[str, ...] = ("vis", "silver", "loan", "fine")


@dataclass
class Case:
    """A charge, motion, appeal, Wizard's War or Wizard's March on the
    Tribunal's docket. Who brings it
    and who it is against are names (or covenant and character names as
    typed); the evidence is one short entry a line."""

    title: str
    kind: CaseKind = "charge"
    brought_by: str = ""
    against: str = ""
    charge: str = ""
    filed_year: int | None = None
    filed_season: Season | Literal[""] = ""
    #: Whether notice of it has been given (by the package's rule it is
    #: due a while before the meeting).
    notice_given: bool = False
    penalty: str = ""
    evidence: str = ""
    prosecutor: str = ""
    defender: str = ""
    #: Who the crime was done to, when not whoever brought the case ("":
    #: the one who brought it); a March's estate gives the victim a share.
    victim: str = ""
    status: CaseStatus = CASE_OPEN
    outcome: str = ""
    #: When what the ruling settled for a term ends, to be debated again
    #: (None: no term); `term_docketed` once that new case is on the
    #: docket.
    term_ends_year: int | None = None
    term_ends_season: Season | Literal[""] = ""
    term_docketed: bool = False
    #: Hermetic law (rules.hermetic_law). A Wizard's War: the month of the
    #: season (1-3) whose full moon the declaration arrived on, how it was
    #: served, and whether its service is disputed (then a meeting hears it).
    month: int | None = None
    served: str = ""
    contested: bool = False
    #: Evidence from a spell trace: the spell's level and Duration, whether
    #: it was a Ritual, and the months since it ended (None: still active).
    trace_level: int | None = None
    trace_duration: str = ""
    trace_ritual: bool = False
    trace_months: int | None = None
    #: Intrigue before the meeting: who works on the case (a character id)
    #: and to what end (rules.hermetic_law.INTRIGUE_AIMS).
    intrigue_by: str = ""
    intrigue_aim: str = ""
    #: Whether both parties to the Intrigue are under Parma Magica (then
    #: The Gift costs nothing), and whether the intriguer's Gift is Blatant.
    intrigue_parma: bool = True
    intrigue_blatant: bool = False
    id: str = field(default_factory=new_instance_id, compare=False)


def _checked_case(case: Case) -> Case:
    """A case as loaded, its Hermetic law numbers checked."""
    if case.month is not None and (
        not isinstance(case.month, int) or not 1 <= case.month <= 3
    ):
        raise ValueError(f"Case {case.title!r}: month {case.month!r} is not 1 to 3")
    for name in ("trace_level", "trace_months"):
        value = getattr(case, name)
        if value is not None and (not isinstance(value, int) or value < 0):
            raise ValueError(f"Case {case.title!r}: {name} {value!r} is not a count")
    return case


@dataclass
class Ruling:
    """A ruling of the Peripheral Code: the year it was made and what it
    says; one made at a meeting names its case."""

    title: str
    year: int | None = None
    says: str = ""
    case_id: str = ""
    id: str = field(default_factory=new_instance_id, compare=False)


@dataclass
class TreasuryEntry:
    """One line of the Tribunal's treasury: vis (pawns of an Art), silver
    (pounds), a loan out of it (to whom, how much, when due) or a fine owed
    to it (by whom, from which case, paid or not). Loans and unpaid fines
    are not yet in hand."""

    kind: str
    amount: float = 0
    art: Art | Literal[""] = ""
    who: str = ""
    due_year: int | None = None
    case_id: str = ""
    paid: bool = False
    note: str = ""
    id: str = field(default_factory=new_instance_id, compare=False)


class DebateTactics(TypedDict):
    """What a side chose for a debate's round in hand (meeting.py): its
    Attack and Defence Ability, the testimony it uses (its place among the
    side's testimony, -1 for none) and the storyguide's modifier."""

    attack: str
    defence: str
    testimony: int
    modifier: int


#: One side's dice in a debate's round as its record keeps them
#: (debate.Throws.record): the Initiative, Attack and Defence dice, then 1
#: or 0 for whether each botched.
ThrowsRecord = tuple[int, int, int, int, int, int]


class DebateProgress(TypedDict):
    """A debate under way, played a round at a time (meeting.py): kept on
    its debate record ("progress") until it ends, then taken off, so a
    finished debate is saved as before. `testimony` is each side's
    testimony as it stood when the debate began (an edit to the case
    mid-debate doesn't move it), `used` the places in it used so far,
    `tactics` the round in hand's choices once `chosen`, and `throws` each
    side's dice for it (ThrowsRecord; () until thrown)."""

    played: int
    testimony: list[list[str]]
    used: list[list[int]]
    chosen: bool
    tactics: list[DebateTactics]
    throws: list[ThrowsRecord | tuple[()]]


def _thrown(kept: Any) -> ThrowsRecord | tuple[()]:
    """A side's dice as a save kept them, as a ThrowsRecord: one kept
    before botches were (the three dice alone) has none botched; any other
    shape is taken as not thrown, so that side throws again."""
    if not isinstance(kept, list | tuple) or not all(
        isinstance(n, int) and not isinstance(n, bool) for n in kept
    ):
        return ()
    if len(kept) == 3:
        a, b, c = kept
        return (a, b, c, 0, 0, 0)
    if len(kept) == 6:
        a, b, c, x, y, z = kept
        return (a, b, c, x, y, z)
    return ()


def _meeting(meeting: Any) -> Meeting | None:
    """The meeting as a save kept it, each debate's dice under way read
    as ThrowsRecords (_thrown)."""
    if not isinstance(meeting, dict):
        return None
    for record in (meeting.get("debates") or {}).values():
        progress = record.get("progress") if isinstance(record, dict) else None
        if isinstance(progress, dict) and isinstance(progress.get("throws"), list):
            progress["throws"] = [_thrown(t) for t in progress["throws"]]
    return cast(Meeting, meeting)


class RollEntry(TypedDict, total=False):
    """A covenant's roll call at a meeting (Meeting.attendance): its named
    magi present (ids) and unnamed ones, its absent, the proxies it carries
    and the Presiding Quaesitor's ruling on them, and whether it shows the
    credential its Tribunal's customs ask (Hibernia's cathach). An older
    save kept only the count absent."""

    present: list[str]
    unnamed: int
    absent: int
    proxies: int
    ruling: str
    shows: bool


class Meeting(TypedDict, total=False):
    """The meeting a Tribunal is holding (meeting.py), kept as a plain
    dict so a save holds it as it is. A step keeps what it decided under
    its own key; a package's steps keep theirs too (Hibernia's council
    and tithe, the Theban elections)."""

    year: int
    season: Season | Literal[""]
    place: str
    days: int
    #: The keys of the steps held.
    done: list[str]
    #: Each case's day, by case id.
    day_of: dict[str, int]
    #: Each covenant's roll call, by covenant id.
    attendance: dict[str, RollEntry]
    #: What the storyguide noted at each step, by step key.
    notes: dict[str, str]
    #: The Diary entry each step's minutes went into, by step key.
    minutes: dict[str, str]
    #: Each case's vote, debate and ruling, by case id.
    votes: dict[str, dict[str, Any]]
    debates: dict[str, dict[str, Any]]
    rulings: dict[str, dict[str, Any]]
    succession: dict[str, Any]
    lot: list[str]
    host: dict[str, Any]
    council: dict[str, Any]
    tithe: dict[str, Any]
    theban: dict[str, Any]
    #: The Rhine's introduction of new magi and conferral of sigils
    #: (rhine_meeting.py).
    rhine_rite: dict[str, Any]
    #: Transylvania's Praeco's purse and Curantis, by step key
    #: (transylvania_meeting.py).
    transylvania: dict[str, dict[str, Any]]
    #: Normandy's Library of the Tribunal and Provence's residency
    #: (normandy_meeting.py, provence_meeting.py).
    normandy_library: dict[str, Any]
    provence_residency: dict[str, Any]
    #: The Greater Alps' ostracism, its sherds' counts alone
    #: (alps_meeting.py).
    alps: dict[str, Any]
    #: Each bloc's stance on each case, by case id then bloc id
    #: (blocs.py), with the storyguide's note on why, kept from the
    #: players' seats.
    stances: dict[str, dict[str, str]]
    stance_notes: dict[str, dict[str, str]]
    #: A seat's side fixed by hand, by case id then seat key
    #: (sigil_casting.seat_key).
    fixes: dict[str, dict[str, str]]
    #: The storyguide's mark that a holder betrays a magus's directions:
    #: the owner's character id, with the case ids betrayed. Kept from the
    #: players' seats.
    betray: dict[str, list[str]]
    #: The cases filed while the meeting is held (a betrayed proxy's), by
    #: id: kept off its agenda, for the next Tribunal to hear.
    later: list[str]


@dataclass
class TribunalDiaryEntry:
    """A line of the Tribunal's Diary: the minutes of a meeting, a change
    the yearly step made, or a note typed in."""

    year: int
    season: Season | Literal[""] = ""
    title: str = ""
    details: str = ""
    #: What the entry changed, so deleting it can undo it (see the
    #: yearly step); empty for an entry typed in.
    changes: list[Change] = field(default_factory=list)
    #: The numbers a meeting's minutes set in the margin ("23 votes, 3
    #: by proxy").
    margin: str = ""
    #: A vote's minutes: the free proxies cast, each owner's character id
    #: with its holder's (HoH: TL p. 48), and the owners who have
    #: disowned the vote cast with their sigil since.
    free_proxies: dict[str, str] = field(default_factory=dict)
    disowned: list[str] = field(default_factory=list)
    id: str = field(default_factory=new_instance_id, compare=False)


@dataclass
class Bloc:
    """A faction that votes together at the Tribunal's meetings, whatever
    the House or covenant: an alliance, a liege and the vassals bound to
    vote as the liege directs, a lineage. Its members are magi (character ids)
    and covenants (each with all its seats); `emblem` is a short mark
    drawn before its name. Its stance is set case by case
    (meeting.py, blocs.py)."""

    name: str
    emblem: str = ""
    magi: list[str] = field(default_factory=list)
    covenants: list[str] = field(default_factory=list)
    id: str = field(default_factory=new_instance_id, compare=False)


@dataclass
class Tribunal:
    id: str
    name: str
    summary: str = ""
    #: Its history, era by era: a chapter of its own, apart from the
    #: summary of what it is like now.
    history: str = ""
    #: Its package (tribunal_packages.PACKAGES): the core rules, or a
    #: region's customs. Never mixed.
    package: str = CORE_PACKAGE
    meets_every: int = MEETS_EVERY
    next_year: int | None = None
    next_season: Season = "Summer"
    meeting_place: str = ""
    #: The Praeco and the Presiding Quaesitor (characters, any detail).
    praeco_id: str | None = None
    quaesitor_id: str | None = None
    #: How many covenants and magi it really has: most are never written
    #: down (None: only those recorded).
    covenants_total: int | None = None
    magi_total: int | None = None
    #: Proxies each covenant holds for the next meeting, by covenant id:
    #: they change at every meeting, so they are kept here.
    proxies: dict[str, int] = field(default_factory=dict)
    cases: list[Case] = field(default_factory=list)
    #: The Peripheral Code in force.
    rulings: list[Ruling] = field(default_factory=list)
    treasury: list[TreasuryEntry] = field(default_factory=list)
    diary: list[TribunalDiaryEntry] = field(default_factory=list)
    #: Each package's own data, by package key: kept when the package is
    #: switched, so switching back finds it again.
    package_data: dict[str, dict[str, Any]] = field(default_factory=dict)
    #: The meeting being held (a dict the meeting module reads), or None.
    meeting: Meeting | None = None
    #: What only the storyguide should read: the record's Secrets
    #: chapter, hidden from players signed in to a hosted copy.
    secrets: list[Secret] = field(default_factory=list)
    #: Who runs it as storyguide (viewing.storyguide_of): "" for no one,
    #: the host, or a Storyguide-role Player's id.
    storyguide_id: str = ""
    # Polemic (Transforming Mythic Europe pp. 27-35): the arguments meant
    # for coming meetings, each with its texts. Older saves load without.
    arguments: list[Argument] = field(default_factory=list)
    #: Its maps (the Atlas: atlas.py), each a picture of its region; the
    #: pins on them are the saga's. Older saves load without.
    maps: list[AtlasMap] = field(default_factory=list)
    #: The Hall it meets in (HALL_LAYOUTS), when its customs leave that to
    #: the record (the core rules'); a book's customs choose their own.
    hall: HallLayout = HALL_LAYOUTS[0]
    #: Whether its votes are cast by secret ballot, a house rule, when its
    #: customs leave that to the record (the core rules'). Older saves
    #: load without.
    secret_ballot: bool = False
    #: The factions that vote together here (Bloc). Older saves load
    #: without.
    blocs: list[Bloc] = field(default_factory=list)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Tribunal:
        # Older saves kept secrets under a heading in the summary or history.
        d = move_secrets(known_fields(cls, data), "summary", "history")
        d["cases"] = [
            _checked_case(Case(**known_fields(Case, c))) for c in d.get("cases", [])
        ]
        d["rulings"] = [Ruling(**known_fields(Ruling, r)) for r in d.get("rulings", [])]
        d["treasury"] = [
            TreasuryEntry(**known_fields(TreasuryEntry, t))
            for t in d.get("treasury", [])
        ]
        d["diary"] = [
            TribunalDiaryEntry(**known_fields(TribunalDiaryEntry, e))
            for e in d.get("diary", [])
        ]
        d["arguments"] = [Argument.from_dict(a) for a in d.get("arguments") or []]
        d["maps"] = [AtlasMap.from_dict(m) for m in d.get("maps") or []]
        d["blocs"] = [Bloc(**known_fields(Bloc, b)) for b in d.get("blocs") or []]
        d["meeting"] = _meeting(d.get("meeting"))
        # A Hall this version doesn't draw (a newer save's) meets in the
        # default rather than stopping the saga loading.
        if d.get("hall", HALL_LAYOUTS[0]) not in HALL_LAYOUTS:
            d["hall"] = HALL_LAYOUTS[0]
        return cls(**d)
