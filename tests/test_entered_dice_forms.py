"""The guard over every form on the one wrapper (table_rolls.rolled), and
Advance Season's dice table (season_dice): with
I'll roll it, a roll stopped at its first box leaves the saga as it was;
faces entered play exactly as the same faces rolled; and the result names
who entered them once. Ars Magica Definitive Edition p. 7, Die Rolls."""

from __future__ import annotations

import dataclasses
import random
from collections.abc import Callable, Iterator
from typing import Any

import pytest

from ars_magica_manager import season_dice, sieges, table_rolls
from ars_magica_manager.commands import (
    CANCELLED,
    Act,
    Command,
    Confirm,
    Finished,
    Form,
    Other,
    Question,
    drive,
)
from ars_magica_manager.entered_dice import ENTER, ROLL
from ars_magica_manager.forms import advance, cast_ritual, cast_spell
from ars_magica_manager.forms import agents as agent_forms
from ars_magica_manager.models import (
    Ability,
    Agent,
    ArtScore,
    Character,
    Characteristics,
    Covenant,
    KnownSpell,
    Laboratory,
    Saga,
    SeasonPlan,
    Siege,
    Spell,
    SpellEffect,
    XpAllocation,
)
from ars_magica_manager.rules import options, spell_effects
from ars_magica_manager.rules import siege as siege_rules
from ars_magica_manager.rules.activities import VIS_STUDY
from ars_magica_manager.rules.xp import ability_xp, art_xp

ALLOWED = {options.ENTERED_DICE_ALLOWED: True}
FACE = 7
MARK = "(entered by the storyguide)"
#: A siege event's dice line, kept in its record only when entered.
SIEGE_DICE = f"Stress die {FACE}; Stress die {FACE}"


class _Sevens(random.Random):
    """A d10 that always shows 7."""

    def randrange(self, *_args: object, **_kwargs: object) -> int:  # type: ignore[override]
        return FACE


def _magus_saga() -> Saga:
    magus = Character(
        id="m",
        name="Terrena",
        type="magus",
        covenant_id="c",
        assigned_lab_id="lab",
        characteristics=Characteristics(stamina=2),
        arts={
            "creo": ArtScore(xp=art_xp(10)),
            "terram": ArtScore(xp=art_xp(4)),
            "ignem": ArtScore(xp=art_xp(8)),
        },
        abilities=[Ability("Penetration", xp=ability_xp(2))],
        spells_known=[KnownSpell("wall"), KnownSpell("bolt")],
        raw_vis={"terram": 10, "creo": 10},
    )
    grog = Character(id="g", name="Bertrand", type="grog")
    return Saga(
        id="s",
        name="S",
        covenants=[Covenant(id="c", saga_id="s", name="Keep", aura=3)],
        characters=[magus, grog],
        laboratories=[
            Laboratory(id="lab", name="Tower", owner_id="m", covenant_id="c")
        ],
        spells=[
            Spell("wall", "The Stone Wall", "Creo", "Terram", level=30, ritual=True),
            Spell(
                "bolt",
                "Pilum of Fire",
                "Creo",
                "Ignem",
                level=20,
                effects=[SpellEffect(spell_effects.DAMAGE, amount=15)],
            ),
        ],
        rule_options=dict(ALLOWED),
    )


def _lord_saga() -> Saga:
    lord = Character(id="lord", name="Lord Robert", type="companion")
    lord.characteristics.presence = 2
    lord.characteristics.communication = 1
    lord.abilities = [Ability("Leadership", xp=ability_xp(3))]
    lord.agents = [
        Agent("Sir Konrad", resistance=0, impressed=True, bond_trait="Owes", bond=2),
        Agent("Magister Hartwig", status="minor_virtue"),
    ]
    return Saga(id="s", name="S", characters=[lord], rule_options=dict(ALLOWED))


def _cast_spell(saga: Saga) -> tuple[Command, dict[str, Any]]:
    magus = saga.characters[0]
    values = {f.key: f.value for f in cast_spell.fields(saga, magus)}
    return cast_spell.cast_form(saga, magus), values


def _cast_ritual(saga: Saga) -> tuple[Command, dict[str, Any]]:
    magus = saga.characters[0]
    values = {f.key: f.value for f in cast_ritual.fields(saga, magus)}
    return cast_ritual.cast_form(saga, magus), values


def _impress(saga: Saga) -> tuple[Command, dict[str, Any]]:
    return agent_forms.impress(saga, saga.characters[0], 1), {}


def _set_task(saga: Saga) -> tuple[Command, dict[str, Any]]:
    values = {"ability": "Leadership", "task": "common", "risk": "death"}
    return agent_forms.set_task(saga, saga.characters[0], 0), values


def _resolve(saga: Saga) -> tuple[Command, dict[str, Any]]:
    values = {"total": 5, "band": "easy", "ease": 6, "risk": "death"}
    return agent_forms.resolve(saga, saga.characters[0], 0), values


def _siege_saga() -> Saga:
    castle = Siege("S", miners=1, sapper=10, counter_sapper=0)
    return Saga(id="s", name="S", sieges=[castle], rule_options=dict(ALLOWED))


