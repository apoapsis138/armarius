"""Cast a Ritual through a Wizard's Vigil: the members, the Vigils cast
first, then the Ritual against its level shared by the members, with a
botch die more for each (DE pp. 98, 263, 369-370, 390; Errata p. 36)."""

from __future__ import annotations

from typing import Any

from ars_magica_manager import warping_response
from ars_magica_manager.commands import Form, Then
from ars_magica_manager.forms import cast_ritual
from ars_magica_manager.models import (
    FATIGUE_LEVELS,
    Ability,
    ArtScore,
    Book,
    Character,
    Characteristics,
    KnownSpell,
    Saga,
    Session,
    Spell,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import options, warping
from ars_magica_manager.rules.casting_virtues import MERCURIAN
from ars_magica_manager.rules.xp import ability_xp, art_xp
from tests.test_cast_ritual import _Dice
from tests.test_cast_ritual import _saga as _one_caster
from tests.test_cast_ritual_effects import TOUCH

VIGIL_30 = Spell("vigil30", "Wizard's Vigil (30)", "Muto", "Vim", level=30)
VIGIL_10 = Spell("vigil10", "Wizard's Vigil (10)", "Muto", "Vim", level=10)
VIGIL_UNSET = Spell("spell_wizard_s_vigil", "Wizard's Vigil", "Muto", "Vim")


def _member(id_: str, name: str, vigil_id: str = "vigil30") -> Character:
    return Character(
        id=id_,
        name=name,
        type="magus",
        covenant_id="c",
        characteristics=Characteristics(stamina=1),
        arts={"muto": ArtScore(xp=art_xp(10)), "vim": ArtScore(xp=art_xp(10))},
        spells_known=[KnownSpell(vigil_id)],
    )


def _saga() -> tuple[Saga, Character]:
    """Terrena (Casting Score 19 in The Stone Wall, level 30) and two magi
    who know Wizard's Vigil (30): Muto 10 + Vim 10 + Stamina 1 + aura 3."""
    saga, magus = _one_caster()
    magus.arts["muto"] = ArtScore(xp=art_xp(10))
    magus.spells_known.append(KnownSpell("vigil30"))
    saga.spells += [VIGIL_30, VIGIL_10, VIGIL_UNSET]
    saga.characters += [_member("b", "Bero"), _member("k", "Kara")]
    return saga, magus


def _values(saga: Saga, magus: Character, **kw: Any) -> dict[str, Any]:
    """Through a Vigil of all three, each casting it."""
    values = {f.key: f.value for f in cast_ritual.fields(saga, magus)}
    return (
        values
        | {
            cast_ritual.VIGIL: True,
            cast_ritual.CASTER_CASTS: True,
            cast_ritual.vigil_key("b"): cast_ritual.CASTS,
            cast_ritual.vigil_key("k"): cast_ritual.CASTS,
        }
        | kw
    )


# -- the form ------------------------------------------------------------------


def test_the_vigil_is_a_tick_with_a_choice_for_each_other_magus():
    saga, magus = _saga()
    fields = {f.key: f for f in cast_ritual.fields(saga, magus)}
    tick = fields[cast_ritual.VIGIL]
    assert tick.kind == "check" and tick.value is False
    bero = fields[cast_ritual.vigil_key("b")]
    assert [v for _label, v in bero.options] == [
        cast_ritual.NOT_IN,
        cast_ritual.TAKES_PART,
        cast_ritual.CASTS,
    ]
    assert bero.value == cast_ritual.NOT_IN
    values = {k: f.value for k, f in fields.items()}
    assert bero.show_if is not None and not bero.show_if(values)
    assert bero.show_if(values | {cast_ritual.VIGIL: True})
    # The caster's own choice is the "casts the Vigil too" tick.
    own = fields[cast_ritual.vigil_key("m")]
    assert own.show_if is not None and not own.show_if(
        values | {cast_ritual.VIGIL: True}
    )
    assert fields[cast_ritual.CASTER_CASTS].kind == "check"


def test_at_a_session_there_is_no_vigil():
    saga, magus = _saga()
    saga.sessions = [Session("evening", under_way=True)]
    keys = {f.key for f in cast_ritual.fields(saga, magus)}
    assert cast_ritual.VIGIL not in keys
    assert cast_ritual.vigil_key("b") not in keys


def test_a_vigil_of_three_shows_the_target_and_the_botch_dice():
    saga, magus = _saga()
    values = _values(saga, magus)
    assert cast_ritual.problem(saga, values) is None
    live = cast_ritual.live(saga, values)
    assert "against 10" in live  # 30 / 3
    assert "60" in live  # the Vigils must reach twice 30
    # One botch die, a die a pawn of vis (6), and one a member (3).
    assert "10 botch dice" in live


# -- what it refuses -----------------------------------------------------------


def test_too_many_members_are_refused():
    saga, magus = _saga()
    low = Spell("low", "A Low Ritual", "Creo", "Terram", level=5, ritual=True)
    saga.spells.append(low)
    magus.spells_known.append(KnownSpell("low"))
    values = _values(saga, magus, **{cast_ritual.spell_key(magus): "low"})
    why = cast_ritual.problem(saga, values) or ""
    assert "at most 2" in why


def test_a_vigil_needs_someone_to_cast_it():
    saga, magus = _saga()
    values = _values(
        saga,
        magus,
        **{
            cast_ritual.CASTER_CASTS: False,
            cast_ritual.vigil_key("b"): cast_ritual.TAKES_PART,
            cast_ritual.vigil_key("k"): cast_ritual.TAKES_PART,
        },
    )
    assert "casts the Vigil" in (cast_ritual.problem(saga, values) or "")


def test_a_vigil_caster_must_know_it_at_a_level():
    saga, magus = _saga()
    bero = saga.character("b")
    assert bero is not None
    bero.spells_known = []
    why = cast_ritual.problem(saga, _values(saga, magus)) or ""
    assert "Bero" in why and "Wizard's Vigil" in why
    bero.spells_known = [KnownSpell("spell_wizard_s_vigil")]
    why = cast_ritual.problem(saga, _values(saga, magus)) or ""
    assert "Bero" in why and "no level" in why


def test_vigils_that_could_never_reach_twice_the_level_are_refused():
    saga, magus = _saga()
    kara = saga.character("k")
    assert kara is not None
    kara.spells_known = [KnownSpell("vigil10")]  # counts for 0
    why = cast_ritual.problem(saga, _values(saga, magus)) or ""
    assert "40" in why and "60" in why


# -- the casting ---------------------------------------------------------------


def test_the_vigils_then_the_ritual_against_its_share_in_every_diary():
    saga, magus = _saga()
    # Each Vigil a simple die of 9 (calm); the Ritual a stress die of 5:
    # 19 + 5 = 24, against 10.
    told = cast_ritual.cast(saga, _values(saga, magus), _Dice(9, 9, 9, 5))
    assert "is cast" in told[0] and "Wizard's Vigil" in told[0]
    assert magus.raw_vis == {"terram": 6, "creo": 8}  # the roller pays
    assert magus.long_term_fatigue == 1
    # Terrena's Vigil: Muto 10 + Vim 5 + Stamina 2 + aura 3 + 9 = 29, a
    # point short: a short-term Fatigue level.
    assert FATIGUE_LEVELS.index(magus.fatigue_level) == 2  # and the Ritual's
    bero = saga.character("b")
    assert bero is not None and bero.fatigue_level == FATIGUE_LEVELS[0]
    for member_id in ("m", "b", "k"):
        member = saga.character(member_id)
        assert member is not None
        assert member.diary[-1].name == "Cast a Ritual: The Stone Wall"
        assert "Bero" in member.diary[-1].details


def test_vigils_short_of_twice_the_level_roll_no_ritual_and_spend_no_vis():
    saga, magus = _saga()
    bero = saga.character("b")
    assert bero is not None
    bero.arts = {}  # 1 + 3 + 1 = 5: far short of 30
    told = cast_ritual.cast(saga, _values(saga, magus), _Dice(9, 1, 9))
    assert "no Ritual" in told[0]
    assert magus.raw_vis == {"terram": 10, "creo": 10}
    assert magus.long_term_fatigue == 0


def test_a_botched_ritual_warps_every_member_a_point_a_zero():
    saga, magus = _saga()
    values = _values(saga, magus, calm=False)
    # The Vigils' stress dice 9, 9, 9; the Ritual's a 0, then two zeros
    # among its ten botch dice.
    faces = [9, 9, 9, 0, 0, 0, 5, 5, 5, 5, 5, 5, 5, 5]
    result = cast_ritual.cast(saga, values, _Dice(*faces))
    told = " ".join(_told(result))
    assert "botched" in told
    for member_id, name in (("m", "Terrena"), ("b", "Bero"), ("k", "Kara")):
        member = saga.character(member_id)
        assert member is not None
        assert warping.total_points(member) == 2
        assert f"{name} gains 2 Warping Points from the botch." in told


def _told(result: Any) -> list[str]:
    return list(result.told) if isinstance(result, Then) else result


def _answer_all(result: Any) -> list[str]:
    asked: list[str] = []
    while isinstance(result, Then):
        form = result.step
        assert isinstance(form, Form) and form.title == warping_response.ROLL
        values = {f.key: f.value for f in form.fields()}
        asked.append(str(values["_choice"]))
        result = form.apply(values | {"answer": warping_response.RESIST})
    return asked


def test_a_botched_vigil_ritual_asks_each_member_about_twilight_in_turn():
    saga, magus = _saga()
    values = _values(saga, magus, calm=False)
    faces = [9, 9, 9, 0, 0, 0, 5, 5, 5, 5, 5, 5, 5, 5]
    result = cast_ritual.cast(saga, values, _Dice(*faces))
    asked = _answer_all(result)
    assert [a.split("'s")[0] for a in asked] == ["Terrena", "Bero", "Kara"]
    for member in saga.characters:
        [entry] = [e for e in member.diary if e.activity == "Aging"]
        assert f"{member.name} gains 2 Warping Points from the botch." in entry.details
        assert "Rule:" in entry.details


def test_a_botched_vigil_warps_its_own_caster_a_point_a_zero():
    saga, magus = _saga()
    values = _values(saga, magus, calm=False)
    told = cast_ritual.cast(saga, values, _Dice(9, 0, 0, 9))
    assert isinstance(told, list)
    assert "no Ritual" in told[0]
    assert "Bero gains 1 Warping Point from the botched Wizard's Vigil." in told[0]
    bero = saga.character("b")
    assert bero is not None and warping.total_points(bero) == 1
    assert warping.total_points(magus) == 0


def test_a_botched_vigil_under_a_ritual_that_lands_still_asks_about_twilight():
    saga, magus = _saga()
    saga.spells.append(TOUCH)
    magus.spells_known.append(KnownSpell("touch"))
    magus.arts["corpus"] = magus.arts["terram"]
    grog = Character(id="g", name="Bertrand", type="grog")
    grog.wounds.light = 1
    saga.characters.append(grog)
    saga.rule_options[options.CONFIRM_SPELL_EFFECTS] = False
    bero = saga.character("b")
    assert bero is not None
    bero.virtues_flaws = [VirtueFlawInstance("vf_twilight_prone")]
    values = _values(saga, magus, calm=False, target="g") | {
        cast_ritual.spell_key(magus): "touch"
    }
    result = cast_ritual.cast(saga, values, _Dice(9, 0, 0, 9, 5))
    assert "is healed" in " ".join(_told(result))
    assert _answer_all(result)[0].startswith("Bero's")
    assert grog.wounds.light == 0


def test_mercurian_magic_halves_the_vis_only_when_every_member_has_it():
    saga, magus = _saga()
    magus.virtues_flaws = [VirtueFlawInstance(MERCURIAN)]
    fields = {f.key: f.value for f in cast_ritual.fields(saga, magus)}
    assert (fields["form_vis"], fields["technique_vis"]) == (3, 0)
    values = _values(saga, magus, form_vis=3, technique_vis=0)
    assert "6 pawns" in (cast_ritual.problem(saga, values) or "")
    for member in saga.characters[1:]:
        member.virtues_flaws = [VirtueFlawInstance(MERCURIAN)]
    assert cast_ritual.problem(saga, values) is None


def test_an_aegis_through_a_vigil_takes_its_members_as_participants():
    from tests.test_cast_aegis import AEGIS_20

    saga, magus = _saga()
    saga.spells.append(AEGIS_20)
    magus.spells_known.append(KnownSpell("aegis20"))
    magus.arts["rego"] = ArtScore(xp=art_xp(10))
    magus.arts["vim"] = ArtScore(xp=art_xp(10))
    magus.raw_vis["vim"] = 10
    values = _values(
        saga,
        magus,
        **{
            cast_ritual.spell_key(magus): "aegis20",
            cast_ritual.AEGIS_COVENANT: "c",
            cast_ritual.vigil_key("k"): cast_ritual.NOT_IN,
            "form_vis": 4,
            "technique_vis": 0,
        },
    )
    assert cast_ritual.problem(saga, values) is None
    cast_ritual.cast(saga, values, _Dice(9, 9, 5))
    assert saga.covenants[0].aegis_participant_ids == ["m", "b"]


def _tablet_saga() -> tuple[Saga, Character]:
    """A Ritual tablet of The Stone Wall, in Terrena's own hands, and a
    fourth magus, so the Vigils still reach 60 with one botched."""
    saga, magus = _saga()
    saga.books.append(
        Book(
            "tab",
            "Wall tablet",
            "Casting Tablet",
            spell_id="wall",
            owner_kind="character",
            owner_id="m",
        )
    )
    magus.abilities = [
        Ability("Artes Liberales", xp=ability_xp(1)),
        Ability("Dead Language: Latin", xp=ability_xp(4)),
    ]
    saga.characters.append(_member("d", "Dido"))
    return saga, magus


def _tablet_values(saga: Saga, magus: Character, **kw: Any) -> dict[str, Any]:
    return _values(
        saga,
        magus,
        cast_from=cast_ritual.TABLET,
        **{
            cast_ritual.tablet_key(magus): "tab",
            cast_ritual.vigil_key("d"): cast_ritual.CASTS,
        },
        **kw,
    )


def test_a_tablet_leader_botches_when_any_vigil_does():
    saga, magus = _tablet_saga()
    values = _tablet_values(saga, magus, calm=False)
    assert cast_ritual.problem(saga, values) is None
    # Terrena's Vigil 9, Bero's a 0 and a zero on its botch die, Kara's and
    # Dido's 9: no die for the tablet, which botches with Bero's zero.
    told = cast_ritual.cast(saga, values, _Dice(9, 0, 0, 9, 9))
    assert "botched" in told[0]
    assert magus.raw_vis == {"terram": 6, "creo": 8}
    assert all(warping.total_points(m) >= 1 for m in saga.characters)


def test_from_a_tablet_the_vigils_roll_stress_dice_whatever_cast_calmly_says():
    # A tablet has no Cast calmly, so its hidden tick (left on) can't make
    # the Vigils safe: Bero's 0 still botches, and so does the leader.
    saga, magus = _tablet_saga()
    values = _tablet_values(saga, magus, calm=True)
    told = cast_ritual.cast(saga, values, _Dice(9, 0, 0, 9, 9))
    assert "botched" in told[0]
