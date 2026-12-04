"""The grand hall: a Tribunal's meeting as the desktop draws it, one seat
for each vote in the hall, in one wedge for each covenant, each seat its
magus's House and the side its vote went; the Praeco and the case's
speakers on the floor; the tally; what a chosen seat or wedge shows; and
the opening card shown once as a meeting opens. Only what is drawn is
worked out here, from the meeting as it stands: nothing new is kept."""

from __future__ import annotations

import heapq
import math
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from typing import NamedTuple

from . import arms, catalog, meeting, tribunal_packages, tribunals, world
from .arms import Arms
from .models import Case, Covenant, Meeting, Saga, Tribunal
from .sheets import tribunal as tribunal_sheet
from .tribunal_packages import Envoy


@dataclass(frozen=True)
class Seat:
    """One seat in the hall: whose (a named magus's, an unnamed one's or a
    proxy's), their House (None when it isn't known), and the side it
    voted (meeting.FOR, AGAINST or UNDECIDED). A named magus's seat keeps
    their id. `out` says why a seat casts no vote (meeting.ABSENT, a
    proxy the Presiding Quaesitor set aside, a credential not shown): such
    a seat still shows, faded, and is counted in no tally."""

    who: str
    house_id: str | None
    side: str
    proxy: bool = False
    magus_id: str = ""
    out: str = ""


@dataclass(frozen=True)
class Bench:
    """A covenant's seats (or an envoy's one), and its arms for the
    pennant over them; `called` is False until the Praeco has called it.
    `in_person` counts the magi in the hall, whether they vote or not."""

    covenant: Covenant | Envoy
    seats: tuple[Seat, ...]
    arms: Arms | None
    called: bool = True
    in_person: int = 0


def votes_in(bench: Bench) -> list[Seat]:
    """The bench's seats that cast a vote."""
    return [s for s in bench.seats if not s.out]


def _members(
    saga: Saga, tribunal: Tribunal, meeting_: Meeting, covenant: Covenant
) -> list[Seat]:
    """Who sits for `covenant`, every side undecided: its named magi
    (but the officers, who stand on the floor), then its unnamed ones,
    then the proxies it carries. The absent, proxies set aside and a
    covenant without its credential keep their seats, out of the vote."""
    here = meeting.named_present(saga, meeting_, covenant)
    in_person = meeting.in_person(saga, meeting_, covenant)
    credential = tribunal_packages.of(tribunal).credential
    lacking = (
        ""
        if meeting.shows(saga, tribunal, meeting_, covenant)
        else f"Did not show its {credential}"
    )
    # An older save kept only a count of the absent: the last magi go.
    gone = max(0, len(here) - in_person)
    answering = here[: len(here) - gone]
    seats = [
        Seat(
            m.name,
            m.hermetic.house,
            meeting.UNDECIDED,
            magus_id=m.id,
            out=lacking if m in answering else meeting.ABSENT,
        )
        for m in world.covenant_magi(saga, covenant)
        if not meeting.is_silent(saga, tribunal, m)
    ]
    unnamed_here = in_person - len(answering)
    seats += [
        Seat(
            f"A magus of {covenant.name}",
            None,
            meeting.UNDECIDED,
            out=lacking if i < unnamed_here else meeting.ABSENT,
        )
        for i in range(covenant.unnamed_magi)
    ]
    set_aside = meeting.ruling(meeting_, covenant) != meeting.ALLOWED
    proxy_out = lacking or (meeting.PROXY_SET_ASIDE if set_aside else "")
    seats += [
        Seat(
            f"A proxy carried by {covenant.name}",
            None,
            meeting.UNDECIDED,
            proxy=True,
            out=proxy_out,
        )
    ] * meeting.carried(tribunal, meeting_, covenant)
    return seats


