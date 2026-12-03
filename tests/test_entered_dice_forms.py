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

from ars_magica_manager import (
    baraka,
    chronicle,
    devotion,
    disputations,
    sieges,
    table_rolls,
    table_rules,
    viewing,
)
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
    holy_influence,
    lacuna,
    season_dice,
)
from ars_magica_manager.forms import agents as agent_forms
from ars_magica_manager.forms import church as church_forms
from ars_magica_manager.forms import polemic as polemic_forms
from ars_magica_manager.forms import sin as sin_forms
from ars_magica_manager.models import (
    Ability,
    Agent,
    Argument,
    ArtScore,
    Book,
    BoundBeing,
    Casting,
    Character,
    Characteristics,
    Covenant,
    KnownSpell,
    Laboratory,
    Petition,
    Player,
    PolemicText,
    Saga,
    ScoredTrait,
    SeasonPlan,
    Session,
    Siege,
    Spell,
    SpellEffect,
    Tribunal,
    VirtueFlawInstance,
    XpAllocation,
)
from ars_magica_manager.rules import devotion as saints
from ars_magica_manager.rules import galdor as galdor_rules
from ars_magica_manager.rules import options, spell_effects
from ars_magica_manager.rules import siege as siege_rules
from ars_magica_manager.rules.activities import VIS_STUDY
from ars_magica_manager.rules.xp import ability_xp, art_xp
from tests.test_chronicle import Faces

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


def _priest_saga() -> Saga:
    """A priest of the Dominion (Realms of Power: The Divine pp. 36-41)."""
    priest = Character(
        id="p",
        name="Father Anselm",
        type="companion",
        characteristics=Characteristics(presence=2, communication=1),
        abilities=[Ability("Leadership", xp=15), Ability("Dominion Lore", xp=15)],
        virtues_flaws=[VirtueFlawInstance("vf_priest")],
        personality_traits=[ScoredTrait("Dedicated (Loyal)", 3)],
    )
    return Saga(id="s", name="S", characters=[priest], rule_options=dict(ALLOWED))


def _holy_influence(saga: Saga) -> tuple[Command, dict[str, Any]]:
    priest = saga.characters[0]
    values = {f.key: f.value for f in holy_influence.fields(priest)}
    return holy_influence.holy_influence_form(saga, priest), values


