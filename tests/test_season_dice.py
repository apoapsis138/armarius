"""Advance Season's dice: under Entered dice allowed, "Enter any dice this
season?", then one table of every roll the season will make, each row
"Roll for me" or "I'll roll it" with its growing boxes, and a further
table for the rolls those dice bring (a Crisis, a lab botch's Warping),
until none are left; the season is then played once with every face.
Plan Season's own "Stress die" box is gone. Ars Magica Definitive Edition
p. 7 (dice), p. 391 (aging), p. 228 (Twilight), p. 378 (vis study)."""

from __future__ import annotations

import dataclasses
import random
from collections.abc import Callable, Iterator
from typing import Any

import pytest

from ars_magica_manager import commands, entered_dice, mobile_covenants, seasons
from ars_magica_manager.entered_dice import ENTER, ROLL
from ars_magica_manager.forms import advance, season_dice
from ars_magica_manager.forms import church as church_forms
from ars_magica_manager.forms import season as season_forms
from ars_magica_manager.models import (
    Ability,
    ArtScore,
    Character,
    Characteristics,
    Covenant,
    CovenantStop,
    Laboratory,
    Neighbour,
    RouteStop,
    Saga,
    SeasonPlan,
    Spell,
    XpAllocation,
)
from ars_magica_manager.rules import activities as rules
from ars_magica_manager.rules import (
    apprentice_seasons,
    experiment,
    lab_seasons,
)
from ars_magica_manager.rules import dice as dice_rules
from ars_magica_manager.rules.xp import ability_xp, art_xp

#: The activities whose plan had its own Stress die box.
TYPED = (
    rules.VIS_STUDY,
    apprentice_seasons.SEARCH,
    experiment.INTEGRATE,
    "search_lacuna",
    church_forms.ORDINATION,
)
ALLOWED = entered_dice.ALLOWED
QUESTION = "Enter any dice this season?"
MARK = "(entered by the storyguide)"
FACE = 7


class _Sevens(random.Random):
    """A d10 that always shows 7."""

    def randrange(self, *_args: object, **_kwargs: object) -> int:  # type: ignore[override]
        return FACE


def _vis_saga(**rule_options: bool) -> Saga:
    """Terrena studies Creo from her own vis this Spring."""
    magus = Character(id="m", name="Terrena", type="magus", covenant_id="c")
    magus.arts = {"creo": ArtScore(xp=art_xp(10))}
    magus.raw_vis = {"creo": 3}
    saga = Saga(
        id="s",
        name="S",
        covenants=[Covenant(id="c", saga_id="s", name="Keep")],
        characters=[magus],
        rule_options=dict(rule_options),
        who_rolls=ALLOWED,
    )
    saga.season_plans = [
        SeasonPlan(
            "m",
            1220,
            "Spring",
            rules.VIS_STUDY,
            [XpAllocation("art:Creo")],
            vis_from="character",
        )
    ]
    return saga


def _aging_saga() -> Saga:
    """Tiberius, 60, rolls for aging this Winter: a die + 6 - 1 (Living
    Conditions); an 8 makes 13, a Crisis (DE p. 391)."""
    covenant = Covenant(id="c", saga_id="s", name="Keep", living_conditions_magi=1)
    magus = Character(id="m", name="Tiberius", type="magus", covenant_id="c")
    magus.background.year_born = 1160
    saga = Saga(
        id="s",
        name="S",
        covenants=[covenant],
        characters=[magus],
        who_rolls=ALLOWED,
    )
    saga.current_season = "Winter"
    return saga


Ask = Callable[[commands.Question], Any]