def benches(
    saga: Saga,
    tribunal: Tribunal,
    meeting_: Meeting,
    case: Case | None,
    called: int | None = None,
) -> list[Bench]:
    """The hall, covenant by covenant in the order of the roll: each
    seat's side as the vote on `case` goes (every seat undecided with no
    case). With `called`, only the first `called` covenants have been
    called; the others' seats are not yet decided."""
    found: list[Bench] = []
    calls = (
        list(meeting.call_the_vote(saga, tribunal, meeting_, case))
        if case is not None
        else []
    )
    for index, covenant in enumerate(meeting.voters(saga, tribunal, meeting_)):
        if isinstance(covenant, Envoy):
            who = covenant.name
            if covenant.speaks_for:
                who += f", for {covenant.speaks_for}"
            members = [Seat(who, None, meeting.UNDECIDED)]
            in_person = 1
        else:
            members = _members(saga, tribunal, meeting_, covenant)
            in_person = meeting.in_person(saga, meeting_, covenant)
        shown = called is None or index < called
        yes = no = 0
        if shown and index < len(calls):
            yes, no = calls[index].yes, calls[index].no
        # For, undecided, Against: the order a wedge's votes fill from its
        # left; a seat out of the vote keeps its place.
        voting = sum(1 for s in members if not s.out)
        sides = iter(
            [meeting.FOR] * yes
            + [meeting.UNDECIDED] * (voting - yes - no)
            + [meeting.AGAINST] * no
        )
        seats = tuple(
            s if s.out else replace(s, side=next(sides, meeting.UNDECIDED))
            for s in members
        )
        shield = None if isinstance(covenant, Envoy) else arms.arms_of(covenant)
        found.append(Bench(covenant, seats, shield, shown, in_person))
    return found


def tally_so_far(benches_: list[Bench]) -> tuple[int, int, int]:
    """For, against and undecided among the votes shown."""
    counts = {meeting.FOR: 0, meeting.AGAINST: 0, meeting.UNDECIDED: 0}
    for bench in benches_:
        for seat in votes_in(bench):
            counts[seat.side] += 1
    return counts[meeting.FOR], counts[meeting.AGAINST], counts[meeting.UNDECIDED]


def roll_caption(benches_: list[Bench], answered: int) -> tuple[str, str]:
    """The caption under the hall as the roll is called, the covenant at
    `answered` the last to answer: "Keep answers", and "4 magi in person ·
    9 sigils in the hall so far" (the magi in person its, the sigils every
    covenant's so far)."""
    bench = benches_[answered]
    magi = bench.in_person
    sigils = sum(len(votes_in(b)) for b in benches_[: answered + 1])
    return (
        f"{bench.covenant.name} answers",
        f"{magi} {'magus' if magi == 1 else 'magi'} in person · "
        f"{sigils} sigil{'' if sigils == 1 else 's'} in the hall so far",
    )


# -- the floor --

#: The Praeco's place on the floor (FOR and AGAINST are the speakers').
PRAECO = "praeco"


@dataclass(frozen=True)
class Speaker:
    """One figure on the floor: the Praeco, or the magus speaking for or
    against the case in hand (`role`, PRAECO, FOR or AGAINST), their name,
    the words under it, and their House (None when not known)."""

    role: str
    name: str
    words: str
    house_id: str | None


def _house(saga: Saga, value: str | None) -> str | None:
    """The House of the character `value` names, if any."""
    found = saga.character(value) if value else None
    return found.hermetic.house if found is not None else None


#: The words under each speaker: a charge is prosecuted and defended, a
#: motion spoken for and against.
SPEAKER_WORDS = {
    False: {meeting.FOR: "prosecutes", meeting.AGAINST: "defends"},
    True: {meeting.FOR: "speaks for", meeting.AGAINST: "speaks against"},
}


def speakers(
    saga: Saga, tribunal: Tribunal, meeting_: Meeting, case: Case | None
) -> list[Speaker]:
    """Who stands on the floor: the Praeco, and with a case in hand its
    two speakers, as the hearing names them (meeting.default_speaker)."""
    praeco = saga.character(tribunal.praeco_id)
    found = [
        Speaker(
            PRAECO,
            praeco.name if praeco is not None else "The Praeco",
            "",
            _house(saga, tribunal.praeco_id),
        )
    ]
    if case is None:
        return found
    for side, words in SPEAKER_WORDS[case.kind == "motion"].items():
        value = meeting.default_speaker(saga, tribunal, meeting_, case, side)
        name = meeting.speaker_name(saga, value) if value else "No one yet"
        found.append(Speaker(side, name, words, _house(saga, value)))
    return found


