"""A Hall for each Tribunal: the five layouts a Tribunal's package
chooses by name (the amphitheatre, horseshoes round a dais, a ring of
chairs in a walled courtyard, tables before a platform, a ring-fort round
the Lia Fail), each group in one block sized to its count, nothing
touching, and a custom Tribunal's own Hall setting."""

from __future__ import annotations

import itertools
import json
import math
from dataclasses import asdict

import pytest
from support import everything_saga

from ars_magica_manager import hall, meeting, storage, tribunal_packages
from ars_magica_manager.forms import tribunal as tribunal_forms
from ars_magica_manager.models import HALL_LAYOUTS, Saga, Tribunal
from ars_magica_manager.tribunal_packages import HallPlan

#: Halls to lay out: the Rhine's covenants, a small hall, one with a lone
#: envoy among large covenants, one with a covenant of no one present, one
#: covenant alone, and a crowded hall.
HALLS = (
    [14, 22, 9, 17, 11, 6, 19, 8, 12, 7],
    [3, 2],
    [1, 30, 1, 25, 1],
    [5, 0, 4],
    [40],
    [24, 31, 18, 27, 22, 16, 29, 20, 25, 19, 23, 26],
)

LAYOUTS = sorted(HALL_LAYOUTS)

#: The details everything else in a Hall stands inside.
ENCLOSURES = {hall.CAVE, hall.BANK, hall.RAMPART}


def _box(placed: hall.Placed) -> hall.Box:
    return hall.seat_box(*placed.point, placed.size)


def _touch(a: hall.Box, b: hall.Box) -> bool:
    ax, ay, aw, ah = a
    bx, by, bw, bh = b
    return ax < bx + bw and bx < ax + aw and ay < by + bh and by < ay + ah


def _inside(inner: hall.Box, outer: hall.Box) -> bool:
    ix, iy, iw, ih = inner
    ox, oy, ow, oh = outer
    return ox <= ix and ix + iw <= ox + ow and oy <= iy and iy + ih <= oy + oh


def _lay(name: str, counts: list[int], quaesitor: bool = False) -> hall.Layout:
    return hall.layout(HallPlan(name, quaesitor=quaesitor), counts)


def test_every_layout_the_package_can_name_is_drawn():
    assert set(hall.LAYOUTS) == set(HALL_LAYOUTS)
    assert HallPlan().layout == hall.AMPHITHEATRE


@pytest.mark.parametrize("name", LAYOUTS)
def test_each_group_has_a_seat_for_each_of_its_votes(name: str):
    for counts in HALLS:
        layout = _lay(name, counts)
        for group, count in enumerate(counts):
            seats = [s for s in layout.seats if s.group == group]
            assert sorted(s.seat for s in seats) == list(range(count))


@pytest.mark.parametrize("name", LAYOUTS)
def test_no_seat_label_or_detail_touches_another(name: str):
    for counts, quaesitor in itertools.product(HALLS, (False, True)):
        layout = _lay(name, counts, quaesitor)
        boxes = [_box(s) for s in layout.seats]
        for a, b in itertools.combinations(layout.seats, 2):
            # Shields whose corners can't meet: their centres at least a
            # shield's diagonal apart.
            reach = math.hypot(1, hall.SHIELD_HEIGHT) * max(a.size, b.size)
            gap = math.hypot(a.point[0] - b.point[0], a.point[1] - b.point[1])
            assert gap >= reach * 0.99, (counts, a, b)
        floor = [f.label for f in layout.figures] + [f.disc for f in layout.figures]
        solid = [d.box for d in layout.details if d.kind not in ENCLOSURES]
        for box in boxes:
            assert not any(_touch(box, other) for other in floor + solid), counts
        for a, b in itertools.combinations(floor + solid, 2):
            if a in solid and b in solid:
                continue
            # A disc sits on its platform or dais; nothing else meets.
            if any(_inside(x, y) for x, y in ((a, b), (b, a))):
                continue
            assert not _touch(a, b), (counts, a, b)
        for enclosure in (d.box for d in layout.details if d.kind in ENCLOSURES):
            for box in boxes + floor:
                assert _inside(box, enclosure), (counts, box)
        for x, y, w, h in [*boxes, *floor, *(d.box for d in layout.details)]:
            assert 0 <= x and x + w <= 1 and 0 <= y and y + h <= layout.height