def _holy_temper(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """Tempering an aura: a stress die (RoP: The Divine p. 38)."""
    command, values = _holy_influence(saga)
    return command, {**values, "target": holy_influence.AURA}


def _sinner_saga() -> Saga:
    """A sinner with a penchant for envy (Realms of Power: The Infernal
    pp. 20-24)."""
    sinner = Character(
        id="c",
        name="Bertrand",
        type="companion",
        characteristics=Characteristics(presence=2, stamina=1, communication=1),
        abilities=[Ability("Leadership", xp=15), Ability("Infernal Lore", xp=5)],
        personality_traits=[ScoredTrait("Cruel (Envious)", 3)],
    )
    return Saga(id="s", name="S", characters=[sinner], rule_options=dict(ALLOWED))


def _infernal_influence(saga: Saga) -> tuple[Command, dict[str, Any]]:
    sinner = saga.characters[0]
    values = {f.key: f.value for f in sin_forms.influence_fields(sinner)}
    return sin_forms.influence_form(saga, sinner), values


def _tarnish(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """Tarnishing an aura: a stress die (RoP: The Infernal p. 24)."""
    command, values = _infernal_influence(saga)
    return command, {**values, "target": sin_forms.AURA}


def _petitioner_saga() -> Saga:
    """Thomas, a pious shoemaker, refused by Saint Peter once (RoP: The
    Divine pp. 87-88)."""
    thomas = Character(id="t", name="Thomas", type="companion")
    thomas.characteristics = Characteristics(communication=1, presence=2)
    thomas.abilities = [
        Ability("Charm", xp=ability_xp(2)),
        Ability("Leadership", xp=ability_xp(3)),
    ]
    thomas.background.confidence_points = 2
    saints.note_answer(thomas, "Saint Peter", False, "Spring", 1220)
    return Saga(
        id="s",
        name="S",
        characters=[thomas],
        books_in_play=["TC", "RoP:D"],
        rule_options=dict(ALLOWED),
    )


def _invoke(saga: Saga) -> tuple[Command, dict[str, Any]]:
    thomas = saga.characters[0]
    values = {f.key: f.value for f in devotion.invoke_fields(saga, thomas)}
    return devotion.invoke_form(saga, thomas), {
        **values,
        "saint": devotion.OTHER,
        "other": "Saint Edmund",
    }


def _threaten(saga: Saga) -> tuple[Command, dict[str, Any]]:
    thomas = saga.characters[0]
    values = {f.key: f.value for f in devotion.threaten_fields(saga, thomas)}
    return devotion.threaten_form(saga, thomas), {
        **values,
        "saint": "Saint Peter",
        "confidence": 1,
    }


def _muslim_saga() -> Saga:
    """Yusuf seeks a forbear's baraka (RoP: The Divine p. 103)."""
    yusuf = Character(id="y", name="Yusuf", type="companion")
    yusuf.background.religion = "Muslim"
    yusuf.characteristics = Characteristics(communication=2)
    yusuf.abilities = [Ability("Charm", xp=ability_xp(1))]
    yusuf.personality_traits = [ScoredTrait("Pious", 2)]
    return Saga(
        id="s",
        name="S",
        characters=[yusuf],
        books_in_play=["RoP:D"],
        rule_options=dict(ALLOWED),
    )


def _baraka(saga: Saga) -> tuple[Command, dict[str, Any]]:
    yusuf = saga.characters[0]
    values = {f.key: f.value for f in baraka.baraka_fields(yusuf)}
    return baraka.baraka_form(saga, yusuf), values


def _clerk_saga() -> Saga:
    """Leandro, an exorcist with a planned petition (The Church pp. 34,
    46-48)."""
    clerk = Character(id="c", name="Leandro", type="companion")
    clerk.characteristics = Characteristics(intelligence=1, communication=1)
    clerk.abilities = [
        Ability("Organization Lore: Church", xp=ability_xp(2)),
        Ability("Civil and Canon Law", xp=ability_xp(1)),
        Ability("Intrigue", xp=ability_xp(1)),
    ]
    clerk.church.grade = "Exorcist"
    clerk.church.petitions = [Petition("A chapel", ease=9)]
    return Saga(id="s", name="S", characters=[clerk], rule_options=dict(ALLOWED))


def _exorcism(saga: Saga) -> tuple[Command, dict[str, Any]]:
    clerk = saga.characters[0]
    values = {f.key: f.value for f in church_forms.exorcism_fields(saga, clerk)}
    return church_forms.exorcism_form(saga, clerk), values


ARGUED = {"argue_law": 2, "argue_intrigue": 1, "made": True}


def _petition(saga: Saga) -> tuple[Command, dict[str, Any]]:
    clerk = saga.characters[0]
    values = {f.key: f.value for f in church_forms.petition_fields(saga, clerk, None)}
    asked = {"ask": "Access to the library", "example": "", "ease": 9}
    return church_forms.petition_form(saga, clerk), {**values, **asked, **ARGUED}


def _petition_made(saga: Saga) -> tuple[Command, dict[str, Any]]:
    """The planned petition made now: its arguments roll."""
    clerk = saga.characters[0]
    planned = clerk.church.petitions[0]
    values = {
        f.key: f.value for f in church_forms.petition_fields(saga, clerk, planned)
    }
    return church_forms.petition_form(saga, clerk, 0), {**values, **ARGUED}


def _schoolmen_saga() -> Saga:
    """Odo and Hugh dispute in Artes Liberales (Art & Academe p. 104)."""

    def scholar(cid: str, name: str, artes: int) -> Character:
        found = Character(id=cid, name=name, type="companion")
        found.characteristics = Characteristics(
            intelligence=2, communication=2, perception=1, stamina=1
        )
        found.abilities = [Ability("Artes Liberales", xp=ability_xp(artes))]
        return found

    schoolmen = [scholar("a", "Odo", 4), scholar("b", "Hugh", 3)]
    return Saga(id="s", name="S", characters=schoolmen, rule_options=dict(ALLOWED))


def _disputatio(saga: Saga) -> tuple[Command, dict[str, Any]]:
    odo = saga.characters[0]
    values = {f.key: f.value for f in disputations.fields(saga, odo)}
    return disputations.disputatio_form(saga, odo), {**values, "exchanges": 2}


def _tribunal_saga() -> Saga:
    """Corvinus's polemic, not yet out (Transforming Mythic Europe p. 29)."""
    corvinus = Character(id="corvinus", name="Corvinus", type="magus")
    corvinus.reputations = [ScoredTrait("Reformer", 3)]
    on_charters = Book(
        id="b1",
        name="On Charters",
        type="Ability Summa",
        ability="Code of Hermes",
        level=4,
        quality=11,
        author_id="corvinus",
    )
    argument = Argument("Covenants may hold charters", ideal="Charters")
    argument.texts.append(PolemicText(book_id="b1", author_id="corvinus"))
    tribunal = Tribunal(id="rhine", name="The Rhine Tribunal", arguments=[argument])
    return Saga(
        id="s",
        name="S",
        characters=[corvinus],
        books=[on_charters],
        tribunals=[tribunal],
        rule_options=dict(ALLOWED),
    )


def _circulate(saga: Saga) -> tuple[Command, dict[str, Any]]:
    tribunal = saga.tribunals[0]
    command = polemic_forms.circulate_form(saga, tribunal, lambda: 0, 0)
    text = tribunal.arguments[0].texts[0]
    fields = polemic_forms.circulate_fields(saga, text)
    return command, {f.key: f.value for f in fields if f.kind != "info"}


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
    "holy influence": (_priest_saga, _holy_influence),
    "holy influence on an aura": (_priest_saga, _holy_temper),
    "infernal influence": (_sinner_saga, _infernal_influence),
    "infernal influence on an aura": (_sinner_saga, _tarnish),
    "invoke a saint": (_petitioner_saga, _invoke),
    "threaten a saint": (_petitioner_saga, _threaten),
    "invoke baraka": (_muslim_saga, _baraka),
    "perform an exorcism": (_clerk_saga, _exorcism),
    "petition the church": (_clerk_saga, _petition),
    "a planned petition made": (_clerk_saga, _petition_made),
    "disputatio": (_schoolmen_saga, _disputatio),
    "circulate a text": (_tribunal_saga, _circulate),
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
    kept: list[str] = []
    entering = _entering(values)

    def ask(question: Question) -> Any:
        if isinstance(question, Confirm) and question.roll_result:
            kept.append(question.question)
        return entering(question)

    outcome = drive(_form(command), ask)
    assert _kept(entered) == _kept(seeded)
    assert isinstance(outcome, Finished)
    if isinstance(outcome.end, advance.Played):
        # A season's results are its records: the mark is in the Diary.
        said = " ".join(str(v) for _, v in _flat(dataclasses.asdict(entered)))
    elif kept:
        # A result kept on Keep (a Disputatio): the mark is in its question.
        said = " ".join(kept)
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
    assert isinstance(command, Form)
    keys = [f.key for f in command.fields()]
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


def _asked(command: Command, values: dict[str, Any]) -> list[str]:
    """The titles of the dice I'll roll it asks for, in turn (7s typed)."""
    titles: list[str] = []
    ask = _entering(values)

    def asking(question: Question) -> Any:
        if isinstance(question, Form) and "face" in {f.key for f in question.fields()}:
            titles.append(question.title)
        return ask(question)

    drive(_form(command), asking)
    return titles


def test_an_invocation_asks_the_petitioners_die_then_the_storyguides() -> None:
    """The petitioner's simple die, then the storyguide's against 15 +
    a simple die (RoP: The Divine p. 87): entered by the same person, so
    the label doesn't call it secret."""
    saga = _petitioner_saga()
    assert _asked(*_invoke(saga)) == [
        "Thomas's invocation",
        "The storyguide's die against Thomas (15 + a simple die)",
    ]


def test_a_petition_asks_a_die_for_each_argument_by_name() -> None:
    """Each argument put: Intelligence + its Ability + a stress die (The
    Church p. 46)."""
    saga = _clerk_saga()
    assert _asked(*_petition(saga)) == [
        "Leandro's Civil and Canon Law argument",
        "Leandro's Intrigue argument",
    ]


def test_a_disputatio_names_each_statement_reply_and_stamina_check() -> None:
    """Attack and Defence each a stress die, question by question, then
    each side's Over-Exertion check (Art & Academe p. 104)."""
    command, values = _disputatio(_schoolmen_saga())
    asked = _asked(command, {**values, "exchanges": 1})
    assert asked == [
        "Odo's statement, question 1",
        "Hugh's reply, question 1",
        "Hugh's statement, question 1",
        "Odo's reply, question 1",
        "Odo's Stamina after the disputatio",
        "Hugh's Stamina after the disputatio",
    ]


def test_a_disputatio_s_diaries_carry_the_mark_when_its_dice_were_entered() -> None:
    saga = _schoolmen_saga()
    command, values = _disputatio(saga)
    drive(_form(command), _entering(values))
    assert all(MARK in c.diary[-1].details for c in saga.characters)


def test_confidence_through_sin_offers_the_dice_and_asks_none() -> None:
    """Confidence through Sin rolls no die (RoP: The Infernal p. 24): I'll
    roll it has nothing to ask, the point is kept, and nothing is marked."""
    saga = _sinner_saga()
    sinner = saga.characters[0]
    command = sin_forms.sin_form(saga, sinner)
    values = {f.key: f.value for f in sin_forms.sin_fields(sinner)}
    assert isinstance(command, Form)
    assert "dice" in [f.key for f in command.fields()]
    outcome = drive(_form(command), _entering(values))
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    assert "entered by" not in " ".join(outcome.end)
    assert sinner.background.confidence_points == 1
    assert "entered by" not in sinner.diary[-1].details


def test_a_text_deleted_while_its_die_is_entered_circulates_nothing() -> None:
    saga = _tribunal_saga()
    argument = saga.tribunals[0].arguments[0]
    text = argument.texts[0]
    command, values = _circulate(saga)

    def ask(question: Question) -> Any:
        assert isinstance(question, Form)
        if "face" in {f.key for f in question.fields()}:
            if text in argument.texts:
                argument.texts.remove(text)
            return {"face": 9}
        return {**values, "dice": ENTER}

    outcome = drive(_form(command), ask)
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    assert "gone" in " ".join(outcome.end)
    assert not text.circulated and text.seasons_spent == 0


def test_a_circulation_asks_its_one_simple_die_by_name() -> None:
    """A season's Circulation Roll: a simple die (TME p. 29), named for
    the one who circulates the text."""
    assert _asked(*_circulate(_tribunal_saga())) == ["Corvinus's Circulation Roll"]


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


@pytest.mark.parametrize(
    ("make", "build"),
    [
        (_priest_saga, holy_influence.holy_influence_form),
        (_sinner_saga, sin_forms.influence_form),
    ],
    ids=["holy", "infernal"],
)
def test_an_influence_result_keeps_a_typed_trait_as_text(
    make: Callable[[], Saga], build: Callable[..., Command]
) -> None:
    """A trait typed with brackets ("[Kind]", or a player's name in the
    entered mark) is shown as typed, never read as markup."""
    saga = make()
    character = saga.characters[0]
    form = _form(build(saga, character, Faces(9, 9, 9)))
    assert isinstance(form, Form)
    values = {f.key: f.value for f in form.fields()}
    outcome = drive(form, _rolling({**values, "trait": "[Kind]"}))
    assert isinstance(outcome, Finished) and isinstance(outcome.end, list)
    assert "\\[Kind]" in " ".join(outcome.end)


def _clerk_tonight() -> tuple[Saga, chronicle.Chronicle]:
    """Leandro's saga with a Session under way, run by the host."""
    saga = _clerk_saga()
    saga.players = [Player("ana", "Ana", "player")]
    tonight = Session("tonight", castings=[Casting("ana", "c")])
    saga.sessions.append(tonight)
    return saga, chronicle.begin(saga, tonight, by=viewing.HOST)


def test_a_petition_planned_at_a_session_saves_with_no_roll() -> None:
    """A petition not made now rolls nothing (The Church p. 46): at a
    Session it is saved as a plan, with no roll to refuse it and nothing
    in the Chronicle, even for a character who can't act tonight."""
    saga, book = _clerk_tonight()
    clerk = saga.characters[0]
    clerk.wounds.dead = True
    planned = clerk.church.petitions[0]
    command = church_forms.petition_form(saga, clerk, 0)
    form = _form(command)
    assert isinstance(form, Form)
    assert table_rolls.VISIBILITY not in [f.key for f in form.fields()]
    values = {
        **{f.key: f.value for f in church_forms.petition_fields(saga, clerk, planned)},
        "ask": "A larger chapel",
    }
    outcome = drive(form, _rolling(values))
    assert isinstance(outcome, Finished)
    assert clerk.church.petitions[0].ask == "A larger chapel"
    assert not [e for e in book.entries if e.kind == chronicle.FORM_ROLL]


def test_a_petition_made_at_a_session_posts_its_arguments() -> None:
    """Made now, its arguments roll at the table (The Church p. 46)."""
    saga, book = _clerk_tonight()
    outcome = drive(*_rolling_args(*_petition_made(saga)))
    assert isinstance(outcome, Finished)
    assert len([e for e in book.entries if e.kind == chronicle.FORM_ROLL]) == 1
    assert saga.characters[0].church.petitions[0].argument_rolls


def _rolling_args(command: Command, values: dict[str, Any]) -> tuple[Form, Any]:
    form = _form(command)
    assert isinstance(form, Form)
    return form, _rolling(values)


def test_an_edited_petition_is_found_again_when_it_is_saved() -> None:
    """A petition deleted above the one being edited, while its form is
    open: Roll for me saves over the one edited, not its old place."""
    saga = _clerk_saga()
    clerk = saga.characters[0]
    clerk.church.petitions.insert(0, Petition("A relic", ease=6))
    edited = clerk.church.petitions[1]
    values = {
        **{f.key: f.value for f in church_forms.petition_fields(saga, clerk, edited)},
        "ask": "A larger chapel",
    }
    form = _form(church_forms.petition_form(saga, clerk, 1))
    assert isinstance(form, Form)
    del clerk.church.petitions[0]
    drive(form, _rolling(values))
    assert [p.ask for p in clerk.church.petitions] == ["A larger chapel"]


def test_a_form_with_no_fields_is_an_act_when_the_app_rolls() -> None:
    saga = _lord_saga()
    saga.rule_options = {}
    assert isinstance(_impress(saga)[0], Act)