def _answering(
    table: Callable[[dict[str, Any], list[str]], dict[str, Any]],
    seen: list[commands.Question] | None = None,
) -> Ask:
    """Yes to the dice question and every other; each dice table answered
    by `table(defaults, row names)`; every other form as it comes."""

    def ask(question: commands.Question) -> Any:
        if seen is not None:
            seen.append(question)
        if isinstance(question, commands.Form):
            fields = question.fields()
            values = {f.key: f.value for f in fields if f.kind != "info"}
            if "set_all" in values or season_dice.APP_REST in values:
                rows = [str(f.value) for f in fields if f.key.startswith("_row_")]
                return table(values, rows)
            return values
        return True

    return ask


def _every(face: int = FACE) -> Callable[[dict[str, Any], list[str]], dict[str, Any]]:
    """I'll roll every one, each die (and each botch die) showing `face`."""

    def fill(values: dict[str, Any], _rows: list[str]) -> dict[str, Any]:
        faces = {k: face for k in values if k.startswith(("face_", "botch_"))}
        return {**values, "set_all": ENTER, **faces}

    return fill


def _questions(seen: list[commands.Question]) -> list[str]:
    return [q.question for q in seen if isinstance(q, commands.Confirm)]


def _tables(seen: list[commands.Question]) -> list[list[str]]:
    return [
        [str(f.value) for f in q.fields() if f.key.startswith("_row_")]
        for q in seen
        if isinstance(q, commands.Form)
        and {"set_all", season_dice.APP_REST} & {f.key for f in q.fields()}
    ]


def _flat(found: Any, at: str = "") -> Iterator[tuple[str, Any]]:
    if isinstance(found, dict):
        for key, value in found.items():
            yield from _flat(value, f"{at}.{key}")
    elif isinstance(found, list):
        for i, value in enumerate(found):
            yield from _flat(value, f"{at}[{i}]")
    else:
        yield at, found


def _kept(saga: Saga) -> dict[str, Any]:
    """What the saga keeps, but for the mark and the records' ids."""
    return {
        at: value.replace(f" {MARK}", "") if isinstance(value, str) else value
        for at, value in _flat(dataclasses.asdict(saga))
        if not at.endswith(".id")
    }


def _magus_diary(saga: Saga) -> str:
    return "\n".join(e.name + "\n" + e.details for e in saga.characters[0].diary)


# -- the question --


def test_the_question_is_asked_only_while_entered_dice_are_allowed():
    seen: list[commands.Question] = []
    commands.drive(advance.play_season(_vis_saga()), _answering(_every(), seen))
    assert QUESTION in _questions(seen)
    seen.clear()
    off = _vis_saga()
    off.who_rolls = entered_dice.APP_ROLLS
    commands.drive(advance.play_season(off), _answering(_every(), seen))
    assert QUESTION not in _questions(seen)
    assert off.current_season == "Summer"


def test_a_season_that_throws_no_dice_asks_nothing_of_them():
    saga = _vis_saga()
    saga.season_plans = []
    seen: list[commands.Question] = []
    commands.drive(advance.play_season(saga), _answering(_every(), seen))
    assert QUESTION not in _questions(seen)
    assert saga.current_season == "Summer"


def test_the_app_rolls_them_plays_the_season_as_before():
    saga = _vis_saga()

    def ask(question: commands.Question) -> Any:
        if isinstance(question, commands.Confirm) and question.question == QUESTION:
            return commands.Other(0)
        return _answering(_every())(question)

    commands.drive(advance.play_season(saga, rng=_Sevens), ask)
    assert saga.current_season == "Summer"
    assert saga.characters[0].arts["creo"].xp == art_xp(10) + FACE
    assert MARK not in _magus_diary(saga)


# -- the table --


def test_the_table_names_whose_roll_each_row_is_and_why():
    seen: list[commands.Question] = []
    commands.drive(advance.play_season(_vis_saga()), _answering(_every(), seen))
    assert _tables(seen) == [["Terrena's Study from vis: stress die"]]