@pytest.mark.parametrize("name", LAYOUTS)
def test_the_floor_has_its_officers_and_a_speaker_each_side(name: str):
    roles = {f.role: f for f in _lay(name, [10, 10]).figures}
    assert set(roles) == {hall.PRAECO, meeting.FOR, meeting.AGAINST}
    assert roles[meeting.FOR].point[0] < roles[meeting.AGAINST].point[0]
    with_quaesitor = {f.role: f for f in _lay(name, [10, 10], True).figures}
    assert set(with_quaesitor) == {*roles, hall.QUAESITOR}
    # The Presiding Quaesitor beside the Praeco.
    praeco, quaesitor = with_quaesitor[hall.PRAECO], with_quaesitor[hall.QUAESITOR]
    assert praeco.point[1] == pytest.approx(quaesitor.point[1])
    assert praeco.point[0] < quaesitor.point[0]


@pytest.mark.parametrize("name", LAYOUTS)
def test_a_click_finds_its_seat_and_the_floor_is_no_ones(name: str):
    layout = _lay(name, [6, 9])
    target = next(s for s in layout.seats if s.group == 1 and s.seat == 4)
    assert hall.seat_at(layout, *target.point) == target
    assert hall.group_at(layout, *target.point) == 1
    praeco = next(f for f in layout.figures if f.role == hall.PRAECO)
    assert hall.group_at(layout, *praeco.point) is None


# -- the rings and the horseshoe: groups round a path --


def _round(centre: hall.Point, half: float):
    """Where a point is along a ring drawn out flat (half circles `half`
    either side of `centre`, straight rows between), starting at the
    bottom's middle and going up the left first: the bottom's left half,
    the left bend, the top, the right bend, then the bottom's right half,
    each stretch measured in its own way and laid end to end."""
    cx, cy = centre

    def along(point: hall.Point) -> float:
        x, y = point
        if x < cx - half:
            return 1 + math.atan2(cx - half - x, y - cy) / math.pi
        if x > cx + half:
            return 3 + math.atan2(x - cx - half, cy - y) / math.pi
        if y < cy:
            return 2 + (x - cx + half) / (2 * half + 1e-12)
        return (cx - x) / (half + 1e-12) if x <= cx else 4 + (cx + half - x) / half

    return along


def _off_the_straights(centre: hall.Point, half: float, point: hall.Point) -> float:
    """How far `point` is from the line a flat ring's rows run round."""
    cx, cy = centre
    nearest = (min(max(point[0], cx - half), cx + half), cy)
    return math.dist(point, nearest)


def _horseshoe(point: hall.Point) -> float:
    """Where a point is along the horseshoe: down its left leg, round its
    bend, up its right leg."""
    top, cy, reference = hall.HORSESHOE_TOP, hall.HORSESHOE_CY, hall.HORSESHOE_REF
    leg = (cy - top) / reference
    x, y = point
    if y <= cy and x < 0.5:
        return (y - top) / reference
    if y <= cy:
        return leg + math.pi + (cy - y) / reference
    return leg + math.atan2(y - cy, 0.5 - x)


def _circle(point: hall.Point) -> float:
    """Where a point is round the ring-fort: its angle from the bottom,
    going up the left first."""
    cx, cy = hall.FORT_CENTRE
    return math.atan2(cx - point[0], point[1] - cy) % (2 * math.pi)


