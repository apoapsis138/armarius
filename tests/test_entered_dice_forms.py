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

from ars_magica_manager import chronicle, sieges, table_rolls, table_rules, viewing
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
from ars_magica_manager.forms import (
    advance,
    cast_ritual,
    cast_spell,
    certamen_duel,
    craft_magic,
    galdor,
    goetic,
    hedge_cast,
    lacuna,
    season_dice,
)
from ars_magica_manager.forms import agents as agent_forms
from ars_magica_manager.models import (
    Ability,
    Agent,
    ArtScore,
    BoundBeing,
    Casting,
    Character,
    Characteristics,
    Covenant,
    KnownSpell,
    Laboratory,
    Player,
    Saga,
    SeasonPlan,
    Session,
    Siege,
    Spell,
    SpellEffect,
    VirtueFlawInstance,
    XpAllocation,
)
from ars_magica_manager.rules import galdor as galdor_rules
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


def _witch_saga() -> Saga:
    """A folk witch who heals (Hedge Magic RE), and a galdraman (Land of
    Fire & Ice pp. 46-50) with a deal struck, so all three songs roll."""
    witch = Character(id="w", name="Grete", type="companion")
    witch.traditions = ["trad_folk_witches"]
    witch.virtues_flaws = [VirtueFlawInstance("vf_the_gift")]
    witch.characteristics = Characteristics(stamina=2)
    witch.abilities = [Ability("Healing", xp=ability_xp(4))]
    singer = Character(id="e", name="Einar", type="companion")
    singer.traditions = [galdor_rules.TRADITION_ID]
    singer.characteristics = Characteristics(communication=2, stamina=2)
    singer.virtues_flaws = [
        VirtueFlawInstance(vf)
        for vf in ("vf_the_gift", galdor_rules.CONJURING, galdor_rules.ENCHANTMENT)
    ]
    singer.abilities = [
        Ability("Music", xp=ability_xp(8)),
        Ability("Galdor Wisdom", xp=ability_xp(8)),
        Ability("Craft: Weaving", xp=ability_xp(5)),
        Ability("Bargain", xp=ability_xp(3)),
        Ability("Ol-galdor", xp=art_xp(6), xp_table="art"),
    ]
    singer.bound_beings = [
        BoundBeing("The Ol lord", galdor_rules.TRADITION_ID, galdor_rules.DEAL)
    ]
    return Saga(
        id="s",
        name="S",
        books_in_play=["LFI"],
        characters=[witch, singer],
        rule_options=dict(ALLOWED),
    )


def _hedge_cast(saga: Saga) -> tuple[Command, dict[str, Any]]:
    witch = saga.characters[0]
    values = {f.key: f.value for f in hedge_cast.fields(saga, witch)}
    return hedge_cast.cast_form(saga, witch), {**values, "level": 5}


SONG = {"song": "Ol-galdor", "level": 10, "aura": 2, "aura_realm": "Magic"}


def _conjure(saga: Saga) -> tuple[Command, dict[str, Any]]:
    singer = saga.characters[1]
    values = {f.key: f.value for f in galdor.conjure_fields(saga, singer)}
    return galdor.conjure_form(saga, singer), {**values, **SONG}


