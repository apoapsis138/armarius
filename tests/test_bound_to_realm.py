"""Bound to (Realm) at the Command seam: which seasons a Stamina roll falls due
for, what failing it does, whose dice are thrown, and who may learn of it.

Book cited: Ars Magica Fifth Edition: Definitive Edition, pp. 120-121
"""

from __future__ import annotations

import tempfile
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from ann_kit import asked, done, saved, words
from conftest import (
    INFO,
    Falls,
    assert_refused_unchanged,
    diary_read,
    new_saga,
    taken_as,
    writer_on,
)
from hypothesis import given, settings
from hypothesis import strategies as st
from rules_kit import switch_rule, wound

from armarius.calendarium import (
    SeasonYear,
    days_later,
    first_morning,
    last_night,
    next_season,
)
from armarius.commands import (
    Actor,
    Advance,
    AdvanceSeason,
    Applied,
    BoundRoll,
    Desk,
    FallsShort,
    FatigueLost,
    Move,
    RecoveryRoll,
    RemoveWound,
    Rest,
    RollEvent,
    Seat,
    SetDate,
    SingleWriter,
    SpendConfidence,
    UndoAdvance,
    WholeSaga,
    falls_short,
)
from armarius.records import (
    Activity,
    Aura,
    BoundCheck,
    Character,
    Covenant,
    DayRating,
    Place,
    PlanSubject,
    Record,
    SagaDate,
    Season,
    SeasonPlan,
    SupernaturalRealm,
    TakenEntry,
)
from armarius.remote.client import parse_remote_view
from armarius.remote.protocol import serialize_seat_view
from armarius.rules import EnteredFaces
from armarius.seats import DESKTOP, Viewer, seat_view
from armarius.store import SagaReader

SPRING, SUMMER, AUTUMN = (
    SeasonYear(season, 1220) for season in ("Spring", "Summer", "Autumn")
)
WATCH = Activity(name="exposure", subjects=(PlanSubject(ability_id="ab_awareness"),))


def aura(realm: SupernaturalRealm, rating: int, **more: Any) -> Aura:
    return Aura(realm=realm, rating=rating, **more)


def place(name: str, *auras: Aura, **more: Any) -> Place:
    return Place(id=name.lower(), name=name, auras=auras, **more)


KEEP = place("Keep", aura("faerie", 3))
GROVE = place("Grove", aura("faerie", 5))
HOME = Covenant(id="home", name="Durenmar", place_id="keep")
#: A grog has no Confidence, so no roll of theirs stops a move for it.
ANN = Character(
    id="ann",
    name="Ann",
    type="grog",
    covenant_id="home",
    default_plan=WATCH,
    virtues_and_flaws=(taken_as("vf_bound_to_realm", "faerie", copy_id="bound"),),
)
PLAYER, SG = Viewer("ana", "player"), Viewer("sg", "storyguide")
OTHER_SG = Viewer("other", "storyguide")
_WEEK_BEFORE = days_later(last_night(SUMMER), -7)
#: A Light Wound whose Recovery roll falls due as Summer ends.
A_WEEK_OLD = replace(wound("Light"), day_taken=_WEEK_BEFORE, interval_from=_WEEK_BEFORE)


def check(season: Season, *, failed: bool = True, year: int = 1220) -> BoundCheck:
    return BoundCheck(season=season, year=year, failed=failed)


def saga_in(folder: Path, season: SeasonYear, *records: Record, **info: Any) -> Path:
    """On the afternoon before the season's last night."""
    evening = replace(last_night(season), night=False)
    return new_saga(folder, *records, info=replace(INFO, date=evening, **info))


def whole(path: Path) -> WholeSaga:
    with SagaReader.open(path) as saga:
        return WholeSaga(saga.change_counter)


def moved(writer: SingleWriter, path: Path, target: SagaDate | None = None) -> Applied:
    """To `target`, or to the end of the season."""
    if target is None:
        return done(writer, AdvanceSeason(actor=Desk(), read=whole(path)))
    return done(writer, Advance(actor=Desk(), read=whole(path), target=target))


def move_of(applied: Applied) -> Move:
    assert applied.move is not None
    return applied.move


def levels(path: Path) -> list[str]:
    return [each.level for each in saved(path).wounds]