ALONG = {
    hall.HORSESHOE: _horseshoe,
    hall.RING: _round(hall.RING_CENTRE, hall.RING_HALF),
    hall.RINGFORT: _circle,
}


@pytest.mark.parametrize("name", sorted(ALONG))
def test_groups_go_round_in_the_roll_each_filling_from_its_start(name: str):
    along = ALONG[name]
    for counts in HALLS:
        layout = _lay(name, counts)
        spans = []
        for group in range(len(counts)):
            mine = sorted(
                (s for s in layout.seats if s.group == group), key=lambda s: s.seat
            )
            if not mine:
                continue
            places = [along(s.point) for s in mine]
            # For, undecided, Against: seat by seat along the path.
            assert all(a <= b + 1e-9 for a, b in itertools.pairwise(places))
            spans.append((places[0], places[-1]))
        for (_first, last), (first, _last) in itertools.pairwise(spans):
            assert last < first


@pytest.mark.parametrize("name", [hall.RING, hall.RINGFORT])
def test_a_ring_parts_every_pair_of_neighbours_even_where_it_closes(name: str):
    for counts in HALLS:
        groups = sum(1 for c in counts if c)
        expected = groups if groups > 1 else 0
        assert len(_lay(name, counts).dividers) == expected


@pytest.mark.parametrize("name", LAYOUTS)
def test_a_hall_too_crowded_for_its_seats_still_stays_inside(name: str):
    layout = _lay(name, [400, 3])
    for x, y, w, h in [_box(s) for s in layout.seats]:
        assert 0 <= x and x + w <= 1 and 0 <= y and y + h <= layout.height


@pytest.mark.parametrize("name", LAYOUTS)
def test_a_hall_past_its_narrowest_seats_still_seats_every_vote(name: str):
    # More seats than even the narrowest fit, and more covenants than
    # there is room for the gaps between them: every vote keeps a seat.
    for counts in ([2500, 3], [1] * 300):
        layout = _lay(name, counts)
        for group, count in enumerate(counts):
            seats = [s for s in layout.seats if s.group == group]
            assert len(seats) == count, (len(counts), group)
        for x, y, w, h in [_box(s) for s in layout.seats]:
            assert 0 <= x and x + w <= 1 and 0 <= y and y + h <= layout.height


@pytest.mark.parametrize("name", [hall.RING, hall.TABLES])
def test_the_levants_ring_and_the_tables_lie_flat_enough_to_fit_a_small_screen(
    name: str,
):
    # Flattened from about three quarters of their width high.
    for counts in HALLS:
        assert _lay(name, counts, quaesitor=True).height <= 0.62, counts


def test_a_package_can_only_name_a_hall_there_is():
    with pytest.raises(ValueError, match="Hall"):
        HallPlan("maze")


def test_a_ring_keeps_its_figures_inside_the_ring():
    # The ring-fort is round: no straights, a half of none.
    for name, centre, half in (
        (hall.RING, hall.RING_CENTRE, hall.RING_HALF),
        (hall.RINGFORT, hall.FORT_CENTRE, 0.0),
    ):
        layout = _lay(name, HALLS[0], quaesitor=True)
        innermost = min(_off_the_straights(centre, half, s.point) for s in layout.seats)
        for figure in layout.figures:
            assert _off_the_straights(centre, half, figure.point) < innermost


# -- Hibernia's ring-fort: round, not drawn out flat --


def _stone_centre(layout: hall.Layout) -> hall.Point:
    (x, y, w, h) = next(d.box for d in layout.details if d.kind == hall.STONE)
    return (x + w / 2, y + h / 2)


