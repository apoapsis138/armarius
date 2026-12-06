"""The grand hall: a Tribunal's meeting as the desktop draws it, one seat
for each vote in the hall, in one block (or table) for each covenant, laid
out as the Tribunal's Hall is, each seat its magus's House and the side
its vote went; the Praeco and the case's speakers on the floor; the
tally; what a chosen seat or covenant's block shows; and
the opening card shown once as a meeting opens. Only what is drawn is
worked out here, from the meeting as it stands: nothing new is kept."""

from __future__ import annotations

import heapq
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from typing import NamedTuple

from . import arms, catalog, meeting, tribunal_packages, tribunals
from .arms import Arms
from .blocs import ABSTAIN
from .markup import plural
from .models import HALL_LAYOUTS, Case, Covenant, Meeting, Saga, Tribunal
from .sheets import tribunal as tribunal_sheet
from .sigil_casting import Cast
from .tribunal_packages import Envoy, HallPlan, Sigil


@dataclass(frozen=True)
class Seat:
    """One seat in the hall, one sigil: whose (a named magus's, an unnamed
    one's or a proxy's), their House (None when it isn't known), and the
    side it voted (blocs.SIDES). A named
    magus's seat keeps their id; a sigil another holds names its `holder`.
    `out` says why a seat casts no vote (meeting.ABSENT, a proxy the
    Presiding Quaesitor set aside, a credential not shown, the customs):
    such a seat still shows, faded, and is counted in no tally. A seat
    that votes on a case keeps how it was cast (sigil_casting.Cast): its
    key among the meeting's fixes, why, its bloc and whether it rebels."""

    who: str
    house_id: str | None
    side: str
    proxy: bool = False
    magus_id: str = ""
    out: str = ""
    holder: str = ""
    cast: Cast | None = None


@dataclass(frozen=True)
class Bench:
    """One group's seats (a covenant's, an envoy's, or the envoys the
    customs seat together), and its arms for the pennant over them;
    `called` is False until the Praeco has called it. `in_person` counts
    the magi in the hall, whether they vote or not."""

    covenant: Covenant | Envoy
    seats: tuple[Seat, ...]
    arms: Arms | None
    called: bool = True
    in_person: int = 0


def votes_in(bench: Bench) -> list[Seat]:
    """The bench's seats that cast a vote."""
    return [s for s in bench.seats if not s.out]


def _seat(sigil: Sigil) -> Seat:
    return Seat(
        sigil.who,
        sigil.house_id,
        meeting.UNDECIDED,
        sigil.proxy,
        sigil.magus_id,
        sigil.out,
        sigil.holder,
    )


#: The order a voter's seats fill from its first: For, then those casting
#: neither way, then Against.
_FILL = {meeting.FOR: 0, meeting.AGAINST: 2}


def _sided(sigils: list[Sigil], calls: dict[str, meeting.Called]) -> tuple[Seat, ...]:
    """The group's seats, each voter's (a covenant's, an envoy's) as its
    call cast them, moved so its For seats fill from its first, then those
    undecided or abstaining, then Against; a seat out of the vote keeps
    its place."""
    found = [_seat(s) for s in sigils]
    for voter in dict.fromkeys(s.voter for s in sigils):
        places = [i for i, s in enumerate(sigils) if s.voter == voter and not s.out]
        call = calls.get(voter)
        casts = call.casts if call is not None else ()
        sided = [
            replace(found[i], side=c.side, cast=c) for i, c in zip(places, casts)
        ] + [found[i] for i in places[len(casts) :]]
        sided.sort(key=lambda seat: _FILL.get(seat.side, 1))
        for i, seat in zip(places, sided):
            found[i] = seat
    return tuple(found)


def benches(
    saga: Saga,
    tribunal: Tribunal,
    meeting_: Meeting,
    case: Case | None,
    called: int | None = None,
) -> list[Bench]:
    """The hall, group by group in the order of the roll (meeting.seating):
    each seat's side as the vote on `case` goes (every seat undecided with
    no case). With `called`, only the first `called` groups have been
    called; the others' seats are not yet decided. Under a secret ballot
    no seat shows a side: only the tally (shown_tally) is known."""
    calls = (
        {
            c.covenant.id: c
            for c in meeting.call_the_vote(saga, tribunal, meeting_, case)
        }
        if case is not None and not tribunal_packages.secret_ballot(tribunal)
        else {}
    )
    found: list[Bench] = []
    for index, (group, sigils) in enumerate(meeting.seating(saga, tribunal, meeting_)):
        shown = called is None or index < called
        seats = _sided(sigils, calls if shown else {})
        if isinstance(group, Envoy):
            shield, in_person = None, sum(1 for s in seats if not s.proxy)
        else:
            shield = arms.arms_of(group)
            in_person = meeting.in_person(saga, meeting_, group)
        found.append(Bench(group, seats, shield, shown, in_person))
    return found


