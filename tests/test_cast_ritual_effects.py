"""A Ritual's own effects, cast at the table: Cast a Ritual aims a Ritual
the app knows the effects of (a healing Ritual's, DE pp. 331-332) at a
target, and on a success its effects land, wait for the storyguide, or are
kept on the roll at a Session, as Cast a Spell's do; Magic Resistance stops
them unless the Ritual's Penetration gets through (DE p. 221)."""

from __future__ import annotations

import json
import random
from typing import Any

import pytest

from ars_magica_manager import at_table, cast_posts, chronicle, table_rolls, viewing
from ars_magica_manager.commands import Form, Then
from ars_magica_manager.forms import cast_ritual, spell_target
from ars_magica_manager.models import (
    Ability,
    ArtScore,
    Background,
    Book,
    Casting,
    Character,
    Characteristics,
    Covenant,
    Handout,
    KnownSpell,
    Player,
    Saga,
    Session,
    Spell,
    SpellEffect,
)
from ars_magica_manager.rules import options, spell_effects
from ars_magica_manager.rules.xp import ability_xp, art_xp
from tests.chronicle_support import Faces


class _Dice(random.Random):
    """A Random whose d10s come out as given."""

    def __init__(self, *faces: int) -> None:
        super().__init__(0)
        self.faces = list(faces)

    def randrange(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        return self.faces.pop(0) if self.faces else 5


#: The Chirurgeon's Healing Touch (DE p. 332): a Momentary Ritual that heals
#: a Light Wound for good (DE p. 331).
TOUCH = Spell(
    "touch",
    "The Chirurgeon's Healing Touch",
    "Creo",
    "Corpus",
    level=20,
    range="Touch",
    duration="Momentary",
    target="Individual",
    ritual=True,
    effects=[
        SpellEffect(
            spell_effects.HEALING, wound="light", sources=["injury", "deprivation"]
        )
    ],
)
WALL = Spell("wall", "The Stone Wall", "Creo", "Terram", level=20, ritual=True)


def _saga(confirming: bool = False) -> tuple[Saga, Character, Character]:
    magus = Character(
        id="m",
        name="Medica",
        type="magus",
        covenant_id="c",
        characteristics=Characteristics(stamina=2),
        arts={
            "creo": ArtScore(xp=art_xp(10)),
            "corpus": ArtScore(xp=art_xp(5)),
            "terram": ArtScore(xp=art_xp(5)),
        },
        abilities=[Ability("Parma Magica", xp=ability_xp(2))],
        spells_known=[KnownSpell("touch"), KnownSpell("wall")],
        raw_vis={"creo": 10, "corpus": 10, "terram": 10},
    )
    grog = Character(id="g", name="Bertrand", type="grog")
    grog.wounds.light = 1
    saga = Saga(
        id="s",
        name="S",
        covenants=[Covenant(id="c", saga_id="s", name="Keep", aura=0)],
        characters=[magus, grog],
        spells=[TOUCH, WALL],
        rule_options={options.CONFIRM_SPELL_EFFECTS: confirming},
    )
    return saga, magus, grog


def _values(saga: Saga, magus: Character, **kw: Any) -> dict[str, Any]:
    values = {f.key: f.value for f in cast_ritual.fields(saga, magus)}
    return values | {cast_ritual.spell_key(magus): "touch", "aura": 0} | kw


def _said(result: Any) -> str:
    assert isinstance(result, list)
    return " ".join(result)


def test_a_healing_ritual_heals_its_target():
    saga, magus, grog = _saga()
    said = _said(cast_ritual.cast(saga, _values(saga, magus, target="g"), _Dice(5)))
    assert "is cast" in said
    assert "Bertrand is healed of a Light Wound" in said
    assert grog.wounds.light == 0
    # The line, healing and all, goes in the caster's Diary.
    assert any("healed" in e.details for e in magus.diary)


def test_a_failed_ritual_heals_no_one():
    saga, magus, grog = _saga()
    # Without Creo: Casting Score 7 + 2 is more than 10 short of level 20
    # (DE p. 214).
    del magus.arts["creo"]
    said = _said(cast_ritual.cast(saga, _values(saga, magus, target="g"), _Dice(2)))
    assert "fails" in said
    assert grog.wounds.light == 1


def test_the_target_is_asked_only_for_a_ritual_with_effects():
    saga, magus, _grog = _saga()
    fields = {f.key: f for f in cast_ritual.fields(saga, magus)}
    target = fields["target"]
    assert target.show_if is not None
    assert target.show_if(_values(saga, magus))
    assert not target.show_if(
        _values(saga, magus) | {cast_ritual.spell_key(magus): "wall"}
    )
    # Nor the typed figures' Defence: a Ritual isn't aimed.
    assert "defence" not in fields


def test_a_ritual_s_target_resists_with_magic_resistance():
    saga, magus, _grog = _saga()
    other = Character(
        id="o",
        name="Aurelia",
        type="magus",
        arts={"corpus": ArtScore(xp=art_xp(5))},
        abilities=[Ability("Parma Magica", xp=ability_xp(5))],
    )
    other.wounds.light = 1
    saga.characters.append(other)
    said = _said(cast_ritual.cast(saga, _values(saga, magus, target="o"), _Dice(5)))
    assert "Aurelia resists" in said
    assert other.wounds.light == 1


def test_a_ritual_at_another_target_says_its_effects_and_lands_none():
    saga, magus, grog = _saga()
    values = _values(saga, magus, target=spell_target.OTHER, resistance=None)
    said = _said(cast_ritual.cast(saga, values, _Dice(5)))
    assert "healed of a Light Wound" in said
    assert grog.wounds.light == 1


#: A Personal Ritual with an effect, to aim at its caster (DE p. 303).
WARD = Spell(
    "ward",
    "Ward of the Self",
    "Creo",
    "Corpus",
    level=20,
    range="Personal",
    duration="Momentary",
    target="Individual",
    ritual=True,
    effects=[
        SpellEffect(
            spell_effects.HEALING, wound="light", sources=["injury", "deprivation"]
        )
    ],
)


def test_a_personal_ritual_heals_its_caster_through_their_own_parma():
    saga, magus, _grog = _saga()
    saga.spells.append(WARD)
    magus.spells_known.append(KnownSpell("ward"))
    magus.wounds.light = 1
    values = _values(saga, magus, target="m") | {cast_ritual.spell_key(magus): "ward"}
    said = _said(cast_ritual.cast(saga, values, _Dice(5)))
    assert "own Magic Resistance doesn't stop it" in said
    assert magus.wounds.light == 0


def test_choosing_a_personal_ritual_aims_it_and_leaving_it_lets_go():
    saga, magus, _grog = _saga()
    saga.spells.append(WARD)
    magus.spells_known.append(KnownSpell("ward"))
    fields = {f.key: f for f in cast_ritual.fields(saga, magus)}
    ritual = fields[cast_ritual.spell_key(magus)]
    assert ritual.fills is not None
    key = cast_ritual.spell_key(magus)
    assert ritual.fills(_values(saga, magus) | {key: "ward"})["target"] == "m"
    assert ritual.fills(_values(saga, magus, target="m"))["target"] == ""
    assert "target" not in ritual.fills(_values(saga, magus, target="g"))
    # So does casting from a tablet, whose Ritual may be another.
    cast_from = fields["cast_from"]
    assert cast_from.fills is not None
    assert cast_from.fills(_values(saga, magus, target="m"))["target"] == ""


def test_with_confirming_on_the_storyguide_ticks_the_healing():
    saga, magus, grog = _saga(confirming=True)
    then = cast_ritual.cast(saga, _values(saga, magus, target="g"), _Dice(5))
    assert isinstance(then, Then) and isinstance(then.step, Form)
    assert grog.wounds.light == 1
    # The vis and the Diary don't wait for the tick.
    assert magus.raw_vis["corpus"] < 10
    assert magus.diary
    then.step.apply({f.key: f.value for f in then.step.fields()})
    assert grog.wounds.light == 0


def test_with_confirming_on_the_diary_says_the_healing_waits_for_the_storyguide():
    # Cancelled or unticked, the healing never lands: the Diary written
    # before the tick mustn't say it did.
    saga, magus, grog = _saga(confirming=True)
    then = cast_ritual.cast(saga, _values(saga, magus, target="g"), _Dice(5))
    assert isinstance(then, Then)
    assert grog.wounds.light == 1
    line = magus.diary[-1].details
    assert line.endswith(
        "Bertrand is healed of a Light Wound or less from injury or deprivation, "
        "for the storyguide to confirm."
    )


@pytest.mark.parametrize(
    ("ticked", "told"),
    [
        (
            True,
            "takes Bertrand: Bertrand is healed of a Light Wound or less "
            "from injury or deprivation.",
        ),
        (False, "takes Bertrand: no effects land on Bertrand."),
    ],
)
def test_once_confirmed_the_diary_says_what_landed(ticked: bool, told: str):
    saga, magus, _grog = _saga(confirming=True)
    then = cast_ritual.cast(saga, _values(saga, magus, target="g"), _Dice(5))
    assert isinstance(then, Then) and isinstance(then.step, Form)
    then.step.apply({"effect_0": ticked})
    line = magus.diary[-1].details
    assert "for the storyguide to confirm" not in line
    assert line.endswith(told)
    assert len(magus.diary) == 1


def test_each_confirm_rewrites_its_own_casting_s_diary_line():
    # Two castings alike: each Spell Effects form tells its own line.
    saga, magus, _grog = _saga(confirming=True)
    magus.raw_vis = {"creo": 20, "corpus": 20, "terram": 20}
    first = cast_ritual.cast(saga, _values(saga, magus, target="g"), _Dice(5))
    second = cast_ritual.cast(saga, _values(saga, magus, target="g"), _Dice(5))
    assert isinstance(first, Then) and isinstance(first.step, Form)
    assert isinstance(second, Then) and isinstance(second.step, Form)
    second.step.apply({"effect_0": True})
    first.step.apply({"effect_0": False})
    lines = [e.details for e in magus.diary]
    assert lines[0].endswith("no effects land on Bertrand.")
    assert lines[1].endswith("from injury or deprivation.")


def _session(saga: Saga, monkeypatch: Any) -> chronicle.Chronicle:
    saga.players = [Player("ana", "Ana")]
    saga.sessions = [
        Session(
            "s1", coming=["ana"], castings=[Casting(player_id="ana", character_id="m")]
        )
    ]
    book = chronicle.begin(saga, saga.sessions[0], by=viewing.HOST)
    monkeypatch.setattr(table_rolls, "host_source", lambda: Faces(5))
    return book


def _cast_at_table(saga: Saga, magus: Character) -> chronicle.Entry:
    form = cast_ritual.cast_form(saga, magus)
    values = {f.key: f.value for f in form.fields()}
    values |= {cast_ritual.spell_key(magus): "touch", "target": "g", "aura": 0}
    form.apply(values | {table_rolls.VISIBILITY: chronicle.PUBLIC})
    book = chronicle.read(saga, saga.sessions[0])
    return [e for e in book.entries if e.kind == chronicle.FORM_ROLL][-1]


def test_at_a_session_the_healing_waits_on_the_roll_for_the_storyguide(
    monkeypatch: Any,
):
    saga, magus, grog = _saga(confirming=True)
    book = _session(saga, monkeypatch)
    entry = _cast_at_table(saga, magus)
    assert entry.body["target"] == "g"
    assert [h["heal"] for h in entry.body["pending"]] == ["light"]
    assert grog.wounds.light == 1
    assert cast_posts.waiting(saga, book) == {entry.number}
    confirm = cast_posts.confirm_effects(saga, book, entry.number)
    assert isinstance(confirm, Form)
    confirm.apply({f.key: f.value for f in confirm.fields()})
    assert grog.wounds.light == 0


def test_at_a_session_with_confirming_off_the_healing_lands_and_is_kept(
    monkeypatch: Any,
):
    saga, magus, grog = _saga()
    _session(saga, monkeypatch)
    entry = _cast_at_table(saga, magus)
    assert grog.wounds.light == 0
    assert entry.body["applied"]


class _SeatRoll:
    def __init__(self) -> None:
        self.dice = Faces(5)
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


def test_a_seat_s_ritual_sends_its_healing_and_the_host_keeps_it_waiting(
    monkeypatch: Any,
):
    saga, magus, grog = _saga()
    _session(saga, monkeypatch)
    seat = _Seat()
    monkeypatch.setattr(at_table, "seat", lambda: seat)
    form = cast_ritual.cast_form(saga, magus)
    values = {f.key: f.value for f in form.fields()}
    values |= {cast_ritual.spell_key(magus): "touch", "target": "g", "aura": 0}
    said = form.apply(values | {table_rolls.VISIBILITY: chronicle.PUBLIC})
    assert "The storyguide confirms its effects in the Chronicle." in " ".join(said)
    assert grog.wounds.light == 1
    sent = cast_posts.for_host(seat.roll.kept)
    kept = cast_posts.from_seat(saga, cast_ritual.TITLE, sent, character_id="m")
    assert not isinstance(kept, str)
    assert [h.get("heal") for h in kept.get("pending", [])] == ["light"]
    assert "applied" not in kept


def test_a_seat_s_ritual_effects_out_of_shape_are_refused():
    saga, _magus, _grog = _saga()
    bad = json.dumps({"target": "nobody", "pending": [{"heal": "light"}]})
    assert (
        cast_posts.from_seat(saga, cast_ritual.TITLE, bad, character_id="m")
        == "The spell's target isn't in the saga."
    )


@pytest.mark.parametrize("form", [cast_posts.SPELL_ROLL, cast_ritual.TITLE])
def test_a_seat_s_effects_at_a_character_the_player_can_t_read_are_refused_as_if_missing(
    form: str,
):
    # Otherwise the reply tells a Player whether a hidden character exists.
    saga, _magus, grog = _saga()
    saga.players = [Player("ana", "Ana")]
    grog.known = False
    sent = json.dumps({"target": "g", "pending": [{"heal": "light"}]})
    missing = json.dumps({"target": "nobody", "pending": [{"heal": "light"}]})
    hidden = cast_posts.from_seat(saga, form, sent, character_id="m", by="ana")
    nowhere = cast_posts.from_seat(saga, form, missing, character_id="m", by="ana")
    assert hidden == nowhere == "The spell's target isn't in the saga."


def test_a_seat_s_effects_at_a_hidden_character_shown_to_the_player_are_kept():
    # A Show's Handout of a character keeps it in the seat's saga, so the
    # Player may aim at it, and naming it tells them nothing new.
    saga, _magus, grog = _saga()
    saga.players = [Player("ana", "Ana")]
    grog.known = False
    saga.handouts = [
        Handout(
            "shown", title="Bertrand", source="characters:g", grants={"ana": "reads"}
        )
    ]
    sent = json.dumps({"target": "g", "pending": [{"heal": "light"}]})
    kept = cast_posts.from_seat(
        saga, cast_ritual.TITLE, sent, character_id="m", by="ana"
    )
    assert not isinstance(kept, str)


def test_a_storyguide_s_seat_may_aim_effects_at_a_hidden_character():
    saga, _magus, grog = _saga()
    saga.players = [Player("sg", "Sam", role="storyguide")]
    grog.known = False
    sent = json.dumps({"target": "g", "pending": [{"heal": "light"}]})
    kept = cast_posts.from_seat(
        saga, cast_ritual.TITLE, sent, character_id="m", by="sg"
    )
    assert not isinstance(kept, str)


NO_SUCH = "That spell leaves no such Condition."


def _ana_s() -> tuple[Saga, Character]:
    """The saga with a Ritual whose only effect is a Condition, "Warded",
    its magus played by Ana."""
    saga, magus, _grog = _saga()
    saga.players = [Player("ana", "Ana")]
    magus.background = Background(player_ids=["ana"])
    saga.spells.append(
        Spell(
            "ward",
            "Ward of the Hours",
            "Rego",
            "Corpus",
            level=20,
            ritual=True,
            effects=[SpellEffect(spell_effects.CONDITION, condition="Warded")],
        )
    )
    return saga, magus


def _warded(saga: Saga, form: str, by: str) -> Any:
    condition = {"spell_id": "ward", "name": "Warded"}
    sent = json.dumps({"target": "g", "pending": [{"condition": condition}]})
    return cast_posts.from_seat(saga, form, sent, by=by)


@pytest.mark.parametrize(("knows", "kept"), [(True, True), (False, False)])
def test_a_seat_s_ritual_condition_must_be_a_ritual_its_caster_can_cast(
    knows: bool, kept: bool
):
    saga, magus = _ana_s()
    if knows:
        magus.spells_known.append(KnownSpell("ward"))
    found = _warded(saga, cast_ritual.TITLE, "ana")
    assert (not isinstance(found, str)) is kept
    if not kept:
        assert found == NO_SUCH


def test_a_seat_s_ritual_condition_from_a_tablet_to_hand_is_kept():
    saga, magus = _ana_s()
    magus.abilities += [
        Ability("Artes Liberales", xp=ability_xp(1)),
        Ability("Latin", xp=ability_xp(4)),
    ]
    saga.books = [
        Book(
            "t",
            "Casting Tablet: ward",
            "Casting Tablet",
            spell_id="ward",
            owner_kind="character",
            owner_id="m",
        )
    ]
    assert not isinstance(_warded(saga, cast_ritual.TITLE, "ana"), str)


def test_a_seat_s_ritual_condition_from_a_caster_with_no_arts_entered_is_kept():
    # Cast a Ritual offers anyone who knows a Ritual, Arts entered or not.
    saga, magus = _ana_s()
    magus.arts = {}
    magus.spells_known.append(KnownSpell("ward"))
    assert not isinstance(_warded(saga, cast_ritual.TITLE, "ana"), str)


def test_a_seat_s_ritual_condition_on_a_cast_a_spell_roll_is_refused():
    # Cast a Spell casts no Ritual, so its roll can't leave one's Condition.
    saga, magus = _ana_s()
    magus.spells_known.append(KnownSpell("ward"))
    assert _warded(saga, cast_posts.SPELL_ROLL, "ana") == NO_SUCH


def test_a_seat_s_condition_from_another_player_s_magus_is_refused():
    saga, magus = _ana_s()
    saga.players.append(Player("bo", "Bo"))
    other = Character(
        id="o",
        name="Other",
        type="magus",
        arts=dict(magus.arts),
        spells_known=[KnownSpell("ward")],
        background=Background(player_ids=["bo"]),
    )
    saga.characters.append(other)
    assert _warded(saga, cast_ritual.TITLE, "ana") == NO_SUCH
    assert not isinstance(_warded(saga, cast_ritual.TITLE, "bo"), str)


def test_a_storyguide_s_seat_sends_a_condition_from_a_magus_they_run():
    saga, magus = _ana_s()
    saga.players.append(Player("sg", "Sam", role="storyguide"))
    magus.spells_known.append(KnownSpell("ward"))
    assert not isinstance(_warded(saga, cast_ritual.TITLE, "sg"), str)
