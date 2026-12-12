"""Cast a Spell (More beside Known Spells): a spell cast at the table,
Formulaic or Spontaneous, at no one, a character or another target; its
Casting Total, then Penetration against Magic Resistance or the aim
against Defence, then its effects (DE pp. 214-215, 221, 223, 394)."""

from __future__ import annotations

import json
import random
from typing import Any

import pytest

from ars_magica_manager import (
    at_table,
    cast_posts,
    chronicle,
    commands,
    fight_posts,
    form_spec,
    table_rolls,
    viewing,
    warping_response,
)
from ars_magica_manager.actions import NodeKind
from ars_magica_manager.commands import Form, Refuse, Then
from ars_magica_manager.forms import (
    cast_spell,
    free_roll,
    menu,
    more,
)
from ars_magica_manager.forms.page import Page
from ars_magica_manager.models import (
    Ability,
    ArtScore,
    Background,
    Casting,
    Character,
    Characteristics,
    Condition,
    Covenant,
    KnownSpell,
    Modifier,
    Player,
    Possession,
    Saga,
    Session,
    Spell,
    SpellEffect,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import (
    battle_transformation,
    options,
    spell_effects,
    virtue_states,
)
from ars_magica_manager.rules.xp import ability_xp, art_xp


class _Dice(random.Random):
    """A Random whose d10s come out as given (a stress die's first 0 is a
    possible botch)."""

    def __init__(self, *faces: int) -> None:
        super().__init__(0)
        self.faces = list(faces)

    def randrange(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        return self.faces.pop(0) if self.faces else 5


BOLT = Spell(
    "bolt",
    "Pilum of Fire",
    "Creo",
    "Ignem",
    level=20,
    effects=[SpellEffect(spell_effects.DAMAGE, amount=15)],
)
TIRE = Spell(
    "tire",
    "Weight of a Thousand Hells",
    "Perdo",
    "Corpus",
    level=10,
    effects=[SpellEffect(spell_effects.FATIGUE, amount=1)],
)


def _saga() -> tuple[Saga, Character, Character]:
    magus = Character(
        id="m",
        name="Flambeau",
        type="magus",
        covenant_id="c",
        characteristics=Characteristics(stamina=2, perception=1),
        arts={
            "creo": ArtScore(xp=art_xp(10)),
            "ignem": ArtScore(xp=art_xp(8)),
            "perdo": ArtScore(xp=art_xp(5)),
            "corpus": ArtScore(xp=art_xp(5)),
        },
        abilities=[
            Ability("Penetration", xp=ability_xp(2)),
            Ability("Finesse", xp=ability_xp(3)),
        ],
        spells_known=[KnownSpell("bolt"), KnownSpell("tire")],
    )
    grog = Character(id="g", name="Bertrand", type="grog")
    covenant = Covenant(id="c", saga_id="s", name="Keep", aura=3)
    saga = Saga(
        id="s",
        name="S",
        covenants=[covenant],
        characters=[magus, grog],
        spells=[BOLT, TIRE],
    )
    return saga, magus, grog


def _values(saga: Saga, magus: Character, **kw: Any) -> dict[str, Any]:
    values = {f.key: f.value for f in cast_spell.fields(saga, magus)}
    return values | kw


# -- the form ------------------------------------------------------------------


def test_the_form_starts_on_the_caster_s_first_spell_and_aura():
    saga, magus, _grog = _saga()
    fields = {f.key: f for f in cast_spell.fields(saga, magus)}
    assert fields["caster"].value == "m"
    assert fields["how"].value == cast_spell.FORMULAIC
    assert fields[cast_spell.spell_key(magus)].value == "bolt"
    assert fields["aura"].value == 3  # where the caster is: their covenant
    assert fields["target"].value == ""


def test_the_aura_starts_on_the_playing_scene_s(monkeypatch: Any):
    saga, magus, _grog = _saga()
    monkeypatch.setattr(
        cast_spell.scene_aura, "aura_now", lambda _saga, _who: (6, "Faerie")
    )
    fields = {f.key: f for f in cast_spell.fields(saga, magus)}
    assert fields["aura"].value == 6
    assert fields["aura_realm"].value == "Faerie"


#: Cast a Spell's Advanced rows: the rest is Quick.
ADVANCED_ONLY = ["aimed", "arcane", "aura", "aura_realm"]


def test_quick_holds_who_casts_what_at_whom_and_advanced_the_rest():
    saga, magus, _grog = _saga()
    fields = cast_spell.fields(saga, magus)
    assert [f.key for f in fields if f.advanced] == ADVANCED_ONLY


def test_cast_calmly_comes_last_with_a_short_help_line():
    saga, magus, _grog = _saga()
    fields = cast_spell.fields(saga, magus)
    assert fields[-1].key == "calm"
    assert fields[-1].hint == "No pressure: a simple die and no botch (DE p. 213)."


def test_every_formulaic_cast_builds_its_calm_tick_in_one_place():
    tick = form_spec.calm_tick(lambda _values: True)
    assert (tick.key, tick.label, tick.kind, tick.value) == (
        "calm",
        "Cast calmly",
        "check",
        False,
    )
    assert tick.hint == "No pressure: a simple die and no botch (DE p. 213)."


def test_hidden_advanced_rows_don_t_change_the_cast():
    saga, magus, _grog = _saga()
    quick = _values(saga, magus, target="g", advanced=False)
    changed = quick | {
        "aimed": True,
        "arcane": next(iter(cast_spell.penetration.ARCANE_CONNECTIONS)),
        "aura": 9,
        "aura_realm": "Infernal",
    }
    assert cast_spell.live(saga, changed) == cast_spell.live(saga, quick)
    said = " ".join(cast_spell.cast(saga, changed | {"target": ""}, _Dice(4)))
    assert "Casting Score 23 + stress die 4 = Casting Total 27" in said


def test_quick_casts_in_the_caster_s_aura_when_the_form_leaves_it_out():
    saga, magus, _grog = _saga()
    finished = {
        k: v
        for k, v in _values(saga, magus, advanced=False).items()
        if k not in ADVANCED_ONLY
    }
    said = " ".join(cast_spell.cast(saga, finished, _Dice(4)))
    # Creo 10 + Ignem 8 + Stamina 2 + the covenant's aura 3.
    assert "Casting Score 23 + stress die 4 = Casting Total 27" in said


def test_values_with_no_advanced_toggle_cast_in_the_caster_s_aura():
    saga, magus, _grog = _saga()
    # As form_spec.result gives them for a form drawn without the toggle.
    finished = {k: v for k, v in _values(saga, magus).items() if k not in ADVANCED_ONLY}
    assert "Casting Score 23 + stress die" in cast_spell.live(saga, finished)


def test_advanced_rows_count_once_shown():
    saga, magus, _grog = _saga()
    line = cast_spell.live(saga, _values(saga, magus, advanced=True, aura=5))
    assert "Casting Score 25 + stress die" in line


def test_only_characters_with_arts_cast():
    saga, magus, _grog = _saga()
    assert cast_spell.casters(saga, magus) == [magus]


def test_the_live_line_shows_the_casting_score_and_penetration_bonus():
    saga, magus, _grog = _saga()
    line = cast_spell.live(saga, _values(saga, magus, target="g"))
    # Creo 10 + Ignem 8 + Stamina 2 + aura 3 = 23.
    assert "Casting Score 23 + stress die" in line
    assert "level 20" in line
    assert "Penetration bonus 2" in line
    assert "no Magic Resistance" in line


def test_it_is_placed_beside_known_spells_for_a_character_with_arts():
    saga, magus, grog = _saga()
    assert menu.lives_at("cast_spell", NodeKind.CHARACTER, "Known Spells")
    assert more.REGISTRY["cast_spell"].label == "Cast a Spell"
    assert more.available("cast_spell", Page(saga, NodeKind.CHARACTER, character=magus))
    assert not more.available(
        "cast_spell", Page(saga, NodeKind.CHARACTER, character=grog)
    )
    form = menu.command(Page(saga, NodeKind.CHARACTER, character=magus), "cast_spell")
    assert form.title.startswith("Cast a Spell")


def _chosen_page(saga: Saga, magus: Character, row: int | None) -> Page:
    """The character's page with Known Spells' row `row` chosen."""
    return Page(
        saga,
        NodeKind.CHARACTER,
        character=magus,
        rows=lambda section: row if section == "section-known-spells" else None,
    )


def test_it_opens_on_the_spell_chosen_in_known_spells():
    saga, magus, _grog = _saga()
    form = menu.command(_chosen_page(saga, magus, 1), "cast_spell")
    assert isinstance(form, Form)
    fields = {f.key: f for f in form.fields()}
    assert fields[cast_spell.spell_key(magus)].value == "tire"


def test_a_chosen_ritual_leaves_it_on_the_first_spell():
    saga, magus, _grog = _saga()
    saga.spells.append(Spell("ward", "A Ward", "Rego", "Vim", level=20, ritual=True))
    magus.spells_known.append(KnownSpell("ward"))
    form = menu.command(_chosen_page(saga, magus, 2), "cast_spell")
    assert isinstance(form, Form)
    fields = {f.key: f for f in form.fields()}
    assert fields[cast_spell.spell_key(magus)].value == "bolt"


def _opening(form: Form) -> dict[str, Any]:
    """The form's fields as it opens, by key, with their starting values."""
    return {f.key: f.value for f in form.fields()}


def test_from_a_row_the_caster_and_spell_are_settled_and_not_shown():
    saga, magus, _grog = _saga()
    form = cast_spell.spell_form(saga, magus, "tire")
    shown = _opening(form)
    assert not {"caster", "how", cast_spell.spell_key(magus)} & set(shown)
    assert {"target", "aura", "aura_realm"} <= set(shown)
    full = _values(saga, magus) | {cast_spell.spell_key(magus): "tire"}
    assert form.validate is not None and form.validate(shown) is None
    assert form.live is not None
    assert form.live(shown) == cast_spell.live(saga, full)


def test_from_a_row_it_casts_as_the_full_form_does(monkeypatch: Any):
    saga, magus, _grog = _saga()
    monkeypatch.setattr(cast_spell.table_rolls, "dice", lambda: _Dice(4))
    form = cast_spell.spell_form(saga, magus, "bolt")
    said = " ".join(str(line) for line in form.apply(_opening(form)))
    assert "Flambeau casts Pilum of Fire: 27 against level 20." in said


def test_from_a_row_a_spell_that_can_t_be_cast_says_why():
    saga, magus, _grog = _saga()
    saga.spells.append(Spell("wards", "Wards", "Rego", "Vim", level=None))
    magus.spells_known.append(KnownSpell("wards"))
    form = cast_spell.spell_form(saga, magus, "wards")
    assert form.validate is not None
    assert "level" in (form.validate(_opening(form)) or "")


# -- Formulaic -----------------------------------------------------------------


def test_a_formulaic_spell_is_cast_at_its_casting_total():
    saga, magus, _grog = _saga()
    lines = cast_spell.cast(saga, _values(saga, magus), _Dice(4))
    said = " ".join(lines)
    assert "Casting Score 23 + stress die 4 = Casting Total 27" in said
    assert "Flambeau casts Pilum of Fire: 27 against level 20." in said


def test_a_formulaic_spell_short_by_ten_or_less_costs_a_fatigue_level():
    saga, magus, _grog = _saga()
    magus.arts["creo"] = ArtScore(xp=art_xp(2))  # score 2 + 8 + 2 + 3 = 15
    said = " ".join(cast_spell.cast(saga, _values(saga, magus), _Dice(2)))
    assert "17 against level 20" in said
    assert "spends a Fatigue level" in said
    assert magus.fatigue_level == "winded"


def test_a_botched_spell_warps_its_caster_a_point_a_zero():
    saga, magus, _grog = _saga()
    # A 0 on the stress die, then a 0 on the one botch die (DE p. 228).
    said = " ".join(cast_spell.cast(saga, _values(saga, magus), _Dice(0, 0)))
    # Its 0 is twenty short of level 20: it fails, for a Fatigue level, and
    # the storyguide decides what it does (DE pp. 213, 227).
    assert (
        "Flambeau fails to cast Pilum of Fire: 0 against level 20. "
        "Botched: the storyguide decides what the spell does."
    ) in said
    assert "spends a Fatigue level" in said
    assert "Flambeau gains 1 Warping Point from the botch" in said
    assert magus.aging.warping_points == 1
    assert magus.diary[-1].name == "Warping +1"
    assert "Flambeau gains 1 Warping Point from the botch." in magus.diary[-1].details
    # One point: no Twilight for a magus who isn't Twilight Prone.
    assert "regains control" not in said


def _asked(result: Any) -> Form:
    """The Wizard's Twilight question a botched casting ends with."""
    assert isinstance(result, Then)
    assert isinstance(result.step, Form)
    return result.step


def _answering(form: Form, answer: str) -> Any:
    values = {f.key: f.value for f in form.fields()}
    return form.apply(values | {"answer": answer})


def test_two_zeros_on_a_botch_risk_twilight(monkeypatch: Any):
    saga, magus, _grog = _saga()
    monkeypatch.setattr(cast_spell.rules, "botch_dice", lambda *_: 2)
    # The casting's 0, two 0s on the botch dice; then Twilight: Stamina 2 +
    # die 9 against Warping Score 0 + 2 points + aura 3 + die 0 (DE p. 228).
    result = cast_spell.cast(saga, _values(saga, magus), _Dice(0, 0, 0, 9, 0))
    assert isinstance(result, Then)
    assert "Flambeau gains 2 Warping Points from the botch" in " ".join(result.told)
    said = " ".join(_answering(_asked(result), warping_response.RESIST))
    assert "The magus regains control in two minutes." in said


def test_a_twilight_prone_magus_risks_twilight_on_one_zero():
    saga, magus, _grog = _saga()
    magus.virtues_flaws = [VirtueFlawInstance("vf_twilight_prone")]
    result = cast_spell.cast(saga, _values(saga, magus), _Dice(0, 0, 9, 0))
    said = " ".join(_answering(_asked(result), warping_response.RESIST))
    assert "The magus regains control in two minutes." in said  # DE p. 148


def test_a_botch_that_risks_twilight_asks_resist_or_enter_resist_first(
    monkeypatch: Any,
):
    saga, magus, _grog = _saga()
    monkeypatch.setattr(cast_spell.rules, "botch_dice", lambda *_: 2)
    asked = _asked(cast_spell.cast(saga, _values(saga, magus), _Dice(0, 0, 0)))
    fields = {f.key: f for f in asked.fields()}
    assert asked.title == "Wizard's Twilight"
    assert fields["answer"].value == warping_response.RESIST
    assert [v for _label, v in fields["answer"].options] == [
        warping_response.RESIST,
        warping_response.ENTER,
    ]
    shown = "\n".join(str(f.value) for f in asked.fields() if f.kind == "info")
    assert "Botched: the storyguide decides what the spell does." in shown
    assert "Flambeau's Warping Score is now 0." in shown
    assert "DE p. 228" in shown
    # The points are already the magus's, the roll not yet made.
    assert magus.aging.warping_points == 2
    assert "regains control" not in magus.diary[-1].details


def test_entering_twilight_after_a_botch_makes_no_roll_to_avoid_it(
    monkeypatch: Any,
):
    saga, magus, _grog = _saga()
    monkeypatch.setattr(cast_spell.rules, "botch_dice", lambda *_: 2)
    result = cast_spell.cast(saga, _values(saga, magus), _Dice(0, 0, 0, 4, 3, 3))
    said = _answering(_asked(result), warping_response.ENTER)
    assert said[0] == "The magus chooses to enter Twilight."
    assert not any(line.startswith("Avoiding Twilight") for line in said)
    assert magus.diary[-1].name == "Wizard's Twilight"


def test_closing_the_twilight_question_resists(monkeypatch: Any):
    saga, magus, _grog = _saga()
    monkeypatch.setattr(cast_spell.rules, "botch_dice", lambda *_: 2)
    result = cast_spell.cast(saga, _values(saga, magus), _Dice(0, 0, 0, 9, 0))
    outcome = commands.drive(_asked(result), lambda _q: commands.CANCELLED)
    assert isinstance(outcome, commands.Finished)
    assert isinstance(outcome.end, list)
    said = " ".join(str(line) for line in outcome.end)
    assert "Avoiding Twilight" in said
    assert "The magus regains control in two minutes." in said


def test_closing_the_question_once_the_magus_is_gone_says_so(monkeypatch: Any):
    saga, magus, _grog = _saga()
    monkeypatch.setattr(cast_spell.rules, "botch_dice", lambda *_: 2)
    result = cast_spell.cast(saga, _values(saga, magus), _Dice(0, 0, 0, 9, 0))
    saga.characters.remove(magus)
    outcome = commands.drive(_asked(result), lambda _q: commands.CANCELLED)
    assert isinstance(outcome, commands.Finished)
    assert isinstance(outcome.end, list) and outcome.end


def test_the_question_shows_the_casting_s_dice(monkeypatch: Any):
    saga, magus, _grog = _saga()
    monkeypatch.setattr(cast_spell.rules, "botch_dice", lambda *_: 2)
    monkeypatch.setattr(table_rolls, "plain_source", lambda: _Dice(0, 0, 0))
    form = cast_spell.cast_form(saga, magus)
    result = form.apply({f.key: f.value for f in form.fields()})
    assert isinstance(result, Then)
    assert result.told[-1].startswith("Stress die 0")
    shown = {f.key: f.value for f in _asked(result).fields()}["_said"]
    assert result.told[-1] in str(shown)


def test_at_a_session_twilight_is_seen_as_the_casting_was_and_rolled_unconscious(
    monkeypatch: Any,
):
    from tests.test_chronicle import Faces

    saga, magus, _grog = _saga()
    monkeypatch.setattr(cast_spell.rules, "botch_dice", lambda *_: 2)
    _session(saga, monkeypatch)
    faces = Faces(0, 0, 0, *[3] * 10)
    monkeypatch.setattr(table_rolls, "host_source", lambda: faces)
    form = cast_spell.cast_form(saga, magus)
    values = {f.key: f.value for f in form.fields()}
    result = form.apply(values | {table_rolls.VISIBILITY: chronicle.PRIVATE})
    # Twilight comes upon them whether or not they can act.
    magus.fatigue_level = "unconscious"
    _answering(_asked(result), warping_response.RESIST)
    book = chronicle.read(saga, saga.sessions[0])
    cast, twilight = [e for e in book.entries if e.kind == chronicle.FORM_ROLL]
    assert twilight.body["form"] == "Wizard's Twilight"
    assert twilight.audience == cast.audience
    assert cast.audience != chronicle.table()


def test_a_row_s_cast_asks_about_twilight_too(monkeypatch: Any):
    from ars_magica_manager.forms import row_cast

    saga, magus, _grog = _saga()
    monkeypatch.setattr(cast_spell.rules, "botch_dice", lambda *_: 2)
    monkeypatch.setattr(table_rolls, "plain_source", lambda: _Dice(0, 0, 0, 9, 0))
    form = row_cast.row_cast(saga, magus, "bolt")
    assert isinstance(form, Form)
    result = form.apply({f.key: f.value for f in form.fields()})
    said = " ".join(_answering(_asked(result), warping_response.RESIST))
    assert "The magus regains control in two minutes." in said


def test_a_botch_refused_at_a_session_keeps_no_warping_and_asks_nothing(
    monkeypatch: Any,
):
    """A casting whose roll can't be kept in the Chronicle didn't happen:
    its botch's Warping isn't kept, and no Twilight is asked."""
    from tests.test_chronicle import Faces

    saga, magus, _grog = _saga()
    monkeypatch.setattr(cast_spell.rules, "botch_dice", lambda *_: 2)
    _session(saga, monkeypatch)
    monkeypatch.setattr(table_rolls, "host_source", lambda: Faces(0, 0, 0))
    monkeypatch.setattr(
        table_rolls.HostRoll, "finish", lambda *_a: "The Chronicle couldn't be saved."
    )
    form = cast_spell.cast_form(saga, magus)
    values = {f.key: f.value for f in form.fields()}
    result = form.apply(values | {table_rolls.VISIBILITY: chronicle.PUBLIC})
    assert isinstance(result, list)
    assert "The roll isn't in the Chronicle" in " ".join(result)
    assert magus.aging.warping_points == 0
    assert magus.aging.warping_realms == {}
    assert not any(e.name.startswith("Warping") for e in magus.diary)


def test_a_botch_below_twilight_asks_nothing():
    saga, magus, _grog = _saga()
    said = cast_spell.cast(saga, _values(saga, magus), _Dice(0, 0))
    assert isinstance(said, list)


def test_at_a_session_twilight_is_its_own_table_roll(monkeypatch: Any):
    saga, magus, _grog = _saga()
    monkeypatch.setattr(cast_spell.rules, "botch_dice", lambda *_: 2)
    from tests.test_chronicle import Faces

    _session(saga, monkeypatch)
    # The host's dice, drawn by both rolls in turn: the casting's 0 and two
    # botch 0s; then Twilight's simple die and comprehension.
    faces = Faces(0, 0, 0, 4, 3, 3, 3, 3)
    monkeypatch.setattr(table_rolls, "host_source", lambda: faces)
    form = cast_spell.cast_form(saga, magus)
    values = {f.key: f.value for f in form.fields()}
    result = form.apply(values | {table_rolls.VISIBILITY: chronicle.PUBLIC})
    _answering(_asked(result), warping_response.ENTER)
    book = chronicle.read(saga, saga.sessions[0])
    cast, twilight = [e for e in book.entries if e.kind == chronicle.FORM_ROLL]
    assert cast.body["form"].startswith("Cast a Spell")
    assert "Flambeau gains 2 Warping Points" in " ".join(cast.body["lines"])
    assert twilight.body["form"] == "Wizard's Twilight"
    assert "The magus chooses to enter Twilight." in twilight.body["lines"]


def test_a_caster_with_a_might_score_is_immune_to_a_botch_s_warping():
    saga, magus, _grog = _saga()
    magus.magic_might = 10
    said = " ".join(cast_spell.cast(saga, _values(saga, magus), _Dice(0, 0)))
    assert "Flambeau is immune to Warping (a Might score)." in said
    assert magus.aging.warping_points == 0


def test_a_botched_aim_doesn_t_warp():
    # Aiming rolls aren't mystical rolls for Warping (DE p. 122).
    saga, magus, _grog = _saga()
    values = _values(saga, magus, target=cast_spell.OTHER, defence=3, aimed=True)
    said = " ".join(cast_spell.cast(saga, values, _Dice(4, 0, 0)))
    assert "Aiming: +4 + a botch" in said
    assert magus.aging.warping_points == 0


def test_a_non_fatiguing_spontaneous_spell_can_t_botch_or_warp():
    saga, magus, _grog = _saga()
    values = _values(
        saga,
        magus,
        how=cast_spell.SPONTANEOUS,
        technique="Creo",
        form="Ignem",
        level=5,
        fatiguing=False,
    )
    cast_spell.cast(saga, values, _Dice(0, 0))
    assert magus.aging.warping_points == 0


def test_a_botched_spontaneous_spell_warps_too():
    saga, magus, _grog = _saga()
    values = _values(
        saga,
        magus,
        how=cast_spell.SPONTANEOUS,
        technique="Creo",
        form="Ignem",
        level=10,
        fatiguing=True,
    )
    cast_spell.cast(saga, values, _Dice(0, 0))
    assert magus.aging.warping_points == 1


def test_a_zero_with_no_zero_on_the_botch_die_doesn_t_warp():
    saga, magus, _grog = _saga()
    cast_spell.cast(saga, _values(saga, magus), _Dice(0, 3, 4))
    assert magus.aging.warping_points == 0


def test_a_formulaic_spell_short_by_more_than_ten_fails():
    saga, magus, _grog = _saga()
    magus.arts["creo"] = ArtScore(xp=art_xp(0))
    magus.arts["ignem"] = ArtScore(xp=art_xp(0))
    said = " ".join(cast_spell.cast(saga, _values(saga, magus), _Dice(2)))
    assert "fails to cast Pilum of Fire" in said
    # It still costs a Fatigue level (DE p. 213).
    assert "spends a Fatigue level" in said
    assert magus.fatigue_level == "winded"


def test_the_caster_s_virtues_and_flaws_change_what_casting_costs():
    saga, magus, _grog = _saga()
    magus.virtues_flaws = [VirtueFlawInstance("vf_enfeebled")]
    values = _values(
        saga,
        magus,
        how=cast_spell.SPONTANEOUS,
        technique="Creo",
        form="Ignem",
        level=10,
        fatiguing=True,
    )
    said = " ".join(cast_spell.cast(saga, values, _Dice(5)))
    assert "spends 2 Fatigue levels" in said
    assert magus.fatigue_level == "weary"


# -- Penetration ---------------------------------------------------------------


def test_a_spell_penetrates_a_target_s_typed_magic_resistance():
    saga, magus, _grog = _saga()
    values = _values(saga, magus, target=cast_spell.OTHER, resistance=8)
    # 23 + 4 = 27; Penetration 27 + 2 - 20 = 9 beats 8.
    said = " ".join(cast_spell.cast(saga, values, _Dice(4, 5, 5)))
    assert "Penetration 9 against Magic Resistance 8" in said
    assert "Pilum of Fire takes The target" in said


def test_a_spell_that_doesn_t_beat_magic_resistance_is_resisted():
    saga, magus, _grog = _saga()
    values = _values(saga, magus, target=cast_spell.OTHER, resistance=9)
    said = " ".join(cast_spell.cast(saga, values, _Dice(4)))
    assert "The target resists Pilum of Fire" in said


def test_a_magic_resistance_of_0_still_needs_a_penetration_of_1():
    saga, magus, _grog = _saga()
    magus.arts["creo"] = ArtScore(xp=art_xp(3))  # score 3 + 8 + 2 + 3 = 16
    # 16 + 2 = 18; Penetration 18 + 2 - 20 = 0 (DE p. 221).
    values = _values(saga, magus, target=cast_spell.OTHER, resistance=0)
    said = " ".join(cast_spell.cast(saga, values, _Dice(2)))
    assert "Penetration 0 against Magic Resistance 0" in said
    assert "The target resists Pilum of Fire" in said
    blank = _values(saga, magus, target=cast_spell.OTHER, resistance=None)
    said = " ".join(cast_spell.cast(saga, blank, _Dice(2, 5, 5)))
    assert "Penetration 0 against no Magic Resistance" in said
    assert "Pilum of Fire takes The target" in said


def test_a_magus_target_resists_with_form_and_parma():
    saga, magus, _grog = _saga()
    rival = Character(
        id="r",
        name="Rival",
        type="magus",
        arts={"ignem": ArtScore(xp=art_xp(5))},
        abilities=[Ability("Parma Magica", xp=ability_xp(2))],
    )
    saga.characters.append(rival)
    values = _values(saga, magus, target="r")
    said = " ".join(cast_spell.cast(saga, values, _Dice(4)))
    # Ignem 5 + Parma 2 x 5 = 15, + the aura's 3 for a magus: more than 9.
    assert "Rival resists Pilum of Fire" in said


def test_the_spell_s_damage_lands_on_a_character_it_penetrates():
    saga, magus, _grog = _saga()
    _confirming(saga, False)
    values = _values(saga, magus, target="g")
    # Cast 4; Damage 15 + 9 = 24 against Soak 0 + 2 = 2: 22 through.
    said = cast_spell.cast(saga, values, _Dice(4, 9, 2))
    assert isinstance(said, list)
    assert "Damage 24 against Soak 2: 22 through" in " ".join(said)
    assert "Pilum of Fire takes Bertrand: Bertrand is killed." in " ".join(said)


def test_armour_doesnt_count_against_damage_that_says_so():
    saga, magus, grog = _saga()
    _confirming(saga, False)
    grog.inventory = [
        Possession(id="a", kind="armor", name="Chain", armor_protection=6, load=6)
    ]
    saga.spells[0].effects = [
        SpellEffect(spell_effects.DAMAGE, amount=15, no_armour=True)
    ]
    values = _values(saga, magus, target="g")
    # As above: the Chain's 6 is left out of Bertrand's Soak.
    said = cast_spell.cast(saga, values, _Dice(4, 9, 2))
    assert isinstance(said, list)
    assert "Armour doesn't count (Soak -6)" in " ".join(said)
    assert "Damage 24 against Soak 2: 22 through" in " ".join(said)


# -- Spontaneous ---------------------------------------------------------------


def test_a_fatiguing_spontaneous_spell_halves_score_and_die_for_a_fatigue_level():
    saga, magus, _grog = _saga()
    values = _values(
        saga,
        magus,
        how=cast_spell.SPONTANEOUS,
        technique="Creo",
        form="Ignem",
        level=10,
        fatiguing=True,
    )
    said = " ".join(cast_spell.cast(saga, values, _Dice(5)))
    # Spontaneous: Creo 10 + Ignem 8 + Stamina 2 + aura 3 = 23; (23 + 5) / 2.
    assert "(Casting Score 23 + stress die 5) × ½ = Casting Total 14" in said
    assert "spends a Fatigue level" in said
    assert magus.fatigue_level == "winded"


def test_a_non_fatiguing_spontaneous_spell_is_a_fifth_of_the_score_with_no_die():
    saga, magus, _grog = _saga()
    values = _values(
        saga,
        magus,
        how=cast_spell.SPONTANEOUS,
        technique="Creo",
        form="Ignem",
        level=5,
        fatiguing=False,
    )
    said = " ".join(cast_spell.cast(saga, values, _Dice()))
    assert "Casting Score 23 × ⅕ = Casting Total 4" in said
    assert "falls short of level 5 (4)" in said
    assert magus.fatigue_level == "fresh"


# -- aiming --------------------------------------------------------------------


def test_an_aimed_spell_ignores_magic_resistance_and_rolls_against_defence():
    saga, magus, _grog = _saga()
    values = _values(
        saga, magus, target=cast_spell.OTHER, resistance=50, defence=3, aimed=True
    )
    # Cast 4; Aiming: Perception 1 + Finesse 3 = 4 + 6 = 10 against 3 + 2.
    said = " ".join(cast_spell.cast(saga, values, _Dice(4, 6, 2, 5, 5)))
    assert "Aiming: +4 + stress die 6 = 10" in said
    assert "Defence: +3 + stress die 2 = 5" in said
    assert "resists" not in said
    assert "Pilum of Fire takes The target" in said


def test_an_aimed_spell_that_doesn_t_beat_defence_misses():
    saga, magus, _grog = _saga()
    values = _values(saga, magus, target=cast_spell.OTHER, defence=9, aimed=True)
    said = " ".join(cast_spell.cast(saga, values, _Dice(4, 3, 8)))
    assert "Pilum of Fire misses The target." in said


# -- effects -------------------------------------------------------------------


def _tiring(saga: Saga, magus: Character) -> dict[str, Any]:
    """Weight of a Thousand Hells at Bertrand: a Fatigue level, no dice
    besides the casting's."""
    return _values(saga, magus, **{cast_spell.spell_key(magus): "tire"}, target="g")


def _confirming(saga: Saga, on: bool) -> None:
    saga.rule_options = {options.CONFIRM_SPELL_EFFECTS: on}


def test_with_confirming_off_the_effects_land_at_once():
    saga, magus, grog = _saga()
    _confirming(saga, False)
    said = " ".join(cast_spell.cast(saga, _tiring(saga, magus), _Dice(4)))
    assert "Weight of a Thousand Hells takes Bertrand" in said
    assert grog.fatigue_level == "winded"


def test_with_confirming_on_the_storyguide_ticks_the_effects_that_land():
    saga, magus, grog = _saga()
    _confirming(saga, True)
    then = cast_spell.cast(saga, _tiring(saga, magus), _Dice(4))
    assert isinstance(then, Then) and isinstance(then.step, Form)
    assert grog.fatigue_level == "fresh"
    values = {f.key: f.value for f in then.step.fields()}
    assert values["effect_0"] is True
    then.step.apply(values | {"effect_0": False})
    assert grog.fatigue_level == "fresh"
    then.step.apply(values)
    assert grog.fatigue_level == "winded"


def test_with_confirming_on_the_casting_says_the_effects_wait_for_the_storyguide():
    # Unticked or cancelled, they never land: the line said before the
    # tick mustn't say they did.
    saga, magus, _grog = _saga()
    _confirming(saga, True)
    then = cast_spell.cast(saga, _tiring(saga, magus), _Dice(4))
    assert isinstance(then, Then) and isinstance(then.step, Form)
    above = {f.key: f.value for f in then.step.fields()}["_roll"]
    assert above.startswith(
        "Weight of a Thousand Hells takes Bertrand: Bertrand loses 1 Fatigue "
        "level, for the storyguide to confirm.\n"
    )


def _mending(saga: Saga, magus: Character) -> dict[str, Any]:
    """Mending Touch at Bertrand: heals a Light Wound from injury."""
    saga.spells.append(
        Spell(
            "mend",
            "Mending Touch",
            "Creo",
            "Corpus",
            level=5,
            effects=[SpellEffect("healing", wound="light", sources=["injury"])],
        )
    )
    magus.spells_known.append(KnownSpell("mend"))
    return _values(saga, magus, **{cast_spell.spell_key(magus): "mend"}, target="g")


def test_healing_with_no_wound_it_reaches_says_so_as_it_lands():
    saga, magus, _grog = _saga()
    _confirming(saga, False)
    said = " ".join(cast_spell.cast(saga, _mending(saga, magus), _Dice(4)))
    assert "Bertrand has no Light Wound or less from injury to heal." in said


def test_confirmed_healing_with_no_wound_it_reaches_says_so():
    saga, magus, _grog = _saga()
    _confirming(saga, True)
    then = cast_spell.cast(saga, _mending(saga, magus), _Dice(4))
    assert isinstance(then, Then) and isinstance(then.step, Form)
    said = then.step.apply({f.key: f.value for f in then.step.fields()})
    assert isinstance(said, list)
    assert said == ["Bertrand has no Light Wound or less from injury to heal."]


def test_a_typed_target_s_effects_are_said_not_kept():
    saga, magus, _grog = _saga()
    _confirming(saga, True)
    values = _values(
        saga, magus, **{cast_spell.spell_key(magus): "tire"}, target=cast_spell.OTHER
    )
    said = cast_spell.cast(saga, values, _Dice(4))
    assert isinstance(said, list)
    assert "Weight of a Thousand Hells takes The target" in " ".join(said)


def _session(saga: Saga, monkeypatch: Any, *faces: int) -> chronicle.Chronicle:
    from tests.test_chronicle import Faces

    saga.players = [Player("ana", "Ana")]
    saga.sessions = [
        Session(
            "s1", coming=["ana"], castings=[Casting(player_id="ana", character_id="m")]
        )
    ]
    book = chronicle.begin(saga, saga.sessions[0], by=viewing.HOST)
    monkeypatch.setattr(table_rolls, "host_source", lambda: Faces(*faces))
    return book


def _cast_at_table(
    saga: Saga, magus: Character, spell: str = "tire"
) -> chronicle.Entry:
    form = cast_spell.cast_form(saga, magus)
    values = {f.key: f.value for f in form.fields()}
    values |= {cast_spell.spell_key(magus): spell, "target": "g"}
    form.apply(values | {table_rolls.VISIBILITY: chronicle.PUBLIC})
    book = chronicle.read(saga, saga.sessions[0])
    return [e for e in book.entries if e.kind == chronicle.FORM_ROLL][-1]


def test_at_a_session_the_effects_wait_on_the_roll_for_the_storyguide(
    monkeypatch: Any,
):
    saga, magus, grog = _saga()
    _confirming(saga, True)
    book = _session(saga, monkeypatch, 4)
    entry = _cast_at_table(saga, magus)
    assert entry.body["target"] == "g"
    assert [h["fatigue"] for h in entry.body["pending"]] == [1]
    assert grog.fatigue_level == "fresh"
    assert cast_posts.waiting(saga, book) == {entry.number}
    confirm = cast_posts.confirm_effects(saga, book, entry.number)
    assert isinstance(confirm, Form)
    confirm.apply({f.key: f.value for f in confirm.fields()})
    assert grog.fatigue_level == "winded"
    book.refresh()
    [effects] = [e for e in book.entries if e.kind == chronicle.SPELL_EFFECTS]
    assert effects.body["roll"] == entry.number
    assert cast_posts.waiting(saga, book) == set()
    # Struck, what landed is taken back.
    free_roll.strike_form(
        book, saga.sessions[0], entry.number, viewing.HOST, saga
    ).apply({"reason": "Wrong spell"})
    assert grog.fatigue_level == "fresh"


def test_at_a_session_with_confirming_off_a_strike_takes_the_effects_back(
    monkeypatch: Any,
):
    saga, magus, grog = _saga()
    _confirming(saga, False)
    book = _session(saga, monkeypatch, 4)
    entry = _cast_at_table(saga, magus)
    assert "pending" not in entry.body
    assert grog.fatigue_level == "winded"
    assert cast_posts.waiting(saga, book) == set()
    free_roll.strike_form(
        book, saga.sessions[0], entry.number, viewing.HOST, saga
    ).apply({"reason": "Wrong spell"})
    assert grog.fatigue_level == "fresh"
    # The caster's own Fatigue isn't given back.
    assert magus.fatigue_level == "fresh"


def _bear(saga: Saga, magus: Character) -> None:
    saga.spells.append(
        Spell(
            "bear",
            "Gift of the Bear's Fortitude",
            "Muto",
            "Corpus",
            level=5,
            duration="Sun",
            effects=[
                SpellEffect(
                    spell_effects.CONDITION,
                    condition="Bear's Fortitude",
                    modifiers=[Modifier(applies_to="soak", amount=3)],
                )
            ],
        )
    )
    magus.spells_known.append(KnownSpell("bear"))


def _strike(book: chronicle.Chronicle, saga: Saga, entry: chronicle.Entry) -> None:
    free_roll.strike_form(
        book, saga.sessions[0], entry.number, viewing.HOST, saga
    ).apply({"reason": "Cast once"})


def test_casting_again_refreshes_the_condition_and_a_strike_gives_it_back(
    monkeypatch: Any,
):
    saga, magus, grog = _saga()
    _confirming(saga, False)
    _bear(saga, magus)
    book = _session(saga, monkeypatch, 4, 4, 4, 4)
    _cast_at_table(saga, magus, "bear")
    [first] = grog.conditions
    second = _cast_at_table(saga, magus, "bear")
    [held] = grog.conditions
    assert held.id != first.id
    _strike(book, saga, second)
    assert grog.conditions == [first]


def test_striking_both_castings_leaves_no_condition(monkeypatch: Any):
    saga, magus, grog = _saga()
    _confirming(saga, False)
    _bear(saga, magus)
    book = _session(saga, monkeypatch, 4, 4, 4, 4)
    first = _cast_at_table(saga, magus, "bear")
    second = _cast_at_table(saga, magus, "bear")
    _strike(book, saga, first)
    assert len(grog.conditions) == 1
    _strike(book, saga, second)
    assert grog.conditions == []


def test_a_struck_roll_s_effects_wait_no_more(monkeypatch: Any):
    saga, magus, _grog = _saga()
    _confirming(saga, True)
    book = _session(saga, monkeypatch, 4)
    entry = _cast_at_table(saga, magus)
    free_roll.strike_form(
        book, saga.sessions[0], entry.number, viewing.HOST, saga
    ).apply({"reason": "Wrong spell"})
    assert cast_posts.waiting(saga, book) == set()
    assert isinstance(cast_posts.confirm_effects(saga, book, entry.number), Refuse)


def test_a_session_begun_while_the_form_is_open_loses_no_effects(
    monkeypatch: Any,
):
    saga, magus, grog = _saga()
    _confirming(saga, True)
    # Opened off the table, the form rolls its own dice (`plain_source`),
    # not the host's: they're fixed before it's built, or now and then it
    # botches and lands nothing. The host's would botch.
    monkeypatch.setattr(table_rolls, "plain_source", lambda: _Dice(4))
    form = cast_spell.cast_form(saga, magus)
    values = {f.key: f.value for f in form.fields()}
    values |= {cast_spell.spell_key(magus): "tire", "target": "g"}
    _session(saga, monkeypatch, 0, 0)
    then = form.apply(values)
    # Opened off the table, it is cast off the table: the effects are ticked.
    assert isinstance(then, Then) and isinstance(then.step, Form)
    then.step.apply({f.key: f.value for f in then.step.fields()})
    assert grog.fatigue_level == "winded"


def test_effects_landed_at_once_are_taken_back_when_the_roll_isn_t_kept(
    monkeypatch: Any,
):
    saga, magus, grog = _saga()
    _confirming(saga, False)
    _session(saga, monkeypatch, 4)
    monkeypatch.setattr(
        table_rolls.HostRoll, "finish", lambda *_a: "The Chronicle couldn't be saved."
    )
    form = cast_spell.cast_form(saga, magus)
    values = {f.key: f.value for f in form.fields()}
    values |= {cast_spell.spell_key(magus): "tire", "target": "g"}
    said = " ".join(form.apply(values | {table_rolls.VISIBILITY: chronicle.PUBLIC}))
    assert "The roll isn't in the Chronicle" in said
    assert grog.fatigue_level == "fresh"


def test_confirmed_effects_not_posted_are_taken_back_and_still_wait(
    monkeypatch: Any,
):
    saga, magus, grog = _saga()
    _confirming(saga, True)
    book = _session(saga, monkeypatch, 4)
    entry = _cast_at_table(saga, magus)
    confirm = cast_posts.confirm_effects(saga, book, entry.number)
    assert isinstance(confirm, Form)

    def unsaved(*_args: Any, **_kw: Any) -> Any:
        raise OSError("disk full")

    with monkeypatch.context() as patched:
        patched.setattr(chronicle.Chronicle, "add", unsaved)
        said = " ".join(confirm.apply({f.key: f.value for f in confirm.fields()}))
    assert "they couldn't be saved" in said
    assert grog.fatigue_level == "fresh"
    assert cast_posts.waiting(saga, book) == {entry.number}


def test_at_a_session_the_caster_is_the_one_the_form_opened_on(
    monkeypatch: Any,
):
    saga, magus, _grog = _saga()
    other = Character(id="o", name="Other", type="magus", arts=dict(magus.arts))
    saga.characters.append(other)
    assert len(cast_spell.casters(saga, magus)) == 2
    _session(saga, monkeypatch, 4)
    [caster] = [f for f in cast_spell.fields(saga, magus) if f.key == "caster"]
    assert caster.options == [("Flambeau", "m")]


class _SeatRoll:
    """A seat's form roll: the host's dice, and what the form finished with."""

    def __init__(self) -> None:
        from tests.test_chronicle import Faces

        self.dice = Faces(4)
        self.kept: Any = None

    def finish(self, lines: list[str], kept: Any = None) -> str | None:
        self.kept = kept
        return None

    def cancel(self) -> None:
        pass


class _Seat:
    def __init__(self) -> None:
        self.roll = _SeatRoll()

    def open_form_roll(self, opening: Any, entered: Any = None) -> _SeatRoll:
        return self.roll

    def held(self) -> None:
        """No Chronicle held here: the host keeps it."""


def test_at_a_seat_the_effects_always_wait_and_nothing_lands_there(
    monkeypatch: Any,
):
    saga, magus, grog = _saga()
    _confirming(saga, False)
    _session(saga, monkeypatch, 4)
    form = cast_spell.cast_form(saga, magus)
    values = {f.key: f.value for f in form.fields()}
    values |= {cast_spell.spell_key(magus): "tire", "target": "g"}
    seat = _Seat()
    monkeypatch.setattr(at_table, "seat", lambda: seat)
    said = form.apply(values | {table_rolls.VISIBILITY: chronicle.PUBLIC})
    assert "The storyguide confirms its effects in the Chronicle." in " ".join(said)
    assert grog.fatigue_level == "fresh"
    assert seat.roll.kept["target"] == "g"
    assert [h["fatigue"] for h in seat.roll.kept["pending"]] == [1]


def test_a_seat_s_effects_are_worded_again_by_the_host_and_wait():
    saga, _magus, _grog = _saga()
    sent = {"target": "g", "pending": [{"wound": "", "fatigue": 1, "text": "is fine"}]}
    kept = cast_posts.from_seat(saga, cast_spell.TITLE, json.dumps(sent))
    assert not isinstance(kept, str)
    assert "applied" not in kept
    assert kept["pending"] == [
        {"wound": "", "fatigue": 1, "text": "loses 1 Fatigue level"}
    ]


def test_a_seat_s_healing_keeps_its_wound_sources():
    saga, _magus, grog = _saga()
    heal = spell_effects.worded(
        spell_effects.Harm(heal="light", sources=("injury", "deprivation"))
    )
    sent = cast_posts.for_host(cast_posts.waiting_on(grog, [heal]))
    kept = cast_posts.from_seat(saga, cast_spell.TITLE, sent)
    assert not isinstance(kept, str)
    assert fight_posts.pending(kept) == [heal]


def test_a_seat_sends_a_condition_by_its_spell_and_name_alone():
    _s, _magus, grog = _saga()
    calmed = Condition(
        "Calmed",
        spell_id="calm",
        spell_name="Calm the Mind",
        modifiers=[Modifier(applies_to="casting_total", amount=-1)],
        duration="Sun",
    )
    kept = cast_posts.waiting_on(
        grog, [spell_effects.Harm(text="is Calmed", condition=calmed)]
    )
    sent = json.loads(cast_posts.for_host(kept))
    assert sent["pending"][0]["condition"] == {"spell_id": "calm", "name": "Calmed"}


def test_a_seat_s_condition_is_made_again_from_the_host_s_spell():
    saga, magus, _grog = _saga()
    magus.spells_known.append(KnownSpell("calm"))
    calm = Modifier(applies_to="casting_total", amount=-1)
    saga.spells.append(
        Spell(
            "calm",
            "Calm the Mind",
            "Rego",
            "Mentem",
            level=5,
            duration="Sun",
            effects=[
                SpellEffect(
                    spell_effects.CONDITION, condition="Calmed", modifiers=[calm]
                )
            ],
        )
    )
    forged = {
        "spell_id": "calm",
        "name": "Calmed",
        "modifiers": [{"applies_to": "casting_total", "amount": 50}],
    }
    kept = cast_posts.from_seat(
        saga,
        cast_spell.TITLE,
        json.dumps({"target": "g", "pending": [{"condition": forged}]}),
        by=viewing.HOST,
    )
    assert not isinstance(kept, str)
    [harm] = kept["pending"]
    assert harm["text"] == "is Calmed"
    assert harm["condition"]["modifiers"][0]["amount"] == -1
    assert harm["condition"]["duration"] == "Sun"


def _purification(saga: Saga) -> None:
    saga.spells.append(
        Spell(
            "pfw",
            "Purification of the Festering Wounds",
            "Creo",
            "Corpus",
            level=20,
            duration="Moon",
            effects=[SpellEffect(spell_effects.HEALING, amount=9)],
        )
    )


def test_a_seat_s_aid_is_made_again_from_the_host_s_spell():
    saga, magus, grog = _saga()
    magus.spells_known.append(KnownSpell("pfw"))
    _purification(saga)
    leaves = Condition("", spell_id="pfw", spell_name="Purification", duration="Sun")
    aid = spell_effects.worded(
        spell_effects.Harm(aid=9, condition=spell_effects.aid_condition(leaves, 9))
    )
    sent = cast_posts.for_host(cast_posts.waiting_on(grog, [aid]))
    kept = cast_posts.from_seat(saga, cast_spell.TITLE, sent, by=viewing.HOST)
    assert not isinstance(kept, str)
    [harm] = fight_posts.pending(kept)
    assert (harm.aid, harm.text) == (9, "gets +9 to Recovery rolls")
    assert harm.condition is not None
    assert harm.condition.duration == "Moon"  # the host's, not the seat's
    assert harm.condition.modifiers == [Modifier("magical_aid", amount=9)]


def test_a_seat_s_aid_must_be_its_spell_s():
    saga, _magus, _grog = _saga()
    _purification(saga)
    named = {"spell_id": "pfw", "name": spell_effects.AID_CONDITION}
    sent = {"target": "g", "pending": [{"aid": 15, "condition": named}]}
    assert (
        cast_posts.from_seat(saga, cast_spell.TITLE, json.dumps(sent))
        == "That spell gives no such aid."
    )
    # Aid with no spell's Condition would be kept for good: refused.
    bare = {"target": "g", "pending": [{"aid": 9}]}
    assert (
        cast_posts.from_seat(saga, cast_spell.TITLE, json.dumps(bare))
        == "That spell gives no such aid."
    )


@pytest.mark.parametrize(
    ("sent", "why"),
    [
        ("not json", "The spell's effects aren't readable."),
        ({"target": "nobody", "pending": []}, "The spell's target isn't in the saga."),
        ({"target": "g", "pending": []}, "A spell sends 1 to 8 effects."),
        (
            {"target": "g", "pending": [{"wound": "mortal"}]},
            "A spell's effect names no wound.",
        ),
        (
            {"target": "g", "pending": [{"fatigue": 7}]},
            "A spell's effect is out of range.",
        ),
        (
            {"target": "g", "pending": [{"aid": True}]},
            "The spell's effects aren't readable.",
        ),
        (
            {"target": "g", "pending": [{"wound": "light", "fatigue": 1}]},
            "A spell's effect does one thing.",
        ),
        (
            {
                "target": "g",
                "pending": [{"condition": {"spell_id": "tire", "name": "Glad"}}],
            },
            "That spell leaves no such Condition.",
        ),
        (
            {"target": "g", "pending": [{"heal": "light", "sources": ["fire"]}]},
            "A spell's effect names no wound source.",
        ),
        (
            {
                "target": "g",
                "pending": [{"heal": "light", "sources": ["injury", "injury"]}],
            },
            "A spell's effect names no wound source.",
        ),
        (
            {"target": "g", "pending": [{"aid": 3, "sources": ["injury"]}]},
            "A spell's effect names no wound source.",
        ),
        (
            {"target": "g", "pending": [{"heal": "light", "sources": "injury"}]},
            "The spell's effects aren't readable.",
        ),
    ],
)
def test_a_seat_s_effects_out_of_shape_are_refused(sent: Any, why: str):
    saga, _magus, _grog = _saga()
    text = sent if isinstance(sent, str) else json.dumps(sent)
    assert cast_posts.from_seat(saga, cast_spell.TITLE, text) == why


def test_a_seat_never_reads_the_effects_target_or_what_landed():
    spec = chronicle.KINDS[chronicle.FORM_ROLL]
    assert set(spec.held_back) >= {"target", "pending", "applied"}


# -- problems ------------------------------------------------------------------


def test_a_spontaneous_spell_needs_a_level():
    saga, magus, _grog = _saga()
    values = _values(saga, magus, how=cast_spell.SPONTANEOUS, level=0)
    assert cast_spell.problem(saga, values) == (
        "A spontaneous spell's level is 1 or more."
    )


def _raging(character: Character) -> Character:
    """`character` in the Ríastradh, at Dazed: a level from Unconscious."""
    character.virtues_flaws.append(VirtueFlawInstance(battle_transformation.RIASTRADH))
    virtue_states.enter(character, battle_transformation.RIASTRADH)
    character.fatigue_level = "dazed"
    return character


def test_a_spell_that_knocks_out_ends_the_target_s_riastradh():
    saga, magus, grog = _saga()
    _confirming(saga, False)
    _raging(grog)
    said = " ".join(cast_spell.cast(saga, _tiring(saga, magus), _Dice(4)))
    assert grog.fatigue_level == "unconscious"
    assert "Bertrand's Ríastradh ends (Unconscious)." in said
    assert grog.conditions == []


def test_confirmed_effects_that_knock_out_end_the_riastradh():
    saga, magus, grog = _saga()
    _confirming(saga, True)
    _raging(grog)
    then = cast_spell.cast(saga, _tiring(saga, magus), _Dice(4))
    assert isinstance(then, Then) and isinstance(then.step, Form)
    said = then.step.apply({f.key: f.value for f in then.step.fields()})
    assert said == [
        "Bertrand loses 1 Fatigue level. Bertrand's Ríastradh ends (Unconscious)."
    ]
    assert grog.conditions == []


def test_a_caster_spent_to_unconscious_leaves_their_riastradh():
    saga, magus, _grog = _saga()
    _raging(magus)
    magus.arts["creo"] = ArtScore(xp=art_xp(2))  # short: a Fatigue level
    said = " ".join(cast_spell.cast(saga, _values(saga, magus), _Dice(2)))
    assert magus.fatigue_level == "unconscious"
    assert "Flambeau's Ríastradh ends (Unconscious)." in said
    assert virtue_states.holding(magus, battle_transformation.RIASTRADH) is None


def test_striking_the_spell_gives_the_fatigue_back_but_not_the_riastradh(
    monkeypatch: Any,
):
    saga, magus, grog = _saga()
    _confirming(saga, False)
    _raging(grog)
    book = _session(saga, monkeypatch, 4)
    entry = _cast_at_table(saga, magus)
    assert "Bertrand's Ríastradh ends (Unconscious)." in chronicle.line(entry, {})
    _strike(book, saga, entry)
    assert grog.fatigue_level == "dazed"
    assert grog.conditions == []


def test_a_roll_the_chronicle_refuses_gives_back_the_riastradh_with_the_fatigue(
    monkeypatch: Any,
):
    saga, magus, grog = _saga()
    _confirming(saga, False)
    _raging(grog)
    _session(saga, monkeypatch, 4)
    monkeypatch.setattr(table_rolls.HostRoll, "finish", lambda *a, **k: "Refused.")
    form = cast_spell.cast_form(saga, magus)
    values = {f.key: f.value for f in form.fields()}
    values |= {cast_spell.spell_key(magus): "tire", "target": "g"}
    form.apply(values | {table_rolls.VISIBILITY: chronicle.PUBLIC})
    assert grog.fatigue_level == "dazed"
    assert virtue_states.holding(grog, battle_transformation.RIASTRADH) is not None


def test_confirmed_effects_the_chronicle_refuses_keep_the_riastradh(
    monkeypatch: Any,
):
    saga, magus, grog = _saga()
    _confirming(saga, True)
    _raging(grog)
    book = _session(saga, monkeypatch, 4)
    entry = _cast_at_table(saga, magus)
    confirm = cast_posts.confirm_effects(saga, book, entry.number)
    assert isinstance(confirm, Form)
    monkeypatch.setattr(cast_posts, "_post", lambda *a, **k: "Refused.")
    said = confirm.apply({f.key: f.value for f in confirm.fields()})
    assert "They haven't landed: Confirm them again." in said
    assert grog.fatigue_level == "dazed"
    assert virtue_states.holding(grog, battle_transformation.RIASTRADH) is not None


class _SeatRolls(_Seat):
    """A seat whose form rolls take the host's `faces` in turn, keeping
    the lines each roll finishes with."""

    def __init__(self, *faces: int) -> None:
        from tests.test_chronicle import Faces

        dice = Faces(*faces)
        self.finished: list[list[str]] = []
        outer = self

        class Roll(_SeatRoll):
            def __init__(self) -> None:
                self.dice, self.kept = dice, None

            def finish(self, lines: list[str], kept: Any = None) -> str | None:
                outer.finished.append(list(lines))
                return None

        self.roll = Roll()


def test_closing_the_question_at_a_seat_resists_and_is_kept_at_the_host(
    monkeypatch: Any,
):
    """Closing Wizard's Twilight resists (DE p. 228) at a Remote seat too:
    the roll to avoid it is drawn from the host and kept there."""
    saga, magus, _grog = _saga()
    monkeypatch.setattr(cast_spell.rules, "botch_dice", lambda *_: 2)
    _session(saga, monkeypatch)
    # The casting's 0 and two botch 0s; then Stamina 2 + 9 against 0 + 2
    # points + aura 3 + 0: the magus regains control.
    seat = _SeatRolls(0, 0, 0, 9, 0)
    monkeypatch.setattr(at_table, "seat", lambda: seat)
    form = cast_spell.cast_form(saga, magus)
    values = {f.key: f.value for f in form.fields()}
    result = form.apply(values | {table_rolls.VISIBILITY: chronicle.PUBLIC})
    outcome = commands.drive(_asked(result), lambda _q: commands.CANCELLED)
    assert isinstance(outcome, commands.Finished)
    assert "The magus regains control in two minutes." in " ".join(outcome.end)
    _cast, twilight = seat.finished
    assert any(line.startswith("Avoiding Twilight") for line in twilight)


def test_an_infernalist_s_botched_casting_asks_about_vituperation(monkeypatch: Any):
    """An infernalist may accept Vituperation without the roll to avoid it
    (RoP: The Infernal p. 95): a botch asks, as a magus is about Twilight."""
    from ars_magica_manager.rules import realm_warping

    saga, magus, _grog = _saga()
    magus.virtues_flaws = [VirtueFlawInstance(realm_warping.FALSE_GIFT)]
    monkeypatch.setattr(cast_spell.rules, "botch_dice", lambda *_: 2)
    asked = _asked(cast_spell.cast(saga, _values(saga, magus), _Dice(0, 0, 0)))
    assert asked.title == "Vituperation"


def test_a_tradition_with_nothing_to_choose_rolls_its_answer_at_once(
    monkeypatch: Any,
):
    """A homunculus wizard's Faerie Calling has no roll to avoid it (RoP:
    Faerie p. 120): the botch asks nothing."""
    from ars_magica_manager.rules import realm_warping

    saga, magus, _grog = _saga()
    magus.virtues_flaws = [VirtueFlawInstance(realm_warping.HOMUNCULUS_WIZARD)]
    monkeypatch.setattr(cast_spell.rules, "botch_dice", lambda *_: 2)
    said = cast_spell.cast(saga, _values(saga, magus), _Dice(0, 0, 0, 9, 0))
    assert isinstance(said, list)
    assert any("Faerie Calling" in line for line in said)


def _calm(saga: Saga) -> None:
    saga.spells.append(
        Spell(
            "calm",
            "Calm the Mind",
            "Rego",
            "Mentem",
            level=5,
            duration="Sun",
            effects=[SpellEffect(spell_effects.CONDITION, condition="Calmed")],
        )
    )


def _ana_plays(saga: Saga, magus: Character) -> None:
    saga.players = [Player("ana", "Ana")]
    magus.background = Background(player_ids=["ana"])


@pytest.mark.parametrize(
    ("effect", "why"),
    [
        (
            {"condition": {"spell_id": "calm", "name": "Calmed"}},
            "That spell leaves no such Condition.",
        ),
        (
            {
                "aid": 9,
                "condition": {"spell_id": "pfw", "name": spell_effects.AID_CONDITION},
            },
            "That spell gives no such aid.",
        ),
    ],
)
def test_a_seat_s_condition_or_aid_from_a_spell_no_caster_of_theirs_knows_is_refused(
    effect: dict[str, Any], why: str
):
    # The spell is in the saga with that effect, but no one the Player casts
    # for knows it: a modified seat could otherwise send any spell's.
    saga, magus, _grog = _saga()
    _calm(saga)
    _purification(saga)
    _ana_plays(saga, magus)
    sent = json.dumps({"target": "g", "pending": [effect]})
    assert cast_posts.from_seat(saga, cast_spell.TITLE, sent, by="ana") == why


def test_a_seat_s_condition_from_a_spell_their_magus_knows_is_kept():
    saga, magus, _grog = _saga()
    _calm(saga)
    _ana_plays(saga, magus)
    magus.spells_known.append(KnownSpell("calm"))
    sent = json.dumps(
        {
            "target": "g",
            "pending": [{"condition": {"spell_id": "calm", "name": "Calmed"}}],
        }
    )
    assert not isinstance(
        cast_posts.from_seat(saga, cast_spell.TITLE, sent, by="ana"), str
    )


def test_a_seat_with_no_player_sends_no_spell_s_condition():
    saga, magus, _grog = _saga()
    _calm(saga)
    magus.spells_known.append(KnownSpell("calm"))
    sent = json.dumps(
        {
            "target": "g",
            "pending": [{"condition": {"spell_id": "calm", "name": "Calmed"}}],
        }
    )
    assert (
        cast_posts.from_seat(saga, cast_spell.TITLE, sent)
        == "That spell leaves no such Condition."
    )