def marking(bench: Bench, seat: Seat) -> tuple[bool, int | None]:
    """A seat clicked at the roll call: whether its magus is marked absent
    (else present again) and, for an unnamed magus, the bench's seat that
    shows it. Unnamed magi are alike, so the last of them present goes, or
    the first away comes back, whichever was clicked."""
    away = seat.out != meeting.ABSENT
    if seat.magus_id:
        return away, None
    unnamed = [i for i, s in enumerate(bench.seats) if not s.magus_id and not s.proxy]
    here = sum(1 for i in unnamed if bench.seats[i].out != meeting.ABSENT)
    return away, unnamed[here - 1 if away else here]


def tally_so_far(benches_: list[Bench]) -> tuple[int, int, int]:
    """For, against and neither (undecided or abstaining) among the votes
    shown."""
    yes = no = neither = 0
    for bench in benches_:
        for seat in votes_in(bench):
            if seat.side == meeting.FOR:
                yes += 1
            elif seat.side == meeting.AGAINST:
                no += 1
            else:
                neither += 1
    return yes, no, neither


def shown_tally(
    tribunal: Tribunal, meeting_: Meeting, case: Case | None, benches_: list[Bench]
) -> tuple[int, int, int]:
    """The tally under the Hall: the seats' sides as they are drawn, or
    under a secret ballot the vote's count once it is held (for,
    against, abstaining), every vote undecided until then."""
    kept = meeting_.get("votes", {}).get(case.id, {}) if case is not None else {}
    if tribunal_packages.secret_ballot(tribunal) and "for" in kept:
        return meeting.kept_votes(kept)
    return tally_so_far(benches_)


def jar_step(tribunal: Tribunal, meeting_: Meeting) -> meeting.Step | None:
    """The name-one ballot whose jar is on the floor: the step in hand,
    or the one held last until the next is held (put away once a case is
    heard or voted on)."""
    steps = meeting.steps(tribunal, meeting_)
    done = meeting_.get("done", [])
    in_hand = next((s for s in steps if not meeting.held(meeting_, s)), None)
    last = next((s for s in steps if done and s.key == done[-1]), None)
    if isinstance(in_hand, (meeting.Hearing, meeting.Vote)):
        last = None
    for step in (in_hand, last):
        if step is not None and step.sherds(meeting_) is not None:
            return step
    return None


def roll_caption(benches_: list[Bench], answered: int) -> tuple[str, str]:
    """The caption under the hall as the roll is called, the covenant at
    `answered` the last to answer: "Keep answers", and "4 magi in person ·
    9 sigils in the hall so far" (both the running count over every
    covenant called so far)."""
    so_far = benches_[: answered + 1]
    magi = sum(b.in_person for b in so_far)
    sigils = sum(len(votes_in(b)) for b in so_far)
    return (
        f"{benches_[answered].covenant.name} answers",
        f"{magi} {'magus' if magi == 1 else 'magi'} in person · "
        f"{plural(sigils, 'sigil')} in the hall so far",
    )


# -- the floor --

#: The Praeco's place on the floor, and the Presiding Quaesitor's where
#: the Hall stands them beside the Praeco (FOR and AGAINST are the
#: speakers').
PRAECO = "praeco"
QUAESITOR = "quaesitor"
OFFICERS = (PRAECO, QUAESITOR)


@dataclass(frozen=True)
class Speaker:
    """One figure on the floor: the Praeco, or the magus speaking for or
    against the case in hand (`role`, PRAECO, FOR or AGAINST), their name,
    the words under it, and their House (None when not known). An
    officer keeps their id, and `out` is meeting.ABSENT once marked absent
    from the roll."""

    role: str
    name: str
    words: str
    house_id: str | None
    magus_id: str = ""
    out: str = ""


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
    """Who stands on the floor: the Praeco (and the Presiding Quaesitor,
    where the Hall stands them there), and with a case in hand its two
    speakers, as the hearing names them (meeting.default_speaker)."""
    officers = [(PRAECO, tribunal.praeco_id, "The Praeco")]
    if plan_of(tribunal).quaesitor:
        officers.append((QUAESITOR, tribunal.quaesitor_id, "The Presiding Quaesitor"))
    found = []
    for role, ident, title in officers:
        officer = saga.character(ident)
        name = officer.name if officer is not None else title
        away = meeting.officer_absent(saga, tribunal, meeting_, ident)
        found.append(
            Speaker(
                role,
                name,
                "",
                _house(saga, ident),
                officer.id if officer is not None else "",
                meeting.ABSENT if away else "",
            )
        )
    if case is None:
        return found
    for side, words in SPEAKER_WORDS[case.kind == "motion"].items():
        value = meeting.default_speaker(saga, tribunal, meeting_, case, side)
        name = meeting.speaker_name(saga, value) if value else "No one yet"
        found.append(Speaker(side, name, words, _house(saga, value)))
    return found


# -- the tally --