def test_a_season_with_every_row_entered_equals_one_rolled_with_those_faces():
    seeded = _vis_saga()

    def app_rolls(question: commands.Question) -> Any:
        if isinstance(question, commands.Confirm) and question.question == QUESTION:
            return commands.Other(0)
        return _answering(_every())(question)

    commands.drive(advance.play_season(seeded, rng=_Sevens), app_rolls)
    entered = _vis_saga()
    commands.drive(advance.play_season(entered), _answering(_every()))
    assert _kept(entered) == _kept(seeded)
    assert entered.characters[0].arts["creo"].xp == art_xp(10) + FACE
    assert _magus_diary(entered).count(MARK) == 1


def test_set_all_roll_for_me_rolls_every_row():
    saga = _vis_saga()

    def roll_all(values: dict[str, Any], _rows: list[str]) -> dict[str, Any]:
        return {**values, "set_all": ROLL}

    commands.drive(advance.play_season(saga, rng=_Sevens), _answering(roll_all))
    assert saga.characters[0].arts["creo"].xp == art_xp(10) + FACE
    assert MARK not in _magus_diary(saga)


def test_row_by_row_each_row_says_roll_for_me_or_i_ll_roll_it():
    saga = _vis_saga()

    def row_by_row(values: dict[str, Any], _rows: list[str]) -> dict[str, Any]:
        assert values["set_all"] == "each" and values["dice_0"] == ROLL
        return {**values, "dice_0": ENTER, "face_0": 1, "again_0_1": 4}

    commands.drive(advance.play_season(saga), _answering(row_by_row))
    # A 1 rolls again and doubles: 4 x 2 = 8 (DE p. 7).
    assert saga.characters[0].arts["creo"].xp == art_xp(10) + 8
    assert MARK in _magus_diary(saga)


# -- further tables --


def test_a_crisis_after_an_entered_aging_roll_comes_as_a_further_table():
    saga = _aging_saga()
    seen: list[commands.Question] = []
    faces = iter([8, 3])

    def table(values: dict[str, Any], _rows: list[str]) -> dict[str, Any]:
        return _every(next(faces))(values, _rows)

    commands.drive(advance.play_season(saga), _answering(table, seen))
    assert _tables(seen) == [
        ["Tiberius's aging roll: stress die"],
        ["Tiberius's Crisis: simple die"],
    ]
    diary = _magus_diary(saga)
    assert "Aging Total 13" in diary and "(die 3)" in diary
    assert MARK in diary


def _lab_saga() -> Saga:
    """Tiberius experiments as he invents Bolt (risk +1): a simple die on
    the Lab Total, and a stress die on the Extraordinary Results chart
    whose botch is Warping for everyone in the lab (DE pp. 274-275)."""
    covenant = Covenant(id="c", saga_id="s", name="Keep")
    magus = Character(id="m", name="Tiberius", type="magus", covenant_id="c")
    magus.characteristics = Characteristics(intelligence=2)
    magus.abilities = [Ability("Magic Theory", xp=ability_xp(6))]
    magus.arts = {"creo": ArtScore(xp=art_xp(10)), "ignem": ArtScore(xp=art_xp(10))}
    magus.assigned_lab_id = "lab"
    lab = Laboratory(id="lab", covenant_id="c", name="Tower", owner_id="m")
    saga = Saga(
        id="s",
        name="S",
        covenants=[covenant],
        characters=[magus],
        laboratories=[lab],
        who_rolls=ALLOWED,
    )
    saga.spells = [Spell("bolt", "Bolt", "Creo", "Ignem", level=10)]
    seasons.plan_lab_work(
        saga,
        SeasonPlan(
            "m",
            1220,
            "Spring",
            lab_seasons.INVENT,
            lab_id="lab",
            spell_id="bolt",
            experimenting=True,
            risk=1,
        ),
    )
    return saga


