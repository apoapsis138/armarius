"""Shared meeting base: `Called`, `Step`, `StepBar` and the helpers more than one
step uses."""

from __future__ import annotations

import random
from collections.abc import Callable, Iterator
from dataclasses import dataclass, replace
from typing import Any, ClassVar, Literal

from .. import (
    blocs,
    mystery_cults,
    players,
    sigil_casting,
    tribunal_packages,
    tribunals,
    world,
)
from ..blocs import AGAINST, FOR, UNDECIDED
from ..commands import (
    Form,
    Then,
)
from ..form_spec import PARSERS, DialogField, FieldError, result
from ..markup import escape
from ..models import (
    Case,
    Character,
    Covenant,
    Meeting,
    RollEntry,
    Saga,
    Season,
    Tribunal,
    TribunalDiaryEntry,
)
from ..rules import debate, sigils
from ..rules.apprentice_seasons import gifted
from ..sheets import tribunal as tribunal_sheet
from ..sigil_casting import Cast, Room
from ..tribunal_packages import Envoy, Sigil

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
        unnamed = min(entry.get("unnamed", 0), covenant.unnamed_magi)
        return len(named_present(saga, meeting, covenant)) + unnamed
    return max(0, world.votes(saga, covenant) - entry.get("absent", 0))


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
        return entry["proxies"]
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


# -- the debate and the vote --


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
    year = meeting.get("year", 0) + max(1, tribunal.meets_every)
    if tribunal_packages.of(tribunal).skips_grand_tribunal and grand_tribunal_year(
        year
    ):
        return year - 1
    return year


def held(meeting: Meeting, step: Step) -> bool:
    return step.key in meeting.get("done", [])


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


def _then_or_end(step: Any) -> Then | None:
    """Kept, then on to `step`; or kept and ended, with no step to follow
    (the desktop runs a kept Then's step next)."""
    return Then(step) if step is not None else None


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


class _Flow:
    """Callbacks into the meeting's step order, wired when `holding` loads, so
    step modules can finish a debate without a circular import."""

    steps: Callable[[Tribunal, Meeting], list[Step]]
    next_step: Callable[[Tribunal, Meeting, Step], Step | None]
    form_of: Callable[[Saga, Tribunal, Step | None], Form | None]
    mark_held: Callable[[Saga, Tribunal, Meeting, Step], None]
    case_step: Callable[[Tribunal], Step | None]


_flow = _Flow()