@pytest.mark.parametrize(
    ("who", "faces", "told", "left"),
    [
        ({}, (9,), "9 for Ann", []),
        ({}, (8,), "8 for Ann", ["Heavy"]),
        ({"stamina": 2}, (7,), "9 for Ann", []),
        ({"virtues_and_flaws": "vf_large"}, (8,), "8 for Ann", []),
        ({"stamina": 3, "virtues_and_flaws": "vf_large"}, (0, 0), "0 for", ["Heavy"]),
        ({"last_bound_check": check("Spring")}, (8,), "8 for", ["Incapacitating"]),
        ({"last_bound_check": check("Spring", failed=False)}, (8,), "8", ["Heavy"]),
        ({"last_bound_check": check("Winter")}, (8,), "8 for", ["Heavy"]),
        ({"last_bound_check": check("Spring", year=1219)}, (8,), "8", ["Heavy"]),
    ],
)
def test_a_season_outside_their_aura_takes_a_stamina_roll(
    tmp_path: Path, who: dict[str, Any], faces: tuple[int, ...], told: str, left: Any
) -> None:
    """Against 9 less Size (DE pp. 120-121)."""
    if large := who.get("virtues_and_flaws"):
        held = (*ANN.virtues_and_flaws, TakenEntry(id=large, copy_id=large))
        who = {**who, "virtues_and_flaws": held}
    path = saga_in(tmp_path, SUMMER, KEEP, HOME, replace(ANN, **who))
    with writer_on(path, dice=Falls(*faces)) as writer:
        move = move_of(moved(writer, path, last_night(SUMMER)))
    assert (move.reached, len(move.worked)) == (last_night(SUMMER), 1)
    fell = left == ["Incapacitating"]
    assert move.stopped == ("something due" if fell else "target")
    assert levels(path) == left
    assert [each.cause for each in saved(path).wounds] == ["disease"] * len(left)
    assert saved(path).last_bound_check == check("Summer", failed=bool(left))
    (said,) = (each for each in words(path) if each.startswith("A Stamina roll"))
    assert f"A Stamina roll of {told}" in said
    assert "Keep" not in said and "Faerie" not in said


SUNNY = DayRating(rating=9, day_kind="night")


@pytest.mark.parametrize(
    ("places", "changed", "rolls"),
    [
        ([KEEP], {}, True),
        ([replace(KEEP, auras=GROVE.auras)], {}, False),
        ([replace(KEEP, auras=(aura("faerie", 4, day_ratings=(SUNNY,)),))], {}, True),
        ([replace(KEEP, auras=(aura("faerie", 5), aura("magic", 6)))], {}, True),
        ([replace(KEEP, auras=(), mundane=True)], {}, True),
        ([replace(KEEP, auras=(), parent_id="grove")], {}, False),
        ([replace(KEEP, parent_id="grove")], {}, True),
        ([KEEP], {"covenant_id": None}, False),
        ([KEEP], {"play_state": "In Creation"}, False),
        ([KEEP], {"dead_on": INFO.date, "death_cause": "injury"}, False),
        ([KEEP], {"virtues_and_flaws": ()}, False),
        ([KEEP], {"plan": "grove"}, False),
        ([replace(KEEP, auras=GROVE.auras)], {"plan": "mill"}, True),
        ([KEEP], {"rule": False}, False),
    ],
)
def test_which_seasons_take_a_roll(
    tmp_path: Path, places: list[Place], changed: dict[str, Any], rolls: bool
) -> None:
    """Only the usual aura that holds sway where they are counts, and nobody is
    rolled for with no Place to go by."""
    plan, rule = changed.pop("plan", None), changed.pop("rule", True)
    spent = SeasonPlan(
        id="plan",
        character_id="ann",
        year=1220,
        season="Summer",
        activity=WATCH,
        place_id=plan,
    )
    people = [HOME, replace(ANN, **changed), *([spent] if plan else [])]
    path = saga_in(tmp_path, SUMMER, GROVE, place("Mill"), *places, *people)
    with writer_on(path, dice=Falls(*([9] if rolls else []))) as writer:
        if not rule:
            assert isinstance(
                switch_rule(writer, "realm_interaction", on=False), Applied
            )
        move = move_of(moved(writer, path, last_night(SUMMER)))
    assert (len(move.worked), bool(saved(path).last_bound_check)) == (rolls, rolls)