def test_the_ring_fort_seats_every_row_round_the_stone():
    for counts in HALLS:
        layout = _lay(hall.RINGFORT, counts)
        centre = _stone_centre(layout)
        # Every seat the same span from the stone all the way round.
        for seat in layout.seats:
            distance = math.dist(seat.point, centre)
            assert hall.FORT_INNER - 1e-9 <= distance <= hall.FORT_OUTER + 1e-9, counts
    # The rows reach as far straight above the stone as straight beside
    # it: round, not drawn out flat.
    layout = _lay(hall.RINGFORT, HALLS[0])
    centre = cx, cy = _stone_centre(layout)
    seats = [s.point for s in layout.seats]
    above = [p for p in seats if abs(p[0] - cx) < 0.06 and p[1] < cy]
    beside = [p for p in seats if abs(p[1] - cy) < 0.06]
    assert above and beside
    reach_above = max(math.dist(p, centre) for p in above)
    reach_beside = max(math.dist(p, centre) for p in beside)
    assert reach_above == pytest.approx(reach_beside, rel=0.06)


def test_the_ring_forts_seats_stay_clear_of_the_rampart_all_the_way_round():
    # The rampart's line is drawn at least a 110th of the Hall's width
    # thick, half of it inside the circle.
    clear = hall.RAMPART_RADIUS - 1 / 220
    for counts in HALLS:
        layout = _lay(hall.RINGFORT, counts)
        for seat in layout.seats:
            x, y, w, h = hall.seat_box(*seat.point, seat.size)
            for corner in ((x, y), (x + w, y), (x, y + h), (x + w, y + h)):
                assert math.dist(corner, hall.FORT_CENTRE) < clear, (counts, seat)


def test_the_ring_forts_banners_stand_clear_of_the_rampart():
    # Half the rampart's line lies outside its circle.
    clear = hall.RAMPART_RADIUS + 1 / 220
    for counts in HALLS:
        layout = _lay(hall.RINGFORT, counts)
        for banner in (d for d in layout.details if d.kind == hall.BANNER):
            x, y, w, h = banner.box
            for corner in ((x, y), (x + w, y), (x, y + h), (x + w, y + h)):
                assert math.dist(corner, hall.FORT_CENTRE) > clear, (counts, banner)


def test_the_ring_fort_is_no_taller_than_round():
    for counts in HALLS:
        assert _lay(hall.RINGFORT, counts).height <= 0.81, counts


def test_the_ring_forts_rampart_and_bank_are_circles_round_the_stone():
    layout = _lay(hall.RINGFORT, HALLS[0])
    centre = _stone_centre(layout)
    for kind in (hall.RAMPART, hall.BANK):
        (x, y, w, h) = next(d.box for d in layout.details if d.kind == kind)
        assert w == pytest.approx(h)
        assert (x + w / 2, y + h / 2) == pytest.approx(centre)


def test_each_covenants_banner_stands_outside_the_rampart_behind_its_seats():
    layout = _lay(hall.RINGFORT, HALLS[0])
    (rampart,) = [d.box for d in layout.details if d.kind == hall.RAMPART]
    for banner in (d for d in layout.details if d.kind == hall.BANNER):
        x, y, w, h = banner.box
        middle = (x + w / 2, y + h / 2)
        assert math.dist(middle, hall.FORT_CENTRE) > rampart[2] / 2
        angles = [_circle(s.point) for s in layout.seats if s.group == banner.group]
        assert min(angles) <= _circle(middle) <= max(angles)


# -- the tables --


def test_each_covenant_has_a_table_its_seats_fit():
    for counts in HALLS:
        layout = _lay(hall.TABLES, counts)
        tables = {d.group: d.box for d in layout.details if d.kind == hall.TABLE}
        assert set(tables) == {g for g, c in enumerate(counts) if c}
        for group, (left, top, wide, tall) in tables.items():
            mine = sorted(
                (s for s in layout.seats if s.group == group), key=lambda s: s.seat
            )
            above = (len(mine) + 1) // 2
            head, foot = mine[:above], mine[above:]
            # Half its seats on the near side, then the rest on the far,
            # each side read from the left: For first, Against last.
            assert all(s.point[1] < top for s in head)
            assert all(s.point[1] > top + tall for s in foot)
            for side in (head, foot):
                xs = [s.point[0] for s in side]
                assert xs == sorted(xs)
                assert len({round(s.point[1], 9) for s in side}) <= 1
            for s in mine:
                x, _y, w, _h = _box(s)
                assert left <= x and x + w <= left + wide
        for a, b in itertools.combinations(tables.values(), 2):
            assert not _touch(a, b)