# -- the tally --


def majority(votes: int) -> int:
    """How many of `votes` carry a vote: more than half."""
    return votes // 2 + 1


def tally_words(votes: tuple[int, int, int]) -> str:
    """ "48 undecided · a majority is 66", under the tally bar."""
    undecided = f"{votes[2]} undecided" if votes[2] else "none undecided"
    return f"{undecided} · a majority is {majority(sum(votes))}"


# -- what a wedge or a seat shows when chosen --

#: Each side as a seat's card names it.
SIDE_WORDS = {
    meeting.FOR: "For",
    meeting.AGAINST: "Against",
    meeting.UNDECIDED: "Undecided",
}


class Card(NamedTuple):
    """What the inspector shows for a wedge or a seat: its title, the
    line under it, its facts (label, value) and any summary (Markdown)."""

    title: str
    subtitle: str
    facts: tuple[tuple[str, str], ...]
    summary: str = ""


def _counts(bench: Bench) -> dict[str, int]:
    """How many of the bench's seats went each way."""
    counts = {side: 0 for side in SIDE_WORDS}
    for seat in votes_in(bench):
        counts[seat.side] += 1
    return counts


def bench_card(bench: Bench) -> Card:
    """A covenant's wedge: its votes, and how many went each way."""
    votes = len(votes_in(bench))
    covenant = bench.covenant
    summary = covenant.summary.strip() if isinstance(covenant, Covenant) else ""
    return Card(
        covenant.name,
        f"{votes} vote{'' if votes == 1 else 's'}",
        tuple((SIDE_WORDS[side], str(n)) for side, n in _counts(bench).items()),
        summary,
    )


def seat_card(bench: Bench, seat: Seat) -> Card:
    """One seat: whose it is, their House, and the covenant's votes it is
    one of (votes are counted by covenant, not by magus)."""
    house = catalog.load_house_catalog_by_id().get(seat.house_id or "")
    vote = "Not yet called"
    if seat.out:
        vote = f"None: {seat.out[0].lower()}{seat.out[1:]}"
    elif bench.called:
        vote = f"{SIDE_WORDS[seat.side]}, one of {_counts(bench)[seat.side]}"
    facts = (
        ("House", house.name if house is not None else "Not known"),
        ("Vote", vote),
    )
    if seat.proxy:
        facts += (("Sits as", "A proxy"),)
    return Card(seat.who, bench.covenant.name, facts)


# -- where each seat sits --
#
# A layout is a plain function from each group's count of seats to where
# they and the floor's figures sit, in hall units: the hall is 1 wide, y
# grows downward. The Hall draws, hit-tests and animates from what it
# returns, whatever the layout.

Point = tuple[float, float]
#: A box: its left, top, width and height.
Box = tuple[float, float, float, float]

#: A seat's shield, as tall as this times its width.
SHIELD_HEIGHT = arms.HEIGHT


class Placed(NamedTuple):
    """One seat placed: its group (the bench's place in the roll), its
    place in the group's seats, its shield's centre, and its width."""

    group: int
    seat: int
    point: Point
    size: float


class Figure(NamedTuple):
    """A figure on the floor (a Speaker's role): the disc's centre and
    radius, the box the disc fills and the box its label is written in."""

    role: str
    point: Point
    radius: float
    disc: Box
    label: Box


class Layout(NamedTuple):
    """Where everything in the hall sits: each seat, the figures on the
    floor, the dashed lines between groups, and the hall's height."""

    seats: list[Placed]
    figures: list[Figure]
    dividers: list[tuple[Point, Point]]
    height: float


def seat_box(x: float, y: float, size: float) -> Box:
    """The box a shield of width `size` centred at (x, y) fills."""
    tall = size * SHIELD_HEIGHT
    return (x - size / 2, y - tall / 2, size, tall)