def test_a_lab_botch_s_twilight_comes_as_a_further_table():
    saga = _lab_saga()
    seen: list[commands.Question] = []
    # The first table: the simple die and the chart's stress die, a 0
    # whose botch dice all show 0. The botch's Warping sets off Wizard's
    # Twilight, whose dice come next (DE p. 228).
    commands.drive(advance.play_season(saga), _answering(_every(0), seen))
    first, *more = _tables(seen)
    assert any("stress die" in row for row in first)
    assert more and any("Wizard's Twilight" in row for row in more[0])
    assert saga.characters[0].aging.warping_points > 0
    assert MARK in _magus_diary(saga)


def test_the_tables_ask_for_a_held_disaster_s_dice_as_the_season_plays_them():
    """A Disaster's wounds wait with a held Twilight, answered once the
    plans are applied and before the season's Recovery
    (seasons.start_season). Choosing Resist brings a recovery roll."""
    saga = _lab_saga()
    saga.laboratories[0].characteristics.safety = -5  # botch dice enough
    seen: list[commands.Question] = []
    commands.drive(advance.play_season(saga), _answering(_every(0), seen))
    rows = [row for table in _tables(seen) for row in table]
    assert any("Wizard's Twilight" in row for row in rows)
    assert any("Tiberius's recovery" in row for row in rows)


def test_canceling_held_twilight_dice_leaves_the_season_unplayed():
    saga = _lab_saga()
    saga.laboratories[0].characteristics.safety = -5
    saga.characters.append(
        Character(
            id="n",
            name="N",
            type="grog",
            covenant_id="c",
            abilities=[Ability("Awareness", xp=5)],
        )
    )
    before = dataclasses.asdict(saga)
    backups = []
    answer = _answering(_every(0))

    def ask(question: commands.Question) -> Any:
        if isinstance(question, commands.Form) and any(
            f.key.startswith("_row_") and "Wizard's Twilight" in f.value
            for f in question.fields()
        ):
            return commands.CANCELLED
        return answer(question)

    assert (
        commands.drive(advance.play_season(saga, backups.append), ask)
        == commands.CANCELLED
    )
    assert dataclasses.asdict(saga) == before
    assert not backups


def test_entered_dice_keeps_a_mobile_covenants_move_out_of_the_backup():
    saga = _lab_saga()
    covenant = saga.covenants[0]
    covenant.stops = [CovenantStop(1220, "Spring", "isle")]
    covenant.route = [RouteStop("isle"), RouteStop("cove")]
    saga.neighbours = [
        Neighbour(id=place, name=place, kind="place") for place in ("isle", "cove")
    ]
    backups = []
    answer = _answering(_every(5))

    def ask(question: commands.Question) -> Any:
        values = answer(question)
        if isinstance(values, dict) and "what_0" in values:
            values["what_0"] = mobile_covenants.MOVE_ON
        return values

    def backup(before: Saga) -> None:
        backups.append(before.covenants[0].stops[-1].place_id)

    played = commands.drive(advance.play_season(saga, backup), ask)
    assert isinstance(played, commands.Finished)
    assert isinstance(played.end, advance.Played)
    assert backups == ["isle"]
    assert saga.covenants[0] is covenant
    assert covenant.stops[-1] == CovenantStop(1220, "Summer", "cove")


def test_a_recovery_roll_names_whose_it_is_and_its_diary_line_is_marked():
    saga = _vis_saga()
    saga.season_plans = []
    saga.characters[0].wounds.heavy = 1
    seen: list[commands.Question] = []
    commands.drive(advance.play_season(saga), _answering(_every(), seen))
    assert any("Terrena's recovery" in row for row in _tables(seen)[0])
    recovery = next(
        e for e in saga.characters[0].diary if e.name.startswith("Recovery")
    )
    assert MARK in recovery.details


def test_a_box_hidden_by_roll_for_me_doesn_t_hold_up_continue():
    row = season_dice.Row(("Terrena's Study from vis", 0), dice_rules.STRESS)
    form = season_dice.table([row], season_dice.Faces(random.Random(1)), lambda: None)
    assert form.validate is not None
    entering = {"set_all": "each", "dice_0": ENTER, "face_0": 12}
    assert form.validate(entering) is not None
    assert form.validate({**entering, "dice_0": ROLL}) is None


