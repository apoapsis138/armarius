"""Holding a Tribunal: the meeting being held, kept on its Tribunal
(Tribunal.meeting) and saved after every step, so leaving it and holding
it again later resumes at the step in hand.

The steps run in a fixed order (Template Method: `Step` is the template,
each kind of step fills in its form, what it works out and its `guide`,
what the app works out at it and what each entry changes): the roll call
(who is present, and the proxies), the Opening, each case and motion on
the day it is heard (its hearing, then its vote, unless it was settled
at the private hearing), the package's own steps (the Theban elections),
Rulings and fines, Treasury and vis, and the Closing, which writes the
meeting into the Tribunal's Diary and ends it. A package can add a step,
never reorder the rest. Holding a step opens the next (commands.Then).

The rules are the Definitive Edition's (Tribunals: a quorum of twelve
magi in person from four covenants and a Quaesitor; the Praeco and the
Presiding Quaesitor do not vote, the Praeco breaking ties), with HoH:
True Lineages for the procedure (Tribunal Procedures: each case has a
prosecution and a defence, an absent accused is defended by a Guernicus
advocate, a case may be settled at the private hearing) and HoH:
Societates for the debate (a motion's proposer debates the Tribunal).

The record is a plain dict, so a save holds it as it is:
{"year", "season", "place", "days", "done": [step keys held],
"day_of": {case id: day}, "attendance": {covenant id: {"present": [magus
ids], "unnamed", "absent", "proxies", "ruling", "shows" (its credential,
where the customs ask one)}}, "notes": {step key: words}}; an older
save's attendance has only the count absent."""

from __future__ import annotations

import itertools
import random
import re
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, replace
from typing import Any, ClassVar, Literal

from . import (
    acta,
    blocs,
    mystery_cults,
    players,
    polemic,
    ruling_templates,
    sigil_casting,
    table_rolls,
    tribunal_packages,
    tribunals,
    world,
)
from . import (
    entered_dice as entering,
)
from .arts import ARTS
from .blocs import AGAINST, FOR, UNDECIDED
from .commands import (
    Act,
    Answer,
    Command,
    Confirm,
    Form,
    Refuse,
    SectionOps,
    Then,
    followed,
    notes,
)
from .form_spec import PARSERS, DialogField, FieldError, pairs, result
from .grids import Grid
from .markup import escape, plural
from .models import (
    CASE_DECIDED,
    Attitude,
    Case,
    Character,
    Covenant,
    DebateProgress,
    DebateTactics,
    Meeting,
    Reason,
    RollEntry,
    Ruling,
    Saga,
    Season,
    TreasuryEntry,
    Tribunal,
    TribunalDiaryEntry,
)
from .references import Fact
from .rules import debate, hermetic_law, sigils
from .rules.apprentice_seasons import gifted
from .sections import BUSINESS_SECTION, VOTE_SECTION
from .sheets import tribunal as tribunal_sheet
from .sigil_casting import Cast, Room
from .tribunal_packages import Envoy, Sigil

#: How many days a meeting lasts unless the storyguide says otherwise.
DEFAULT_DAYS = 3

#: What the Presiding Quaesitor rules on a covenant's proxies.
ALLOWED = "Allowed"
SET_ASIDE = "Set aside"
RULINGS = (ALLOWED, SET_ASIDE)

_ORDINALS = (
    "First",
    "Second",
    "Third",
    "Fourth",
    "Fifth",
    "Sixth",
    "Seventh",
    "Eighth",
    "Ninth",
    "Tenth",
)


def day_name(day: int) -> str:
    """ "The Second Day"."""
    if 1 <= day <= len(_ORDINALS):
        return f"The {_ORDINALS[day - 1]} Day"
    return f"Day {day}"


def _begin(saga: Saga, tribunal: Tribunal) -> Meeting:
    """A new meeting record: when the Tribunal is due to meet (or now),
    where, and its cases spread over the days but the last, as many as
    its customs give (meeting_days), else DEFAULT_DAYS."""
    length = tribunal_packages.of(tribunal).meeting_days or DEFAULT_DAYS
    meeting: Meeting = {
        "year": tribunal.next_year
        if tribunal.next_year is not None
        else saga.current_year,
        "season": tribunal.next_season or saga.current_season,
        "place": tribunal.meeting_place.strip(),
        "days": length,
        "done": [],
        "day_of": {},
        "attendance": {},
        "notes": {},
    }
    meeting["day_of"] = _spread(tribunal_sheet.heard_cases(tribunal), length)
    return meeting