def _figure(role: str, x: float, y: float, radius: float, label: Box) -> Figure:
    return Figure(
        role, (x, y), radius, (x - radius, y - radius, 2 * radius, 2 * radius), label
    )


#: The amphitheatre: the centre of its hemicycle, its outermost and least
#: innermost rows' radii, and the room left above the outermost row.
OUTER, INNER, ABOVE = 0.47, 0.21, 0.035
CENTRE = (0.5, ABOVE + OUTER)
#: The widest and narrowest gap between neighbouring seats' centres, and a
#: shield's width as a share of it (its corners never meet a neighbour's).
WIDEST, NARROWEST, SHIELD = 0.075, 0.006, 0.62
#: The angle left between neighbouring wedges (radians).
WEDGE_GAP = 0.012


def _radii(pitch: float) -> list[float]:
    """The rows, outermost first, a pitch apart."""
    rows = int((OUTER - INNER) / pitch + 1e-9) + 1
    return [OUTER - j * pitch for j in range(rows)]


def _span(count: int, radii: list[float], pitch: float) -> float:
    """The least angle a wedge of `count` seats needs: the count-th
    smallest of the angles at which each row gains a seat."""
    if count <= 0:
        return 0.0
    gains = [(pitch / r, r, 1) for r in radii]
    heapq.heapify(gains)
    angle = 0.0
    for _ in range(count):
        angle, r, k = heapq.heappop(gains)
        heapq.heappush(gains, ((k + 1) * pitch / r, r, k + 1))
    return angle


def _room(counts: Sequence[int]) -> float:
    """The angle the wedges share: the hemicycle less the gaps between."""
    wedges = sum(1 for c in counts if c > 0)
    return math.pi - WEDGE_GAP * max(0, wedges - 1)


def _polar(angle: float, r: float) -> Point:
    """The point `r` from the hall's centre at `angle` (pi left, 0 right)."""
    cx, cy = CENTRE
    return (cx + math.cos(angle) * r, cy - math.sin(angle) * r)


def _fits(counts: Sequence[int], pitch: float) -> bool:
    radii = _radii(pitch)
    return sum(_span(c, radii, pitch) for c in counts) <= _room(counts)


def _rows_of(count: int, caps: list[int]) -> list[int]:
    """`count` seats shared among rows holding at most `caps`, each row in
    proportion to what it holds."""
    room = sum(caps)
    shares = [count * cap / room for cap in caps]
    taken = [int(share) for share in shares]
    for row in sorted(range(len(caps)), key=lambda r: taken[r] - shares[r]):
        if sum(taken) >= count:
            break
        if taken[row] < caps[row]:
            taken[row] += 1
    return taken


def amphitheatre(counts: Sequence[int]) -> Layout:
    """The hemicycle: each group in one true wedge, left to right in the
    order of `counts`, sized to its count, its seats in rows a pitch apart
    and filling the wedge from its left; the Praeco on the floor under
    them, the speaker for on the left and against on the right. The
    seats are as large as lets every wedge fit."""
    low, high = NARROWEST, WIDEST
    if not _fits(counts, high):
        for _ in range(30):
            middle = (low + high) / 2
            low, high = (middle, high) if _fits(counts, middle) else (low, middle)
        pitch = low
    else:
        pitch = high
    radii = _radii(pitch)
    spans = [_span(c, radii, pitch) for c in counts]
    spare = (_room(counts) - sum(spans)) / sum(spans) if sum(spans) else 0.0
    size = pitch * SHIELD
    seats: list[Placed] = []
    dividers: list[tuple[Point, Point]] = []
    left = math.pi
    for group, (count, span) in enumerate(zip(counts, spans)):
        if count <= 0:
            continue
        if left < math.pi:
            edge = left + WEDGE_GAP / 2
            dividers.append(
                (
                    _polar(edge, radii[-1] - pitch / 2),
                    _polar(edge, OUTER + pitch / 2),
                )
            )
        span *= 1 + spare
        caps = [int(span * r / pitch + 1e-9) for r in radii]
        places: list[tuple[float, float]] = []
        for r, n in zip(radii, _rows_of(count, caps)):
            places += [(left - span * (k + 0.5) / n, r) for k in range(n)]
        places.sort(key=lambda place: (-place[0], place[1]))
        seats += [
            Placed(group, seat, _polar(a, r), size)
            for seat, (a, r) in enumerate(places)
        ]
        left -= span + WEDGE_GAP
    return Layout(seats, _floor(), dividers, CENTRE[1] + 0.07)