def test_a_roll_of_botch_dice_alone_asks_for_every_one_in_its_row():
    """An unsafe laboratory's botch roll throws its botch dice with no
    stress die before them (DE p. 288): one row, a box for each."""
    row = season_dice.Row(
        ("Tiberius's Invent a spell", 1), "botch die 1 of 3", 3, alone=True
    )
    faces = season_dice.Faces(random.Random(1))
    form = season_dice.table([row], faces, lambda: None)
    boxes = [f.key for f in form.fields() if f.kind == "optint"]
    assert len(boxes) == 3
    form.apply({"set_all": ENTER, **dict(zip(boxes, (0, 4, 0), strict=True))})
    assert faces.faces[row.key] == [0, 4, 0]


def test_a_season_label_leaves_a_form_s_own_roll_named_as_it_was():
    """A form's entered dice (a galdor's Warping, outside a season) keep the
    form's own name for their roll: only a season's source is renamed."""
    from ars_magica_manager.seasons import chance

    class Asking(random.Random):
        def __init__(self) -> None:
            super().__init__()
            self.told: list[str] = []

        def rolling(self, label: str) -> None:
            self.told.append(label)

    form = Asking()
    with chance.rolling(form, "Bero's Warping"):
        pass
    assert form.told == []


def test_a_fair_s_roll_in_the_world_s_turn_names_its_fair():
    from support import everything_saga

    from ars_magica_manager import world_turns

    saga = everything_saga()
    saga.current_season = "Winter"
    dice = season_dice.SeasonDice(season_dice.Faces(random.Random(1)), trial=2)
    world_turns.season_proposals(saga, dice)
    assert any(row.label == "Soest fair: Keep" for row in dice.needed)


def test_a_die_whose_kind_hangs_on_an_unknown_die_waits_for_a_further_table():
    """The low and the high play throw a second die under the same roll,
    but not the same kind of die: it can't be asked for yet."""

    def trial(dice: random.Random) -> None:
        assert isinstance(dice, season_dice.SeasonDice)
        dice.rolling("Terrena's roll")
        dice.throwing(dice_rules.Throw(dice_rules.STRESS))
        first = dice.randrange(10)
        second = dice_rules.STRESS if first == 9 else dice_rules.SIMPLE
        dice.throwing(dice_rules.Throw(second))
        dice.randrange(10)

    rows = season_dice.needed(season_dice.Faces(random.Random(1)), trial)
    assert [row.why for row in rows] == ["Terrena's roll: stress die"]


def test_a_die_typed_but_never_thrown_in_the_real_play_is_told():
    """The real play threw fewer dice under a roll than the copy did: a
    later die would have taken another's faces, so the play says so."""
    faces = season_dice.Faces(random.Random(1))
    first = season_dice.Row(("Terrena's roll", 0), dice_rules.SIMPLE)
    second = season_dice.Row(("Terrena's roll", 1), dice_rules.SIMPLE)
    faces.give(first, [4])
    faces.give(second, [5])
    dice = season_dice.SeasonDice(faces)
    dice.rolling("Terrena's roll")
    dice.throwing(dice_rules.Throw(dice_rules.SIMPLE))
    assert dice.randrange(10) == 4
    assert dice.astray() == ["Terrena's roll"]


def test_a_die_the_copy_never_threw_is_told_too():
    faces = season_dice.Faces(random.Random(1))
    faces.give(season_dice.Row(("Terrena's roll", 0), dice_rules.SIMPLE), [4])
    dice = season_dice.SeasonDice(faces)
    dice.rolling("Terrena's roll")
    for _ in range(2):
        dice.throwing(dice_rules.Throw(dice_rules.SIMPLE))
        dice.randrange(10)
    assert dice.astray() == ["Terrena's roll"]