def _siege(saga: Saga) -> tuple[Command, dict[str, Any]]:
    values = {"event": siege_rules.UNDERMINE, "wall": "0"}
    return sieges.next_event(saga, saga.sieges[0]), values


def _vis_study_saga() -> Saga:
    """Terrena studies Creo from her own vis this Spring: a stress die."""
    saga = _magus_saga()
    saga.season_plans = [
        SeasonPlan(
            "m",
            1220,
            "Spring",
            VIS_STUDY,
            [XpAllocation("art:Creo")],
            vis_from="character",
        )
    ]
    return saga


def _advance(saga: Saga) -> tuple[Command, dict[str, Any]]:
    # The season's own source, so the rolled play is the patched one.
    return advance.advance_season(saga, rng=lambda: table_rolls.plain_source()), {}


FORMS: dict[str, tuple[Callable[[], Saga], Callable[[Saga], Any]]] = {
    "cast a spell": (_magus_saga, _cast_spell),
    "cast a ritual": (_magus_saga, _cast_ritual),
    "impress": (_lord_saga, _impress),
    "set a task": (_lord_saga, _set_task),
    "resolve the task": (_lord_saga, _resolve),
    "next siege event": (_siege_saga, _siege),
    "advance season": (_vis_study_saga, _advance),
}


def _form(command: Command) -> Form | Confirm:
    assert isinstance(command, (Form, Confirm)), command
    return command


def _entering(values: dict[str, Any], stop: bool = False) -> Callable[[Question], Any]:
    """Chooses I'll roll it, then types 7 in every box (or stops at the
    first); Advance Season's question is answered Enter dice, and its
    table I'll roll every one."""

    def ask(question: Question) -> Any:
        if isinstance(question, Confirm):
            return True
        assert isinstance(question, Form)
        fields = question.fields()
        keys = [f.key for f in fields]
        if "face" in keys:
            return CANCELLED if stop else dict.fromkeys(keys, FACE)
        if season_dice.SET_ALL in keys:
            if stop:
                return CANCELLED
            shown = {f.key: f.value for f in fields if f.kind != "info"}
            faces = {k: FACE for k in keys if k.startswith(("face_", "botch_"))}
            return {**shown, season_dice.SET_ALL: ENTER, **faces}
        return {**values, "dice": ENTER}

    return ask


def _rolling(values: dict[str, Any]) -> Callable[[Question], Any]:
    """Roll for me; Advance Season's question answered The app rolls them."""

    def ask(question: Question) -> Any:
        if isinstance(question, Confirm):
            return Other(0) if question.question == season_dice.QUESTION else True
        return {**values, "dice": ROLL}

    return ask


@pytest.mark.parametrize("name", FORMS)
def test_a_roll_stopped_at_its_first_box_leaves_the_saga_as_it_was(name: str) -> None:
    make, opened = FORMS[name]
    saga = make()
    before = dataclasses.asdict(saga)
    command, values = opened(saga)
    drive(_form(command), _entering(values, stop=True))
    assert dataclasses.asdict(saga) == before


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
    """What the saga keeps, but for the mark (in a Diary entry, or a dice
    line only entered dice add to a siege's record) and the records' ids,
    which are new for each saga made."""
    return {
        at: value.replace(f" {MARK}", "") if isinstance(value, str) else value
        for at, value in _flat(dataclasses.asdict(saga))
        if not at.endswith(".id") and value != f"{SIEGE_DICE} {MARK}"
    }


@pytest.mark.parametrize("name", FORMS)
def test_faces_entered_play_as_the_same_faces_rolled(
    name: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    make, opened = FORMS[name]
    monkeypatch.setattr(table_rolls, "plain_source", _Sevens)
    seeded = make()
    command, values = opened(seeded)
    form = _form(command)
    drive(form, _rolling(values))
    entered = make()
    command, values = opened(entered)
    outcome = drive(_form(command), _entering(values))
    assert _kept(entered) == _kept(seeded)
    assert isinstance(outcome, Finished)
    if isinstance(outcome.end, advance.Played):
        # A season's results are its records: the mark is in the Diary.
        said = " ".join(str(v) for _, v in _flat(dataclasses.asdict(entered)))
    else:
        assert isinstance(outcome.end, list)
        said = " ".join(outcome.end)
    assert said.count(MARK) == 1


@pytest.mark.parametrize("opened", [_cast_spell, _cast_ritual])
def test_a_caster_gone_while_the_dice_are_entered_casts_nothing(
    opened: Callable[[Saga], Any],
) -> None:
    saga = _magus_saga()
    magus = saga.characters[0]
    command, values = opened(saga)

    def ask(question: Question) -> Any:
        assert isinstance(question, Form)
        if "face" in {f.key for f in question.fields()}:
            if magus in saga.characters:
                saga.characters.remove(magus)
            return {"face": FACE}
        return {**values, "dice": ENTER}

    outcome = drive(_form(command), ask)
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    assert "gone" in " ".join(outcome.end)
    assert magus.diary == [] and magus.raw_vis == {"terram": 10, "creo": 10}


def test_a_form_with_no_fields_is_an_act_when_the_app_rolls() -> None:
    saga = _lord_saga()
    saga.rule_options = {}
    assert isinstance(_impress(saga)[0], Act)