@settings(max_examples=25, deadline=None)
@given(st.lists(st.none() | st.integers(2, 9), min_size=1, max_size=6))
def test_two_failed_seasons_running_lay_them_low_and_undo_gives_all_back(
    seasons: list[int | None],
) -> None:
    """Each season is spent in a strong enough aura, or outside one with a die
    that makes the roll on a 9."""
    plans: list[SeasonPlan] = []
    now = SUMMER
    for at, die in enumerate(seasons):
        plan = SeasonPlan(
            id=f"plan-{at}",
            character_id="ann",
            year=now.year,
            season=now.season,
            activity=WATCH,
            place_id="grove" if die is None else "keep",
        )
        plans.append(plan)
        now = next_season(now)
    with tempfile.TemporaryDirectory() as folder:
        path = saga_in(Path(folder), SUMMER, KEEP, GROVE, HOME, ANN, *plans)
        faces = [die for die in seasons if die is not None for _ in range(2)]
        failed = False
        with writer_on(path, dice=Falls(*faces)) as writer:
            for die in seasons:
                fails = die is not None and die < 9
                expected = ["Incapacitating" if failed else "Heavy"] if fails else []
                before = saved(path)
                moved(writer, path)
                assert levels(path) == expected
                done(writer, UndoAdvance(actor=Desk()))
                assert saved(path) == before
                move = move_of(moved(writer, path))
                assert levels(path) == expected
                for each in saved(path).wounds:
                    done(writer, RemoveWound(**asked(path), wound_id=each.id))
                if move.stopped == "something due":
                    assert fails and failed
                    move = move_of(moved(writer, path))
                assert move.stopped == "target"
                failed = fails


def test_a_season_rolled_for_isnt_rolled_for_again_that_night(tmp_path: Path) -> None:
    path = saga_in(tmp_path, SUMMER, KEEP, HOME, replace(ANN, long_term_fatigue=1))
    rested = FatigueLost(short_term=0, long_term=0)
    with writer_on(path, dice=Falls(9)) as writer:
        moved(writer, path, last_night(SUMMER))
        done(writer, Rest(**asked(path), to=rested))
        move = move_of(moved(writer, path))
    assert move.stopped == "target"
    assert saved(path).last_bound_check == check("Summer", failed=False)


def test_a_date_set_back_leaves_the_last_roll_and_what_follows_it(
    tmp_path: Path,
) -> None:
    """A failed Summer no longer counts against Autumn once Spring and Summer
    are played again and made."""
    path = saga_in(tmp_path, SUMMER, KEEP, HOME, ANN)
    with writer_on(path, dice=Falls(2, 9, 9, 2)) as writer:
        moved(writer, path)
        for each in saved(path).wounds:
            done(writer, RemoveWound(**asked(path), wound_id=each.id))
        back = replace(last_night(SUMMER), night=False)
        done(writer, SetDate(actor=Desk(), read=whole(path), target=back))
        assert saved(path).last_bound_check == check("Summer")
        assert move_of(moved(writer, path, last_night(SUMMER))).worked == ()
        spring = replace(last_night(SPRING), night=False)
        done(writer, SetDate(actor=Desk(), read=whole(path), target=spring))
        for season in (SPRING, SUMMER, AUTUMN):
            assert saved(path).wounds == ()
            moved(writer, path)
            failed = season == AUTUMN
            assert saved(path).last_bound_check == check(season.season, failed=failed)
    assert levels(path) == ["Heavy"]


@pytest.mark.parametrize(
    ("die", "now", "then"),
    [(6, [], "Heavy"), (2, ["Incapacitating"], "Incapacitating")],
)
def test_confidence_judges_the_season_again(
    tmp_path: Path, die: int, now: list[str], then: str
) -> None:
    """DE p. 29: 3 more for the point. What the roll then did is what the next
    season goes by."""
    ann = replace(ANN, type="companion", last_bound_check=check("Spring"))
    path = saga_in(tmp_path, SUMMER, KEEP, HOME, ann)
    with writer_on(path, dice=Falls(die, 2)) as writer:
        made = moved(writer, path, last_night(SUMMER))
        assert move_of(made).stopped == "confidence"
        assert levels(path) == ["Incapacitating"]
        spend = SpendConfidence(**asked(path), roll_id=made.roll_ids[0], points=1)
        done(writer, spend)
        assert levels(path) == now
        assert saved(path).last_bound_check == check("Summer", failed=bool(now))
        for each in saved(path).wounds:
            done(writer, RemoveWound(**asked(path), wound_id=each.id))
        moved(writer, path)
        moved(writer, path, last_night(AUTUMN))
    assert levels(path) == [then]