def majority(votes: int) -> int:
    """How many of `votes` win outright: more than half of the hall, so a
    side past it has won whatever the undecided do. (A vote carries by a
    simple majority of the votes cast, the Praeco breaking a tie: Houses
    of Hermes: True Lineages p. 58.)"""
    return votes // 2 + 1


def tally_words(votes: tuple[int, int, int]) -> str:
    """ "48 undecided · 66 wins outright", under the tally bar."""
    undecided = f"{votes[2]} undecided" if votes[2] else "none undecided"
    return f"{undecided} · {majority(sum(votes))} wins outright"


# -- what a wedge or a seat shows when chosen --

#: Each side as a seat's card names it.
SIDE_WORDS = {
    meeting.FOR: "For",
    meeting.AGAINST: "Against",
    meeting.UNDECIDED: "Undecided",
    ABSTAIN: "Abstain",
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
    """A covenant's wedge: its votes, and how many went each way (and
    abstained, when any did)."""
    votes = len(votes_in(bench))
    covenant = bench.covenant
    summary = covenant.summary.strip() if isinstance(covenant, Covenant) else ""
    return Card(
        covenant.name,
        plural(votes, "vote"),
        tuple(
            (SIDE_WORDS[side], str(n))
            for side, n in _counts(bench).items()
            if n or side != ABSTAIN
        ),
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
    if seat.holder:
        facts += (("Held by", seat.holder),)
    elif seat.proxy:
        facts += (("Sits as", "A proxy"),)
    cast = seat.cast if bench.called and not seat.out else None
    if cast is not None and cast.bloc:
        asked = SIDE_WORDS.get(cast.asked, "A free vote")
        facts += (("Bloc", f"{cast.bloc} asks: {asked}"),)
        if cast.rebel:
            facts += (("Rebel", "Votes against their bloc"),)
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


#: The Halls a Tribunal's package can name.
AMPHITHEATRE, HORSESHOE, RING, TABLES, RINGFORT = HALL_LAYOUTS

#: What a Hall draws besides its seats and figures: the Rhine's arches;
#: Transylvania's dais and throne; the Levant's courtyard walls; the
#: cave, platform and tables of Stonehenge; Hibernia's bank, rampart,
#: banners and stone; and words on the floor (the gate, the door).
ARCH, DAIS, THRONE, WALL, LABEL = "arch", "dais", "throne", "wall", "label"
CAVE, PLATFORM, TABLE = "cave", "platform", "table"
BANK, RAMPART, BANNER, STONE = "bank", "rampart", "banner", "stone"
#: Thebes' marble pillars round the rim, and the jar its sherds go into.
PILLAR, JAR = "pillar", "jar"


class Detail(NamedTuple):
    """One thing a Hall draws besides its seats: its kind, the box it
    fills (a round one's circle fills its box), any words it carries, and
    the group it belongs to (-1 for none)."""

    kind: str
    box: Box
    words: str = ""
    group: int = -1


class Layout(NamedTuple):
    """Where everything in the hall sits: each seat, the figures on the
    floor, the dashed lines between groups, the hall's height, and what
    else its Hall draws."""

    seats: list[Placed]
    figures: list[Figure]
    dividers: list[tuple[Point, Point]]
    height: float
    details: Sequence[Detail] = ()


def seat_box(x: float, y: float, size: float) -> Box:
    """The box a shield of width `size` centred at (x, y) fills."""
    tall = size * SHIELD_HEIGHT
    return (x - size / 2, y - tall / 2, size, tall)


def _round_box(centre: Point, radius: float) -> Box:
    """The box a circle of `radius` round `centre` fills."""
    return (centre[0] - radius, centre[1] - radius, 2 * radius, 2 * radius)


def _figure(role: str, x: float, y: float, radius: float, label: Box) -> Figure:
    return Figure(role, (x, y), radius, _round_box((x, y), radius), label)


#: A Hall with nothing of its own: no details, the Praeco alone.
PLAIN = HallPlan()

#: The widest and narrowest gap between neighbouring seats' centres, and a
#: shield's width as a share of it (its corners never meet a neighbour's).
WIDEST, NARROWEST, SHIELD = 0.075, 0.006, 0.62
#: The room left between neighbouring groups along a hall's path: an
#: angle where it bends, a share of the outermost row where it runs
#: straight.
WEDGE_GAP = 0.012


def _rows(outer: float, inner: float, pitch: float) -> list[float]:
    """The rows, outermost first, a pitch apart."""
    rows = int((outer - inner) / pitch + 1e-9) + 1
    return [outer - j * pitch for j in range(rows)]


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


def _rows_of(count: int, caps: list[int]) -> list[int]:
    """`count` seats shared among rows holding at most `caps`, each row in
    proportion to what it holds. No seat is ever left out: any the rows
    can't hold go to the outermost."""
    room = sum(caps)
    if room <= 0:
        return [count] + [0] * (len(caps) - 1)
    shares = [count * cap / room for cap in caps]
    taken = [int(share) for share in shares]
    for row in sorted(range(len(caps)), key=lambda r: taken[r] - shares[r]):
        if sum(taken) >= count:
            break
        if taken[row] < caps[row]:
            taken[row] += 1
    taken[0] += max(0, count - sum(taken))
    return taken


#: The least pitch a crowded hall's seats shrink to, past NARROWEST.
LEAST = 1e-5


def _largest(fits: Callable[[float], bool], high: float) -> float:
    """The widest pitch up to `high` that `fits`; in a hall too crowded
    for NARROWEST, seats narrower still."""
    if fits(high):
        return high
    low = NARROWEST
    while not fits(low) and low > LEAST:
        low /= 2
    if not fits(low):
        return low
    for _ in range(30):
        middle = (low + high) / 2
        low, high = (middle, high) if fits(middle) else (low, middle)
    return low


class _Path(NamedTuple):
    """The path a hall's groups go round, in rows a pitch apart from
    `outer` in to `inner`. `along` runs from 0 to `end`: an angle where the
    path bends. `point(r, t)` is where the row `r` from the path's middle
    is at `t`; `length(r, t)` how far along that row `t` is, and `at(r, s)`
    the `t` that far along. Along any stretch each row is at least `r`
    times the stretch long, so a group's room is worked out as a wedge's.
    A closed path leaves a gap after its last group too."""

    outer: float
    inner: float
    end: float
    closed: bool
    point: Callable[[float, float], Point]
    length: Callable[[float, float], float]
    at: Callable[[float, float], float]


def _arc(centre: Point, start: float, turn: int) -> _Path:
    """A plain arc round `centre`: `t` is the angle from `start` turned
    `turn` (-1 clockwise on the page, as the hemicycle runs from the left;
    1 the other way)."""

    def point(r: float, t: float) -> Point:
        angle = start + turn * t
        return (centre[0] + math.cos(angle) * r, centre[1] - math.sin(angle) * r)

    return _Path(0.0, 0.0, 0.0, False, point, lambda r, t: r * t, lambda r, s: s / r)


class _Banded(NamedTuple):
    """Seats placed along a path: the seats, the lines between groups, and
    the stretch of the path each group's seats take."""

    seats: list[Placed]
    dividers: list[tuple[Point, Point]]
    stretches: dict[int, tuple[float, float]]


def _band(counts: Sequence[int], path: _Path) -> _Banded:
    """Each group in one stretch of `path`, in the order of `counts`, sized
    to its count, its seats in rows filling the stretch from its start,
    the stretches spread to take the whole path. The seats are as large as
    lets every group fit. So many groups that their gaps would take most
    of the path have narrower gaps."""
    groups = sum(1 for c in counts if c > 0)
    gaps = groups if path.closed else max(0, groups - 1)
    gap = min(WEDGE_GAP, path.end / (4 * gaps)) if gaps else WEDGE_GAP
    room = path.end - gap * gaps

    def fits(pitch: float) -> bool:
        radii = _rows(path.outer, path.inner, pitch)
        return sum(_span(c, radii, pitch) for c in counts) <= room

    pitch = _largest(fits, WIDEST)
    radii = _rows(path.outer, path.inner, pitch)
    spans = [_span(c, radii, pitch) for c in counts]
    spare = (room - sum(spans)) / sum(spans) if sum(spans) else 0.0
    size = pitch * SHIELD
    seats: list[Placed] = []
    dividers: list[tuple[Point, Point]] = []
    stretches: dict[int, tuple[float, float]] = {}

    def divider(edge: float) -> tuple[Point, Point]:
        """The dashed line across every row at `edge`."""
        inner, outer = radii[-1] - pitch / 2, path.outer + pitch / 2
        return path.point(inner, edge), path.point(outer, edge)

    start = gap / 2 if path.closed else 0.0
    t = start
    for group, (count, span) in enumerate(zip(counts, spans)):
        if count <= 0:
            continue
        if t > start:
            dividers.append(divider(t - gap / 2))
        span *= 1 + spare
        caps = [int(span * r / pitch + 1e-9) for r in radii]
        places: list[tuple[float, float]] = []
        for r, n in zip(radii, _rows_of(count, caps)):
            first, last = path.length(r, t), path.length(r, t + span)
            places += [
                (path.at(r, first + (last - first) * (k + 0.5) / n), r)
                for k in range(n)
            ]
        places.sort()
        seats += [
            Placed(group, seat, path.point(r, along), size)
            for seat, (along, r) in enumerate(places)
        ]
        stretches[group] = (t, t + span)
        t += span + gap
    if path.closed and groups > 1:
        dividers.append(divider(path.end - gap / 2))
    return _Banded(seats, dividers, stretches)


# -- the floor's figures --

#: A label's line, and the room between a disc and its label.
LINE, UNDER = 0.026, 0.005


def _officers(
    cx: float,
    y: float,
    radius: float,
    wide: float,
    quaesitor: bool,
    apart: float = 0.0,
) -> list[Figure]:
    """The Praeco at (cx, y), or with the Presiding Quaesitor the two side
    by side, the Praeco on the left, at least `apart` from cx; each label
    under its disc."""
    if not quaesitor:
        places = [(PRAECO, cx, wide)]
    else:
        apart = max(apart, radius + 0.015)
        places = [(PRAECO, cx - apart, 2 * apart - 0.005)]
        places.append((QUAESITOR, cx + apart, 2 * apart - 0.005))
    return [
        _figure(role, x, y, radius, (x - w / 2, y + radius + UNDER, w, LINE))
        for role, x, w in places
    ]


def _speakers(
    cx: float, y: float, apart: float, radius: float, wide: float
) -> list[Figure]:
    """The speaker for on the left of cx and against on the right, `apart`
    from it, each with two lines under its disc."""
    return [
        _figure(
            side,
            cx + sign * apart,
            y,
            radius,
            (cx + sign * apart - wide / 2, y + radius + UNDER, wide, 2 * LINE),
        )
        for side, sign in ((meeting.FOR, -1), (meeting.AGAINST, 1))
    ]


# -- the amphitheatre --

#: The amphitheatre: the centre of its hemicycle, its outermost and least
#: innermost rows' radii, and the room left above the outermost row.
OUTER, INNER, ABOVE = 0.47, 0.21, 0.035
CENTRE = (0.5, ABOVE + OUTER)
#: The Rhine's arches of the Mercere Portals: the angles they stand at on
#: the rim (degrees), how far out their feet are, and their size.
ARCH_ANGLES, ARCH_OUT, ARCH_SIZE = (150, 132, 48, 30), 0.54, (0.044, 0.06)
#: Thebes' pillars (The Sundered Eagle p. 76): how many stand round the
#: rim, how far beyond the outermost row, and a drum's radius; the rows
#: draw in, and lower, to leave them room. The sherd jar's size, and its
#: foot below the hemicycle's centre.
PILLARS, PILLAR_OUT, PILLAR_RADIUS = 15, 0.042, 0.009
PILLARED_OUTER, PILLARED_ABOVE = 0.445, 0.065
JAR_SIZE, JAR_FOOT = (0.05, 0.06), 0.065


def amphitheatre(counts: Sequence[int], plan: HallPlan = PLAIN) -> Layout:
    """The hemicycle: each group in one true wedge, left to right in the
    order of `counts`, sized to its count, its seats in rows a pitch apart
    and filling the wedge from its left; the Praeco on the floor under
    them, the speaker for on the left and against on the right. The
    seats are as large as lets every wedge fit. The Rhine's arches stand
    in the corners beyond the rim; Thebes' pillars stand round it, with
    the sherd jar on the floor."""
    outer = PILLARED_OUTER if PILLAR in plan.details else OUTER
    centre = (0.5, PILLARED_ABOVE + outer) if PILLAR in plan.details else CENTRE
    path = _arc(centre, math.pi, -1)._replace(outer=outer, inner=INNER, end=math.pi)
    banded = _band(counts, path)
    cx, cy = centre
    figures = _officers(cx, cy - 0.085, 0.036, 0.18, plan.quaesitor)
    figures += _speakers(cx, cy - 0.03, 0.135, 0.03, 0.18)
    details: list[Detail] = []
    if ARCH in plan.details:
        wide, tall = ARCH_SIZE
        for degrees in ARCH_ANGLES:
            x, y = _arc(centre, 0.0, 1).point(ARCH_OUT, math.radians(degrees))
            details.append(Detail(ARCH, (x - wide / 2, y - tall, wide, tall)))
    if PILLAR in plan.details:
        for k in range(PILLARS):
            a = math.pi * k / (PILLARS - 1)
            at = _arc(centre, 0.0, 1).point(outer + PILLAR_OUT, a)
            details.append(Detail(PILLAR, _round_box(at, PILLAR_RADIUS)))
    if JAR in plan.details:
        wide, tall = JAR_SIZE
        details.append(Detail(JAR, (cx - wide / 2, cy + JAR_FOOT - tall, wide, tall)))
    return Layout(banded.seats, figures, banded.dividers, cy + 0.07, details)


# -- the horseshoe --

#: Transylvania's horseshoes round the dais: where their legs begin, the
#: centre of their bend, and the outermost and least innermost rows (the
#: rows' distance from the hall's middle, on the legs as round the bend).
HORSESHOE_TOP, HORSESHOE_CY = 0.05, 0.30
HORSESHOE_OUTER, HORSESHOE_INNER = 0.33, 0.17
#: How far along the legs one unit of the path runs.
HORSESHOE_REF = HORSESHOE_OUTER


def _horseshoe_path() -> _Path:
    """Down the left leg, round the bend and up the right leg. On the legs
    every row is as long as the outermost row's unit, so no row is shorter
    than its share of a wedge."""
    top, cy, ref = HORSESHOE_TOP, HORSESHOE_CY, HORSESHOE_REF
    leg = (cy - top) / ref

    def point(r: float, t: float) -> Point:
        if t < leg:
            return (0.5 - r, top + t * ref)
        if t < leg + math.pi:
            angle = t - leg
            return (0.5 - r * math.cos(angle), cy + r * math.sin(angle))
        return (0.5 + r, cy - (t - leg - math.pi) * ref)

    def length(r: float, t: float) -> float:
        if t < leg:
            return t * ref
        if t < leg + math.pi:
            return leg * ref + (t - leg) * r
        return leg * ref + math.pi * r + (t - leg - math.pi) * ref

    def at(r: float, s: float) -> float:
        if s < leg * ref:
            return s / ref
        if s < leg * ref + math.pi * r:
            return leg + (s - leg * ref) / r
        return leg + math.pi + (s - leg * ref - math.pi * r) / ref

    end = 2 * leg + math.pi
    return _Path(HORSESHOE_OUTER, HORSESHOE_INNER, end, False, point, length, at)


def horseshoe(counts: Sequence[int], plan: HallPlan = PLAIN) -> Layout:
    """Rows of seats in a horseshoe open at the top, its groups down the
    left, round the bend and up the right; the Praeco on the throne on the
    dais in the opening, the speakers inside the horseshoe."""
    banded = _band(counts, _horseshoe_path())
    cx = 0.5
    dais = (cx - 0.13, 0.02, 0.26, 0.125)
    figures = _officers(cx, 0.062, 0.032, 0.16, plan.quaesitor)
    praeco = figures[0].disc
    throne = (
        praeco[0] - 0.006,
        praeco[1] - 0.006,
        praeco[2] + 0.012,
        praeco[3] + 0.008,
    )
    figures += _speakers(cx, 0.2, 0.07, 0.028, 0.135)
    details = [Detail(DAIS, dais), Detail(THRONE, throne)]
    height = HORSESHOE_CY + HORSESHOE_OUTER + 0.04
    return Layout(banded.seats, figures, banded.dividers, height, details)


# -- the rings: the Levant's courtyard, drawn out flat, and Hibernia's
# ring-fort, round --


def _ring_path(centre: Point, half: float, outer: float, inner: float) -> _Path:
    """Round a ring drawn out flat: two half circles `half` either side of
    `centre`, joined by straight rows above and below. It runs from the
    bottom's middle, up the left first. Along the straights every row is
    as long as the outermost row's unit, as on the horseshoe's legs, so no
    row is shorter than its share of a wedge."""
    cx, cy = centre
    ref = outer
    side = half / ref  # half a straight, in units along the path
    # Where each stretch ends: the bottom's left half, the left bend, the
    # top, the right bend and the bottom's right half.
    ends = (side, side + math.pi, 3 * side + math.pi, 3 * side + 2 * math.pi)
    end = 4 * side + 2 * math.pi

    def point(r: float, t: float) -> Point:
        if t < ends[0]:
            return (cx - t * ref, cy + r)
        if t < ends[1]:
            angle = t - ends[0]
            return (cx - half - r * math.sin(angle), cy + r * math.cos(angle))
        if t < ends[2]:
            return (cx - half + (t - ends[1]) * ref, cy - r)
        if t < ends[3]:
            angle = t - ends[2]
            return (cx + half + r * math.sin(angle), cy - r * math.cos(angle))
        return (cx + half - (t - ends[3]) * ref, cy + r)

    def length(r: float, t: float) -> float:
        bends = min(max(t - ends[0], 0.0), math.pi) + min(
            max(t - ends[2], 0.0), math.pi
        )
        return (t - bends) * ref + bends * r

    def at(r: float, s: float) -> float:
        lengths = (side * ref, math.pi * r, 2 * side * ref, math.pi * r)
        t = 0.0
        for stretch, (long, unit) in enumerate(zip(lengths, (ref, r, ref, r))):
            if s < long:
                return t + s / unit
            s -= long
            t = ends[stretch]
        return t + s / ref

    return _Path(outer, inner, end, True, point, length, at)


def _ring_box(centre: Point, half: float, radius: float) -> Box:
    """The box round a flat ring `radius` out from its straights."""
    cx, cy = centre
    return (cx - half - radius, cy - radius, 2 * (half + radius), 2 * radius)


def _ring_floor(centre: Point, quaesitor: bool) -> list[Figure]:
    """The floor inside a ring: the officers above its middle, the speakers
    lower down either side."""
    cx, cy = centre
    figures = _officers(cx, cy - 0.095, 0.03, 0.14, quaesitor)
    return figures + _speakers(cx, cy + 0.02, 0.13, 0.026, 0.2)


#: The Levant's ring of chairs: its centre, how far its straights run
#: either side of it, its outermost and least innermost rows, and the
#: courtyard wall round it (its room inside the rows, and its thickness),
#: the gate half as wide as its gap.
RING_CENTRE, RING_HALF = (0.5, 0.293), 0.19
RING_OUTER, RING_INNER = 0.23, 0.16
COURT, WALL_THICK, GATE = 0.045, 0.006, 0.06


def ring(counts: Sequence[int], plan: HallPlan = PLAIN) -> Layout:
    """Chairs set in a ring in a walled courtyard, its groups round from
    the bottom up the left; the Praeco in the middle, the speakers below,
    the gate in the bottom wall."""
    path = _ring_path(RING_CENTRE, RING_HALF, RING_OUTER, RING_INNER)
    banded = _band(counts, path)
    cx = RING_CENTRE[0]
    wall = WALL_THICK
    left, top, wide, tall = _ring_box(RING_CENTRE, RING_HALF, RING_OUTER + COURT)
    left, top = left - wall, top - wall
    wide, tall = wide + 2 * wall, tall + 2 * wall
    bottom, half = top + tall - wall, wide / 2
    details = [
        Detail(WALL, (left, top, wide, wall)),
        Detail(WALL, (left, top, wall, tall)),
        Detail(WALL, (left + wide - wall, top, wall, tall)),
        Detail(WALL, (left, bottom, half - GATE, wall)),
        Detail(WALL, (cx + GATE, bottom, half - GATE, wall)),
        Detail(LABEL, (cx - 0.05, bottom + wall / 2 - LINE / 2, 0.1, LINE), "Gate"),
    ]
    figures = _ring_floor(RING_CENTRE, plan.quaesitor)
    height = top + tall + 0.012
    return Layout(banded.seats, figures, banded.dividers, height, details)


#: Hibernia's ring-fort, round: its centre (the Lia Fail's), the rows,
#: the rampart, the banners standing on the bank beyond it, and a
#: banner's and the stone's size.
FORT_CENTRE = (0.5, 0.405)
FORT_OUTER, FORT_INNER = 0.305, 0.19
RAMPART_RADIUS, BANNER_RADIUS, BANK_RADIUS = 0.35, 0.376, 0.385
BANNER_SIZE, STONE_SIZE = (0.02, 0.03), (0.028, 0.045)


def ringfort(counts: Sequence[int], plan: HallPlan = PLAIN) -> Layout:
    """Rows in a circle round the Lia Fail inside the rampart, its groups
    round from the bottom up the left, each covenant's banner on the bank
    behind it; the Praeco above the stone, the speakers either side."""
    path = _arc(FORT_CENTRE, -math.pi / 2, -1)._replace(
        outer=FORT_OUTER, inner=FORT_INNER, end=2 * math.pi, closed=True
    )
    banded = _band(counts, path)
    cx, cy = FORT_CENTRE
    stone_w, stone_h = STONE_SIZE
    details = [
        Detail(BANK, _round_box(FORT_CENTRE, BANK_RADIUS)),
        Detail(RAMPART, _round_box(FORT_CENTRE, RAMPART_RADIUS)),
        Detail(STONE, (cx - stone_w / 2, cy - stone_h / 2, stone_w, stone_h)),
    ]
    wide, tall = BANNER_SIZE
    for group, (first, last) in banded.stretches.items():
        x, y = path.point(BANNER_RADIUS, (first + last) / 2)
        details.append(
            Detail(BANNER, (x - wide / 2, y - tall / 2, wide, tall), group=group)
        )
    figures = _officers(cx, cy - 0.09, 0.03, 0.14, plan.quaesitor)
    figures += _speakers(cx, cy + 0.005, 0.08, 0.026, 0.13)
    height = cy + BANK_RADIUS + 0.012
    return Layout(banded.seats, figures, banded.dividers, height, details)


# -- the tables --

#: Stonehenge's cave: the platform's top, height and width; the speakers'
#: row (their discs' middle); where the tables begin, the most height they may take, the room
#: between tables and between their rows, and their widest pitch.
PLATFORM_TOP, PLATFORM_TALL, PLATFORM_WIDE = 0.03, 0.095, 0.24
SPEAKERS_Y = 0.17
TABLES_TOP, TABLES_TALL = 0.26, 0.29
TABLE_GAP, TABLE_ROW_GAP, TABLE_WIDEST = 0.03, 0.025, 0.06
#: The tables' room across the cave.
TABLES_WIDE = 0.94


class _Table(NamedTuple):
    group: int
    count: int
    wide: float


def _table_rows(tables: list[_Table]) -> list[list[_Table]]:
    """The tables in the order of the roll, as many to a row as fit."""
    rows: list[list[_Table]] = []
    used = TABLES_WIDE + 1
    for table in tables:
        if used + TABLE_GAP + table.wide > TABLES_WIDE:
            rows.append([])
            used = -TABLE_GAP
        rows[-1].append(table)
        used += TABLE_GAP + table.wide
    return rows


def _table_tall(pitch: float) -> tuple[float, float, float]:
    """A table's height, the room between it and its seats, and a table
    with its seats both sides, at `pitch`."""
    board, clear = 0.5 * pitch, 0.15 * pitch
    seat = pitch * SHIELD * SHIELD_HEIGHT
    return board, clear, board + 2 * (clear + seat)


def tables(counts: Sequence[int], plan: HallPlan = PLAIN) -> Layout:
    """A table for each covenant, half its seats on the near side and the
    rest on the far, the tables in rows centred across the cave, in the
    order of the roll; the platform for the Praeco (and the Presiding
    Quaesitor) at the head, the speakers before it, the door at the foot."""

    def laid(pitch: float) -> list[list[_Table]]:
        return _table_rows(
            [_Table(g, c, (c + 1) // 2 * pitch) for g, c in enumerate(counts) if c]
        )

    def fits(pitch: float) -> bool:
        rows = laid(pitch)
        block = _table_tall(pitch)[2]
        tall = len(rows) * block + max(0, len(rows) - 1) * TABLE_ROW_GAP
        wide = max((t.wide for row in rows for t in row), default=0.0)
        return tall <= TABLES_TALL and wide <= TABLES_WIDE

    # Too crowded for even the narrowest seats, they shrink until the
    # longest table spans the cave.
    longest = max(((c + 1) // 2 for c in counts if c), default=1)
    pitch = min(_largest(fits, TABLE_WIDEST), TABLES_WIDE / longest)
    board, clear, block = _table_tall(pitch)
    size = pitch * SHIELD
    seat_tall = size * SHIELD_HEIGHT
    seats: list[Placed] = []
    details: list[Detail] = []
    y = TABLES_TOP
    for row in laid(pitch):
        across = sum(t.wide for t in row) + TABLE_GAP * (len(row) - 1)
        x = (1 - across) / 2
        table_top = y + seat_tall + clear
        for table in row:
            details.append(
                Detail(TABLE, (x, table_top, table.wide, board), group=table.group)
            )
            near = (table.count + 1) // 2
            for seat in range(table.count):
                k, side = (seat, -1) if seat < near else (seat - near, 1)
                centre_y = (
                    table_top - clear - seat_tall / 2
                    if side < 0
                    else table_top + board + clear + seat_tall / 2
                )
                seats.append(
                    Placed(table.group, seat, (x + pitch * (k + 0.5), centre_y), size)
                )
            x += table.wide + TABLE_GAP
        y += block + TABLE_ROW_GAP
    foot = max(y - TABLE_ROW_GAP, TABLES_TOP) + 0.015
    cx = 0.5
    details.append(Detail(LABEL, (cx - 0.05, foot, 0.1, LINE), "Door"))
    height = foot + LINE + 0.02
    details.append(Detail(CAVE, (0.01, 0.01, 0.98, height - 0.02)))
    platform = (cx - PLATFORM_WIDE / 2, PLATFORM_TOP, PLATFORM_WIDE, PLATFORM_TALL)
    details.append(Detail(PLATFORM, platform))
    # The platform has room for the two officers' names in full.
    figures = _officers(
        cx, PLATFORM_TOP + 0.034, 0.026, 0.16, plan.quaesitor, PLATFORM_WIDE / 4
    )
    figures += _speakers(cx, SPEAKERS_Y, 0.12, 0.026, 0.16)
    return Layout(seats, figures, [], height, details)


#: Each Hall a Tribunal's package can name, by name.
LAYOUTS: dict[str, Callable[[Sequence[int], HallPlan], Layout]] = {
    AMPHITHEATRE: amphitheatre,
    HORSESHOE: horseshoe,
    RING: ring,
    TABLES: tables,
    RINGFORT: ringfort,
}


def layout(plan: HallPlan, counts: Sequence[int]) -> Layout:
    """Where everything sits in the Hall `plan` names, for groups of
    `counts` seats."""
    return LAYOUTS[plan.layout](counts, plan)


def plan_of(tribunal: Tribunal) -> HallPlan:
    """The Hall the Tribunal meets in: its package's, or, where the
    customs leave it to the record (the core rules), the record's own."""
    package = tribunal_packages.of(tribunal)
    return package.hall if package.hall is not None else HallPlan(tribunal.hall)


def seat_at(layout: Layout, x: float, y: float) -> Placed | None:
    """The seat whose shield is at (x, y), if any."""
    for placed in layout.seats:
        left, top, wide, tall = seat_box(*placed.point, placed.size)
        if left <= x <= left + wide and top <= y <= top + tall:
            return placed
    return None


def figure_at(layout: Layout, x: float, y: float) -> Figure | None:
    """The figure on the floor whose disc is at (x, y), if any."""
    for figure in layout.figures:
        if math.dist(figure.point, (x, y)) <= figure.radius:
            return figure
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