def test_a_season_whose_dice_went_astray_says_so_when_played(
    monkeypatch: pytest.MonkeyPatch,
):
    """A choice made between the copy's play and the real one (an
    experiment's results, the world's review) changed which dice were
    thrown: the season says which rolls to check."""
    saga = _vis_saga()
    resolve = seasons.resolve

    def resolved(on: Saga, rng: random.Random | None = None) -> list[Any]:
        # The real play (on the saga itself) skips the study the copy rolled.
        return [] if on is saga and rng is not None else resolve(on, rng)

    monkeypatch.setattr(seasons, "resolve", resolved)
    finished = commands.drive(advance.play_season(saga), _answering(_every()))
    played = getattr(finished, "end", None)
    assert isinstance(played, advance.Played)
    assert "Study from vis" in played.message
    assert "check" in played.message


def test_a_season_with_no_rolls_left_is_played_on_one_copy_not_two():
    played: list[random.Random] = []
    faces = season_dice.Faces(random.Random(1))
    assert season_dice.needed(faces, played.append) == []
    assert len(played) == 1


# -- Every die entered --

APP_MARK = "(rolled by the app)"


def _entered_by_hand(
    face: int = FACE,
) -> Callable[[dict[str, Any], list[str]], dict[str, Any]]:
    """Under Every die entered: each die (and botch die) shows `face`."""

    def fill(values: dict[str, Any], _rows: list[str]) -> dict[str, Any]:
        faces = {k: face for k in values if k.startswith(("face_", "botch_"))}
        return {**values, **faces}

    return fill


def _app_rest(values: dict[str, Any], _rows: list[str]) -> dict[str, Any]:
    return {**values, season_dice.APP_REST: True}


_RANDRANGE = random.Random.randrange


def _no_d10(rng: random.Random, start: int, *rest: Any) -> int:
    """randrange, but a d10 (randrange(10)) is refused: the app drew a die.
    Other draws (the seed of the season's other chances) go on."""
    if (start, *rest) == (10,):
        raise AssertionError("the app drew a die")
    return _RANDRANGE(rng, start, *rest)


def test_under_every_die_entered_the_question_is_skipped_and_each_row_fixed(
    monkeypatch: pytest.MonkeyPatch,
):
    # Every die is entered, so the season's source never draws one.
    monkeypatch.setattr(random.Random, "randrange", _no_d10)
    saga = _vis_saga()
    saga.who_rolls = entered_dice.EVERY_DIE
    seen: list[commands.Question] = []
    commands.drive(advance.play_season(saga), _answering(_entered_by_hand(), seen))
    assert QUESTION not in _questions(seen)
    [table] = [q for q in seen if isinstance(q, commands.Form) and _tables([q])]
    keys = {f.key for f in table.fields()}
    assert "set_all" not in keys and "dice_0" not in keys
    assert saga.characters[0].arts["creo"].xp == art_xp(10) + FACE
    assert MARK in _magus_diary(saga)


def test_let_the_app_roll_the_rest_hands_the_season_s_dice_to_the_app():
    saga = _aging_saga()
    saga.who_rolls = entered_dice.EVERY_DIE
    seen: list[commands.Question] = []
    commands.drive(advance.play_season(saga, rng=_Sevens), _answering(_app_rest, seen))
    assert len(_tables(seen)) == 1
    diary = _magus_diary(saga)
    assert APP_MARK in diary and MARK not in diary


def test_the_rest_handed_to_the_app_is_marked_apart_from_the_dice_entered():
    """An entered 8 brings a Crisis (DE p. 391); its die left to the app,
    the aging line's dice carry both marks."""
    saga = _aging_saga()
    saga.who_rolls = entered_dice.EVERY_DIE
    tables = iter([_entered_by_hand(8), _app_rest])

    def table(values: dict[str, Any], rows: list[str]) -> dict[str, Any]:
        return next(tables)(values, rows)

    commands.drive(advance.play_season(saga, rng=_Sevens), _answering(table))
    diary = _magus_diary(saga)
    assert "Aging Total 13" in diary
    dice_line = next(line for line in diary.splitlines() if "Simple die 7" in line)
    assert dice_line.endswith(f"{MARK} {APP_MARK}")