def _spread(cases: list[Case], days: int) -> dict[str, int]:
    """Each case's day: spread in docket order over every day but the
    last, which is kept for the rulings and the closing."""
    open_days = max(1, days - 1)
    count = max(1, len(cases))
    return {c.id: 1 + i * open_days // count for i, c in enumerate(cases)}


def days(meeting: Meeting) -> int:
    return max(1, int(meeting.get("days") or DEFAULT_DAYS))


def day_of(meeting: Meeting, case: Case) -> int:
    """The day `case` is heard: as the Opening set it, else the first."""
    day = meeting.get("day_of", {}).get(case.id, 1)
    return max(1, min(days(meeting), int(day)))


# -- attendance --


def _attendance(meeting: Meeting, covenant: Covenant) -> RollEntry:
    return meeting.get("attendance", {}).get(covenant.id, {})


def named_present(saga: Saga, meeting: Meeting, covenant: Covenant) -> list[Character]:
    """`covenant`'s named magi answering the roll: those ticked present,
    or (before the roll call, or in an older save that kept only a count)
    all of them."""
    magi = world.covenant_magi(saga, covenant)
    entry = _attendance(meeting, covenant)
    if "present" not in entry:
        return magi
    ticked = set(entry["present"])
    return [m for m in magi if m.id in ticked]


def in_person(saga: Saga, meeting: Meeting, covenant: Covenant) -> int:
    """How many of `covenant`'s magi, named or not, are in the hall."""
    entry = _attendance(meeting, covenant)
    if "present" in entry:
        unnamed = min(int(entry.get("unnamed") or 0), covenant.unnamed_magi)
        return len(named_present(saga, meeting, covenant)) + unnamed
    return max(0, world.votes(saga, covenant) - int(entry.get("absent") or 0))


def absent(saga: Saga, meeting: Meeting, covenant: Covenant) -> int:
    return world.votes(saga, covenant) - in_person(saga, meeting, covenant)


def officers(tribunal: Tribunal) -> set[str]:
    """The Praeco and the Presiding Quaesitor: in the hall, neither votes
    (the Praeco only breaks a tie), unless the Tribunal's customs let the
    Praeco vote."""
    praeco = None if tribunal_packages.of(tribunal).praeco_votes else tribunal.praeco_id
    return {i for i in (praeco, tribunal.quaesitor_id) if i}


def is_silent(saga: Saga, tribunal: Tribunal, magus: Character) -> bool:
    """Whether a magus present casts no vote: an officer; an unGifted
    Redcap, at every Tribunal (DE p. 15), where a Gifted one votes; or any
    Redcap where the customs say Redcaps don't vote. A Redcap carrying a
    magus's sigil still casts that vote, as his covenant's proxy."""
    if magus.id in officers(tribunal):
        return True
    package = tribunal_packages.of(tribunal)
    if package.casts_no_vote is not None and package.casts_no_vote(
        saga, tribunal, magus
    ):
        return True
    if magus.hermetic.house != REDCAP_HOUSE:
        return False
    return not tribunal_packages.of(tribunal).redcaps_vote or not gifted(magus)


def _held_in(saga: Saga, magus: Character, roll: set[str]) -> bool:
    """Whether a magus of one of the `roll`'s covenants holds `magus`'s
    sigil (so it sits with them, not with `magus`)."""
    _name, holder = sigils.sigil_holder(saga, magus)
    return holder is not None and holder.covenant_id in roll


def answering(
    saga: Saga, tribunal: Tribunal, meeting: Meeting, covenant: Covenant
) -> tuple[list[Character], int]:
    """`covenant`'s named magi in the hall and how many unnamed ones. An
    older save kept only the count absent: they come off the magi who
    vote, the unnamed first and then the last named, as `present` counts
    them."""
    named = named_present(saga, meeting, covenant)
    here = in_person(saga, meeting, covenant)
    if "present" in _attendance(meeting, covenant):
        return named, max(0, min(covenant.unnamed_magi, here - len(named)))
    roll = {c.id for c in tribunals.covenants_of(saga, tribunal)}
    voting = [
        m
        for m in named
        if not is_silent(saga, tribunal, m) and not _held_in(saga, m, roll)
    ]
    away = max(0, len(named) + covenant.unnamed_magi - here)
    unnamed_away = min(away, covenant.unnamed_magi)
    gone = voting[len(voting) - min(len(voting), away - unnamed_away) :]
    return [m for m in named if m not in gone], covenant.unnamed_magi - unnamed_away


def home_in_roll(
    saga: Saga, tribunal: Tribunal, magus_id: str | None
) -> Covenant | None:
    """The covenant of the Tribunal's roll the magus answers the roll
    with, if they have one (an officer from elsewhere answers none)."""
    magus = saga.character(magus_id) if magus_id else None
    if magus is None or not magus.covenant_id:
        return None
    home = saga.covenant(magus.covenant_id)
    return home if home in tribunals.covenants_of(saga, tribunal) else None


def officer_absent(
    saga: Saga, tribunal: Tribunal, meeting: Meeting, magus_id: str | None
) -> bool:
    """Whether an officer of the Tribunal (the Praeco, the Presiding
    Quaesitor) was marked absent from the roll."""
    home = home_in_roll(saga, tribunal, magus_id)
    return home is not None and magus_id not in {
        m.id for m in named_present(saga, meeting, home)
    }


def magi_present(
    saga: Saga, tribunal: Tribunal, meeting: Meeting
) -> list[tuple[Character, Covenant]]:
    """Every named magus in the hall, with their covenant, in the order of
    the roll."""
    return [
        (m, c)
        for c in tribunals.covenants_of(saga, tribunal)
        for m in named_present(saga, meeting, c)
    ]


#: The quorum: magi in person, from covenants, and a Quaesitor (DE,
#: Tribunals).
QUORUM_MAGI, QUORUM_COVENANTS = 12, 4
REDCAP_HOUSE = "house_mercere"


def quorum(saga: Saga, tribunal: Tribunal, meeting: Meeting) -> str:
    """ "13 magi from 5 covenants, and a Quaesitor: quorate", or what it
    lacks (or as the Tribunal's customs count it: the Grand Tribunal's
    delegates)."""
    own = tribunal_packages.of(tribunal).quorum
    if own is not None:
        return own(saga, tribunal, meeting)
    counts = [
        in_person(saga, meeting, c) for c in tribunals.covenants_of(saga, tribunal)
    ]
    magi, covenants = sum(counts), sum(1 for n in counts if n)
    quaesitor = saga.character(tribunal.quaesitor_id)
    home = home_in_roll(saga, tribunal, tribunal.quaesitor_id)
    if home is not None and quaesitor not in named_present(saga, meeting, home):
        quaesitor = None
    words = (
        f"{magi} {'magus' if magi == 1 else 'magi'} from {covenants} "
        f"covenant{'' if covenants == 1 else 's'}"
    )
    if quaesitor is not None:
        words += ", and a Quaesitor"
    elif tribunal_packages.of(tribunal).quorum_needs_quaesitor:
        words += ", and no Quaesitor"
    lacking = []
    if magi < QUORUM_MAGI:
        lacking.append(f"{QUORUM_MAGI} magi")
    if covenants < QUORUM_COVENANTS:
        lacking.append(f"{QUORUM_COVENANTS} covenants")
    needs_quaesitor = tribunal_packages.of(tribunal).quorum_needs_quaesitor
    if quaesitor is None and needs_quaesitor:
        lacking.append("a Quaesitor")
    if lacking:
        return f"{words}: not quorate (it needs {' and '.join(lacking)})"
    return f"{words}: quorate"


def carried(tribunal: Tribunal, meeting: Meeting, covenant: Covenant) -> int:
    """The proxies `covenant` carries into the hall: as attendance
    recorded them, else as the Tribunal's roster holds them."""
    entry = _attendance(meeting, covenant)
    if "proxies" in entry:
        return int(entry.get("proxies") or 0)
    return tribunal_sheet.proxies(tribunal, covenant)


def ruling(meeting: Meeting, covenant: Covenant) -> str:
    return _attendance(meeting, covenant).get("ruling") or ALLOWED


def shows(saga: Saga, tribunal: Tribunal, meeting: Meeting, covenant: Covenant) -> bool:
    """Whether `covenant` shows what its Tribunal's customs ask of it to
    be represented (Hibernia's cathach): as attendance recorded it, else
    unless the customs say it can't."""
    if not tribunal_packages.of(tribunal).credential:
        return True
    entry = _attendance(meeting, covenant)
    if "shows" in entry:
        return bool(entry["shows"])
    return not tribunal_packages.lacks_credential(saga, tribunal, covenant)


# -- seats: one for each sigil --
#
# Each seat in the hall is one voting sigil (tribunal_packages.Sigil): a
# magus's own, a sigil held for another, or a proxy a covenant carries.
# A held sigil sits with its holder's covenant, so it moves with them. A
# seat that casts no vote keeps its place with its reason: its magus
# absent, its holder absent or an officer, the proxies set aside, the
# covenant's credential not shown, or as the customs say (may_vote).


def held_by(saga: Saga, tribunal: Tribunal) -> dict[str, list[Character]]:
    """The magi of the Tribunal's roll whose sigils another holds, by the
    holder's id, in the order of the roll."""
    found: dict[str, list[Character]] = {}
    for covenant in tribunals.covenants_of(saga, tribunal):
        for magus in world.covenant_magi(saga, covenant):
            if is_silent(saga, tribunal, magus):
                continue
            _name, holder = sigils.sigil_holder(saga, magus)
            if holder is not None:
                found.setdefault(holder.id, []).append(magus)
    return found


def _holder_out(magus: Character, here: set[str], set_aside: bool) -> str:
    """Why the sigils `magus` holds cast no vote ("" when they do). An
    officer, who casts no vote of their own, still casts those."""
    if magus.id not in here:
        return f"Its holder, {magus.name}, is absent"
    return PROXY_SET_ASIDE if set_aside else ""


def seats_of(
    saga: Saga,
    tribunal: Tribunal,
    meeting: Meeting,
    covenant: Covenant,
    held: dict[str, list[Character]] | None = None,
) -> list[Sigil]:
    """`covenant`'s seats, one for each sigil, in order: its named magi
    (but the officers, who stand on the floor, and those who cast no vote
    of their own, who have none), its unnamed ones, the sigils its magi
    hold for others, then the proxies it carries. `held` is held_by's,
    when worked out already."""
    if held is None:
        held = held_by(saga, tribunal)
    roll = {c.id for c in tribunals.covenants_of(saga, tribunal)}
    named, unnamed_here = answering(saga, tribunal, meeting, covenant)
    here = {m.id for m in named}
    magi = world.covenant_magi(saga, covenant)
    seats: list[Sigil] = []
    for magus in magi:
        if is_silent(saga, tribunal, magus):
            continue
        if _held_in(saga, magus, roll):
            continue
        name, holder = sigils.sigil_holder(saga, magus)
        house = magus.hermetic.house
        out = "" if magus.id in here else ABSENT
        if holder is not None:
            away = f"Held by {name}, who doesn't sit at this Tribunal"
            seats.append(
                Sigil(
                    magus.name,
                    house,
                    covenant.id,
                    magus.id,
                    holder=name,
                    proxy=True,
                    out=away,
                )
            )
        else:
            # Their own, or a parens the saga doesn't have: the sigil sits
            # where it always has, cast as its owner's covenant casts it.
            seats.append(
                Sigil(magus.name, house, covenant.id, magus.id, holder=name, out=out)
            )
    seats += [
        Sigil(
            f"A magus of {covenant.name}",
            None,
            covenant.id,
            out="" if i < unnamed_here else ABSENT,
        )
        for i in range(covenant.unnamed_magi)
    ]
    set_aside = ruling(meeting, covenant) != ALLOWED
    for magus in magi:
        owners = held.get(magus.id, [])
        if not owners and not magus.hermetic.held_sigils:
            continue
        out = _holder_out(magus, here, set_aside)
        owned = [(o.name, o.hermetic.house, o.id) for o in owners]
        owned += [(n, None, "") for n in magus.hermetic.held_sigils]
        seats += [
            Sigil(
                who,
                house,
                covenant.id,
                ident,
                holder=magus.name,
                proxy=True,
                out=out,
                holder_id=magus.id,
            )
            for who, house, ident in owned
        ]
    seats += [
        Sigil(
            f"A proxy carried by {covenant.name}",
            None,
            covenant.id,
            proxy=True,
            out=PROXY_SET_ASIDE if set_aside else "",
        )
    ] * carried(tribunal, meeting, covenant)
    if not shows(saga, tribunal, meeting, covenant):
        lacking = f"Did not show its {tribunal_packages.of(tribunal).credential}"
        seats = [s if s.out else replace(s, out=lacking) for s in seats]
    return _may_vote(saga, tribunal, covenant, seats)


def _may_vote(
    saga: Saga, tribunal: Tribunal, covenant: Covenant, seats: list[Sigil]
) -> list[Sigil]:
    """`seats` with the Tribunal's customs' reasons any still voting may
    not (Specification: the package's may_vote)."""
    check = tribunal_packages.of(tribunal).may_vote
    if check is None:
        return seats
    voting = [i for i, s in enumerate(seats) if not s.out]
    reasons = check(saga, tribunal, covenant, [seats[i] for i in voting])
    found = list(seats)
    for i, why in zip(voting, reasons):
        if why:
            found[i] = replace(found[i], out=why)
    return found


def present(
    saga: Saga,
    tribunal: Tribunal,
    meeting: Meeting,
    covenant: Covenant,
    held: dict[str, list[Character]] | None = None,
) -> tuple[int, int]:
    """`covenant`'s votes in the hall: its seats that vote, its magi's own
    and its proxies (the sigils its magi hold for others and those it
    carries)."""
    seats = [s for s in seats_of(saga, tribunal, meeting, covenant, held) if not s.out]
    proxies = sum(1 for s in seats if s.proxy)
    return len(seats) - proxies, proxies


def voters(saga: Saga, tribunal: Tribunal, meeting: Meeting) -> list[Covenant | Envoy]:
    """Who the Praeco calls, in order: the covenants of the roll, then
    those its customs let vote beside them (Hibernia's ambassadors)."""
    return [
        *tribunals.covenants_of(saga, tribunal),
        *tribunal_packages.envoys(saga, tribunal, meeting),
    ]


def votes_of(
    saga: Saga,
    tribunal: Tribunal,
    meeting: Meeting,
    voter: Covenant | Envoy,
    held: dict[str, list[Character]] | None = None,
) -> int:
    """A voter's votes in the hall: a covenant's seats that vote, an
    envoy's own and the sigils they carry."""
    if isinstance(voter, Envoy):
        return 1 + voter.proxies
    return sum(present(saga, tribunal, meeting, voter, held))


def envoy_seats(envoy: Envoy) -> list[Sigil]:
    """An envoy's seat, and one for each sigil they carry."""
    who = f"{envoy.name}, for {envoy.speaks_for}" if envoy.speaks_for else envoy.name
    return [Sigil(who, None, envoy.id)] + [
        Sigil(
            f"A sigil carried by {envoy.name}",
            None,
            envoy.id,
            holder=envoy.name,
            proxy=True,
        )
    ] * envoy.proxies


def seating(
    saga: Saga, tribunal: Tribunal, meeting: Meeting
) -> list[tuple[Covenant | Envoy, list[Sigil]]]:
    """The hall, group by group in the order the Praeco calls them, each
    with its seats (Composite: the seats are the leaves, a group the node
    the Hall draws as one block): each covenant of the roll, then the
    envoys, those the customs seat together (a delegation, "Envoys and
    Redcaps") as one group named for it."""
    held = held_by(saga, tribunal)
    found: list[tuple[Covenant | Envoy, list[Sigil]]] = [
        (c, seats_of(saga, tribunal, meeting, c, held))
        for c in tribunals.covenants_of(saga, tribunal)
    ]
    groups: dict[str, list[Sigil]] = {}
    for envoy in tribunal_packages.envoys(saga, tribunal, meeting):
        if not envoy.group:
            found.append((envoy, envoy_seats(envoy)))
        elif envoy.group in groups:
            groups[envoy.group] += envoy_seats(envoy)
        else:
            groups[envoy.group] = envoy_seats(envoy)
            found.append(
                (Envoy(f"group_{envoy.group}", envoy.group), groups[envoy.group])
            )
    return found


def hall(saga: Saga, tribunal: Tribunal, meeting: Meeting) -> tuple[int, int]:
    """Every vote in the hall, and how many of them are proxies."""
    magi = proxies = 0
    held = held_by(saga, tribunal)
    for covenant in tribunals.covenants_of(saga, tribunal):
        m, p = present(saga, tribunal, meeting, covenant, held)
        magi += m
        proxies += p
    for envoy in tribunal_packages.envoys(saga, tribunal, meeting):
        magi += 1
        proxies += envoy.proxies
    return magi + proxies, proxies


def present_text(saga: Saga, tribunal: Tribunal, meeting: Meeting) -> str:
    """ "23 votes, 3 by proxy"."""
    votes, proxies = hall(saga, tribunal, meeting)
    words = f"{votes} vote{'' if votes == 1 else 's'}"
    return f"{words}, {proxies} by proxy" if proxies else words


# -- the roll call in the hall --

#: Why a seat in the hall casts no vote.
ABSENT = "Absent"
PROXY_SET_ASIDE = "Proxy set aside by the Presiding Quaesitor"


def at_roll_call(tribunal: Tribunal) -> bool:
    """Whether the roll is being called: no meeting opened yet, or one
    whose roll call is still the step in hand."""
    meeting = tribunal.meeting
    return meeting is None or current(tribunal, meeting).key == "attendance"


def _roll_change(
    saga: Saga, tribunal: Tribunal, covenant: Covenant, changes: RollEntry
) -> None:
    """`covenant`'s attendance as it stands, written out in full (opening
    the meeting at its roll call if none is yet) with `changes` made, its
    absent counted again; its proxies kept on the roster, as holding the
    roll call does."""
    if tribunal.meeting is None:
        tribunal.meeting = _begin(saga, tribunal)
    meeting = tribunal.meeting
    named, unnamed = answering(saga, tribunal, meeting, covenant)
    entry: RollEntry = {
        "present": [m.id for m in named],
        "unnamed": unnamed,
        "proxies": carried(tribunal, meeting, covenant),
        "ruling": ruling(meeting, covenant),
    }
    kept = _attendance(meeting, covenant)
    if "shows" in kept:
        entry["shows"] = kept["shows"]
    entry.update(changes)
    here, count = entry.get("present", []), entry.get("unnamed", 0)
    entry["absent"] = world.votes(saga, covenant) - len(here) - count
    meeting.setdefault("attendance", {})[covenant.id] = entry
    proxies = entry.get("proxies", 0)
    if proxies:
        tribunal.proxies[covenant.id] = proxies
    else:
        tribunal.proxies.pop(covenant.id, None)


def mark_absent(
    saga: Saga,
    tribunal: Tribunal,
    covenant: Covenant,
    magus_id: str,
    absent: bool = True,
) -> None:
    """Marks one of `covenant`'s magi absent from the roll (or present
    again): a named magus by id, or with no id one of its unnamed magi."""
    named, unnamed = answering(saga, tribunal, record(saga, tribunal), covenant)
    if not magus_id:
        count = max(0, min(covenant.unnamed_magi, unnamed + (-1 if absent else 1)))
        _roll_change(saga, tribunal, covenant, RollEntry(unnamed=count))
        return
    here = {m.id for m in named} - {magus_id}
    if not absent:
        here.add(magus_id)
    order = [m.id for m in world.covenant_magi(saga, covenant)]
    present_ = [i for i in order if i in here]
    _roll_change(saga, tribunal, covenant, RollEntry(present=present_))


def set_proxies(saga: Saga, tribunal: Tribunal, covenant: Covenant, count: int) -> None:
    """The proxies `covenant` carries into the hall (never fewer than
    none)."""
    _roll_change(saga, tribunal, covenant, RollEntry(proxies=max(0, count)))


def set_ruling(saga: Saga, tribunal: Tribunal, covenant: Covenant, choice: str) -> None:
    """The Presiding Quaesitor's ruling on `covenant`'s proxies (RULINGS)."""
    _roll_change(saga, tribunal, covenant, RollEntry(ruling=choice))


def set_shows(
    saga: Saga, tribunal: Tribunal, covenant: Covenant, showing: bool
) -> None:
    """Whether `covenant` shows what its Tribunal's customs ask of it (its
    cathach)."""
    _roll_change(saga, tribunal, covenant, RollEntry(shows=showing))


def at_the_roll(tribunal: Tribunal, change: Callable[[], Any]) -> Command:
    """A change made in the hall to the roll: made while the roll is
    called, refused once it has been held."""
    if not at_roll_call(tribunal):
        return Refuse(
            "The roll call",
            "The roll has been called: who is present can't change now.",
        )
    return Act(change)


# -- the debate and the vote --

LEANINGS = (FOR, AGAINST, UNDECIDED)


def rng() -> random.Random:
    """The app's own world rolls at a meeting, such as a sortition or a
    lot, which no one at the table makes (tests replace it)."""
    return random.Random()


def _party(covenant: Covenant | Envoy, words: str) -> bool:
    name = covenant.name.strip().casefold()
    return bool(name) and name in words.casefold()


def leaning_why(
    saga: Saga,
    case: Case,
    covenant: Covenant | Envoy,
    tribunal: Tribunal | None = None,
) -> tuple[str, str]:
    """How a covenant leans on `case` before the debate, and why: a party
    votes its own side; any other leans by its magi's secret society, then
    by its attitude toward a troupe covenant that is a party (Warm or
    better with it, Wary or worse against it), and is otherwise undecided.
    An envoy has no attitudes: undecided unless a party. (A bloc's stance,
    such as a Rhine gild's, comes before the leaning: sigil_casting.)"""
    if _party(covenant, case.brought_by):
        return FOR, "it brings the case"
    if _party(covenant, case.against):
        return AGAINST, "the case is against it"
    if isinstance(covenant, Envoy):
        return UNDECIDED, "an ambassador sides with no one unless a party"
    # Its magi's secret society, as a faction.
    society = mystery_cults.cult_leaning(saga, case, covenant)
    if society is not None:
        side, why = society
        return (FOR if side == "brought_by" else AGAINST), why
    for player in world.player_covenants(saga):
        if player is covenant:
            continue
        side = FOR if _party(player, case.brought_by) else None
        if side is None and _party(player, case.against):
            side = AGAINST
        if side is None:
            continue
        score = world.attitude_score(world.attitude_toward(covenant, player.id))
        role = "brings it" if side == FOR else "defends"
        feeling = f"{world.attitude_word(score)} ({world.signed(score)})"
        if score > 0:
            return side, f"{feeling} toward {player.name}, which {role}"
        if score < 0:
            other = AGAINST if side == FOR else FOR
            return other, f"{feeling} toward {player.name}, which {role}"
    return UNDECIDED, "no settled view of either party"


def default_leaning(
    saga: Saga,
    case: Case,
    covenant: Covenant | Envoy,
    tribunal: Tribunal | None = None,
) -> str:
    return leaning_why(saga, case, covenant, tribunal)[0]


def leanings(
    saga: Saga, tribunal: Tribunal, meeting: Meeting, case: Case
) -> dict[str, str]:
    """Each voter's leaning on `case`, by id: as the vote was held, else
    the defaults."""
    kept = meeting.get("votes", {}).get(case.id, {}).get("leanings", {})
    return {
        c.id: kept.get(c.id) or default_leaning(saga, case, c, tribunal)
        for c in voters(saga, tribunal, meeting)
    }


def debate_of(meeting: Meeting, case: Case) -> dict[str, Any] | None:
    return meeting.get("debates", {}).get(case.id)


def settled(meeting: Meeting, case: Case) -> bool:
    """Whether `case` was settled at the private hearing: it is neither
    debated nor voted on."""
    return bool((debate_of(meeting, case) or {}).get("settled"))


def certamen_winner(meeting: Meeting, case: Case) -> str | None:
    """Who won the certamen fought in the place of `case`'s debate (FOR
    the prosecution, AGAINST the defence), which binds the case with no
    vote (HoH: Societates p. 92); None when it was not heard so."""
    held_debate = debate_of(meeting, case) or {}
    if held_debate.get("heard_by") != debate.BY_CERTAMEN:
        return None
    return held_debate.get("certamen") or None


def strength(meeting: Meeting, case: Case) -> tuple[str | None, int]:
    """Who won the debate (FOR the prosecution or proposer, AGAINST the
    defence, None for none yet or a tie) and its Argument Strength,
    after a proposal's penalty."""
    held_debate = debate_of(meeting, case)
    if held_debate is None or held_debate.get("settled"):
        return None, 0
    lost = held_debate.get("lost", [0, 0])
    if lost[0] == lost[1]:
        return None, 0
    side = FOR if lost[0] < lost[1] else AGAINST
    margin = abs(lost[0] - lost[1])
    if case.kind == "motion" and side == FOR:
        margin += debate.proposal_penalty(
            held_debate.get("proposal", ""), held_debate.get("forum", debate.LOCAL)
        )
    return (side, margin) if margin > 0 else (None, 0)


@dataclass(frozen=True)
class Called:
    """One covenant's (or envoy's) votes as the Praeco calls it: how many
    for, against and abstaining (the undecided abstain at the count), how
    many of them the debate swayed, the tally of the hall so far, and each
    voting seat's cast, in the order of its seats."""

    covenant: Covenant | Envoy
    votes: int
    yes: int
    no: int
    abstain: int
    swayed: int
    tally: tuple[int, int, int]
    casts: tuple[Cast, ...] = ()


def _room(
    saga: Saga,
    tribunal: Tribunal,
    meeting: Meeting,
    case: Case,
    leaning: dict[str, str] | None,
) -> Room:
    """What each seat is cast from: each voter's leaning (`leaning`, else
    as the vote was held or by default) and why, and the blocs."""
    members = voters(saga, tribunal, meeting)
    lean = leaning if leaning is not None else leanings(saga, tribunal, meeting, case)
    whys: dict[str, str] = {}
    for voter in members:
        side, why = leaning_why(saga, case, voter, tribunal)
        same = lean.get(voter.id, side) == side
        whys[voter.id] = why if same else "as the storyguide set it"
    return Room(
        saga, tribunal, meeting, case, lean, whys, blocs.blocs_of(saga, tribunal)
    )


def seat_casts(
    saga: Saga,
    tribunal: Tribunal,
    meeting: Meeting,
    case: Case,
    leaning: dict[str, str] | None = None,
) -> list[tuple[Covenant | Envoy, list[Sigil], list[Cast]]]:
    """Each voter in the order of the roll, with its seats and how each
    seat that votes is cast on `case` (sigil_casting): the debate's victor
    winning the undecided seats it swayed and (from a Triumphant Victory)
    some of its opponents', first called first, and the rebels marked."""
    room = _room(saga, tribunal, meeting, case, leaning)
    held = held_by(saga, tribunal)
    found: list[tuple[Covenant | Envoy, list[Sigil], list[Cast]]] = []
    every: list[Cast] = []
    for voter in voters(saga, tribunal, meeting):
        seats = (
            envoy_seats(voter)
            if isinstance(voter, Envoy)
            else seats_of(saga, tribunal, meeting, voter, held)
        )
        casts = [
            sigil_casting.cast(room, s, i) for i, s in enumerate(seats) if not s.out
        ]
        found.append((voter, seats, casts))
        every += casts
    side, margin = strength(meeting, case)
    if side is not None:
        neutral, hostile = sigil_casting.counts(every, blocs.other_side(side))
        from_neutral, from_hostile = debate.swayed(margin, neutral, hostile)
        every = sigil_casting.sway(every, side, from_neutral, from_hostile)
    every = sigil_casting.with_rebels(every)
    at = 0
    for i, (voter, seats, casts) in enumerate(found):
        found[i] = (voter, seats, every[at : at + len(casts)])
        at += len(casts)
    return found


def call_the_vote(
    saga: Saga,
    tribunal: Tribunal,
    meeting: Meeting,
    case: Case,
    leaning: dict[str, str] | None = None,
) -> Iterator[Called]:
    """The vote on `case`, covenant by covenant in the order of the roll
    (Iterator), each seat cast as seat_casts says."""
    tally = [0, 0, 0]
    for voter, _seats, casts in seat_casts(saga, tribunal, meeting, case, leaning):
        yes = sum(1 for c in casts if c.side == FOR)
        no = sum(1 for c in casts if c.side == AGAINST)
        abstain = len(casts) - yes - no
        tally[0] += yes
        tally[1] += no
        tally[2] += abstain
        yield Called(
            voter,
            len(casts),
            yes,
            no,
            abstain,
            sum(1 for c in casts if c.swayed),
            (tally[0], tally[1], tally[2]),
            tuple(casts),
        )


def tally(
    saga: Saga,
    tribunal: Tribunal,
    meeting: Meeting,
    case: Case,
    leaning: dict[str, str] | None = None,
) -> tuple[int, int, int]:
    """For, against and abstaining, once every covenant is called."""
    final = (0, 0, 0)
    for called in call_the_vote(saga, tribunal, meeting, case, leaning):
        final = called.tally
    return final


def passes(votes: tuple[int, int, int], tie: str = "") -> bool | None:
    """Whether a vote carries: more for than against, or on a tie as the
    Praeco breaks it (None: a tie he hasn't broken yet)."""
    yes, no, _abstain = votes
    if yes != no:
        return yes > no
    if tie in (FOR, AGAINST):
        return tie == FOR
    return None


def kept_votes(kept: dict[str, Any]) -> tuple[int, int, int]:
    return kept["for"], kept["against"], kept.get("abstain", 0)


def vote_outcome(meeting: Meeting, case: Case) -> str:
    """ "Carried, 9 to 7" or "Failed, 4 to 10", as the vote went ("" with
    no vote held); a tie says the Praeco broke it."""
    kept = meeting.get("votes", {}).get(case.id)
    if kept is None:
        return ""
    word = "Carried" if passes(kept_votes(kept), kept.get("tie", "")) else "Failed"
    tied = " on the Praeco's casting vote" if kept["for"] == kept["against"] else ""
    return f"{word}, {kept['for']} to {kept['against']}{tied}"


def tally_text(votes: tuple[int, int, int], tie: str = "") -> str:
    """ "For 9, against 10, 4 abstaining: it fails"; on a tie, as the
    Praeco breaks it."""
    yes, no, abstain = votes
    outcome = passes(votes, tie)
    if yes == no and outcome is None:
        verdict = "a tie, for the Praeco to break"
    elif yes == no:
        verdict = f"a tie: the Praeco casts {'for' if outcome else 'against'} it, and {'it is carried' if outcome else 'it fails'}"
    else:
        verdict = "it is carried" if outcome else "it fails"
    rest = f", {abstain} abstaining" if abstain else ""
    return f"For {yes}, against {no}{rest}: {verdict}"


def tally_bar(votes: tuple[int, int, int], width: int = 30) -> str:
    """The tally as a bar: for, abstaining, against."""
    total = sum(votes) or 1
    yes = round(votes[0] * width / total)
    no = round(votes[1] * width / total)
    middle = max(0, width - yes - no)
    return "█" * yes + "░" * middle + "▓" * no


# -- the steps (Template Method) --


@dataclass
class Step:
    """One step of the order of business: its key in the record, what the
    list calls it and the day it is held. `fields`, `apply`, `text` and
    `guide` are the parts each kind fills in; holding a step (`hold`) is
    the same for all: its form, then the step marked held, the record
    saved with the saga, and the next step's form."""

    key: str
    title: str
    day: int

    def fields(
        self, saga: Saga, tribunal: Tribunal, meeting: Meeting
    ) -> list[DialogField]:
        return [_note_field(meeting, self.key)]

    def validate(self, meeting: Meeting, values: dict[str, Any]) -> str | None:
        return None

    def apply(
        self,
        saga: Saga,
        tribunal: Tribunal,
        meeting: Meeting,
        values: dict[str, Any],
    ) -> None:
        _keep_note(meeting, self.key, values)

    def text(self, saga: Saga, tribunal: Tribunal, meeting: Meeting) -> str:
        return _note_text(meeting, self.key)

    def under_way(self, meeting: Meeting) -> bool:
        """Whether saving it began something still going on (a debate
        played round by round): it is held once that ends, not before."""
        return False

    def sherds(self, meeting: Meeting) -> int | None:
        """The sherds in the jar while a name-one ballot's round is read
        (hall.jar_step): None for a step with no jar."""
        return None

    def save_label(self) -> str:
        return "Hold"

    def guide(
        self, saga: Saga, tribunal: Tribunal, meeting: Meeting
    ) -> tuple[str, str]:
        """What the app works out at this step, and what each thing
        entered changes (plain words; "" for nothing to say)."""
        return "", "Anything noted goes into the minutes."

    def minutes(
        self, saga: Saga, tribunal: Tribunal, meeting: Meeting
    ) -> tuple[str, str]:
        """What the minutes say of the step, and the numbers set in their
        margin (the step's Note is added to them)."""
        return "", ""

    def live(
        self,
        saga: Saga,
        tribunal: Tribunal,
        meeting: Meeting,
        values: dict[str, Any],
    ) -> str:
        """A line kept up to date under the form as it is filled in ("":
        none)."""
        return ""

    #: Whether the storyguide answers this step even when its form could
    #: be saved as it stands: a step that changes who votes, or holds an
    #: election or a judgement of its own. Quick hold stops at it.
    storyguide_decides: ClassVar[bool] = False

    def needs_answer(self, saga: Saga, tribunal: Tribunal, meeting: Meeting) -> bool:
        """Whether Quick hold stops here for the storyguide: the form as it
        stands can't be saved, or the step is theirs to decide and asks
        something besides a note."""
        fields = self.fields(saga, tribunal, meeting)
        try:
            values = saved_as_it_stands(fields)
        except FieldError:
            return True
        if self.validate(meeting, values) is not None:
            return True
        return self.storyguide_decides and any(
            f.kind != "info" and f.key != "note" for f in fields
        )

    def unattended_values(
        self, saga: Saga, tribunal: Tribunal, meeting: Meeting
    ) -> dict[str, Any]:
        """What Hold unattended saves the step's form with: the form as it
        stands (a step that changes who votes gives the book's default
        instead). Raises FieldError when that can't be saved."""
        return saved_as_it_stands(self.fields(saga, tribunal, meeting))

    def left_undone(self, saga: Saga, tribunal: Tribunal, meeting: Meeting) -> str:
        """What Hold unattended, having held the step, left for the
        storyguide to do, in plain words ("" for nothing): said with how
        each case ended."""
        return ""


def saved_as_it_stands(
    fields: list[DialogField], changes: dict[str, Any] | None = None
) -> dict[str, Any]:
    """A form saved as it opens (with `changes` made first), as the
    desktop saves it: each shown field's value, parsed. Raises FieldError
    for a field that is required and empty."""
    given = changes or {}

    def read(spec: DialogField) -> Any:
        value = given.get(spec.key, spec.value)
        return "" if value is None and spec.kind in PARSERS else value

    return result(fields, read)


def player_magi(saga: Saga, covenant: Covenant) -> list[Character]:
    """The covenant's magi a Player plays; in a saga with no Players named
    on anyone, the magi of the troupe's own covenants."""
    magi = world.covenant_magi(saga, covenant)
    if any(players.has_players(c.background) for c in saga.characters):
        return [m for m in magi if players.has_players(m.background)]
    return magi if covenant.played else []


def _note_field(meeting: Meeting, key: str) -> DialogField:
    return DialogField(
        "note",
        "Note",
        "area",
        meeting.get("notes", {}).get(key, ""),
        hint="Anything said or decided at this step, in your own words.",
    )


def _keep_note(meeting: Meeting, key: str, values: dict[str, Any]) -> None:
    note = (values.get("note") or "").strip()
    notes = meeting.setdefault("notes", {})
    if note:
        notes[key] = note
    else:
        notes.pop(key, None)


def _note_text(meeting: Meeting, key: str) -> str:
    note = meeting.get("notes", {}).get(key, "")
    return f"[$label]Note:[/] {escape(note)}" if note else ""


def _join(*parts: str) -> str:
    return "\n".join(p for p in parts if p)


class Opening(Step):
    """The day count, where it is held, and the day each case is heard."""

    def fields(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        cases = tribunal_sheet.heard_cases(tribunal)
        found = [
            DialogField(
                "place",
                "Held at",
                "text",
                meeting.get("place", ""),
                placeholder=tribunal.meeting_place.strip() or "a covenant",
            ),
            DialogField(
                "days",
                "Days",
                "int",
                days(meeting),
                required=True,
                hint="How long the meeting lasts; the last day is kept for "
                "the rulings and the closing.",
            ),
        ]
        if cases:
            found.append(DialogField("days_note", "", "info", "The day each is heard:"))
        found += [
            DialogField(
                f"day_{c.id}", c.title, "int", day_of(meeting, c), required=True
            )
            for c in cases
        ]
        return found

    def validate(self, meeting: Meeting, values: dict[str, Any]):
        count = values.get("days") or 0
        if count < 1:
            return "A meeting lasts at least a day."
        for key, value in values.items():
            if key.startswith("day_") and not 1 <= (value or 0) <= count:
                return f"Each case is heard on a day from 1 to {count}."
        return None

    def apply(
        self, saga: Saga, tribunal: Tribunal, meeting: Meeting, values: dict[str, Any]
    ):
        meeting["place"] = values.get("place", "")
        meeting["days"] = values["days"]
        meeting["day_of"] = {
            key.removeprefix("day_"): value
            for key, value in values.items()
            if key.startswith("day_")
        }

    def text(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        roll = ", ".join(c.name for c in tribunals.covenants_of(saga, tribunal))
        return _join(
            f"[$label]Held at:[/] {escape(meeting.get('place') or '(not set)')}",
            f"[$label]Days:[/] {days(meeting)}",
            f"[$label]The roll of covenants:[/] {escape(roll or '(none recorded)')}",
        )

    def save_label(self):
        return "Open"

    def guide(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        return (
            "Each case and motion is spread over the days but the last, in "
            "the order of the docket; the last day is kept for the rulings "
            "and the closing.",
            "Held at names the place in the Acta. Days sets how long the "
            "meeting lasts, and the day you give a case is the day its "
            "hearing and vote come in the order of business.",
        )

    def minutes(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        roll = ", ".join(c.name for c in tribunals.covenants_of(saga, tribunal))
        place = meeting.get("place") or ""
        at = f" at {place}" if place else ""
        count = days(meeting)
        words = f"The Tribunal opened{at} and the oaths were sworn."
        if roll:
            words += f" The roll of covenants was read: {roll}."
        return words, f"{count} day{'' if count == 1 else 's'}"


class Attendance(Step):
    """The roll call: each covenant's magi ticked present (or the whole
    covenant at once), how many of a sketch covenant's unnamed magi came,
    and the proxies each carries with the Presiding Quaesitor's ruling on
    them."""

    def fields(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        found: list[DialogField] = []
        credential = tribunal_packages.of(tribunal).credential
        for covenant in tribunals.covenants_of(saga, tribunal):
            cid = covenant.id
            name = covenant.name
            magi = world.covenant_magi(saga, covenant)
            here = named_present(saga, meeting, covenant)
            if credential:
                lacks = tribunal_packages.lacks_credential(saga, tribunal, covenant)
                found.append(
                    DialogField(
                        f"shows_{cid}",
                        f"{name}: shows its {credential}",
                        "check",
                        shows(saga, tribunal, meeting, covenant),
                        hint=f"{lacks}."
                        if lacks
                        else "Without it, its magi and "
                        "the proxies it carries have no vote.",
                    )
                )
            whole = len(here) == len(magi) and in_person(
                saga, meeting, covenant
            ) == world.votes(saga, covenant)
            if magi:
                found.append(
                    DialogField(
                        f"all_{cid}",
                        f"{name}: all present",
                        "check",
                        whole,
                        hint="Untick to tick its magi one by one.",
                    )
                )
            for magus in magi:
                role = ""
                if magus.id == tribunal.praeco_id:
                    role = " (Praeco: votes only to break a tie)"
                elif magus.id == tribunal.quaesitor_id:
                    role = " (Presiding Quaesitor: no vote)"
                found.append(
                    DialogField(
                        f"present_{cid}_{magus.id}",
                        f"{escape(magus.name)}{role}",
                        "check",
                        magus in here,
                        show_if=lambda v, cid=cid: not v.get(f"all_{cid}"),
                    )
                )
            if covenant.unnamed_magi:
                kept = _attendance(meeting, covenant)
                unnamed = (
                    int(kept.get("unnamed") or 0)
                    if "present" in kept
                    else covenant.unnamed_magi
                )
                found.append(
                    DialogField(
                        f"unnamed_{cid}",
                        f"{name}: unnamed magi present",
                        "int",
                        unnamed,
                        hint=f"Of its {covenant.unnamed_magi} magi not named.",
                        show_if=lambda v, cid=cid, named=bool(magi): (
                            not named or not v.get(f"all_{cid}")
                        ),
                    )
                )
            found += [
                DialogField(
                    f"proxies_{cid}",
                    f"{name}: proxies",
                    "int",
                    carried(tribunal, meeting, covenant),
                    hint="The sigils it carries for magi not in the hall.",
                ),
                DialogField(
                    f"ruling_{cid}",
                    f"{name}: Quaesitor",
                    "select",
                    ruling(meeting, covenant),
                    options=pairs(RULINGS),
                    required=True,
                    hint="Whether the Presiding Quaesitor allows its proxies.",
                    show_if=lambda v, cid=cid: (v.get(f"proxies_{cid}") or 0) > 0,
                ),
            ]
        if not found:
            found.append(
                DialogField(
                    "none", "", "info", "No covenant belongs to this Tribunal yet."
                )
            )
        return found

    def validate(self, meeting: Meeting, values: dict[str, Any]):
        if any(
            (v or 0) < 0
            for k, v in values.items()
            if k.startswith(("unnamed_", "proxies_"))
        ):
            return "Magi present and proxies can't be fewer than none."
        return None

    def unattended_values(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        # Held unattended, no player magus is in the hall: their sigils
        # come only by proxy (HoH: TL p. 48).
        fields = self.fields(saga, tribunal, meeting)
        stands = {f.key: f.value for f in fields}
        changes: dict[str, Any] = {}
        for covenant in tribunals.covenants_of(saga, tribunal):
            cid = covenant.id
            absent = {m.id for m in player_magi(saga, covenant)}
            if not absent:
                continue
            # "All present" unticked: the rest of its magi keep the
            # attendance the form gave them.
            everyone = bool(stands.get(f"all_{cid}"))
            changes[f"all_{cid}"] = False
            for magus in world.covenant_magi(saga, covenant):
                key = f"present_{cid}_{magus.id}"
                here = everyone or bool(stands.get(key))
                changes[key] = here and magus.id not in absent
        return saved_as_it_stands(fields, changes)

    def apply(
        self, saga: Saga, tribunal: Tribunal, meeting: Meeting, values: dict[str, Any]
    ):
        attendance = meeting.setdefault("attendance", {})
        for covenant in tribunals.covenants_of(saga, tribunal):
            cid = covenant.id
            proxies = values.get(f"proxies_{cid}") or 0
            everyone = bool(values.get(f"all_{cid}"))
            magi = world.covenant_magi(saga, covenant)
            here = [
                m.id for m in magi if everyone or values.get(f"present_{cid}_{m.id}")
            ]
            unnamed = (
                covenant.unnamed_magi
                if everyone or f"unnamed_{cid}" not in values
                else min(values[f"unnamed_{cid}"] or 0, covenant.unnamed_magi)
            )
            attendance[cid] = {
                "present": here,
                "unnamed": unnamed,
                "absent": world.votes(saga, covenant) - len(here) - unnamed,
                "proxies": proxies,
                "ruling": values.get(f"ruling_{cid}") or ALLOWED,
            }
            if f"shows_{cid}" in values:
                attendance[cid]["shows"] = bool(values[f"shows_{cid}"])
            if proxies:
                tribunal.proxies[cid] = proxies
            else:
                tribunal.proxies.pop(cid, None)

    def text(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        return _join(
            f"[$label]Present:[/] {escape(present_text(saga, tribunal, meeting))}",
            f"[$label]Quorum:[/] {escape(quorum(saga, tribunal, meeting))}",
        )

    def save_label(self):
        return "Call the roll"

    def guide(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        return (
            "The votes in the hall: one for each magus present and each "
            "proxy the Presiding Quaesitor allows. The Praeco and the "
            "Presiding Quaesitor don't vote (the Praeco breaks a tie). The "
            "quorum: twelve magi in person from four covenants, and a "
            "Quaesitor.",
            "Who you tick present can speak at the hearings and votes; "
            "proxies add votes but never a voice. The proxies are kept on "
            "the roster for the next meeting.",
        )

    def minutes(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        lines = []
        credential = tribunal_packages.of(tribunal).credential
        for covenant in tribunals.covenants_of(saga, tribunal):
            if not shows(saga, tribunal, meeting, covenant):
                lines.append(
                    f"{covenant.name} did not show its {credential}, and was "
                    "not represented."
                )
                continue
            gone = absent(saga, meeting, covenant)
            if gone:
                missing = [
                    m.name
                    for m in world.covenant_magi(saga, covenant)
                    if m not in named_present(saga, meeting, covenant)
                ]
                who = f" ({', '.join(missing)})" if missing else ""
                lines.append(f"{covenant.name}: {gone} absent{who}.")
            proxies = carried(tribunal, meeting, covenant)
            if proxies:
                ruled = (
                    "allowed"
                    if ruling(meeting, covenant) == ALLOWED
                    else "set aside by the Presiding Quaesitor"
                )
                lines.append(
                    f"{covenant.name} carried {proxies} "
                    f"prox{'y' if proxies == 1 else 'ies'}, {ruled}."
                )
        return (
            " ".join(lines) or "Every magus answered the roll.",
            present_text(saga, tribunal, meeting),
        )


#: Who can speak at a hearing besides the magi present: a Guernicus
#: advocate defends an absent accused, the Presiding Quaesitor prosecutes
#: a high crime no one else will, and a motion's proposer debates the
#: whole Tribunal (HoH: True Lineages, Tribunal Procedures; HoH:
#: Societates, Proposal Cases). A name entered before speakers were
#: chosen is kept as entered.
ADVOCATE, QUAESITOR, THE_TRIBUNAL, AS_ENTERED = (
    "@advocate",
    "@quaesitor",
    "@tribunal",
    "@as:",
)
_SPEAKERS = {
    ADVOCATE: "A Guernicus advocate",
    QUAESITOR: "The Presiding Quaesitor",
    THE_TRIBUNAL: "The Tribunal",
}


def speaker_name(saga: Saga, value: str) -> str:
    """Who `value` (a speaker choice) names."""
    if value in _SPEAKERS:
        return _SPEAKERS[value]
    if value.startswith(AS_ENTERED):
        return value.removeprefix(AS_ENTERED)
    found = saga.character(value)
    return found.name if found is not None else value


def speaker_options(
    saga: Saga, tribunal: Tribunal, meeting: Meeting, case: Case, side: str
) -> list[tuple[str, str]]:
    """Who can speak for (FOR) or against (AGAINST) `case`: the magi
    present, then the Presiding Quaesitor (prosecuting a charge), a
    Guernicus advocate (defending one) or the Tribunal (opposing a
    motion), and a name the case had before."""
    found = [
        (f"{escape(m.name)} ({escape(c.name)})", m.id)
        for m, c in magi_present(saga, tribunal, meeting)
    ]
    motion = case.kind == "motion"
    if side == FOR and not motion:
        quaesitor = saga.character(tribunal.quaesitor_id)
        if quaesitor is None:
            found.append((_SPEAKERS[QUAESITOR], QUAESITOR))
        elif quaesitor.id not in [v for _l, v in found]:
            found.append(
                (f"{escape(quaesitor.name)}, Presiding Quaesitor", quaesitor.id)
            )
    if side == AGAINST:
        special = THE_TRIBUNAL if motion else ADVOCATE
        found.append((_SPEAKERS[special], special))
    before = (case.prosecutor if side == FOR else case.defender).strip()
    if before and not any(speaker_name(saga, v) == before for _l, v in found):
        found.append((f"{escape(before)} (as entered)", AS_ENTERED + before))
    return found


def _magus_named(saga: Saga, words: str) -> Character | None:
    found = _character(saga, words)
    return found if found is not None and found.type == "magus" else None


def default_speaker(
    saga: Saga, tribunal: Tribunal, meeting: Meeting, case: Case, side: str
) -> str:
    """Who speaks unless the storyguide says otherwise: as the hearing was
    held, else the case's speaker, else the magus (or a magus of the
    covenant) the case names, else the Quaesitor prosecuting, a Guernicus
    advocate defending an absent accused, and the Tribunal opposing a
    motion; "" for a motion no one present can speak for."""
    options = [v for _l, v in speaker_options(saga, tribunal, meeting, case, side)]
    index = 0 if side == FOR else 1
    kept = (debate_of(meeting, case) or {}).get("speakers")
    if kept and kept[index] in options:
        return kept[index]
    before = (case.prosecutor if side == FOR else case.defender).strip()
    named = _character(saga, before) if before else None
    if named is not None and named.id in options:
        return named.id
    if before and AS_ENTERED + before in options:
        return AS_ENTERED + before
    words = case.brought_by if side == FOR else case.against
    here = magi_present(saga, tribunal, meeting)
    magus = _magus_named(saga, words) if words.strip() else None
    if magus is not None and magus.id in options:
        return magus.id
    if magus is None and words.strip():
        for m, c in here:
            if _party(c, words):
                return m.id
    if side == AGAINST:
        return THE_TRIBUNAL if case.kind == "motion" else ADVOCATE
    if QUAESITOR in options:
        return QUAESITOR
    return options[0] if options else ""


def unscored(saga: Saga, options: list[tuple[str, str]]) -> set[str]:
    """The speakers among `options` with no scores written down: they
    debate at a skill."""
    found = set()
    for _label, value in options:
        character = saga.character(value)
        if character is None or not debate.has_scores(character):
            found.add(value)
    return found


def _skill(value: str) -> str:
    return debate.ABLE if value in (ADVOCATE, QUAESITOR) else debate.MIDDLING


def _between_magi(saga: Saga, case: Case) -> bool:
    """Whether a case is brought by one magus of the saga against another:
    a personal charge, which certamen may decide (HoH:S p. 92)."""
    magi = {c.name.strip().casefold() for c in saga.characters if c.type == "magus"}
    by, on = case.brought_by.strip().casefold(), case.against.strip().casefold()
    return by in magi and on in magi and by != on


def _debated(values: dict[str, Any]) -> bool:
    """Whether the hearing is a debate: not settled in private, nor left to
    certamen."""
    return not values.get("settled") and values.get("heard_by") != debate.BY_CERTAMEN


def _proposal_fields(kept: dict[str, Any]) -> list[DialogField]:
    """What a motion proposes, and which body it changes."""
    return [
        DialogField(
            "proposal",
            "Proposal",
            "select",
            kept.get("proposal") or "Clarification",
            options=pairs(debate.PROPOSALS),
            required=True,
            hint="An Addition costs it 1 Argument Strength, an "
            "Alteration of the Code 3.",
        ),
        DialogField(
            "forum",
            "Changes",
            "select",
            kept.get("forum") or debate.LOCAL,
            options=[(words, value) for value, words in debate.PROPOSAL_FORUMS.items()],
            required=True,
            hint="A regional Tribunal changes only its Peripheral Code, "
            "but may recommend the proposal to the next Grand Tribunal.",
        ),
    ]


def _debate_fields(kept: dict[str, Any]) -> list[DialogField]:
    """The rounds, the defence's testimony and the levels each side lost
    (blank: rolled)."""
    entered = kept.get("entered") and not kept.get("settled")
    return [
        DialogField(
            "rounds",
            "Rounds",
            "int",
            kept.get("rounds") or debate.DEFAULT_ROUNDS,
            required=True,
            hint=f"The praeco allows 1 to {debate.MAX_ROUNDS}; a side "
            f"that loses {debate.KNOCKED_OUT} levels ends it.",
            show_if=_debated,
        ),
        DialogField(
            "defence_testimony",
            "Defence testimony",
            "area",
            kept.get("defence_testimony", ""),
            hint="One a line, as the case's Evidence is for the "
            "prosecution: a peer's +3, an apprentice's +2, any other "
            "+1, and +3 more if a Quaesitor examined it.",
            show_if=_debated,
        ),
        DialogField(
            "lost_for",
            "Levels lost (for)",
            "optint",
            kept.get("lost", [None, None])[0] if entered else None,
            hint="Leave both blank to roll the debate; for certamen on "
            "one point, the Fatigue levels each lost in it.",
            show_if=_debated,
        ),
        DialogField(
            "lost_against",
            "Levels lost (against)",
            "optint",
            kept.get("lost", [None, None])[1] if entered else None,
            show_if=_debated,
        ),
    ]


class Hearing(Step):
    """A charge or appeal debated between its prosecutor and defender, or
    a motion between one who speaks for it and one against: the speakers
    (chosen from the magi present, a Guernicus advocate, the Presiding
    Quaesitor or the Tribunal), the rounds the praeco allows, and each
    side's debate Fatigue levels lost, entered or (left blank) rolled by
    the Societates rules with the case's evidence as the prosecution's
    testimony. A charge may instead be settled at the private hearing."""

    def __init__(self, case: Case, day: int) -> None:
        motion = case.kind == "motion"
        title = f"Motion: {case.title}" if motion else case.title
        super().__init__(f"case:{case.id}", title, day)
        self.case = case
        #: Why certamen can't take the debate's place ("": it may), as the
        #: form last worked it out.
        self.certamen_bar = debate.binding_certamen_bar(
            case.kind, case.charge, between_magi=True
        )

    def fields(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        case = self.case
        kept = debate_of(meeting, case) or {}
        self.certamen_bar = debate.binding_certamen_bar(
            case.kind, case.charge, between_magi=_between_magi(saga, case)
        )
        found: list[DialogField] = []
        if case.kind != "motion":
            found += self._how_heard_fields(kept)
        found += self._speaker_fields(saga, tribunal, meeting, kept)
        if case.kind == "motion":
            found += _proposal_fields(kept)
        argued = _polemic_words(saga, tribunal, case)
        if argued:
            found.append(DialogField("polemic", "Arguments", "info", argued))
        found += _debate_fields(kept)
        return [*found, _note_field(meeting, self.key)]

    def _how_heard_fields(self, kept: dict[str, Any]) -> list[DialogField]:
        """Whether the charge is settled in private, and if not, whether it
        is debated or left to certamen (and who won it)."""
        heard_by = {
            key: label
            for key, label in debate.HEARD_BY.items()
            if key != debate.BY_CERTAMEN or not self.certamen_bar
        }
        if kept.get("heard_by") == debate.BY_CERTAMEN:
            # A hearing already decided by certamen keeps its choice.
            heard_by[debate.BY_CERTAMEN] = debate.HEARD_BY[debate.BY_CERTAMEN]
        return [
            DialogField(
                "settled",
                "Settled in private",
                "check",
                bool(kept.get("settled")),
                hint="Both sides accept the Presiding Quaesitor's ruling: "
                "it is neither debated nor voted on.",
            ),
            DialogField(
                "heard_by",
                "Heard by",
                "select",
                kept.get("heard_by") or debate.BY_DEBATE,
                options=[(label, key) for key, label in heard_by.items()],
                required=True,
                hint=(
                    "Certamen in the debate's place binds a personal charge "
                    "between two magi, however persuasive the loser"
                    if not self.certamen_bar
                    else "Not certamen in its place: " + escape(self.certamen_bar)
                )
                + " On one point of a case, certamen doesn't win the vote: "
                "enter the Fatigue levels each lost.",
                show_if=lambda v: not v.get("settled"),
            ),
            DialogField(
                "certamen",
                "Certamen won by",
                "select",
                kept.get("certamen") or None,
                options=[("The prosecution", FOR), ("The defence", AGAINST)],
                show_if=lambda v: (
                    not v.get("settled") and v.get("heard_by") == debate.BY_CERTAMEN
                ),
            ),
        ]

    def _speaker_fields(
        self, saga: Saga, tribunal: Tribunal, meeting: Meeting, kept: dict[str, Any]
    ) -> list[DialogField]:
        """For each side: who speaks, the skill they debate as (asked only
        for a speaker with no scores) and the thesis they argue."""
        case = self.case
        motion = case.kind == "motion"
        skills = kept.get("skills") or ["", ""]
        found: list[DialogField] = []
        for index, (side, key, label) in enumerate(
            (
                (FOR, "prosecutor", "Speaks for it" if motion else "Prosecutor"),
                (AGAINST, "defender", "Speaks against it" if motion else "Defender"),
            )
        ):
            options = speaker_options(saga, tribunal, meeting, case, side)
            chosen = default_speaker(saga, tribunal, meeting, case, side)
            lacking = unscored(saga, options)
            found += [
                DialogField(
                    key,
                    label,
                    "select",
                    chosen,
                    options=options,
                    required=True,
                    hint="The magi present, or "
                    + (
                        "the Presiding Quaesitor."
                        if side == FOR
                        else "the Tribunal itself."
                        if motion
                        else "a Guernicus advocate for an accused who is absent."
                    ),
                ),
                DialogField(
                    f"skill_{key}",
                    f"{label}: debates as",
                    "select",
                    skills[index] or _skill(chosen),
                    options=pairs(tuple(debate.SKILLS)),
                    required=True,
                    hint="No scores are written down for them: how well they debate.",
                    show_if=lambda v, key=key, lacking=lacking: (
                        _debated(v) and v.get(key) in lacking
                    ),
                ),
                DialogField(
                    f"thesis_{key}",
                    f"{label}: argues",
                    "select",
                    (kept.get("theses") or [debate.GOOD_FAITH] * 2)[index]
                    or debate.GOOD_FAITH,
                    options=[(words, value) for value, words in debate.THESES.items()],
                    hint="A flawed or despised thesis starts the debate levels "
                    "down; one argued knowing it false loses the speaker's "
                    "Truthful Trait from each Defence Total.",
                    show_if=_debated,
                ),
            ]
        return found

    def validate(self, meeting: Meeting, values: dict[str, Any]):
        if values.get("settled"):
            return None
        heard_by = values.get("heard_by") or debate.BY_DEBATE
        if heard_by == debate.BY_CERTAMEN:
            kept = debate_of(meeting, self.case) or {}
            if self.certamen_bar and kept.get("heard_by") != debate.BY_CERTAMEN:
                return self.certamen_bar
            if values.get("certamen") not in (FOR, AGAINST):
                return "Say who won the certamen."
            return None
        if heard_by == debate.ON_A_POINT and values.get("lost_for") is None:
            return "Enter the Fatigue levels each side lost in the certamen."
        if not 1 <= (values.get("rounds") or 0) <= debate.MAX_ROUNDS:
            return f"A debate runs 1 to {debate.MAX_ROUNDS} rounds."
        entered = [values.get("lost_for"), values.get("lost_against")]
        if (entered[0] is None) != (entered[1] is None):
            return "Enter both sides' levels lost, or neither to roll."
        if any(v is not None and not 0 <= v <= debate.KNOCKED_OUT for v in entered):
            return f"A side loses 0 to {debate.KNOCKED_OUT} levels."
        if values.get("prosecutor") and values.get("prosecutor") == values.get(
            "defender"
        ):
            return "One magus can't speak for both sides."
        return None

    def apply(
        self, saga: Saga, tribunal: Tribunal, meeting: Meeting, values: dict[str, Any]
    ):
        case = self.case
        speakers = [values.get("prosecutor") or "", values.get("defender") or ""]
        skills = [
            values.get("skill_prosecutor") or _skill(speakers[0]),
            values.get("skill_defender") or _skill(speakers[1]),
        ]
        case.prosecutor = speaker_name(saga, speakers[0]) if speakers[0] else ""
        case.defender = speaker_name(saga, speakers[1]) if speakers[1] else ""
        defence = values.get("defence_testimony", "")
        record: dict[str, Any] = {
            "speakers": speakers,
            "skills": skills,
            "rounds": values.get("rounds") or debate.DEFAULT_ROUNDS,
            "defence_testimony": defence,
            "proposal": values.get("proposal", ""),
            "forum": values.get("forum") or debate.LOCAL,
            "heard_by": values.get("heard_by") or debate.BY_DEBATE,
            "theses": [
                values.get("thesis_prosecutor") or debate.GOOD_FAITH,
                values.get("thesis_defender") or debate.GOOD_FAITH,
            ],
        }
        if values.get("settled"):
            record |= {"settled": True, "lost": [0, 0], "entered": False, "lines": []}
            record["heard_by"] = debate.BY_DEBATE
            meeting.get("votes", {}).pop(case.id, None)
        elif record["heard_by"] == debate.BY_CERTAMEN:
            record |= {
                "certamen": values.get("certamen"),
                "lost": [0, 0],
                "entered": False,
                "lines": [],
            }
            meeting.get("votes", {}).pop(case.id, None)
        elif values.get("lost_for") is not None:
            record |= {
                "lost": [values["lost_for"], values["lost_against"]],
                "entered": True,
                "lines": [],
            }
        else:
            # Played a round at a time from here (begin_debate), each
            # side's dice a roll of its own.
            record |= {
                "entered": False,
                "lines": [],
                "polemic": list(polemic.case_bonuses(saga, tribunal, case)),
            }
            begin_debate(saga, tribunal, meeting, case, record)
        meeting.setdefault("debates", {})[case.id] = record
        _keep_note(meeting, self.key, values)
        if _debating(record):
            # Held again: it isn't held until its debate ends.
            done = meeting.get("done", [])
            if self.key in done:
                done.remove(self.key)
            return Then(_resume(saga, tribunal, case))
        if not record.get("settled"):
            _record_outcome(tribunal, meeting, case)
        return None

    def under_way(self, meeting: Meeting) -> bool:
        return _debating(debate_of(meeting, self.case))

    def needs_answer(self, saga: Saga, tribunal: Tribunal, meeting: Meeting) -> bool:
        # The storyguide hears each case: its speakers, rounds and dice.
        return True

    def text(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        # The details panel names the step: the case's own heading goes.
        lines = tribunal_sheet.case_text(saga, tribunal, self.case).split("\n")
        return _join(
            debate_text(meeting, self.case),
            *lines[1:],
            _note_text(meeting, self.key),
        )

    def guide(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        motion = self.case.kind == "motion"
        certamen = (
            ""
            if motion
            else " Certamen in the debate's place decides a personal charge "
            "between two magi with no vote (not an appeal, nor a violation of "
            "the Code: DE p. 230)."
        )
        cost = (
            " A motion's proposer loses 1 of it for an Addition to the Code, "
            "3 for an Alteration, and 1 more at the Grand Tribunal."
            if motion
            else ""
        )
        settle = (
            ""
            if motion
            else " Settled at the private hearing: no debate and no vote; "
            "the ruling says how it was settled."
        )
        return (
            "Left blank, the debate is played round by round "
            "(HoH: Societates): before each round each side chooses its "
            "Attack Ability (Folk Ken, Intrigue or Artes Liberales, with "
            "Communication) and Defence Ability (Charm, Guile or Leadership, "
            "with Intelligence), and any testimony, and you may set a "
            "modifier on each side; then each side's dice are rolled for you "
            "or entered. The case's Evidence backs the prosecution and the "
            "Defence testimony the defence, each used once. End debate stops "
            "it early. The side that loses fewer levels wins, "
            "and the difference is its Argument Strength, which sways the "
            "undecided votes at the vote. A thesis argued in bad faith or "
            "despised starts behind, and a motion the Tribunal opposes is "
            "questioned by a different magus present each round." + cost,
            "The speakers' own scores count; one with none written down "
            "debates at the skill you give (Middling, Able or Formidable). "
            "More rounds give the better speaker more chances. Entering both "
            "levels lost replaces the debate." + settle + certamen,
        )

    def minutes(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        case = self.case
        if settled(meeting, case):
            return (
                f"{case.title} was settled before the Presiding Quaesitor at "
                "the private hearing, and not heard in the hall.",
                "settled",
            )
        won = certamen_winner(meeting, case)
        if won is not None:
            winner = case.prosecutor if won == FOR else case.defender
            winner = winner or ("The prosecution" if won == FOR else "The defence")
            return (
                f"{case.title} was decided by certamen in the place of a "
                f"debate, which {winner} won; its result binds the case.",
                "by certamen",
            )
        side, margin = strength(meeting, case)
        words = (
            f"{case.prosecutor or 'Its speaker'} spoke for {case.title}; "
            f"{case.defender or 'none'} against."
        )
        if side is not None:
            winner = case.prosecutor if side == FOR else case.defender
            winner = winner or ("Its side" if side == FOR else "The other side")
            words += f" {winner} carried the hall ({debate.sway(margin)[0]})."
        else:
            words += " Neither carried the hall."
        forum = (debate_of(meeting, case) or {}).get("forum")
        if case.kind == "motion" and forum == debate.RECOMMENDED:
            words += (
                " If carried, it is recommended to the Grand Tribunal of "
                f"{next_grand_tribunal(int(meeting.get('year') or saga.current_year))}."
            )
        lost = (debate_of(meeting, case) or {}).get("lost", [0, 0])
        return words, f"levels {lost[0]}–{lost[1]}"


def _lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


#: A hearing's sides as an argument names them.
_POLEMIC_SIDES = {FOR: "for", AGAINST: "against"}


def _polemic_words(saga: Saga, tribunal: Tribunal, case: Case) -> str:
    """The arguments circulated for and against `case` and the bonus each
    side gains from them on every Attack and Defense (Transforming Mythic
    Europe p. 31); "" for none."""
    argued = polemic.arguments_for(tribunal, case)
    if not argued:
        return ""
    bonuses = polemic.case_bonuses(saga, tribunal, case)
    names = ", ".join(escape(a.topic) for a in argued)
    return (
        f"{names}: {polemic.signed(bonuses[0])} for it, "
        f"{polemic.signed(bonuses[1])} against it, on every Attack and Defense "
        "(Transforming Mythic Europe p. 31)."
    )


def _character(saga: Saga, name: str) -> Character | None:
    wanted = name.strip().casefold()
    if not wanted:
        return None
    return next((c for c in saga.characters if c.name.casefold() == wanted), None)


def debate_text(meeting: Meeting, case: Case) -> str:
    """The debate's outcome, and each round as it went."""
    held_debate = debate_of(meeting, case)
    if held_debate is None:
        return ""
    debated = not held_debate.get("settled") and certamen_winner(meeting, case) is None
    rounds = held_debate.get("lines", []) if debated else []
    return _join(debate_outcome(meeting, case), *(escape(line) for line in rounds))


def debate_outcome(meeting: Meeting, case: Case) -> str:
    """How the debate came out, without its rounds: settled, decided by
    certamen, or the levels lost and who carries the hall ("" with no
    hearing saved)."""
    held_debate = debate_of(meeting, case)
    if held_debate is None:
        return ""
    if held_debate.get("settled"):
        return (
            "[$label]Settled at the private hearing:[/] neither debated nor voted on."
        )
    won = certamen_winner(meeting, case)
    if won is not None:
        winner = case.prosecutor if won == FOR else case.defender
        winner = winner or ("the prosecution" if won == FOR else "the defence")
        return (
            f"[$label]Decided by certamen:[/] {escape(winner)} won; the result "
            "binds the case, with no vote."
        )
    lost = held_debate.get("lost", [0, 0])
    sides = f"{case.prosecutor or 'For'} lost {lost[0]}, {case.defender or 'against'} {lost[1]}"
    side, margin = strength(meeting, case)
    if side is None:
        outcome = "neither carries the hall"
    else:
        name, neutral, hostile = debate.sway(margin)
        winner = case.prosecutor if side == FOR else case.defender
        won = f"{neutral}% of the undecided votes"
        if hostile:
            won += f" and {hostile}% of the other side's"
        outcome = (
            f"{winner or side} wins with an Argument Strength of {margin} "
            f"({name}): {won}"
        )
    argued = held_debate.get("polemic") or [0, 0]
    texts = (
        f"[$label]Polemic:[/] {polemic.signed(argued[0])} for it, "
        f"{polemic.signed(argued[1])} against it, on every Attack and Defense."
        if any(argued)
        else ""
    )
    return _join(
        f"[$label]The debate:[/] {escape(sides)} levels; {escape(outcome)}.",
        texts,
    )


# -- a debate played round by round (HoH: Societates pp. 90-92) --
#
# A small State machine: the record's "progress" (DebateProgress) says
# where the debate stands, and each command plays its next part. Before a
# round each side chooses its tactics and the storyguide may set a
# modifier on each (the round panel); then each side's dice are a roll of
# their own through the wrapper (table_rolls.rolled), so nothing an earlier
# round drew can move a later round's faces; the second roll plays the
# round. It ends at its planned rounds, at a knockout, or when the
# storyguide ends it; the hearing is held then.


def begin_debate(
    saga: Saga,
    tribunal: Tribunal,
    meeting: Meeting,
    case: Case,
    record: dict[str, Any],
) -> None:
    """Start `record`'s debate: each side's levels lost from its thesis,
    and (unless a side is beaten before it begins) its progress."""
    speaking, _ids = _speaking(saga, tribunal, meeting, case, record, 1)
    record["lost"] = [debate.starting_levels(side) for side in speaking]
    if debate.KNOCKED_OUT in record["lost"]:
        return
    progress: DebateProgress = {
        "played": 0,
        "testimony": [
            _lines(case.evidence),
            _lines(record.get("defence_testimony", "")),
        ],
        "used": [[], []],
        "chosen": False,
        "tactics": [],
        "throws": [(), ()],
    }
    record["progress"] = progress


def debate_under_way(tribunal: Tribunal) -> Case | None:
    """The case being heard whose debate is being played, round by round,
    if any."""
    meeting = tribunal.meeting
    if meeting is None:
        return None
    return next(
        (
            case
            for case in tribunal_sheet.heard_cases(tribunal)
            if _debating(debate_of(meeting, case))
        ),
        None,
    )


def _debating(record: dict[str, Any] | None) -> bool:
    """Whether `record` is a debate still being played."""
    return "progress" in (record or {})


def _round_number(record: dict[str, Any]) -> int:
    """The round the debate on `record` plays next."""
    return _progress(record)["played"] + 1


def _planned(record: dict[str, Any]) -> int:
    """The rounds the storyguide set for the debate on `record`."""
    return int(record.get("rounds") or debate.DEFAULT_ROUNDS)


def _ended_line(played: int) -> str:
    """The praeco's word ending a debate after `played` rounds."""
    return f"after round {played}" if played else "before its first round"


def debate_so_far(saga: Saga, tribunal: Tribunal) -> str:
    """The debate under way, for the case panel over its rows: the round
    next and the levels lost ("" with none under way). A motion's planned
    length is the storyguide's alone (HoH: Societates p. 92), so it isn't
    shown for one."""
    case = debate_under_way(tribunal)
    if case is None or tribunal.meeting is None:
        return ""
    record = debate_of(tribunal.meeting, case) or {}
    number = _round_number(record)
    planned = "" if case.kind == "motion" else f" of {_planned(record)}"
    lost = record.get("lost", [0, 0])
    names = [escape(speaker_name(saga, value)) for value in record["speakers"]]
    return (
        f"[$label]Next:[/] round {number}{planned}. [$label]Levels lost:[/] "
        f"{names[0]} {lost[0]}, {names[1]} {lost[1]}."
    )


def _progress(record: dict[str, Any]) -> DebateProgress:
    progress: DebateProgress = record["progress"]
    return progress


def _panel(
    saga: Saga,
    tribunal: Tribunal,
    meeting: Meeting,
    case: Case,
    speakers: list[str],
) -> list[Character]:
    """A motion opposed by the Tribunal itself: the magi present but its
    proposer, who question it in turn, a different one each round (HoH:
    Societates p. 92); none for any other hearing."""
    if case.kind != "motion" or speakers[1] != THE_TRIBUNAL:
        return []
    return [m for m, _c in magi_present(saga, tribunal, meeting) if m.id != speakers[0]]


def _speaking(
    saga: Saga,
    tribunal: Tribunal,
    meeting: Meeting,
    case: Case,
    record: dict[str, Any],
    number: int,
) -> tuple[tuple[debate.Debater, debate.Debater], tuple[str, str]]:
    """The two sides speaking in round `number`, as debaters arguing their
    theses with their polemic bonus, and the character whose dice each
    side's are ("" for none: the storyguide's). In a motion the Tribunal
    opposes, the second is that round's questioner, at the Tribunal's
    skill when no scores are written down."""
    speakers, skills, theses = record["speakers"], record["skills"], record["theses"]
    argued = record.get("polemic") or [0, 0]
    panel = _panel(saga, tribunal, meeting, case, speakers)
    who: list[tuple[str, Character | None]] = [
        (speaker_name(saga, value), saga.character(value)) for value in speakers
    ]
    if panel:
        member = panel[(number - 1) % len(panel)]
        who[1] = (member.name, member)
    sides = [
        replace(
            debate.arguing(
                debate.debater(name, character, skills[i]), theses[i], character
            ),
            polemic=argued[i],
        )
        for i, (name, character) in enumerate(who)
    ]
    ids = [character.id if character is not None else "" for _n, character in who]
    return (sides[0], sides[1]), (ids[0], ids[1])


def _testimony(record: dict[str, Any]) -> list[list[str]]:
    """Each side's testimony, as it stood when the debate began: the
    case's Evidence backs the prosecution, the Defence testimony the
    defence."""
    return _progress(record)["testimony"]


def _resume(saga: Saga, tribunal: Tribunal, case: Case) -> Command:
    """The debate's next part: the round panel, or the dice a side has
    still to throw for the round in hand."""
    assert tribunal.meeting is not None
    progress = _progress(debate_of(tribunal.meeting, case) or {})
    if not progress["chosen"]:
        return _round_form(saga, tribunal, case)
    return _side_roll(saga, tribunal, case, 0 if not progress["throws"][0] else 1)


def next_round(saga: Saga, tribunal: Tribunal) -> Command:
    """Next round: the debate under way goes on where it stands."""
    case = debate_under_way(tribunal)
    if case is None:
        return Refuse("Next round", "No debate is under way.")
    return _resume(saga, tribunal, case)


def end_debate(saga: Saga, tribunal: Tribunal) -> Command:
    """End debate: the praeco ends the debate under way after the rounds
    played (HoH: Societates p. 90); a round half thrown is not played."""
    case = debate_under_way(tribunal)
    if case is None:
        return Refuse("End debate", "No debate is under way.")
    assert tribunal.meeting is not None
    played = _progress(debate_of(tribunal.meeting, case) or {})["played"]
    return Confirm(
        f"End the debate on {escape(case.title)} {_ended_line(played)}? The "
        "side that has lost fewer levels wins it, and the case is put to the "
        "vote.",
        lambda: _ended_by_praeco(saga, tribunal, case),
        yes_label="End debate",
        title="End debate",
    )


def _ended_by_praeco(saga: Saga, tribunal: Tribunal, case: Case) -> Any:
    """The praeco ends the debate: it is finished, and the case's vote is
    in hand."""
    meeting = tribunal.meeting
    assert meeting is not None
    played = _progress(debate_of(meeting, case) or {})["played"]
    _finish(
        saga,
        tribunal,
        meeting,
        case,
        f"The praeco ends the debate {_ended_line(played)}.",
    )
    return Then(_going_on(saga, tribunal, case))


def _going_on(saga: Saga, tribunal: Tribunal, case: Case) -> Any:
    """The step after a finished debate's hearing (None after the last, or
    when the case is no longer heard)."""
    meeting = tribunal.meeting
    if meeting is None:
        return None
    hearing = _hearing_step(tribunal, meeting, case)
    following = next_step(tribunal, meeting, hearing) if hearing is not None else None
    return _form_of(saga, tribunal, following)


def _form_of(saga: Saga, tribunal: Tribunal, step: Step | None) -> Form | None:
    """The form holding goes on to at `step`: none after the last step,
    nor at a case's hearing or vote, which its panel on the Meeting page
    holds."""
    if step is None or isinstance(step, (Hearing, Vote)):
        return None
    return step_form(saga, tribunal, step)


def _onward(saga: Saga, tribunal: Tribunal, step: Step) -> Then | None:
    """On from `step`, once held, to the next step's form (None with the
    meeting over, after the last step, or at a case)."""
    if tribunal.meeting is None:
        return None
    form = _form_of(saga, tribunal, next_step(tribunal, tribunal.meeting, step))
    return Then(form) if form is not None else None


def _hearing_step(tribunal: Tribunal, meeting: Meeting, case: Case) -> Step | None:
    """`case`'s hearing among the meeting's steps (None once it is no
    longer heard: ruled or withdrawn mid-debate)."""
    return next(
        (s for s in steps(tribunal, meeting) if s.key == f"case:{case.id}"), None
    )


def _record_outcome(tribunal: Tribunal, meeting: Meeting, case: Case) -> None:
    """An argument backing the winner is won, one backing the loser lost
    (Transforming Mythic Europe p. 35)."""
    won = certamen_winner(meeting, case) or strength(meeting, case)[0]
    polemic.record_outcome(tribunal, case, _POLEMIC_SIDES.get(won or ""))


def _finish(
    saga: Saga, tribunal: Tribunal, meeting: Meeting, case: Case, last: str = ""
) -> None:
    """End `case`'s debate (with `last` its closing line, if any): its
    progress taken off, its arguments won or lost, its hearing held."""
    record = debate_of(meeting, case) or {}
    record.pop("progress", None)
    if last:
        record["lines"] = [*record.get("lines", []), last]
    _record_outcome(tribunal, meeting, case)
    hearing = _hearing_step(tribunal, meeting, case)
    if hearing is not None:
        _mark_held(saga, tribunal, meeting, hearing)


def _round_form(saga: Saga, tribunal: Tribunal, case: Case) -> Form:
    """The round panel: the rounds so far, and for each side its Attack
    and Defence Ability (starting on what it is best at), any testimony
    it has left and the storyguide's modifier."""
    meeting = tribunal.meeting
    assert meeting is not None
    record = debate_of(meeting, case) or {}
    number = _round_number(record)
    speaking, _ids = _speaking(saga, tribunal, meeting, case, record, number)
    testimony = _testimony(record)
    used = _progress(record)["used"]
    lost = record.get("lost", [0, 0])
    hidden = (
        " (a proposal's length is kept from the players)"
        if case.kind == "motion"
        else ""
    )
    names = [escape(side.name) for side in speaking]
    head = [
        DialogField(
            "_round",
            "",
            "info",
            f"Round {number} of {_planned(record)}{hidden}. Levels lost so far: "
            f"{names[0]} {lost[0]}, {names[1]} {lost[1]}.",
        ),
        *(
            DialogField(f"_so_far_{i}", "", "info", escape(line))
            for i, line in enumerate(record.get("lines", []))
        ),
    ]

    def side_fields(index: int) -> list[DialogField]:
        side = speaking[index]
        name = names[index]
        unused = _unused_testimony(testimony[index], used[index])
        best = _best_testimony(unused)
        left = [
            (f"{line} (+{debate.testimony_bonus(line)})", str(at))
            for at, line in unused
        ]
        found = [
            DialogField(
                f"attack_{index}",
                f"{name}: attacks with",
                "select",
                side.attack(),
                options=[
                    (f"{a} ({side.attacks.get(a, 0)})", a) for a in debate.ATTACKS
                ],
                required=True,
                hint="Communication + this Ability, and its pairing with the "
                "other side's Defence Ability: +3, 0 or -3.",
            ),
            DialogField(
                f"defence_{index}",
                f"{name}: defends with",
                "select",
                side.defence(),
                options=[
                    (f"{d} ({side.defences.get(d, 0)})", d) for d in debate.DEFENCES
                ],
                required=True,
                hint="Intelligence + this Ability.",
            ),
        ]
        if left:
            found.append(
                DialogField(
                    f"testimony_{index}",
                    f"{name}: uses testimony",
                    "select",
                    str(best) if best >= 0 else "",
                    options=[
                        ("None this round", ""),
                        *((escape(w), v) for w, v in left),
                    ],
                    hint="Each is used once, in a round of the side's choosing: "
                    + (
                        "it raises the Attack."
                        if index == 0
                        else "it raises the Defence."
                    ),
                )
            )
        found.append(
            DialogField(
                f"modifier_{index}",
                f"{name}: storyguide's modifier",
                "int",
                0,
                hint="Added to both its Attack and Defence this round, for "
                "the circumstances; shown in the round's line.",
            )
        )
        return found

    def apply(values: dict[str, Any]) -> Any:
        _choose(
            _progress(debate_of(meeting, case) or {}),
            [
                {
                    "attack": values.get(f"attack_{i}") or speaking[i].attack(),
                    "defence": values.get(f"defence_{i}") or speaking[i].defence(),
                    "testimony": int(values.get(f"testimony_{i}") or -1),
                    "modifier": int(values.get(f"modifier_{i}") or 0),
                }
                for i in (0, 1)
            ],
        )
        return Then(_side_roll(saga, tribunal, case, 0))

    return Form(
        f"Debate: {escape(case.title)}, round {number}",
        lambda: [*head, *side_fields(0), *side_fields(1)],
        apply,
        save_label="Throw the dice",
        help_id="hold-tribunal",
    )


def _unused_testimony(lines: list[str], used: list[int]) -> list[tuple[int, str]]:
    """A side's testimony not yet used, each with its place in `lines`."""
    return [(at, line) for at, line in enumerate(lines) if at not in used]


def _best_testimony(unused: list[tuple[int, str]]) -> int:
    """A side's best testimony left (_unused_testimony), the first on a
    tie (-1 with none left): the round panel's default, which "None this
    round" keeps for later."""
    best = max(unused, key=lambda pair: debate.testimony_bonus(pair[1]), default=None)
    return -1 if best is None else best[0]


def _choose(progress: DebateProgress, tactics: list[DebateTactics]) -> None:
    """The round in hand's tactics chosen: its dice are thrown next."""
    progress["tactics"] = tactics
    progress["chosen"] = True
    progress["throws"] = [(), ()]


def _choose_by_default(saga: Saga, tribunal: Tribunal, case: Case) -> None:
    """The round in hand's tactics as its panel offers them: each side on
    what it is best at, its best testimony left and no modifier."""
    meeting = tribunal.meeting
    assert meeting is not None
    record = debate_of(meeting, case) or {}
    speaking, _ids = _speaking(
        saga, tribunal, meeting, case, record, _round_number(record)
    )
    testimony, used = _testimony(record), _progress(record)["used"]
    _choose(
        _progress(record),
        [
            {
                "attack": speaking[i].attack(),
                "defence": speaking[i].defence(),
                "testimony": _best_testimony(_unused_testimony(testimony[i], used[i])),
                "modifier": 0,
            }
            for i in (0, 1)
        ],
    )


def roll_the_debate(saga: Saga, tribunal: Tribunal) -> Command:
    """Roll the debate: the case being heard debated to its end with each
    side's own dice and its best tactics each round, as its round panels
    taken as they stand would (HoH: Societates pp. 90-92). A hearing not
    yet saved is heard first as its form stands, a debate begun goes on
    from where it stands, and the meeting stays at the case: its vote is
    held from its panel."""
    debating = debate_under_way(tribunal)
    if debating is not None:
        rolled = _rolled_on(saga, tribunal, debating)
        assert rolled is not None  # a debate under way has dice to throw
        return rolled
    now = _case_step(tribunal)
    meeting = tribunal.meeting
    if not isinstance(now, Hearing) or meeting is None:
        return Refuse("Roll the debate", "No case is being heard.")
    values = _as_it_stands(now.fields(saga, tribunal, meeting))
    values |= {
        "settled": False,
        "heard_by": debate.BY_DEBATE,
        "lost_for": None,
        "lost_against": None,
    }
    problem = now.validate(meeting, values)
    if problem is not None:
        return Refuse("Roll the debate", f"{escape(problem)} Edit the hearing.")

    def heard() -> Command | None:
        now.apply(saga, tribunal, meeting, values)
        if not _debating(debate_of(meeting, now.case)):
            # A side beaten before it begins: the hearing is over.
            _mark_held(saga, tribunal, meeting, now)
        return _rolled_on(saga, tribunal, now.case)

    return Act(heard, title="Roll the debate")


def _as_it_stands(fields: list[DialogField]) -> dict[str, Any]:
    """A step's form as it opens, saved untouched: every field's value,
    shown or not (a case's buttons save its step's form as it stands)."""
    return {f.key: f.value for f in fields if f.kind != "info"}


def _rolled_on(saga: Saga, tribunal: Tribunal, case: Case) -> Command | None:
    """The rolled debate's next dice (None once it has ended)."""
    meeting = tribunal.meeting
    record = debate_of(meeting, case) if meeting is not None else None
    if record is None or not _debating(record):
        return None
    progress = _progress(record)
    if not progress["chosen"]:
        _choose_by_default(saga, tribunal, case)
    return _side_roll(
        saga,
        tribunal,
        case,
        0 if not progress["throws"][0] else 1,
        after=lambda _lines, _ended: _rolled_on(saga, tribunal, case),
    )


@dataclass(frozen=True)
class DebateRow:
    """One line of a debate, as the case panel shows it: the round it was
    played in (None for a line of no round, the praeco's), the side whose
    line it is (0 the prosecution or proposer, 1 the other; None for no
    round), whether its attack cost the other side levels, and the line
    without its round."""

    round: int | None
    side: int | None
    scored: bool
    text: str


_ROUND_LINE = re.compile(r"Round (\d+): (.*)")
#: A hit's end (rules.debate.play_round): "...: 3 levels lost."
_LEVELS_LOST = re.compile(r": (\d+) levels? lost\.$")


def _speaking_side(text: str, names: tuple[str, str]) -> int | None:
    """The side whose name `text` opens with, the longer name first (one
    may begin with the other); None for neither, a speaker renamed since."""
    longest = sorted(
        (side for side in (0, 1) if names[side]), key=lambda s: -len(names[s])
    )
    return next(
        (side for side in longest if text.startswith(f"{names[side]}'s ")), None
    )


def debate_rows(saga: Saga, meeting: Meeting, case: Case) -> list[DebateRow]:
    """`case`'s debate as rows, a line each, in the order played: in a
    round, the higher Initiative's attack first (rules.debate.play_round).
    A round's line opens with the name of the side speaking, and a hit
    ends with the levels it cost."""
    record = debate_of(meeting, case) or {}
    speakers = record.get("speakers") or ["", ""]
    names = (speaker_name(saga, speakers[0]), speaker_name(saga, speakers[1]))
    rows: list[DebateRow] = []
    for line in record.get("lines", []):
        found = _ROUND_LINE.fullmatch(line)
        if found is None:
            rows.append(DebateRow(None, None, False, line))
            continue
        number, text = int(found.group(1)), found.group(2)
        lost = _LEVELS_LOST.search(text)
        scored = lost is not None and int(lost.group(1)) > 0
        rows.append(DebateRow(number, _speaking_side(text, names), scored, text))
    return rows


def debate_grid(debate: list[DebateRow]) -> Grid:
    """A debate's rows (debate_rows) as the case shows them: a row a
    line, each round numbered on its first line, and an attack that cost
    levels in bold."""
    rows: list[list[str]] = []
    styles: dict[tuple[int, int], str] = {}
    last: int | None = None
    for index, row in enumerate(debate):
        number = "" if row.round is None or row.round == last else str(row.round)
        last = row.round
        rows.append([number, row.text])
        if row.scored:
            styles[(index, 0)] = styles[(index, 1)] = "b"
    return Grid(
        ["Round", "The debate"],
        rows,
        list(range(len(rows))),
        "",
        styles,
        stretch=1,
    )


def hold_the_vote(saga: Saga, tribunal: Tribunal) -> Command:
    """Hold the vote: the case put to the vote is voted on with each
    covenant's leaning as it stands, as its form saved as it stands would;
    a tie asks only how the Praeco casts."""
    now = _case_step(tribunal)
    meeting = tribunal.meeting
    if not isinstance(now, Vote) or meeting is None:
        return Refuse("Hold the vote", "No case is put to the vote.")
    fields = now.fields(saga, tribunal, meeting)
    values = _as_it_stands(fields)
    lean = leanings(saga, tribunal, meeting, now.case)

    def held(tie: str) -> Any:
        # What it asks (a betrayed proxy's case) comes first, as at Save.
        asked = now.apply(saga, tribunal, meeting, {**values, "tie": tie})
        _mark_held(saga, tribunal, meeting, now)
        return _then(asked, lambda: _onward(saga, tribunal, now))

    yes, no, _abstain = tally(saga, tribunal, meeting, now.case, lean)
    if yes != no:
        return Act(lambda: held(""), title="Hold the vote")
    tie_field = next(f for f in fields if f.key == "tie")
    return Form(
        f"The vote: {escape(now.case.title)}",
        lambda: [
            DialogField("_tied", "", "info", f"The votes are tied, {yes} to {no}."),
            replace(tie_field, show_if=None),
        ],
        lambda chosen: held(chosen.get("tie") or AGAINST),
        save_label="Hold the vote",
        help_id="hold-tribunal",
    )


def hold_the_case(saga: Saga, tribunal: Tribunal) -> Command:
    """Hold the case in hand, as the step bar's Hold does: a vote is held
    as it stands (hold_the_vote), a hearing or a debate under way rolled
    to its end (roll_the_debate). No case's form is opened."""
    now = _case_step(tribunal)
    if isinstance(now, Vote):
        return hold_the_vote(saga, tribunal)
    if isinstance(now, Hearing):
        return roll_the_debate(saga, tribunal)
    return Refuse("Hold", "No case is in hand.")


def hold_tip(tribunal: Tribunal) -> str:
    """What the step bar's Hold does at the step in hand, for its tooltip:
    at a case it holds it with no form (hold_the_case), at any other step
    it opens the step's form."""
    if tribunal.meeting is None:
        return "Call the roll, which opens the meeting."
    now = _case_step(tribunal)
    if isinstance(now, Vote):
        return "Hold the vote as it stands."
    if isinstance(now, Hearing):
        if debate_under_way(tribunal) is not None:
            return "Hold the hearing: roll the rest of its debate."
        return "Hold the hearing: roll its debate."
    return "Hold the step in hand: open its form."


def _round_tactics(record: dict[str, Any]) -> tuple[debate.Tactics, debate.Tactics]:
    """The round in hand's tactics, each testimony chosen as its bonus."""
    testimony = _testimony(record)
    chosen = _progress(record)["tactics"]

    def bonus(index: int) -> int:
        at = chosen[index]["testimony"]
        lines = testimony[index]
        return debate.testimony_bonus(lines[at]) if 0 <= at < len(lines) else 0

    found = [
        debate.Tactics(
            chosen[i]["attack"], chosen[i]["defence"], bonus(i), chosen[i]["modifier"]
        )
        for i in (0, 1)
    ]
    return found[0], found[1]


def _side_roll(
    saga: Saga,
    tribunal: Tribunal,
    case: Case,
    side: int,
    after: Callable[[list[str], bool], Any] | None = None,
) -> Command:
    """One side's dice for the round in hand: a roll of its own through
    the wrapper (its speaker's, or the storyguide's for one with no
    sheet), posted to the Chronicle as it lands. The second side's plays
    the round; `after` (given its lines and whether the debate has ended)
    is what follows, the round's result by default."""
    following = after or (
        lambda lines, ended: _round_result(saga, tribunal, case, lines, ended)
    )
    meeting = tribunal.meeting
    assert meeting is not None
    record = debate_of(meeting, case) or {}
    number = _round_number(record)
    speaking, ids = _speaking(saga, tribunal, meeting, case, record, number)
    name = speaking[side].name
    shown = f"Debate: {escape(case.title)}, round {number}: {escape(name)}'s dice"
    tribunal_id, case_id = tribunal.id, case.id

    def build(on: Saga, source: random.Random) -> Form:
        held_tribunal, held_meeting, held_case, held = _debate_on(
            on, tribunal_id, case_id
        )
        progress = _progress(held)

        def apply(_values: dict[str, Any]) -> Any:
            try:
                with table_rolls.drawing(
                    on, shown, character_id=ids[side], own=source
                ) as drawn:
                    thrown = debate.throw(drawn.dice, name, saga=on)
                    played = None
                    if side == 0:
                        drawn.lines = [f"{shown}."]
                    else:
                        before = progress["throws"][0]
                        assert before  # the first side threw first
                        played = debate.play_round(
                            number,
                            speaking,
                            _round_tactics(held),
                            (debate.Throws.kept(before), thrown),
                            (held["lost"][0], held["lost"][1]),
                        )
                        drawn.lines = list(played.lines)
            except (ValueError, table_rolls.DiceUnavailable) as problem:
                return notes(escape(f"Nothing was rolled: {problem}"))
            progress["throws"][side] = thrown.record()
            if played is None:
                return Then(_side_roll(saga, tribunal, case, 1, after))
            _keep_round(on, held_tribunal, held_meeting, held_case, held, played)
            return Then(following(played.lines, not _debating(held)))

        return Form(shown, list, apply, save_label="Roll", help_id="hold-tribunal")

    form = table_rolls.rolled(
        saga,
        build,
        character_id=ids[side],
        where=f"{name}'s dice",
        posting=table_rolls.Posting.AS_BUILT,
    )
    if not form.fields():
        return Act(lambda: form.apply({}), title=shown)
    return form


def _debate_on(
    on: Saga, tribunal_id: str, case_id: str
) -> tuple[Tribunal, Meeting, Case, dict[str, Any]]:
    """The tribunal, meeting, case and debate record still being played,
    looked up afresh on `on` (a roll's trial copy of the saga); a part
    gone stops the roll (entering.found)."""
    tribunal = entering.found(on.tribunal(tribunal_id))
    meeting = entering.found(tribunal.meeting)
    case = entering.found(next((c for c in tribunal.cases if c.id == case_id), None))
    record = entering.found(debate_of(meeting, case))
    return (
        tribunal,
        meeting,
        case,
        entering.found(record if _debating(record) else None),
    )


def _keep_round(
    saga: Saga,
    tribunal: Tribunal,
    meeting: Meeting,
    case: Case,
    record: dict[str, Any],
    played: debate.Played,
) -> None:
    """Keep the round just played on its record: the levels lost, its
    lines, the testimony used; the debate finished at a knockout or once
    its planned rounds are played."""
    progress = _progress(record)
    record["lost"] = list(played.lost)
    record["lines"] = [*record.get("lines", []), *played.lines]
    for index, chosen in enumerate(progress["tactics"]):
        if chosen["testimony"] >= 0:
            progress["used"][index].append(chosen["testimony"])
    progress["played"] += 1
    progress["chosen"] = False
    progress["throws"] = [(), ()]
    if played.ended or progress["played"] >= _planned(record):
        _finish(saga, tribunal, meeting, case)


def _round_result(
    saga: Saga, tribunal: Tribunal, case: Case, lines: list[str], ended: bool
) -> Confirm:
    """What the round did; while the debate goes on, Next round or End
    debate (cancelling stops here, to go on later), and once it has ended,
    how it stands, Go on closing it on the case's vote."""
    said = "\n".join(escape(line) for line in lines)
    if ended:
        meeting = tribunal.meeting
        standing = debate_text(meeting, case) if meeting is not None else ""
        return Confirm(
            f"{said}\n\nThe debate is over.\n{standing}",
            lambda: _going_on(saga, tribunal, case),
            yes_label="Go on",
            title=f"Debate: {escape(case.title)}",
            default="Go on",
            yes_safe=True,
        )
    return Confirm(
        said,
        lambda: _round_form(saga, tribunal, case),
        yes_label="Next round",
        title=f"Debate: {escape(case.title)}",
        others=(Answer("End debate", lambda: _ended_by_praeco(saga, tribunal, case)),),
        default="Next round",
        yes_safe=True,
    )


class Vote(Step):
    """The vote on a case: each covenant's leaning (from its attitude to
    the parties, which the storyguide can change), the votes the debate
    swayed, the tally as each covenant is called, and on a tie the
    Praeco's casting vote."""

    def __init__(self, case: Case, day: int) -> None:
        super().__init__(f"vote:{case.id}", f"The vote: {case.title}", day)
        self.case = case

    def needs_answer(self, saga: Saga, tribunal: Tribunal, meeting: Meeting) -> bool:
        # As Hold holds it (hold_the_vote): a tie asks how the Praeco
        # casts, and a betrayed direction whether to open a case.
        lean = leanings(saga, tribunal, meeting, self.case)
        yes, no, _abstain = tally(saga, tribunal, meeting, self.case, lean)
        if yes == no:
            return True
        if not CASE_FORM:
            return False
        casts = [
            c
            for _voter, _seats, each in seat_casts(saga, tribunal, meeting, self.case)
            for c in each
        ]
        return bool(betrayals(saga, casts))

    def fields(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        lean = leanings(saga, tribunal, meeting, self.case)
        kept = meeting.get("votes", {}).get(self.case.id, {})

        def tied(values: dict[str, Any]) -> bool:
            yes, no, _abstain = tally(
                saga,
                tribunal,
                unheld(meeting, self.case),
                self.case,
                self._leaning(saga, tribunal, meeting, values),
            )
            return yes == no

        return [
            *(
                DialogField(
                    f"lean_{c.id}",
                    f"{c.name}: leans",
                    "select",
                    lean[c.id],
                    options=pairs(LEANINGS),
                    required=True,
                    hint=f"Of itself: {why}.",
                )
                for c in voters(saga, tribunal, meeting)
                for _lean, why in [leaning_why(saga, self.case, c)]
            ),
            DialogField(
                "tie",
                "The Praeco casts",
                "select",
                kept.get("tie") or AGAINST,
                options=pairs((FOR, AGAINST)),
                required=True,
                hint="The votes are tied: the Praeco breaks the tie. On a "
                "call for a Wizard's March a tie defeats it.",
                show_if=tied,
            ),
            _note_field(meeting, self.key),
        ]

    def _leaning(
        self, saga: Saga, tribunal: Tribunal, meeting: Meeting, values: dict[str, Any]
    ) -> dict[str, str]:
        return {
            c.id: values.get(f"lean_{c.id}") or UNDECIDED
            for c in voters(saga, tribunal, meeting)
        }

    def live(
        self, saga: Saga, tribunal: Tribunal, meeting: Meeting, values: dict[str, Any]
    ) -> str:
        votes = tally(
            saga,
            tribunal,
            unheld(meeting, self.case),
            self.case,
            self._leaning(saga, tribunal, meeting, values),
        )
        return escape(tally_text(votes, values.get("tie") or ""))

    def apply(
        self, saga: Saga, tribunal: Tribunal, meeting: Meeting, values: dict[str, Any]
    ):
        lean = self._leaning(saga, tribunal, meeting, values)
        before = unheld(meeting, self.case)
        # The count as hold_the_vote saw it, so a tie it asked about stays one.
        yes, no, abstain = tally(saga, tribunal, before, self.case, lean)
        called = call_the_vote(saga, tribunal, before, self.case, lean)
        casts = [c for each in called for c in each.casts]
        meeting.setdefault("votes", {})[self.case.id] = {
            "leanings": lean,
            "for": yes,
            "against": no,
            "abstain": abstain,
            "tie": (values.get("tie") or AGAINST) if yes == no else "",
            "casts": {c.key: c.side for c in casts},
            "swayed": [c.key for c in casts if c.swayed],
        }
        _keep_note(meeting, self.key, values)
        offer = _betrayal_offers(saga, tribunal, self.case, betrayals(saga, casts))
        return Then(offer) if offer is not None else None

    def text(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        kept = meeting.get("votes", {}).get(self.case.id)
        if kept is None:
            return ""
        return _join(
            f"[$label]The vote:[/] "
            f"{escape(tally_text(kept_votes(kept), kept.get('tie', '')))}.",
            _note_text(meeting, self.key),
        )

    def guide(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        return (
            "Each covenant starts leaning by its attitude to the parties (said "
            "under it). The debate's victor wins a share of the undecided votes "
            "(10% from an Edge up to 60% from a Landslide) and, from a "
            "Triumphant Victory, some of the other side's. The covenants are "
            "called in the order of the roll; the undecided abstain.",
            "Change a leaning and the tally under the form follows it. On a "
            "tie, choose how the Praeco casts. The vote is the ruling's "
            "starting point.",
        )

    def minutes(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        kept = meeting.get("votes", {}).get(self.case.id)
        if kept is None:
            return "", ""
        votes = kept_votes(kept)
        margin = f"{votes[0]}–{votes[1]}"
        if votes[2]:
            margin += f", {votes[2]} abst."
        casts = [
            c
            for _voter, _seats, each in seat_casts(saga, tribunal, meeting, self.case)
            for c in each
        ]
        # The minutes reach every seat: a secret ballot's keep the tally
        # alone, never how a sigil was cast.
        crimes = [
            f"{holder.name} cast {owner.name}'s sigil against {owner.name}'s "
            "directions, a high crime (HoH: TL p. 48)."
            for owner, holder in betrayals(saga, casts)
            if not tribunal_packages.secret_ballot(tribunal)
        ]
        return (
            " ".join(
                [
                    f"The vote on {self.case.title}: "
                    f"{tally_text(votes, kept.get('tie', ''))}.",
                    *crimes,
                ]
            ),
            margin,
        )


def unheld(meeting: Meeting, case: Case) -> Meeting:
    """`meeting` as it was before the vote on `case` was held: each seat
    cast afresh, as the Vote's form changes it (sigil_casting.cast), from
    the leanings it was held with."""
    kept = meeting.get("votes", {}).get(case.id)
    if kept is None:
        return meeting
    found: Meeting = {**meeting}
    found["votes"] = {
        **meeting.get("votes", {}),
        case.id: {"leanings": kept.get("leanings", {})},
    }
    return found


def betrayals(saga: Saga, casts: Sequence[Cast]) -> list[tuple[Character, Character]]:
    """Each holder who cast a sigil against its owner's directions, with
    its owner: (owner, holder)."""
    found = []
    for each in casts:
        owner = saga.character(each.owner_id or None)
        holder = saga.character(each.holder_id or None)
        if each.betrayed and owner is not None and holder is not None:
            found.append((owner, holder))
    return found


#: The form that opens a case on the docket from a draft (the Tribunal's
#: case form, forms.tribunal, which registers itself: it imports this
#: module, so this one can't import it). A registry, as a list.
CASE_FORM: list[Callable[[Saga, Tribunal, Case], Form]] = []


def _betrayal_offers(
    saga: Saga,
    tribunal: Tribunal,
    case: Case,
    found: list[tuple[Character, Character]],
) -> Confirm | None:
    """After a vote, an offer for each betrayed direction to open a case
    against its holder: betraying a proxy's directions is a high crime
    (HoH: TL p. 48). None with none, or no case form."""
    if not found or not CASE_FORM:
        return None
    (owner, holder), rest = found[0], found[1:]

    def onward() -> Confirm | None:
        return _betrayal_offers(saga, tribunal, case, rest)

    def open_case() -> Form:
        draft = Case(
            f"{owner.name} v. {holder.name}",
            kind="charge",
            brought_by=owner.name,
            against=holder.name,
            charge=f"Casting {owner.name}'s sigil against their directions on "
            f"{case.title}, a high crime (HoH: TL p. 48).",
        )
        before = len(tribunal.cases)

        def filed(_done: Any) -> Confirm | None:
            # Kept off this meeting's agenda, for the next Tribunal.
            record = tribunal.meeting
            if record is not None:
                later = record.setdefault("later", [])
                later += [c.id for c in tribunal.cases[before:]]
            return onward()

        # Closed unsaved, the next betrayal is asked about all the same.
        form = replace(CASE_FORM[0](saga, tribunal, draft), closed=lambda: None)
        return followed(form, filed)

    return Confirm(
        f"{escape(holder.name)} cast {escape(owner.name)}'s sigil against "
        f"{escape(owner.name)}'s directions on {escape(case.title)}: a high crime "
        "(HoH: TL p. 48). Open a case against them for the next Tribunal?",
        open_case,
        yes_label="Open a case",
        title="A betrayed proxy",
        others=(Answer("Not now", onward, safe=True),),
        default="Not now",
    )


class Elections(Step):
    """The Tribunal's offices, each given a holder and a term (only when
    its customs have offices: the Theban archai)."""

    storyguide_decides = True

    def _offices(self, tribunal: Tribunal) -> list[dict[str, Any]]:
        return tribunal_packages.entries(tribunal, tribunal.package, "archai")

    def fields(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        offices = self._offices(tribunal)
        magi = [
            (m.name, m.id)
            for c in tribunals.covenants_of(saga, tribunal)
            for m in world.covenant_magi(saga, c)
        ]
        found: list[DialogField] = []
        for index, office in enumerate(offices):
            found += [
                DialogField(
                    f"holder_{index}",
                    office.get("office") or "(an office)",
                    "select",
                    office.get("holder_id"),
                    options=magi,
                    allow_blank=True,
                ),
                DialogField(
                    f"term_{index}", "Term ends", "optint", office.get("term_ends")
                ),
            ]
        if not offices:
            found.append(
                DialogField(
                    "none", "", "info", "No offices recorded: add them on its tab."
                )
            )
        return [*found, _note_field(meeting, self.key)]

    def guide(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        return (
            "Nothing is worked out: the offices are as recorded on the Tribunal's tab.",
            "Each holder you choose takes the office now, until the term's "
            "end you give; the Acta lists them.",
        )

    def apply(
        self, saga: Saga, tribunal: Tribunal, meeting: Meeting, values: dict[str, Any]
    ):
        for index, office in enumerate(self._offices(tribunal)):
            if f"holder_{index}" in values:
                office["holder_id"] = values[f"holder_{index}"]
                office["term_ends"] = values.get(f"term_{index}")
        _keep_note(meeting, self.key, values)

    def minutes(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        lines = []
        for office in self._offices(tribunal):
            holder = saga.character(office.get("holder_id"))
            if holder is not None:
                term = office.get("term_ends")
                until = f", until {term}" if term else ""
                lines.append(f"{holder.name} was chosen {office.get('office')}{until}.")
        return " ".join(lines), ""


def eldest_magi(saga: Saga, tribunal: Tribunal) -> list[Character]:
    """The Tribunal's named magi, eldest first (those whose birth year
    isn't known last)."""
    magi = [
        m
        for c in tribunals.covenants_of(saga, tribunal)
        for m in world.covenant_magi(saga, c)
    ]
    return sorted(
        magi,
        key=lambda m: (m.background.year_born is None, m.background.year_born or 0),
    )


class Succession(Step):
    """A Tribunal whose customs name its eldest magus Praeco: with none,
    the eldest is offered; set them aside and the next eldest is."""

    # Who is Praeco breaks ties: Quick hold leaves it to the storyguide,
    # and Hold unattended takes the eldest, as the form offers.
    storyguide_decides = True

    def fields(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        praeco = saga.character(tribunal.praeco_id)
        if praeco is not None:
            return [
                DialogField(
                    "none",
                    "",
                    "info",
                    f"{escape(praeco.name)} is Praeco: there is no succession.",
                ),
                _note_field(meeting, self.key),
            ]
        magi = eldest_magi(saga, tribunal)
        if not magi:
            return [
                DialogField(
                    "none",
                    "",
                    "info",
                    "No magus of the Tribunal is recorded to name.",
                ),
                _note_field(meeting, self.key),
            ]
        return [
            DialogField(
                "praeco",
                "Praeco",
                "select",
                magi[0].id,
                options=[(escape(_aged(saga, m)), m.id) for m in magi],
                required=True,
                hint="The eldest magus is named Praeco; if they decline or are "
                "set aside, choose the next eldest.",
            ),
            _note_field(meeting, self.key),
        ]

    def apply(
        self, saga: Saga, tribunal: Tribunal, meeting: Meeting, values: dict[str, Any]
    ):
        if values.get("praeco"):
            meeting["succession"] = {
                "named": values["praeco"],
                "set_aside": [
                    m.id
                    for m in itertools.takewhile(
                        lambda m: m.id != values["praeco"], eldest_magi(saga, tribunal)
                    )
                ],
            }
            tribunal.praeco_id = values["praeco"]
        _keep_note(meeting, self.key, values)

    def text(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        praeco = saga.character(tribunal.praeco_id)
        if praeco is None:
            return _join("[$label]Praeco:[/] vacant", _note_text(meeting, self.key))
        return _join(
            f"[$label]Praeco:[/] {escape(praeco.name)}", _note_text(meeting, self.key)
        )

    def save_label(self):
        return "Name"

    def guide(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        return (
            "With no Praeco, the eldest magus of the Tribunal (by Year Born) "
            "is offered.",
            "The magus you name becomes Praeco; any older magi are written in "
            "the minutes as set aside.",
        )

    def minutes(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        held = meeting.get("succession") or {}
        named = saga.character(held.get("named"))
        if named is None:
            return "", ""
        aside = [saga.character(i) for i in held.get("set_aside", [])]
        passed = ", ".join(m.name for m in aside if m is not None)
        words = f"The Praeco's seat being vacant, {named.name} was named Praeco"
        words += f", {passed} being set aside." if passed else ", as the eldest."
        return words, "Praeco"


def _aged(saga: Saga, magus: Character) -> str:
    born = magus.background.year_born
    return f"{magus.name} (age {saga.current_year - born})" if born else magus.name


def lot_choices(saga: Saga, tribunal: Tribunal) -> list[Covenant]:
    """The covenants the next host is drawn from: the Tribunal's own."""
    return tribunals.covenants_of(saga, tribunal)


class HostByLot(Step):
    """The next meeting's host covenant drawn by lot, with one redraw;
    it becomes the Tribunal's meeting place."""

    def _lot(self, saga: Saga, tribunal: Tribunal, meeting: Meeting) -> list[str]:
        """The two draws (the lot and its one redraw), made once and kept
        with the meeting so the form shows the same each time."""
        ids = [c.id for c in lot_choices(saga, tribunal)]
        drawn = [i for i in meeting.get("lot", []) if i in ids]
        if len(drawn) < 2 and ids:
            drawn = [random.choice(ids), random.choice(ids)]
            meeting["lot"] = drawn
        return drawn

    def _host(
        self, saga: Saga, tribunal: Tribunal, meeting: Meeting, redraw: bool
    ) -> Covenant | None:
        drawn = self._lot(saga, tribunal, meeting)
        if not drawn:
            return None
        return saga.covenant(drawn[1] if redraw else drawn[0])

    def fields(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        host = self._host(saga, tribunal, meeting, False)
        if host is None:
            return [
                DialogField("none", "", "info", "No covenant is recorded to draw."),
                _note_field(meeting, self.key),
            ]
        return [
            DialogField(
                "drawn",
                "",
                "info",
                f"The lot falls on {escape(host.name)}.",
            ),
            DialogField(
                "redraw",
                "Redraw",
                "check",
                False,
                hint="The lot may be drawn again once; the second draw stands.",
            ),
            _note_field(meeting, self.key),
        ]

    def live(
        self, saga: Saga, tribunal: Tribunal, meeting: Meeting, values: dict[str, Any]
    ):
        host = self._host(saga, tribunal, meeting, bool(values.get("redraw")))
        return f"Next host: {escape(host.name)}." if host is not None else ""

    def apply(
        self, saga: Saga, tribunal: Tribunal, meeting: Meeting, values: dict[str, Any]
    ):
        host = self._host(saga, tribunal, meeting, bool(values.get("redraw")))
        if host is not None:
            meeting["host"] = {"id": host.id, "redrawn": bool(values.get("redraw"))}
            tribunal.meeting_place = host.name
        _keep_note(meeting, self.key, values)

    def text(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        held = meeting.get("host") or {}
        host = saga.covenant(held.get("id"))
        shown = f"[$label]Next host:[/] {escape(host.name)}" if host else ""
        return _join(shown, _note_text(meeting, self.key))

    def save_label(self):
        return "Draw"

    def guide(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        return (
            "The lot is drawn from the Tribunal's covenants, with one redraw, "
            "and kept, so holding the step again draws the same.",
            "Tick Redraw and the second draw stands. The covenant drawn "
            "becomes the next meeting's place.",
        )

    def minutes(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        held = meeting.get("host") or {}
        host = saga.covenant(held.get("id"))
        if host is None:
            return "", ""
        again = " on the second draw" if held.get("redrawn") else ""
        return (
            f"The lot for the next host fell{again} on {host.name}, where the "
            "Tribunal meets next.",
            "By lot",
        )


class Rulings(Step):
    """The ruling on each case heard (starting from how its vote went),
    written out or from a template whose blanks are asked next; any fine
    and who pays it; whether the ruling goes into the Peripheral Code; a
    term after which it is debated again; and how a party covenant's
    attitude toward a troupe covenant on the other side moves. All of it
    is written when the meeting closes."""

    def needs_answer(self, saga: Saga, tribunal: Tribunal, meeting: Meeting) -> bool:
        # Each ruling's words, fine and term are the storyguide's.
        return bool(tribunal_sheet.heard_cases(tribunal))

    def fields(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        cases = tribunal_sheet.heard_cases(tribunal)
        found: list[DialogField] = []
        offered = ruling_templates.templates(saga)
        termed = {
            t["name"]
            for t in offered
            if ruling_templates.YEARS in ruling_templates.blanks(t["text"])
        }
        for c in cases:
            kept = ruling_of(meeting, c)
            short = _short(c.title)
            won = certamen_winner(meeting, c)
            start = (
                "Settled at the private hearing."
                if settled(meeting, c)
                else f"Decided by certamen for the {'prosecution' if won == FOR else 'defence'}."
                if won is not None
                else vote_outcome(meeting, c)
            )
            found += [
                DialogField(
                    f"template_{c.id}",
                    f"{short}: written from",
                    "select",
                    kept.get("template", ""),
                    options=[
                        ("Written out", ""),
                        *((t["name"], t["name"]) for t in offered),
                    ],
                    hint="A template's blanks are asked next (The saga's settings keep "
                    "the templates).",
                ),
                DialogField(
                    f"outcome_{c.id}",
                    f"{short}: the ruling",
                    "text",
                    kept.get("outcome") or c.outcome or start,
                    show_if=lambda v, cid=c.id: not v.get(f"template_{cid}"),
                ),
                DialogField(
                    f"fine_{c.id}",
                    f"{short}: fine",
                    "optfloat",
                    kept.get("fine"),
                    hint="Pawns of vis, or pounds of silver with no Art.",
                ),
                DialogField(
                    f"art_{c.id}",
                    f"{short}: fine in",
                    "select",
                    kept.get("art") or "",
                    options=pairs(ARTS),
                    allow_blank=True,
                    show_if=lambda v, cid=c.id: v.get(f"fine_{cid}") is not None,
                ),
                DialogField(
                    f"who_{c.id}",
                    f"{short}: fined",
                    "text",
                    kept.get("who", c.against),
                    show_if=lambda v, cid=c.id: v.get(f"fine_{cid}") is not None,
                ),
                DialogField(
                    f"code_{c.id}",
                    f"{short}: into the Code",
                    "check",
                    kept.get("code", c.kind == "motion"),
                ),
                DialogField(
                    f"term_{c.id}",
                    f"{short}: term",
                    "optint",
                    kept.get("term"),
                    hint="Years until it comes back to be debated again (blank: "
                    "never). A notice comes the season before and when it "
                    "ends, and it goes back on the docket.",
                    show_if=lambda v, cid=c.id: v.get(f"template_{cid}") not in termed,
                ),
                *_march_fields(c, kept),
            ]
            pair = parties(saga, c)
            if pair is not None:
                other, player = pair
                found.append(
                    DialogField(
                        f"attitude_{c.id}",
                        f"{short}: {other.name}",
                        "select",
                        kept.get("attitude", default_attitude(meeting, c, other)),
                        options=[(a, a) for a in ATTITUDE_CHANGES],
                        required=True,
                        hint=f"How {other.name}'s attitude toward {player.name} moves.",
                    )
                )
        if not cases:
            found.append(DialogField("none", "", "info", "No case was heard."))
        return [*found, _note_field(meeting, self.key)]

    def validate(self, meeting: Meeting, values: dict[str, Any]):
        for key, value in values.items():
            if key.startswith("fine_") and value is not None and value <= 0:
                return "A fine is more than nothing; leave it blank for none."
            if key.startswith("term_") and value is not None and value < 1:
                return "A term is a year or more; leave it blank for none."
            if key.startswith("refused_"):
                problem = hermetic_law.refusals_problem(value)
                if problem:
                    return problem
        return None

    def apply(
        self, saga: Saga, tribunal: Tribunal, meeting: Meeting, values: dict[str, Any]
    ):
        kept = meeting.setdefault("rulings", {})
        asked: list[Case] = []
        for case in tribunal_sheet.heard_cases(tribunal):
            if f"template_{case.id}" not in values:
                continue
            before = kept.get(case.id, {})
            name = values.get(f"template_{case.id}") or ""
            template = ruling_templates.named(saga, name) if name else None
            record = {
                "template": name if template is not None else "",
                "fine": values.get(f"fine_{case.id}"),
                "art": values.get(f"art_{case.id}") or "",
                "who": values.get(f"who_{case.id}", ""),
                "code": bool(values.get(f"code_{case.id}")),
                "attitude": values.get(f"attitude_{case.id}", "0"),
                "term": values.get(f"term_{case.id}"),
                "marched": hermetic_law.marched(
                    bool(values.get(f"march_{case.id}")),
                    values.get(f"refused_{case.id}"),
                ),
                "refused": values.get(f"refused_{case.id}"),
            }
            if template is None:
                case.outcome = values.get(f"outcome_{case.id}", "")
            else:
                blanks = _blanks(case, template, before, record["term"])
                record["blanks"] = blanks
                record["term"] = _years(blanks) or record["term"]
                case.outcome = ruling_templates.fill(template["text"], blanks)
                asked.append(case)
            record["outcome"] = case.outcome
            kept[case.id] = record
        _keep_note(meeting, self.key, values)
        return _ask_blanks(saga, tribunal, meeting, self, asked)

    def text(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        lines = []
        for c in tribunal_sheet.heard_cases(tribunal):
            kept = ruling_of(meeting, c)
            line = f"[b]{escape(c.title)}:[/] {escape(c.outcome or '(no ruling yet)')}"
            if kept.get("fine"):
                line += f" · fine {escape(fine_text(kept))}"
            if kept.get("term"):
                line += f" · debated again in {kept['term']} years"
            if kept.get("marched"):
                line += " · Marched: cast out when the Tribunal closes"
            lines.append(line)
        return _join(*lines, _note_text(meeting, self.key))

    def guide(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        return (
            "Each ruling starts from how its vote went. Closing the meeting "
            "writes them: each case decided, a fine owed to the treasury, the "
            "ruling into the Peripheral Code if ticked, the party's attitude "
            "moved, and a term's end set to come due.",
            "Choose a template and its blanks are asked next, making the "
            "ruling's words. A {years} blank, or the term given a written-out "
            "ruling, sets a term in years: a notice comes the season before it ends and when it does, "
            "and the matter goes back on the docket. Written out, the words "
            "are yours.",
        )

    def minutes(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        lines = []
        fines = []
        for c in tribunal_sheet.heard_cases(tribunal):
            if not c.outcome.strip():
                continue
            lines.append(f"{c.title}: {c.outcome.rstrip('.')}.")
            kept = ruling_of(meeting, c)
            if kept.get("fine"):
                fines.append(f"fine {fine_text(kept)}")
        return " ".join(lines), "; ".join(fines)


def _march_fields(case: Case, kept: dict[str, Any]) -> list[DialogField]:
    """A conviction's Wizard's March (rules.hermetic_law): called and
    carried for a high crime, or the lesser penalty refused three times."""
    short = _short(case.title)
    found = []
    if hermetic_law.may_march(case):
        found.append(
            DialogField(
                f"march_{case.id}",
                f"{short}: Marched",
                "check",
                bool(kept.get("marched", case.kind == hermetic_law.MARCH)),
                hint="The prosecution called for a March and a majority carried "
                "it (a tie defeats it), or the Tribunal ratified a Quaesitor's "
                "(HoH: TL pp. 58, 63).",
            )
        )
    if case.kind == "charge":
        found.append(
            DialogField(
                f"refused_{case.id}",
                f"{short}: penalty refused",
                "optint",
                kept.get("refused"),
                hint=f"Times the convicted magus refused a lesser penalty: at "
                f"{hermetic_law.REFUSALS} they're Marched (HoH: TL p. 59).",
            )
        )
    return found


def _years(blanks: dict[str, str]) -> int | None:
    years = str(blanks.get(ruling_templates.YEARS) or "").strip()
    return int(years) if years.isdigit() and int(years) > 0 else None


def _blanks(
    case: Case, template: dict[str, str], before: dict[str, Any], term: int | None
) -> dict[str, str]:
    """A template's blanks as they stand: as last filled for this template,
    else suggested from the case."""
    same = before.get("template") == template["name"]
    kept = before.get("blanks", {}) if same else {}
    return {
        blank: kept.get(blank) or ruling_templates.suggested(case, blank, term)
        for blank in ruling_templates.blanks(template["text"])
    }


def _ask_blanks(
    saga: Saga,
    tribunal: Tribunal,
    meeting: Meeting,
    step: Step,
    cases: list[Case],
) -> Form | None:
    """The blanks of each case's template, a form a case: each makes its
    ruling's words (and a {years} blank its term), and the minutes are
    written again."""
    if not cases:
        return None
    case, rest = cases[0], cases[1:]
    kept = ruling_of(meeting, case)
    template = ruling_templates.named(saga, kept.get("template", ""))
    if template is None:
        return _ask_blanks(saga, tribunal, meeting, step, rest)

    def fields() -> list[DialogField]:
        found = [
            DialogField("_says", "", "info", escape(template["text"])),
        ]
        for blank in ruling_templates.blanks(template["text"]):
            value = kept.get("blanks", {}).get(blank, "")
            if blank == ruling_templates.YEARS:
                found.append(
                    DialogField(
                        f"blank_{blank}",
                        "Years",
                        "optint",
                        int(value) if str(value).isdigit() else None,
                        hint="Until it is debated again.",
                    )
                )
            else:
                found.append(
                    DialogField(f"blank_{blank}", blank.capitalize(), "text", value)
                )
        return found

    def filled(values: dict[str, Any]) -> dict[str, str]:
        return {
            k.removeprefix("blank_"): "" if v is None else str(v)
            for k, v in values.items()
            if k.startswith("blank_")
        }

    def live(values: dict[str, Any]) -> str:
        return escape(ruling_templates.fill(template["text"], filled(values)))

    def apply(values: dict[str, Any]) -> Form | None:
        blanks = filled(values)
        kept["blanks"] = blanks
        kept["term"] = _years(blanks) or kept.get("term")
        case.outcome = kept["outcome"] = ruling_templates.fill(template["text"], blanks)
        write_minutes(saga, tribunal, meeting, step)
        return _ask_blanks(saga, tribunal, meeting, step, rest)

    return Form(
        f"Ruling: {escape(case.title)} ({escape(template['name'])})",
        fields,
        apply,
        live=live,
        save_label="Rule",
        help_id="hold-tribunal",
    )


#: The attitude moves a ruling can make, as the yearly step offers them.
ATTITUDE_CHANGES = ("0", "+1", "+2", "-1", "-2", "-3")


def _short(title: str) -> str:
    """A case's title cut to fit beside a field's own words."""
    return title if len(title) <= 18 else title[:17] + "…"


def ruling_of(meeting: Meeting, case: Case) -> dict[str, Any]:
    return meeting.get("rulings", {}).get(case.id, {})


def fine_text(kept: dict[str, Any]) -> str:
    """ "3 pawns of Corpus" or "10 pounds of silver"."""
    entry = TreasuryEntry("fine", kept.get("fine") or 0, art=kept.get("art") or "")
    if not entry.art:
        entry.kind = "silver"
    return tribunal_sheet.amount_text(entry)


def parties(saga: Saga, case: Case) -> tuple[Covenant, Covenant] | None:
    """A case between a troupe covenant and another recorded covenant:
    (the other, the troupe's); None otherwise."""
    played = world.player_covenants(saga)
    for player in played:
        for words, other_words in (
            (case.brought_by, case.against),
            (case.against, case.brought_by),
        ):
            if not _party(player, words):
                continue
            other = next(
                (
                    c
                    for c in saga.covenants
                    if c is not player and not c.played and _party(c, other_words)
                ),
                None,
            )
            if other is not None:
                return other, player
    return None


def default_attitude(meeting: Meeting, case: Case, other: Covenant) -> str:
    """A party that lost its case takes it ill (-1); otherwise no move."""
    kept = meeting.get("votes", {}).get(case.id)
    if kept is None:
        return "0"
    carried = bool(passes(kept_votes(kept), kept.get("tie", "")))
    brought = _party(other, case.brought_by)
    return "0" if carried == brought else "-1"


class Treasury(Step):
    """The treasury as it stands, and the loans that fall due this year."""

    def _due(self, tribunal: Tribunal, meeting: Meeting) -> list[str]:
        year = meeting.get("year")
        return [
            f"{e.who or 'a loan'}: {tribunal_sheet.amount_text(e)}"
            for e in tribunal.treasury
            if e.kind == "loan" and not e.paid and e.due_year == year
        ]

    def fields(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        found = [
            DialogField(f"balance_{n}", "", "info", f"{label}: {words}")
            for n, (label, words) in enumerate(tribunal_sheet.balance_lines(tribunal))
        ]
        due = self._due(tribunal, meeting)
        if due:
            found.append(DialogField("due", "", "info", "Loans due: " + "; ".join(due)))
        return [*found, _note_field(meeting, self.key)]

    def guide(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        return (
            "The treasury's balance, and the loans that fall due this year.",
            "Nothing changes here: note anything paid or lent, and record it "
            "on the Treasury tab.",
        )

    def text(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        balance = [
            f"[$label]{escape(label)}:[/] {escape(words)}"
            for label, words in tribunal_sheet.balance_lines(tribunal)
        ]
        due = self._due(tribunal, meeting)
        return _join(
            *balance,
            f"[$label]Loans due:[/] {escape('; '.join(due))}" if due else "",
            _note_text(meeting, self.key),
        )

    def minutes(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        due = self._due(tribunal, meeting)
        words = "The treasury was reckoned."
        if due:
            words += f" Loans due: {'; '.join(due)}."
        lines = tribunal_sheet.balance_lines(tribunal)
        return words, lines[0][1] if lines else ""


class Closing(Step):
    """Ends the meeting: each case with a ruling is decided, the meeting
    goes into the Diary, and the next one is set."""

    def needs_answer(self, saga: Saga, tribunal: Tribunal, meeting: Meeting) -> bool:
        # Closing can't be undone: the storyguide closes the meeting.
        return True

    def fields(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        return [
            DialogField("what", "", "info", closing_text(saga, tribunal, meeting)),
            _note_field(meeting, self.key),
        ]

    def text(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        return escape(closing_text(saga, tribunal, meeting))

    def save_label(self):
        return "Close"

    def guide(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        return (
            closing_text(saga, tribunal, meeting),
            "Closing ends the meeting; its steps can't be held again afterwards.",
        )

    def minutes(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        return (
            f"The Tribunal closed; it meets again in "
            f"{meeting.get('season', 'Summer')} {_next(tribunal, meeting)}.",
            "",
        )


#: The Grand Tribunal meets every 33 years, in 1228 and 1261 (Guardians of
#: the Forests p. 140).
GRAND_TRIBUNAL_EVERY, GRAND_TRIBUNAL_YEAR = 33, 1228


def grand_tribunal_year(year: int) -> bool:
    return (year - GRAND_TRIBUNAL_YEAR) % GRAND_TRIBUNAL_EVERY == 0


def next_grand_tribunal(year: int) -> int:
    """The first Grand Tribunal after `year` (the year itself excluded)."""
    return (
        year
        + GRAND_TRIBUNAL_EVERY
        - (year - GRAND_TRIBUNAL_YEAR) % GRAND_TRIBUNAL_EVERY
    )


def _next(tribunal: Tribunal, meeting: Meeting) -> int:
    """The next meeting's year: its interval on, a year earlier if that is
    a Grand Tribunal's year and the Tribunal's customs say so."""
    year = int(meeting.get("year") or 0) + max(1, tribunal.meets_every)
    if tribunal_packages.of(tribunal).skips_grand_tribunal and grand_tribunal_year(
        year
    ):
        return year - 1
    return year


def closing_text(saga: Saga, tribunal: Tribunal, meeting: Meeting) -> str:
    """What closing the meeting does."""
    decided = sum(bool(c.outcome.strip()) for c in tribunal_sheet.heard_cases(tribunal))
    words = f"{decided} case{'' if decided == 1 else 's'}"
    return (
        f"Closing ends the meeting: {words} with a ruling are decided (their "
        f"fines owed to the treasury, and into the Code as the rulings say), "
        f"the Acta goes into the Diary, and the next meeting is set for "
        f"{meeting.get('season', 'Summer')} {_next(tribunal, meeting)}."
    )


#: The package steps the core knows how to hold, by name: what the list
#: calls each, its kind, and when it is held: on the first day after the
#: attendance ("opening"), or on the last day before the rulings ("end")
#: or just before the closing ("closing").
_PACKAGE_STEPS: dict[str, tuple[str, type[Step], str]] = {
    "elections": ("Elections", Elections, "end"),
    "succession": ("The Praeco's succession", Succession, "opening"),
    "host_by_lot": ("The next host, by lot", HostByLot, "closing"),
}


#: The steps that fill the Tribunal's offices, so the Acta lists them.
OFFICE_STEPS = {"elections", "sortition", "archon_polemarch"}


def register_step(name: str, title: str, kind: type[Step], when: str) -> None:
    """Makes a package's own step one the meeting can hold, under the name
    its package lists in meeting_steps."""
    _PACKAGE_STEPS[name] = (title, kind, when)


def steps(tribunal: Tribunal, meeting: Meeting) -> list[Step]:
    """The order of business, in the order it is held."""
    last = days(meeting)
    added: dict[str, list[Step]] = {"opening": [], "end": [], "closing": []}
    for name in tribunal_packages.of(tribunal).meeting_steps:
        title, kind, when = _PACKAGE_STEPS.get(name, (name.title(), Step, "end"))
        added[when].append(kind(name, title, 1 if when == "opening" else last))
    found: list[Step] = [
        Attendance("attendance", "The roll call and proxies", 1),
        Opening("opening", "Opening and the oaths", 1),
        *added["opening"],
    ]
    cases = sorted(
        tribunal_sheet.heard_cases(tribunal), key=lambda c: day_of(meeting, c)
    )
    for case in cases:
        found.append(Hearing(case, day_of(meeting, case)))
        if not settled(meeting, case) and certamen_winner(meeting, case) is None:
            found.append(Vote(case, day_of(meeting, case)))
    found += [
        *added["end"],
        Rulings("rulings", "Rulings and fines", last),
        Treasury("treasury", "Treasury and vis", last),
        *added["closing"],
        Closing("closing", "Closing", last),
    ]
    return found


def held(meeting: Meeting, step: Step) -> bool:
    return step.key in meeting.get("done", [])


def current(tribunal: Tribunal, meeting: Meeting) -> Step:
    """The step in hand: the first not yet held."""
    found = steps(tribunal, meeting)
    return next((s for s in found if not held(meeting, s)), found[-1])


def now_text(tribunal: Tribunal, meeting: Meeting) -> str:
    """ "The Second Day › Fengheld v. Arnhaven"."""
    step = current(tribunal, meeting)
    return f"{day_name(step.day)} › {step.title}"


# -- holding a step --


def _when(saga: Saga, meeting: Meeting) -> tuple[int, Season | Literal[""]]:
    return int(meeting.get("year") or saga.current_year), meeting.get("season", "")


def write_minutes(saga: Saga, tribunal: Tribunal, meeting: Meeting, step: Step) -> None:
    """The step's minutes, one Diary entry a step with its numbers in the
    margin; holding a step again rewrites its entry."""
    words, margin = step.minutes(saga, tribunal, meeting)
    note = meeting.get("notes", {}).get(step.key, "")
    words = " ".join(w for w in (words, note) if w)
    if not words:
        return
    year, season = _when(saga, meeting)
    title = f"¶ {day_name(step.day)}: {step.title}"
    written = meeting.setdefault("minutes", {})
    entry = next((e for e in tribunal.diary if e.id == written.get(step.key)), None)
    if entry is None:
        entry = TribunalDiaryEntry(year, season)
        tribunal.diary.append(entry)
        written[step.key] = entry.id
    entry.title, entry.details, entry.margin = title, words, margin


def write_free_proxies(
    saga: Saga, tribunal: Tribunal, meeting: Meeting, step: Step
) -> None:
    """A vote's minutes keep whose sigils were cast as their holders chose
    (owner to holder), for each owner to disown afterwards
    (tribunal_proxies; HoH: TL p. 48)."""
    if not isinstance(step, Vote):
        return
    entry_id = meeting.get("minutes", {}).get(step.key)
    entry = next((e for e in tribunal.diary if e.id == entry_id), None)
    if entry is None:
        return
    entry.free_proxies = {
        c.owner_id: c.holder_id
        for _voter, _seats, casts in seat_casts(saga, tribunal, meeting, step.case)
        for c in casts
        if c.free and c.owner_id and c.holder_id
    }


#: What is told when a step is held (Observer): each gets the step just
#: held, after it is marked held. The minutes are the first.
LISTENERS: list[Callable[[Saga, Tribunal, Meeting, Step], None]] = [
    write_minutes,
    write_free_proxies,
]


def _decide(saga: Saga, tribunal: Tribunal, meeting: Meeting) -> None:
    """Each case with a ruling is decided, and what its ruling says is
    written: the Peripheral Code, the fine owed to the treasury, and the
    party's attitude."""
    year, season = _when(saga, meeting)
    for case in tribunal_sheet.heard_cases(tribunal):
        if not case.outcome.strip():
            continue
        case.status = CASE_DECIDED
        kept = ruling_of(meeting, case)
        if kept.get("term"):
            case.term_ends_year = year + int(kept["term"])
            case.term_ends_season = season or "Summer"
            case.term_docketed = False
        if kept.get("code"):
            tribunal.rulings.append(Ruling(case.title, year, case.outcome, case.id))
        if kept.get("marched"):
            hermetic_law.renounce(saga, tribunal, case, year)
        if kept.get("fine"):
            art = kept.get("art") or ""
            tribunal.treasury.append(
                TreasuryEntry(
                    "fine" if art else "silver",
                    kept["fine"],
                    art=art,
                    who=kept.get("who", ""),
                    case_id=case.id,
                    note="" if art else "a fine, owed",
                )
            )
        change = int(kept.get("attitude") or 0)
        pair = parties(saga, case)
        if change and pair is not None:
            other, player = pair
            attitude = world.attitude_toward(other, player.id)
            if attitude is None:
                attitude = Attitude(player.id, 0)
                other.attitudes.append(attitude)
            attitude.reasons.append(
                Reason(f"Ruled on at Tribunal: {case.title}", change, year, season)
            )


def acta_text(saga: Saga, tribunal: Tribunal, meeting: Meeting) -> str:
    """The Acta, built from the meeting (acta.ActaBuilder)."""
    year, season = _when(saga, meeting)
    builder = acta.ActaBuilder().heading(
        tribunals.title_text(tribunal.name), meeting.get("place", ""), season, year
    )
    attending = [
        c.name
        for c in tribunals.covenants_of(saga, tribunal)
        if sum(present(saga, tribunal, meeting, c)) > 0
    ]
    builder.attendance(attending, present_text(saga, tribunal, meeting))
    for case in tribunal_sheet.heard_cases(tribunal):
        if case.outcome.strip():
            kept = ruling_of(meeting, case)
            fine = fine_text(kept) if kept.get("fine") else ""
            builder.ruling(case.title, case.outcome, fine, kept.get("who", ""))
    if OFFICE_STEPS & set(meeting.get("done", [])):
        for office in tribunal_packages.entries(tribunal, tribunal.package, "archai"):
            holder = saga.character(office.get("holder_id"))
            if holder is not None:
                term = office.get("term_ends")
                builder.office(
                    office.get("office") or "to an office",
                    holder.name,
                    str(term) if term else "",
                )
    witnesses = [
        c.name
        for c in (
            saga.character(tribunal.praeco_id),
            saga.character(tribunal.quaesitor_id),
        )
        if c is not None
    ]
    return builder.witnesses(witnesses).text()


def _close(saga: Saga, tribunal: Tribunal, meeting: Meeting) -> None:
    """The meeting ends: its rulings are written, the Acta goes into the
    Diary, and the next meeting is set."""
    year, season = _when(saga, meeting)
    text = acta_text(saga, tribunal, meeting)
    _decide(saga, tribunal, meeting)
    tribunal.diary.append(
        TribunalDiaryEntry(
            year,
            season,
            acta.title(tribunals.title_text(tribunal.name), season, year),
            text,
        )
    )
    tribunal.next_year = _next(tribunal, meeting)
    tribunal.next_season = meeting.get("season") or tribunal.next_season
    tribunal.meeting = None


def position(
    tribunal: Tribunal, meeting: Meeting, step: Step
) -> tuple[int, int, Step | None]:
    """Where `step` stands in the order of business: its number, how many
    steps there are, and the next one (None after the last)."""
    found = steps(tribunal, meeting)
    keys = [s.key for s in found]
    index = keys.index(step.key) if step.key in keys else len(found) - 1
    following = found[index + 1] if index + 1 < len(found) else None
    return index + 1, len(found), following


def next_step(tribunal: Tribunal, meeting: Meeting, step: Step) -> Step | None:
    """The step holding `step` leads to: the one after it, or (when that
    was held already) the step in hand; None after the Closing."""
    if isinstance(step, Closing):
        return None
    _number, _count, following = position(tribunal, meeting, step)
    if following is not None and not held(meeting, following):
        return following
    in_hand = current(tribunal, meeting)
    if held(meeting, in_hand) or in_hand.key == step.key:
        return None
    return in_hand


def guide_lines(
    saga: Saga,
    tribunal: Tribunal,
    meeting: Meeting,
    step: Step,
    markup: bool = True,
) -> list[str]:
    """What the app works out at `step` and what your entries change: the
    details panel's markup lines, or (`markup` False) the form head's
    plain ones."""
    worked, entered = step.guide(saga, tribunal, meeting)

    def line(head: str, words: str) -> str:
        if not words:
            return ""
        return f"[b]{head}[/] {escape(words)}" if markup else f"{head} {words}"

    return [
        found
        for found in (
            line("Worked out for you:", worked),
            line("What you enter changes:", entered),
        )
        if found
    ]


#: The key of a step form's What happens toggle among its values: on, the
#: form shows how saving goes on and what the step works out and changes.
WHAT_HAPPENS = "what_happens"


def _intro(
    saga: Saga, tribunal: Tribunal, meeting: Meeting, step: Step
) -> list[DialogField]:
    """The head of a step's form: one line, where it stands and what
    follows; then, while What happens is on, how saving goes on and its
    guide."""
    number, count, _following = position(tribunal, meeting, step)
    following = next_step(tribunal, meeting, step)
    # How saving goes on, under What happens; none where the line says it.
    going_on: list[str] = []
    if isinstance(step, Closing):
        then = "Closing ends the meeting."
        going_on = ["Saving holds it and closes the meeting."]
    elif following is None:
        then = "Saving holds it."
    else:
        then = f"Next: {following.title}."
        going_on = [
            "Saving holds it and opens the next step. "
            "Cancel to stop; the meeting waits at the step in hand."
        ]
    lines = [*going_on, *guide_lines(saga, tribunal, meeting, step, markup=False)]

    def what_happens_on(values: dict[str, Any]) -> bool:
        return bool(values.get(WHAT_HAPPENS))

    return [
        DialogField(WHAT_HAPPENS, "What happens", "toggle", False),
        DialogField("_where", "", "info", f"Step {number} of {count}. {then}"),
        *(
            DialogField(f"_guide_{i}", "", "info", line, show_if=what_happens_on)
            for i, line in enumerate(lines)
        ),
    ]


def _then(step: Any, after: Callable[[], Any]) -> Any:
    """`step`, with `after()` run once it and every form it leads to are
    saved, or a question it asks answered (None: at once)."""
    if step is None:
        return after()
    if isinstance(step, Form):
        return followed(step, lambda done: _then(done, after))
    if isinstance(step, Then):
        return replace(step, step=_then(step.step, after))
    if isinstance(step, Confirm):
        yes = step.apply
        return replace(
            step,
            apply=lambda: _then(yes(), after),
            others=tuple(
                replace(a, apply=lambda given=a.apply: _then(given(), after))
                for a in step.others
            ),
        )
    return step


def _mark_held(saga: Saga, tribunal: Tribunal, meeting: Meeting, step: Step) -> None:
    """`step` held: marked done, its minutes written, and the Closing
    ending the meeting."""
    done = meeting.setdefault("done", [])
    if step.key not in done:
        done.append(step.key)
    for listener in LISTENERS:
        listener(saga, tribunal, meeting, step)
    if isinstance(step, Closing):
        _close(saga, tribunal, meeting)


def step_form(
    saga: Saga,
    tribunal: Tribunal,
    step: Step,
    meeting: Meeting | None = None,
) -> Form:
    """Hold `step` of the meeting being held (or of `meeting`, a new one
    its roll call begins): its form; on saving it (and any form it asks
    next, such as a ruling's blanks) the step is marked held and the next
    step's form opens (commands.Then); the Closing ends the meeting."""
    record = meeting if meeting is not None else tribunal.meeting
    assert record is not None

    def validate(values: dict[str, Any]) -> str | None:
        # A debate under way is played out or ended first: another step,
        # or this hearing again, would begin a second debate or count its
        # half-played levels.
        debating = debate_under_way(tribunal) if meeting is None else None
        if debating is not None:
            return (
                f"The debate on {debating.title} is under way: play it on with "
                "Next round, or End debate, first."
            )
        return step.validate(record, values)

    def go_on() -> Any:
        return _onward(saga, tribunal, step)

    def apply(values: dict[str, Any]) -> Any:
        tribunal.meeting = record
        asked = step.apply(saga, tribunal, record, values)
        if step.under_way(record):
            return asked  # held when what it began ends (a debate)
        _mark_held(saga, tribunal, record, step)
        return _then(asked, go_on)

    number, count, _following = position(tribunal, record, step)
    heading = (
        f"Hold Tribunal: {tribunals.title(tribunal)}"
        if meeting is not None
        else f"Step {number} of {count}: {day_name(step.day)}, {step.title}"
    )
    return Form(
        heading,
        lambda: [
            *_intro(saga, tribunal, record, step),
            *step.fields(saga, tribunal, record),
        ],
        apply,
        validate=validate,
        live=lambda values: step.live(saga, tribunal, record, values),
        save_label=step.save_label(),
        help_id="hold-tribunal",
    )


def hold(saga: Saga, tribunal: Tribunal) -> Command:
    """Hold Tribunal: the step in hand, or (with no meeting being held)
    a new meeting's Opening; cancelling that holds none. A debate under
    way goes on where it stands."""
    if tribunal.meeting is not None:
        debating = debate_under_way(tribunal)
        if debating is not None:
            return _resume(saga, tribunal, debating)
        return step_form(saga, tribunal, current(tribunal, tribunal.meeting))
    meeting = _begin(saga, tribunal)
    return step_form(saga, tribunal, steps(tribunal, meeting)[0], meeting)


# -- what the hall shows --


def record(saga: Saga, tribunal: Tribunal) -> Meeting:
    """The meeting being held, or the one Hold Tribunal would open (not
    kept): what the hall shows before it opens."""
    return tribunal.meeting if tribunal.meeting is not None else _begin(saga, tribunal)


def title(saga: Saga, tribunal: Tribunal) -> str:
    """ "The Meeting: Summer 1228", or "The Next Meeting: Summer 1228"."""
    meeting = record(saga, tribunal)
    words = "The Meeting" if tribunal.meeting is not None else "The Next Meeting"
    return f"{words}: {meeting.get('season', '')} {meeting.get('year', '')}"


@dataclass(frozen=True)
class StepBar:
    """What the bar over the meeting says: the step in hand (or that the
    meeting is not yet open), and whether there is a meeting to abandon."""

    words: str
    opened: bool


def step_bar(saga: Saga, tribunal: Tribunal) -> StepBar:
    """The bar over the meeting (Facade): it asks the meeting which step
    is in hand rather than reading its steps."""
    meeting = tribunal.meeting
    if meeting is None:
        return StepBar("Not yet opened: Hold calls the roll and opens it.", False)
    number, count, _following = position(tribunal, meeting, current(tribunal, meeting))
    return StepBar(f"Step {number} of {count}: {now_text(tribunal, meeting)}", True)


def facts(saga: Saga, tribunal: Tribunal) -> list[Fact]:
    """Where it is held, the step after the one in hand (the step bar
    names that one), the votes in the hall and the quorum."""
    meeting = record(saga, tribunal)
    held_at = Fact("Held at", meeting.get("place") or "(not set)")
    if tribunal.meeting is None:
        return [held_at]
    following = next_step(tribunal, meeting, current(tribunal, meeting))
    return [
        held_at,
        Fact(
            "Then",
            following.title if following is not None else "the meeting closes",
        ),
        Fact("Present", present_text(saga, tribunal, meeting)),
        Fact("Quorum", quorum(saga, tribunal, meeting)),
    ]


def business_title(saga: Saga, tribunal: Tribunal) -> str:
    count = days(record(saga, tribunal))
    return f"Order of Business ({count} day{'' if count == 1 else 's'})"


def business_grid(saga: Saga, tribunal: Tribunal) -> Grid:
    """The steps by day, each day a heading over its steps (keyed by
    their place in the order of business), each marked held ✓, in hand ▶
    or to come."""
    meeting = record(saga, tribunal)
    now = current(tribunal, meeting).key if tribunal.meeting is not None else None
    rows: list[list[str]] = []
    keys: list[int | None] = []
    styles: dict[tuple[int, int], str] = {}
    shown_day = 0
    for index, step in enumerate(steps(tribunal, meeting)):
        if step.day != shown_day:
            rows.append([day_name(step.day), ""])
            keys.append(None)
            shown_day = step.day
        row = len(rows)
        if held(meeting, step):
            mark = "✓ held"
        elif step.key == now:
            mark = "▶ in hand"
            styles[(row, 0)] = styles[(row, 1)] = "b"
        else:
            mark = "to come"
            styles[(row, 1)] = "$label"
        rows.append([step.title, mark])
        keys.append(index)
    return Grid(["Step", ""], rows, keys, "", styles, caps=[44, 9])


def _attending(
    saga: Saga, tribunal: Tribunal, meeting: Meeting, voter: Covenant | Envoy
) -> list[str]:
    """A voter's magi, those absent, the proxies it carries and its votes
    in the hall (an envoy has no roll: its own vote and the sigils it
    carries)."""
    if isinstance(voter, Envoy):
        carries = str(voter.proxies) if voter.proxies else ""
        return ["", "", carries, str(votes_of(saga, tribunal, meeting, voter))]
    proxies = carried(tribunal, meeting, voter)
    set_aside = proxies and ruling(meeting, voter) == SET_ASIDE
    votes = str(sum(present(saga, tribunal, meeting, voter)))
    if not shows(saga, tribunal, meeting, voter):
        votes = f"0, no {tribunal_packages.of(tribunal).credential}"
    return [
        str(world.votes(saga, voter)),
        str(absent(saga, meeting, voter)),
        f"{proxies} (set aside)" if set_aside else str(proxies),
        votes,
    ]


def vote_case(saga: Saga, tribunal: Tribunal) -> Case | None:
    """The case the Vote section shows: the one in hand (its debate or
    its vote), else the last voted on, else the first to be heard but one
    settled at its hearing or by certamen, which no vote follows. While
    the roll is called, as with no meeting open, no case is in hand."""
    meeting = record(saga, tribunal)
    if not at_roll_call(tribunal):
        now = current(tribunal, meeting)
        if isinstance(now, (Hearing, Vote)):
            return now.case
    cases = [
        c
        for c in tribunal_sheet.heard_cases(tribunal)
        if not settled(meeting, c) and certamen_winner(meeting, c) is None
    ]
    voted = [c for c in cases if c.id in meeting.get("votes", {})]
    if voted:
        return voted[-1]
    return min(cases, key=lambda c: day_of(meeting, c), default=None)


def vote_title(saga: Saga, tribunal: Tribunal) -> str:
    """ "The Vote: Fengheld v. Keep (23 votes)", or with no case to vote
    on, "The Vote (23 votes in the hall)"."""
    votes, _ = hall(saga, tribunal, record(saga, tribunal))
    counted = plural(votes, "vote")
    case = vote_case(saga, tribunal)
    if case is None:
        return f"The Vote ({counted} in the hall)"
    return f"The Vote: {case.title} ({counted})"


#: The vote table's columns: who is in the hall, then how they vote.
_HALL_COLUMNS = ["Covenant", "Magi", "Absent", "Proxies", "Votes"]
_VOTE_COLUMNS = ["For", "Against", "Undecided", "Note"]


def vote_grid(saga: Saga, tribunal: Tribunal, *, tally_row: bool = False) -> Grid:
    """Each covenant once, as the Praeco calls it: its magi, those absent,
    the proxies it carries and its votes in the hall; then, with a case
    to vote on, its votes for, against and undecided, and those the
    debate swayed; then (`tally_row`) the tally, as a row of the grid.
    Under a secret ballot only who is in the hall: the Hall shows the
    tally kept."""
    case = vote_case(saga, tribunal)
    meeting = record(saga, tribunal)
    rows: list[list[str]] = []
    styles: dict[tuple[int, int], str] = {}
    if case is None or tribunal_packages.secret_ballot(tribunal):
        for voter in voters(saga, tribunal, meeting):
            rows.append([voter.name, *_attending(saga, tribunal, meeting, voter)])
        return Grid(
            _HALL_COLUMNS,
            rows,
            list(range(len(rows))),
            "No covenant belongs to this Tribunal yet.",
            caps=[22, 4, 6, 13, 0],
        )
    called = list(call_the_vote(saga, tribunal, meeting, case))
    note_column = len(_HALL_COLUMNS) + 3
    for index, c in enumerate(called):
        note = ""
        if _party(c.covenant, case.brought_by):
            note = "brings it"
        elif _party(c.covenant, case.against):
            note = "defends"
        if c.swayed:
            note = _join_words(note, f"{c.swayed} swayed")
            styles[(index, note_column)] = "$warning"
        rows.append(
            [
                c.covenant.name,
                *_attending(saga, tribunal, meeting, c.covenant),
                str(c.yes),
                str(c.no),
                str(c.abstain),
                note,
            ]
        )
    keys: list[int | None] = list(range(len(rows)))
    if called and tally_row:
        yes, no, abstain = called[-1].tally
        rows.append(
            ["Tally", "", "", "", str(yes + no + abstain), str(yes), str(no)]
            + [str(abstain), ""]
        )
        keys.append(None)
        for column in range(len(rows[-1])):
            styles[(len(rows) - 1, column)] = "b"
    return Grid(
        _HALL_COLUMNS + _VOTE_COLUMNS,
        rows,
        keys,
        "No covenant belongs to this Tribunal yet.",
        styles,
        caps=[22, 4, 6, 13, 5, 3, 7, 9, 24],
    )


def _join_words(first: str, second: str) -> str:
    return f"{first}; {second}" if first else second


def vote_ops(saga: Saga, tribunal: Tribunal) -> SectionOps:
    """Edit holds the vote on the case the section shows; while the roll
    is called (or no meeting is open) it holds the roll call first. With
    no case, the table shows only who is in the hall, and Edit holds the
    roll call again; with a case no vote follows, the step in hand."""

    def edit(_row: int) -> Command:
        if tribunal.meeting is None or at_roll_call(tribunal):
            return hold(saga, tribunal)
        case = vote_case(saga, tribunal)
        key = "attendance" if case is None else f"vote:{case.id}"
        found = steps(tribunal, tribunal.meeting)
        step = next((s for s in found if s.key == key), None)
        if step is None:
            return hold(saga, tribunal)
        return step_form(saga, tribunal, step)

    return SectionOps(
        edit=edit,
        rows=lambda: [c.name for c in voters(saga, tribunal, record(saga, tribunal))],
    )


def in_hand_row(tribunal: Tribunal) -> int:
    """The step in hand's place in the order of business (the roll call's,
    with no meeting open)."""
    if tribunal.meeting is None:
        return 0
    key = current(tribunal, tribunal.meeting).key
    found = steps(tribunal, tribunal.meeting)
    return next(i for i, step in enumerate(found) if step.key == key)


def _case_step(tribunal: Tribunal) -> Hearing | Vote | None:
    """The step in hand, if it hears a case or votes on one."""
    if tribunal.meeting is None:
        return None
    now = current(tribunal, tribunal.meeting)
    return now if isinstance(now, (Hearing, Vote)) else None


def case_in_hand(tribunal: Tribunal) -> Case | None:
    """The case being heard or voted on, if the step in hand is one."""
    now = _case_step(tribunal)
    return None if now is None else now.case


def in_hand_line(tribunal: Tribunal) -> str:
    """The case in hand in a line: being heard or put to the vote, and
    who brings it and against whom ("" with no case in hand)."""
    now = _case_step(tribunal)
    if now is None:
        return ""
    case = now.case
    parts = ["Being heard" if isinstance(now, Hearing) else "Put to the vote"]
    if case.brought_by.strip():
        parts.append(f"brought by {case.brought_by.strip()}")
    if case.against.strip():
        parts.append(f"against {case.against.strip()}")
    return " · ".join(parts)


def step_text(saga: Saga, tribunal: Tribunal, index: int | None) -> str:
    """The details panel: the chosen step, what was entered at it and
    what it worked out."""
    meeting = record(saga, tribunal)
    found = steps(tribunal, meeting)
    if index is None or index >= len(found):
        return "[$label]Choose a step to read what was entered at it.[/]"
    step = found[index]
    if tribunal.meeting is None:
        state = "the meeting is not yet open"
    else:
        state = "held" if held(meeting, step) else "to come"
    heading = f"[b]{escape(step.title)}[/]  {day_name(step.day)}, {state}"
    body = step.text(saga, tribunal, meeting) if tribunal.meeting is not None else ""
    return _join(
        heading,
        body or "[$label]Hold it with Hold step.[/]",
        *guide_lines(saga, tribunal, meeting, step),
    )


def business_ops(saga: Saga, tribunal: Tribunal) -> SectionOps:
    """Edit holds the chosen step (again, if it was held; with no meeting
    open, the Opening), or with none chosen the step in hand; Delete
    abandons the meeting, keeping what its steps changed."""

    def edit(row: int) -> Command:
        if tribunal.meeting is None:
            return hold(saga, tribunal)
        found = steps(tribunal, tribunal.meeting)
        step = found[min(row, len(found) - 1)]
        if isinstance(step, Hearing) and step.under_way(tribunal.meeting):
            return _resume(saga, tribunal, step.case)
        return step_form(saga, tribunal, step)

    def remove(_row: int) -> Command:
        if tribunal.meeting is None:
            return Refuse("Abandon", "No meeting is being held.")

        def apply() -> None:
            tribunal.meeting = None

        return Confirm(
            "Abandon this meeting? What its steps changed stays as it is.",
            apply,
            yes_label="Abandon",
        )

    return SectionOps(
        edit=edit,
        remove=remove,
        rows=lambda: [s.title for s in steps(tribunal, record(saga, tribunal))],
        unchosen=lambda: in_hand_row(tribunal),
    )


def ops(saga: Saga, tribunal: Tribunal) -> dict[str, SectionOps]:
    """The hall's sections the core edits, by id."""
    return {
        BUSINESS_SECTION: business_ops(saga, tribunal),
        VOTE_SECTION: vote_ops(saga, tribunal),
    }


# The packages' own steps register themselves with the meeting.
from . import (  # noqa: F401
    alps_meeting,
    hibernia_meeting,
    normandy_meeting,
    provence_meeting,
    rhine_meeting,
    theban_meeting,
    transylvania_meeting,
)