def test_the_tables_wrap_into_centred_rows():
    layout = _lay(hall.TABLES, HALLS[-1])
    tables = [d.box for d in layout.details if d.kind == hall.TABLE]
    rows: dict[float, list[hall.Box]] = {}
    for box in tables:
        rows.setdefault(round(box[1], 9), []).append(box)
    assert len(rows) > 1
    for row in rows.values():
        left = min(b[0] for b in row)
        right = max(b[0] + b[2] for b in row)
        assert left == pytest.approx(1 - right)


def test_the_tables_face_the_platform_and_the_speakers_stand_between():
    layout = _lay(hall.TABLES, HALLS[0], quaesitor=True)
    (platform,) = [d.box for d in layout.details if d.kind == hall.PLATFORM]
    roles = {f.role: f for f in layout.figures}
    for officer in (hall.PRAECO, hall.QUAESITOR):
        assert _inside(roles[officer].disc, platform)
    first_table = min(d.box[1] for d in layout.details if d.kind == hall.TABLE)
    for side in (meeting.FOR, meeting.AGAINST):
        assert platform[1] + platform[3] < roles[side].disc[1] < first_table
    assert any(d.kind == hall.LABEL and d.words == "Door" for d in layout.details)


# -- each hall's details, as its book describes --


def test_each_hall_draws_its_books_details():
    def kinds(layout: hall.Layout) -> set[str]:
        return {d.kind for d in layout.details}

    counts = HALLS[0]
    assert kinds(_lay(hall.AMPHITHEATRE, counts)) == set()
    rhine = hall.layout(HallPlan(details=(hall.ARCH,)), counts)
    assert kinds(rhine) == {hall.ARCH}
    assert {hall.DAIS, hall.THRONE} <= kinds(_lay(hall.HORSESHOE, counts))
    ring = _lay(hall.RING, counts)
    assert hall.WALL in kinds(ring)
    assert [d.words for d in ring.details if d.kind == hall.LABEL] == ["Gate"]
    assert {hall.CAVE, hall.PLATFORM, hall.TABLE} <= kinds(_lay(hall.TABLES, counts))
    fort = _lay(hall.RINGFORT, counts)
    assert {hall.RAMPART, hall.STONE} <= kinds(fort)
    # Each covenant's cathach banner on the bank beyond the rampart.
    banners = [d.group for d in fort.details if d.kind == hall.BANNER]
    assert banners == list(range(len(counts)))


def test_the_rhines_arches_stand_on_the_rim_clear_of_the_seats():
    for counts in HALLS:
        layout = hall.layout(HallPlan(details=(hall.ARCH,)), counts)
        arches = [d.box for d in layout.details if d.kind == hall.ARCH]
        assert len(arches) >= 4
        cx, cy = hall.CENTRE
        for x, y, w, h in arches:
            assert math.dist((x + w / 2, y + h), (cx, cy)) > hall.OUTER


# -- which Tribunal has which Hall --


def _tribunal(package: str, hall_name: str = HALL_LAYOUTS[0]) -> Tribunal:
    return Tribunal(id="t", name="T", package=package, hall=hall_name)