def test_let_the_app_roll_the_rest_keeps_the_faces_typed_on_its_table():
    """The 8 typed beside the tick stays (an Aging Total of 13, a Crisis:
    DE p. 391); only the Crisis die it brings goes to the app."""
    saga = _aging_saga()
    saga.who_rolls = entered_dice.EVERY_DIE
    seen: list[commands.Question] = []

    def table(values: dict[str, Any], rows: list[str]) -> dict[str, Any]:
        return _app_rest(_entered_by_hand(8)(values, rows), rows)

    commands.drive(advance.play_season(saga, rng=_Sevens), _answering(table, seen))
    assert len(_tables(seen)) == 1
    diary = _magus_diary(saga)
    assert "Aging Total 13" in diary
    dice_line = next(line for line in diary.splitlines() if "Simple die 7" in line)
    assert dice_line.endswith(f"{MARK} {APP_MARK}")


def _every_table() -> commands.Form:
    saga = _aging_saga()
    saga.who_rolls = entered_dice.EVERY_DIE
    seen: list[commands.Question] = []

    def stop(values: dict[str, Any], _rows: list[str]) -> Any:
        return commands.CANCELLED

    commands.drive(advance.play_season(saga, rng=_Sevens), _answering(stop, seen))
    [table] = [q for q in seen if isinstance(q, commands.Form) and _tables([q])]
    return table


def test_every_die_s_boxes_stay_while_the_rest_goes_to_the_app():
    table = _every_table()
    face = next(f for f in table.fields() if f.key == "face_0")
    assert face.show_if is None or face.show_if({season_dice.APP_REST: True})
    assert table.validate is not None
    # Unticked, every face shown is needed; ticked, an empty one is the app's.
    assert table.validate({"face_0": None}) is not None
    assert table.validate({"face_0": None, season_dice.APP_REST: True}) is None
    assert table.validate({"face_0": 4}) is None


# -- Plan Season's die box is gone --


def test_plan_season_has_no_stress_die_box():
    magus = Character(id="m", name="Terrena", type="magus")
    saga = Saga(id="s", name="S", characters=[magus])
    for activity in TYPED:
        plan = SeasonPlan(
            character_id="m", year=1220, season="Spring", activity=activity
        )
        keys = [f.key for f in season_forms.season_plan_fields(saga, magus, plan)]
        assert "die" not in keys


def test_a_saved_plan_s_typed_die_is_dropped_on_load():
    for activity in TYPED:
        data = {"character_id": "m", "year": 1220, "season": "Spring"}
        plan = SeasonPlan.from_dict({**data, "activity": activity, "die": 7})
        assert not hasattr(plan, "die")
    lab = SeasonPlan.from_dict(
        {
            "character_id": "m",
            "year": 1220,
            "season": "Spring",
            "activity": "x",
            "die": 7,
            "horoscope": 3,
            "horoscope_die": 8,
        }
    )
    # Lab Planning's Die and Horoscope die went too.
    assert not hasattr(lab, "die")
    assert (lab.horoscope_die, lab.horoscope) == (None, 3)


def _ordination_saga() -> Saga:
    """Leandro, a Doorkeeper, sits the Lector's examination this Spring:
    Intelligence + Church Lore + a stress die (The Church p. 34)."""
    clerk = Character(id="c", name="Leandro", type="companion")
    clerk.characteristics = Characteristics(intelligence=1)
    clerk.abilities = [Ability("Organization Lore: Church", xp=ability_xp(2))]
    clerk.church.grade = "Doorkeeper"
    saga = Saga(id="s", name="S", characters=[clerk], who_rolls=ALLOWED)
    saga.season_plans = [
        SeasonPlan(
            "c",
            1220,
            "Spring",
            church_forms.ORDINATION,
            [XpAllocation("ability:Organization Lore: Church")],
            title="Lector",
        )
    ]
    return saga