def _conjure_held(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """A song held three hours: a die for the song, then one an hour."""
    command, values = _conjure(saga)
    return command, {**values, "duration": "Concentration", "hours": 3}


def _bargain(saga: Saga) -> tuple[Command, dict[str, Any]]:
    singer = saga.characters[1]
    values = {f.key: f.value for f in galdor.bargain_fields(singer)}
    terms = {"lord": "L", "service": "S", "how": galdor.ROLLS, "level": 20}
    return galdor.bargain_form(saga, singer), {**values, **terms}


def _bind(saga: Saga) -> tuple[Command, dict[str, Any]]:
    singer = saga.characters[1]
    values = {f.key: f.value for f in galdor.bind_fields(saga, singer)}
    return galdor.bind_form(saga, singer), {**values, **SONG, "name": "Blue Cloak"}


def _duel_saga() -> Saga:
    def magus(cid: str, name: str, re: int, te: int) -> Character:
        m = Character(id=cid, name=name, type="magus")
        m.characteristics = Characteristics(presence=1, perception=1, stamina=1)
        m.arts = {"rego": ArtScore(xp=art_xp(re)), "terram": ArtScore(xp=art_xp(te))}
        m.raw_vis = {"rego": 4}
        return m

    magi = [magus("m", "Moratamis", 8, 0), magus("c", "Carolus", 7, 6)]
    return Saga(id="s", name="S", characters=magi, rule_options=dict(ALLOWED))


def _certamen(saga: Saga) -> tuple[Command, dict[str, Any]]:
    mora = saga.characters[0]
    values = {f.key: f.value for f in certamen_duel.fields(saga, mora)}
    duel = {"technique": "Rego", "form": "Terram", "attack_vis": 1}
    return certamen_duel.duel_form(saga, mora), {**values, **duel}


def _craft(saga: Saga) -> tuple[Command, dict[str, Any]]:
    values = {f.key: f.value for f in craft_magic.craft_fields()}
    return craft_magic.craft_form(saga, saga.characters[0]), values


def _lacuna(saga: Saga) -> tuple[Command, dict[str, Any]]:
    magus = saga.characters[0]
    values = {f.key: f.value for f in lacuna.lacuna_fields(saga, magus)}
    return lacuna.lacuna_form(saga, magus), values


def _goetic_saga() -> Saga:
    sorcerer = Character(
        id="g",
        name="Nicolai",
        type="companion",
        characteristics=Characteristics(presence=1, intelligence=3),
        abilities=[
            Ability("Summoning", xp=55, xp_table="art"),
            Ability("Infernal Lore", xp=30),
        ],
    )
    return Saga(id="s", name="S", characters=[sorcerer], rule_options=dict(ALLOWED))


def _goetic(saga: Saga) -> tuple[Command, dict[str, Any]]:
    sorcerer = saga.characters[0]
    values = {f.key: f.value for f in goetic.goetic_fields(saga, sorcerer)}
    return goetic.goetic_form(saga, sorcerer), values


FORMS: dict[str, tuple[Callable[[], Saga], Callable[[Saga], Any]]] = {
    "cast a spell": (_magus_saga, _cast_spell),
    "cast a ritual": (_magus_saga, _cast_ritual),
    "impress": (_lord_saga, _impress),
    "set a task": (_lord_saga, _set_task),
    "resolve the task": (_lord_saga, _resolve),
    "next siege event": (_siege_saga, _siege),
    "advance season": (_vis_study_saga, _advance),
    "cast a power": (_witch_saga, _hedge_cast),
    "conjure a spirit": (_witch_saga, _conjure),
    "conjure a spirit, held for hours": (_witch_saga, _conjure_held),
    "bargain with a lord": (_witch_saga, _bargain),
    "bind an item": (_witch_saga, _bind),
    "certamen": (_duel_saga, _certamen),
    "craft by magic": (_magus_saga, _craft),
    "cast in a lacuna": (_magus_saga, _lacuna),
    "ars goetia": (_goetic_saga, _goetic),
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


@pytest.mark.parametrize(
    ("make", "opened", "gone"),
    [
        (_witch_saga, _hedge_cast, 0),
        (_witch_saga, _conjure, 1),
        (_witch_saga, _bind, 1),
        (_witch_saga, _bargain, 1),
        (_magus_saga, _craft, 0),
        (_magus_saga, _lacuna, 0),
        (_duel_saga, _certamen, 0),
        (_duel_saga, _certamen, 1),
        (_goetic_saga, _goetic, 0),
    ],
)
def test_one_gone_while_the_dice_are_entered_changes_nothing(
    make: Callable[[], Saga], opened: Callable[[Saga], Any], gone: int
) -> None:
    saga = make()
    who = saga.characters[gone]
    command, values = opened(saga)
    before = dataclasses.asdict(saga)

    def ask(question: Question) -> Any:
        assert isinstance(question, Form)
        if "face" in {f.key for f in question.fields()}:
            if who in saga.characters:
                saga.characters.remove(who)
            return {"face": FACE}
        return {**values, "dice": ENTER}

    outcome = drive(_form(command), ask)
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    assert "gone" in " ".join(outcome.end)
    saga.characters.insert(gone, who)
    assert dataclasses.asdict(saga) == before


@pytest.mark.parametrize("name", [n for n in FORMS if n != "advance season"])
def test_the_form_asks_no_die_of_its_own_but_offers_the_dice(name: str) -> None:
    # Advance Season offers its dice as a question, and Plan Season's own
    # die box is gone (test_season_dice).
    make, opened = FORMS[name]
    command, _values = opened(make())
    keys = [f.key for f in _form(command).fields()]
    assert "die" not in keys and "dice" in keys


def test_a_player_types_no_dice_for_a_rival_another_plays() -> None:
    """Certamen draws both magi's dice (DE p. 231): at a Session, Ana, who
    plays Moratamis, may not type Carolus's, whom Ben plays."""
    saga = _duel_saga()
    ana, ben = Player("ana", "Ana", "player"), Player("ben", "Ben", "player")
    saga.players = [ana, ben]
    tonight = Session("tonight", castings=[Casting("ana", "m"), Casting("ben", "c")])
    saga.sessions.append(tonight)
    chronicle.begin(saga, tonight, by=viewing.HOST)
    before = dataclasses.asdict(saga)
    command, values = _certamen(saga)
    viewing.use(viewing.Viewer(viewing.PLAYER, ana))
    try:
        values = {**values, table_rolls.VISIBILITY: chronicle.PUBLIC}
        outcome = drive(_form(command), _entering(values))
    finally:
        viewing.use(viewing.STORYGUIDE_VIEWER)
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    assert outcome.end == [table_rules.NOT_YOURS_TO_ROLL]
    assert dataclasses.asdict(saga)["characters"] == before["characters"]


def test_a_hedge_casting_with_no_die_asks_none_and_is_unmarked() -> None:
    """A ba'al shem's minor amulet rolls no die (Realms of Power: The
    Divine): I'll roll it has nothing to ask, and nothing is marked as
    entered."""
    adept = Character(id="a", name="Yosef", type="companion")
    adept.traditions = ["trad_baal_shem"]
    adept.characteristics = Characteristics(dexterity=2)
    adept.abilities = [Ability("Craft Amulets", xp=ability_xp(4))]
    saga = Saga(id="s", name="S", characters=[adept], rule_options=dict(ALLOWED))
    fields = hedge_cast.fields(saga, adept)
    [rule] = [f for f in fields if f.key == "rule"]
    amulet = next(key for label, key in rule.options if "Minor amulet" in label)
    values = {**{f.key: f.value for f in fields}, "rule": amulet}
    values["casting"] = next(
        key
        for _label, key in next(f for f in fields if f.key == "casting").options
        if "Craft Amulets" in key
    )
    command = hedge_cast.cast_form(saga, adept)
    outcome = drive(_form(command), _entering(values))
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    assert "no die" in " ".join(outcome.end)
    assert "entered by" not in " ".join(outcome.end)
    assert "entered by" not in adept.diary[-1].details


def test_a_line_marked_already_keeps_the_dice_line_under_it_unmarked() -> None:
    """A casting marked on its own line that draws a die it doesn't say
    (a botch's Warping) adds the dice line, and the mark stays once."""
    lines = [f"Healing: it botches. {MARK}"]
    said = table_rolls._saying(lines, "Stress die 0; Simple die 4", MARK)
    assert said == [lines[0], "Stress die 0; Simple die 4"]


def test_dice_said_across_two_lines_mark_the_last_line() -> None:
    lines = ["Rolled Stress", "die 7 on the hour"]
    said = table_rolls._saying(lines, "Stress\ndie 7", MARK)
    assert said[-1].endswith(MARK) and " ".join(said).count(MARK) == 1


def test_a_form_with_no_fields_is_an_act_when_the_app_rolls() -> None:
    saga = _lord_saga()
    saga.rule_options = {}
    assert isinstance(_impress(saga)[0], Act)