@pytest.mark.parametrize(
    ("package", "layout", "details", "quaesitor"),
    [
        ("rhine", hall.AMPHITHEATRE, (hall.ARCH,), False),
        ("theban", hall.AMPHITHEATRE, (hall.PILLAR, hall.JAR), False),
        ("grand", hall.AMPHITHEATRE, (), False),
        ("alps", hall.AMPHITHEATRE, (), False),
        ("novgorod", hall.AMPHITHEATRE, (), False),
        ("normandy", hall.AMPHITHEATRE, (), False),
        ("provence", hall.AMPHITHEATRE, (), False),
        ("transylvania", hall.HORSESHOE, (), False),
        ("levant", hall.RING, (), False),
        ("stonehenge", hall.TABLES, (), True),
        ("hibernia", hall.RINGFORT, (), False),
    ],
)
def test_each_tribunals_package_chooses_its_hall(
    package: str, layout: str, details: tuple[str, ...], quaesitor: bool
):
    # A book's Tribunal takes its Hall from its package, whatever its record says.
    plan = hall.plan_of(_tribunal(package, hall.RING))
    assert plan == HallPlan(layout, details, quaesitor)


def test_a_custom_tribunal_takes_its_own_hall():
    assert tribunal_packages.CORE.hall is None
    for name in HALL_LAYOUTS:
        assert hall.plan_of(_tribunal("core", name)) == HallPlan(name)


def test_stonehenges_floor_names_the_presiding_quaesitor():
    saga = everything_saga()
    rhine = saga.tribunal("rhine")
    assert rhine is not None
    opening = meeting.hold(saga, rhine)
    opening.apply({f.key: f.value for f in opening.fields() if f.kind != "info"})
    severinus = next(c for c in saga.characters if c.name == "Severinus")
    rhine.quaesitor_id = severinus.id
    roles = [s.role for s in hall.speakers(saga, rhine, rhine.meeting, None)]
    assert hall.QUAESITOR not in roles
    rhine.package = "stonehenge"
    floor = {s.role: s for s in hall.speakers(saga, rhine, rhine.meeting, None)}
    assert floor[hall.QUAESITOR].name == "Severinus"
    assert floor[hall.QUAESITOR].house_id == severinus.hermetic.house
    rhine.quaesitor_id = None
    floor = {s.role: s for s in hall.speakers(saga, rhine, rhine.meeting, None)}
    assert floor[hall.QUAESITOR].name == "The Presiding Quaesitor"


# -- the custom Tribunal's Hall setting --


def test_a_tribunals_hall_is_kept_and_a_strange_one_meets_in_the_amphitheatre():
    tribunal = Tribunal.from_dict({"id": "t", "name": "T", "hall": hall.TABLES})
    assert tribunal.hall == hall.TABLES
    assert Tribunal.from_dict({"id": "t", "name": "T"}).hall == hall.AMPHITHEATRE
    # A Hall this version doesn't know (a newer save's) never stops the
    # saga loading: the Tribunal meets in the default, and the load says so.
    data = json.loads(json.dumps(asdict(everything_saga())))
    data["tribunals"][0]["hall"] = "maze"
    opened, resets = storage.opened_from_data(data)
    assert opened.tribunals[0].hall == hall.AMPHITHEATRE
    assert [(r.field, r.old) for r in resets] == [("hall", "maze")]


def test_the_edit_form_offers_a_custom_tribunal_its_hall():
    saga = Saga(id="s", name="S")
    tribunal = _tribunal("core")
    saga.tribunals.append(tribunal)
    form = tribunal_forms.edit_tribunal_form(saga, tribunal)
    (field,) = [f for f in form.fields() if f.key == "hall"]
    assert [value for _label, value in field.options] == list(HALL_LAYOUTS)
    assert field.value == hall.AMPHITHEATRE
    # Shown only while the customs leave the Hall to the record.
    assert field.show_if is not None
    assert field.show_if({"package": "core"})
    assert not field.show_if({"package": "rhine"})
    # Customs no longer known fall back to the core rules, as the Hall does.
    assert field.show_if({"package": "gone"})
    form.apply({"hall": hall.RINGFORT})
    assert tribunal.hall == hall.RINGFORT
    assert hall.plan_of(tribunal).layout == hall.RINGFORT