@pytest.mark.parametrize("since", ["a wound", "the date"])
def test_no_confidence_once_something_else_befell_them(
    tmp_path: Path, since: str
) -> None:
    path = saga_in(tmp_path, SUMMER, KEEP, HOME, replace(ANN, type="companion"))
    with writer_on(path, dice=Falls(6)) as writer:
        made = moved(writer, path, last_night(SUMMER))
        if since == "a wound":
            heavy = saved(path).wounds[0].id
            done(writer, RemoveWound(**asked(path), wound_id=heavy))
        else:
            moved(writer, path)
        spend = SpendConfidence(**asked(path), roll_id=made.roll_ids[0], points=1)
        said = assert_refused_unchanged(writer, path, spend).words
    assert said == "That roll can no longer have Confidence spent on it."


def test_with_their_own_dice_the_night_waits_for_the_roll(tmp_path: Path) -> None:
    path = saga_in(tmp_path, SUMMER, KEEP, HOME, ANN, who_rolls="allowed")
    onward: dict[str, Any] = {"actor": Desk(), "own_dice": True}
    thrown = EnteredFaces(faces=(4,), mode="stress")
    heard: list[RollEvent] = []
    with writer_on(path, dice=Falls()) as writer:
        writer.on_roll(heard.append)
        early = BoundRoll(**asked(path), entered=thrown)
        said = assert_refused_unchanged(writer, path, early).words
        assert said == "No roll to stay well waits for Ann."
        season = AdvanceSeason(**onward, read=whole(path))
        move = move_of(done(writer, season))
        assert (move.reached, move.stopped) == (last_night(SUMMER), "dice due")
        again = AdvanceSeason(**onward, read=whole(path))
        said = assert_refused_unchanged(writer, path, again).words
        assert said == "A roll already waits for its dice, so the date rests here."
        done(writer, BoundRoll(**asked(path), entered=thrown))
        assert levels(path)[-1] == "Heavy"
        spent = BoundRoll(**asked(path), entered=thrown)
        said = assert_refused_unchanged(writer, path, spent).words
        assert said == "No roll to stay well waits for Ann."
        season = AdvanceSeason(**onward, read=whole(path))
        assert move_of(done(writer, season)).reached == first_morning(AUTUMN)
    lines = [(line.label, line.amount) for line in heard[-1].roll.lines]
    assert lines == [("Stamina", 0)]


def test_with_a_recovery_roll_due_that_night_each_is_made_once(tmp_path: Path) -> None:
    ann = replace(ANN, wounds=(A_WEEK_OLD,))
    path = saga_in(tmp_path, SUMMER, KEEP, HOME, ann, who_rolls="allowed")
    with writer_on(path, dice=Falls()) as writer:

        def onward() -> AdvanceSeason:
            return AdvanceSeason(actor=Desk(), own_dice=True, read=whole(path))

        assert move_of(done(writer, onward())).stopped == "dice due"
        for face in (8, 5):
            said = assert_refused_unchanged(writer, path, onward()).words
            assert said == "A roll already waits for its dice, so the date rests here."
            thrown: dict[str, Any] = asked(path)
            thrown["entered"] = EnteredFaces(faces=(face,), mode="stress")
            sickens = BoundRoll(**thrown)
            heals = RecoveryRoll(**thrown, wound_id=A_WEEK_OLD.id)
            done(writer, sickens if face == 8 else heals)
        move = move_of(done(writer, onward()))
    assert (move.reached, move.stopped) == (first_morning(AUTUMN), "target")
    assert levels(path) == ["Light", "Heavy"]


def test_a_move_rests_at_each_roll_that_can_take_confidence(tmp_path: Path) -> None:
    """A Recovery roll and this one, due the same night."""
    ann = replace(ANN, type="companion", wounds=(A_WEEK_OLD,))
    path = saga_in(tmp_path, SUMMER, KEEP, HOME, ann)
    with writer_on(path, dice=Falls(5, 6)) as writer:
        first, second, last = (moved(writer, path) for _ in range(3))
    for made in (first, second):
        rested = move_of(made)
        assert (rested.reached, rested.stopped) == (last_night(SUMMER), "confidence")
        assert len(made.roll_ids) == 1
    assert move_of(last).reached == first_morning(AUTUMN)
    assert levels(path) == ["Light", "Heavy"]


