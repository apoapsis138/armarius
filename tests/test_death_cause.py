"""The death cause: a short line on Dead, written in the Diary with the
date; un-ticking Dead takes the entry out."""

from ars_magica_manager.commands import Act, Confirm, Finished, drive
from ars_magica_manager.forms.character import description_edits
from ars_magica_manager.health_edits import toggle_dead
from ars_magica_manager.models import Character, DiaryEntry, Saga, Wounds
from ars_magica_manager.rules import body


def _saga() -> tuple[Saga, Character]:
    grog = Character(id="g", name="Aelfric", type="grog")
    saga = Saga(id="s", name="S", characters=[grog])
    saga.current_year, saga.current_season = 1220, "Winter"
    return saga, grog


def _save(saga: Saga, grog: Character, **values: object) -> None:
    form = description_edits(saga, grog)["Wounds"]
    shown = {f.key: f.value for f in form.fields()}
    form.apply(shown | values)


def _deaths(grog: Character) -> list[str]:
    return [e.details for e in grog.diary if e.name == "Died"]


def test_ticking_dead_with_a_cause_writes_it_in_the_diary_with_the_date():
    saga, grog = _saga()
    _save(saga, grog, dead=True, death_cause="Died of the Ague")
    [entry] = [e for e in grog.diary if e.name == "Died"]
    assert (entry.year, entry.season, entry.details) == (
        1220,
        "Winter",
        "Died of the Ague",
    )
    assert grog.wounds.death_cause == "Died of the Ague"


def test_dead_with_no_cause_is_allowed():
    saga, grog = _saga()
    _save(saga, grog, dead=True, death_cause="")
    assert grog.wounds.dead
    assert _deaths(grog) == [""]


def test_unticking_dead_takes_the_entry_and_the_cause_out():
    saga, grog = _saga()
    _save(saga, grog, dead=True, death_cause="A fall")
    _save(saga, grog, dead=False)
    assert _deaths(grog) == []
    assert grog.wounds.death_cause == ""


def test_unticked_and_ticked_again_leaves_one_entry():
    saga, grog = _saga()
    _save(saga, grog, dead=True, death_cause="A fall")
    _save(saga, grog, dead=False)
    _save(saga, grog, dead=True, death_cause="A fever")
    assert _deaths(grog) == ["A fever"]


def test_a_changed_cause_while_dead_rewrites_its_entry():
    saga, grog = _saga()
    _save(saga, grog, dead=True, death_cause="A fall")
    _save(saga, grog, dead=True, death_cause="A fall from the tower")
    assert _deaths(grog) == ["A fall from the tower"]


def test_a_changed_cause_keeps_the_date_of_the_death():
    saga, grog = _saga()
    _save(saga, grog, dead=True, death_cause="A fall")
    saga.current_year, saga.current_season = 1222, "Spring"
    _save(saga, grog, dead=True, death_cause="A fall from the tower")
    [entry] = [e for e in grog.diary if e.name == "Died"]
    assert (entry.year, entry.season) == (1220, "Winter")


def test_a_hand_written_entry_named_died_stays():
    saga, grog = _saga()
    grog.diary.append(DiaryEntry(1210, "Summer", "Died", "Her brother, at sea"))
    _save(saga, grog, dead=True, death_cause="A fall")
    _save(saga, grog, dead=False)
    assert _deaths(grog) == ["Her brother, at sea"]


def test_the_cause_is_asked_only_while_dead_is_ticked():
    saga, grog = _saga()
    form = description_edits(saga, grog)["Wounds"]
    [cause] = [f for f in form.fields() if f.key == "death_cause"]
    assert cause.label == "Cause of death"
    assert cause.show_if is not None
    assert not cause.show_if({"dead": False})
    assert cause.show_if({"dead": True})


def test_unticking_dead_on_the_sheet_takes_the_entry_out_too():
    saga, grog = _saga()
    _save(saga, grog, dead=True, death_cause="A fall")
    act = toggle_dead(grog, when=None)
    assert isinstance(act, Act)
    act.apply()
    assert (grog.wounds.dead, grog.wounds.death_cause, _deaths(grog)) == (
        False,
        "",
        [],
    )