def test_the_ordination_plan_has_no_die_box_of_its_own():
    saga = _ordination_saga()
    clerk, plan = saga.characters[0], saga.season_plans[0]
    keys = [f.key for f in season_forms.season_plan_fields(saga, clerk, plan)]
    assert "ordination_grade" in keys and "ordination_die" not in keys
    [(_, read)] = church_forms.READS
    assert "die" not in read({"ordination_grade": "Lector"})


def test_the_examination_s_die_is_asked_in_advance_season_s_table():
    saga = _ordination_saga()
    seen: list[commands.Question] = []
    commands.drive(advance.play_season(saga), _answering(_every(), seen))
    assert _tables(seen) == [["Leandro's Ordination: stress die"]]
    [examined] = saga.characters[0].church.ordinations
    assert examined.die == FACE
    assert MARK in _magus_diary(saga)


def test_the_twilight_choice_precedes_its_dice_and_willing_entry_skips_resistance():
    """The magus may choose not to resist before dice are entered (DE p. 228)."""
    from ars_magica_manager import warping_response

    saga = _lab_saga()
    saga.laboratories[0].characteristics.safety = -5
    rows: list[str] = []
    choosing = False

    def enter(question: commands.Question) -> Any:
        nonlocal choosing
        if isinstance(question, commands.Form):
            values = {f.key: f.value for f in question.fields() if f.kind != "info"}
            if "answer_0" in values:
                choosing = True
                return values | {"answer_0": warping_response.ENTER}
            if {"set_all", season_dice.APP_REST} & values.keys():
                for field in question.fields():
                    if field.key.startswith("_row_"):
                        row = str(field.value)
                        if "Wizard's Twilight" in row:
                            assert choosing
                            rows.append(row)
                        assert "Tiberius's recovery" not in row
                return _every(5 if choosing else 0)(values, [])
        return _answering(_every(0))(question)

    commands.drive(advance.play_season(saga), enter)
    assert choosing and rows
    assert "simple die" in rows[0]
    assert all(
        "weren't used" not in entry.details for entry in saga.characters[0].diary
    )


def test_held_twilight_with_no_prior_dice_asks_before_entering_dice():
    """When no dice precede a held Warping response, Enter any dice? is still
    asked before showing a table (DE p. 228)."""

    def no_prior(_dice: random.Random) -> None:
        return None

    def twilight_trial(dice: random.Random) -> None:
        dice_rules.rolling(dice, "Tiberius's Wizard's Twilight")
        dice_rules.simple_die(dice)

    def run(enter_dice: bool) -> list[commands.Question]:
        seen: list[commands.Question] = []

        def then(factory: Callable[[], random.Random]) -> Any:
            dice = factory()
            assert isinstance(dice, season_dice.SeasonDice)
            return dice.continue_with(twilight_trial, lambda: "done")

        def ask(question: commands.Question) -> Any:
            seen.append(question)
            if isinstance(question, commands.Confirm):
                return True if enter_dice else commands.Other(0)
            if isinstance(question, commands.Form):
                values = {f.key: f.value for f in question.fields() if f.kind != "info"}
                return _every(5)(values, [])
            return True

        step = season_dice.ask(no_prior, then, _Sevens)
        assert commands.drive(step, ask) == commands.Finished("done")
        return seen

    skipped = run(enter_dice=False)
    assert _questions(skipped) == [QUESTION]
    assert _tables(skipped) == []

    entered = run(enter_dice=True)
    assert _questions(entered) == [QUESTION]
    tables = [q for q in entered if isinstance(q, commands.Form)]
    assert len(tables) == 1
    assert tables[0].title == "The Season's Dice"