def _floor() -> list[Figure]:
    """The amphitheatre's floor: the Praeco in the middle, the speakers
    lower down either side, each label under its disc."""
    cx, cy = CENTRE
    wide, line = 0.18, 0.026
    praeco_y, speaker_y, speaker_x = cy - 0.085, cy - 0.03, 0.125
    return [
        _figure(
            PRAECO, cx, praeco_y, 0.036, (cx - wide / 2, praeco_y + 0.042, wide, line)
        ),
        *(
            _figure(
                side,
                cx + sign * speaker_x,
                speaker_y,
                0.03,
                (cx + sign * speaker_x - wide / 2, speaker_y + 0.035, wide, 2 * line),
            )
            for side, sign in ((meeting.FOR, -1), (meeting.AGAINST, 1))
        ),
    ]


def seat_at(layout: Layout, x: float, y: float) -> Placed | None:
    """The seat whose shield is at (x, y), if any."""
    for placed in layout.seats:
        left, top, wide, tall = seat_box(*placed.point, placed.size)
        if left <= x <= left + wide and top <= y <= top + tall:
            return placed
    return None


def group_at(layout: Layout, x: float, y: float) -> int | None:
    """The group whose seats are at (x, y): the seat's there, else the
    group of the nearest seat less than a seat's pitch away."""
    found = seat_at(layout, x, y)
    if found is not None:
        return found.group
    near: tuple[float, int] | None = None
    for placed in layout.seats:
        px, py = placed.point
        away = math.hypot(px - x, py - y)
        if away < placed.size / SHIELD and (near is None or away < near[0]):
            near = (away, placed.group)
    return near[1] if near is not None else None


# -- the opening card --


def roman(number: int) -> str:
    """ "MCCXXVIII"."""
    numerals = (
        (1000, "M"),
        (900, "CM"),
        (500, "D"),
        (400, "CD"),
        (100, "C"),
        (90, "XC"),
        (50, "L"),
        (40, "XL"),
        (10, "X"),
        (9, "IX"),
        (5, "V"),
        (4, "IV"),
        (1, "I"),
    )
    words = ""
    for value, letters in numerals:
        while number >= value:
            words += letters
            number -= value
    return words


@dataclass(frozen=True)
class OpeningCard:
    """What the card says as a meeting opens."""

    anno: str
    title: str
    opened: str
    arms: list[tuple[str, Arms]] = field(default_factory=list)
    numbers: str = ""


def opening_card(saga: Saga, tribunal: Tribunal) -> OpeningCard:
    record = meeting.record(saga, tribunal)
    year = int(record.get("year") or saga.current_year)
    place = record.get("place") or ""
    members = tribunals.covenants_of(saga, tribunal)
    votes, _proxies = meeting.hall(saga, tribunal, record)
    cases = tribunal_sheet.heard_cases(tribunal)
    motions = sum(1 for c in cases if c.kind == "motion")
    heard = len(cases) - motions
    numbers = [
        f"{len(members)} covenant{'' if len(members) == 1 else 's'}",
        f"{votes} vote{'' if votes == 1 else 's'}",
        f"{heard} case{'' if heard == 1 else 's'}",
        f"{motions} motion{'' if motions == 1 else 's'}",
    ]
    praeco = saga.character(tribunal.praeco_id)
    if praeco is not None:
        numbers.append(f"{praeco.name} presiding")
    name = tribunals.title(tribunal)
    return OpeningCard(
        f"Anno Domini {roman(year)}",
        f"The {name}",
        f"is opened at {place}" if place else "is opened",
        [(c.name, found) for c in members if (found := arms.arms_of(c)) is not None],
        " · ".join(numbers),
    )