def test_marking_dead_on_the_sheet_writes_the_entry_with_the_date():
    saga, grog = _saga()
    step = toggle_dead(grog, when=(saga.current_year, saga.current_season))
    assert isinstance(step, Confirm)
    assert isinstance(drive(step, lambda _question: True), Finished)
    [entry] = [e for e in grog.diary if e.name == "Died"]
    assert (entry.year, entry.season, entry.details) == (1220, "Winter", "")


def test_a_death_with_no_saga_date_keeps_its_cause_and_writes_no_entry():
    grog = Character(id="g", name="Aelfric", type="grog")
    body.dies(grog, "A fall", None)
    assert (grog.wounds.dead, grog.wounds.death_cause, grog.diary) == (
        True,
        "A fall",
        [],
    )


def test_a_revived_character_loses_the_entry():
    _, grog = _saga()
    body.dies(grog, "An Incapacitating wound", (1220, "Winter"))
    body.revive(grog, crisis=2)
    assert (grog.wounds.dead, grog.wounds.crisis, _deaths(grog)) == (False, 2, [])


def test_a_second_death_keeps_the_first_cause():
    _, grog = _saga()
    body.dies(grog, "The Ague", (1220, "Winter"))
    body.dies(grog, "Killed outright", (1221, "Spring"))
    assert (grog.wounds.death_cause, _deaths(grog)) == ("The Ague", ["The Ague"])


def test_clearing_dead_takes_out_the_death_s_entry_not_an_older_blank_one():
    _, grog = _saga()
    grog.diary.append(DiaryEntry(1210, "Summer", "Died", ""))
    body.dies(grog, "", (1220, "Winter"))
    body.undies(grog)
    assert [(e.year, e.details) for e in grog.diary] == [(1210, "")]


def test_a_take_harm_roll_writes_the_death_only_when_kept():
    import random

    from ars_magica_manager import health
    from ars_magica_manager.commands import Form
    from ars_magica_manager.rules import harm

    saga, grog = _saga()
    step = health.take_harm_form(saga, grog, random.Random(1))
    assert isinstance(step, Form)
    values = {"kind": harm.INJURY, "bonus": 200, "coverage": "1"}
    step.apply(values)
    shown = step.apply(values)
    assert (grog.wounds.dead, _deaths(grog)) == (False, [])
    assert isinstance(shown, Confirm)
    shown.apply()
    assert (grog.wounds.dead, _deaths(grog)) == (True, ["Killed outright"])


def test_a_killing_blow_in_a_fight_writes_the_dated_entry():
    from ars_magica_manager.models import Combatant
    from ars_magica_manager.rules import fight

    saga, grog = _saga()
    fighter = fight.Fighter(saga, Combatant(grog.name, "character", grog.id))
    fighter.wound("dead")
    [entry] = [e for e in grog.diary if e.name == "Died"]
    assert (entry.year, entry.season, entry.details) == (
        1220,
        "Winter",
        "Killed outright",
    )


def test_an_older_save_with_no_death_cause_loads_blank():
    wounds = Wounds.from_dict({"dead": True})
    assert (wounds.dead, wounds.death_cause) == (True, "")


def test_a_player_cannot_set_another_s_death_or_its_cause():
    """The save guard keeps another's wounds and Diary as they were."""
    from dataclasses import asdict

    from ars_magica_manager import players
    from ars_magica_manager.models import Player

    saga, grog = _saga()
    before = {"characters": [asdict(grog)]}
    _save(saga, grog, dead=True, death_cause="A fall")
    ana = Player(id="ana", name="Ana", role=players.PLAYER)
    kept, refused = players.guard_changes(ana, before, {"characters": [asdict(grog)]})
    assert refused == ["characters[g]"]
    assert kept["characters"][0]["wounds"]["death_cause"] == ""
    assert kept["characters"][0]["diary"] == []