@pytest.mark.parametrize(("seat", "runs"), [("sg", True), ("other", False)])
def test_a_seat_spends_on_the_roll_its_move_made_for_someone_it_runs(
    tmp_path: Path, seat: str, runs: bool
) -> None:
    """Of another storyguide's, the mover isn't told that a roll was made."""
    ann = replace(ANN, type="companion", storyguide_id="sg")
    path = saga_in(tmp_path, SUMMER, KEEP, HOME, ann)
    with writer_on(path, dice=Falls(6)) as writer:
        writer.admit(seat, "storyguide")
        onward = Advance(actor=Seat(seat), read=whole(path), target=last_night(SUMMER))
        made = done(writer, onward)
        assert levels(path) == ["Heavy"]
        assert move_of(made).stopped == ("confidence" if runs else "target")
        assert (len(made.roll_ids), len(move_of(made).worked)) == (runs, runs)
        for roll_id in made.roll_ids:
            spend: dict[str, Any] = asked(path) | {"actor": Seat(seat)}
            done(writer, SpendConfidence(**spend, roll_id=roll_id, points=1))
    assert levels(path) == ([] if runs else ["Heavy"])


@pytest.mark.parametrize("who", [Seat("ana"), Seat("sg")])
def test_whoever_plays_or_runs_them_may_make_the_roll(
    tmp_path: Path, who: Seat
) -> None:
    """Only the host's own desktop enters its dice, and it may not roll for
    another storyguide's character."""
    ann = replace(ANN, owner="ana", storyguide_id="sg")
    night = replace(INFO, date=last_night(SUMMER))
    path = new_saga(tmp_path, KEEP, HOME, ann, info=night)

    def roll_of(actor: Actor, **entered: Any) -> BoundRoll:
        return BoundRoll(**asked(path) | {"actor": actor}, **entered)

    with writer_on(path, dice=Falls(6)) as writer:
        for player in ("ana", "ben"):
            writer.admit(player, "player")
        for storyguide in ("sg", "other"):
            writer.admit(storyguide, "storyguide")
        faces = EnteredFaces(faces=(6,), mode="stress")
        for refused in (
            *(roll_of(each) for each in (Seat("ben"), Seat("other"), Desk())),
            roll_of(who, entered=faces),
        ):
            assert_refused_unchanged(writer, path, refused, reason="not permitted")
        made = done(writer, roll_of(who))
    assert len(made.roll_ids) == 1
    assert levels(path) == ["Heavy"]


def test_a_player_learns_nothing_of_the_check_or_where_it_fell_short(
    tmp_path: Path,
) -> None:
    """Their sheet goes by what they know of: a hidden Place or aura never
    changes what it says."""
    grove = replace(GROVE, known=True)
    hidden = replace(grove, auras=(*grove.auras, aura("magic", 9, known=False)))

    def told(folder: str, who: Viewer, *records: Record) -> FallsShort | None:
        (tmp_path / folder).mkdir()
        # A player isn't told that a roll was made.
        rolled = check("Summer", failed=False) if who == PLAYER else None
        ann = replace(ANN, owner="ana", known=True, last_bound_check=rolled)
        path = saga_in(tmp_path / folder, SUMMER, *records, ann)
        with writer_on(path) as writer, SagaReader.open(path) as saga:
            return falls_short(saga, writer.catalog_for(saga), "ann", who)

    home = replace(HOME, known=True, place_id="grove")
    for at, place_ in enumerate((grove, hidden)):
        assert told(f"known-{at}", PLAYER, place_, home) is None
    for who in (SG, DESKTOP):
        assert told(f"sway-{who.id or 'host'}", who, hidden, home) is not None
    unplaced = told("none", PLAYER, home_without := replace(home, place_id=None))
    assert unplaced is not None and home_without.place_id is None
    for at, place_ in enumerate((GROVE, replace(hidden, known=False))):
        assert told(f"hidden-{at}", PLAYER, place_, home) == unplaced

    failed = replace(
        ANN,
        owner="ana",
        known=True,
        storyguide_id="sg",
        last_bound_check=check("Spring"),
    )
    path = saga_in(tmp_path, SUMMER, KEEP, HOME, failed)
    with writer_on(path, dice=Falls(2)) as writer:
        moved(writer, path, last_night(SUMMER))
    with SagaReader.open(path) as saga:
        views = [
            (seat_view(saga, who), diary_read(saga, who))
            for who in (PLAYER, SG, OTHER_SG)
        ]
    for (view, diary), sees in zip(views, (False, True, False), strict=True):
        shown = parse_remote_view(dict(serialize_seat_view(view)))
        (ann,) = shown.records_of(Character)
        assert len(ann.wounds) == 1
        assert (ann.last_bound_check is not None) == sees
        assert any("Stamina roll" in entry.words for entry in diary) == sees
