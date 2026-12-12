"""Cast a Ritual from a Casting Tablet: Cast a Ritual's form also casts
from a Ritual tablet the caster, their laboratory or their covenant holds,
if they can read it (Artes Liberales 1, Latin 4: DE p. 271). The tablet's
roll is Stamina + Technique + Form + aura + stress die, with its own table:
Fatigue even on success (long-term for a Ritual), a Warping Point at -21 to
-30 and the spell's magnitude below that, a Twilight check at two or more
(DE p. 263)."""

from __future__ import annotations

import random
from typing import Any

from ars_magica_manager import vis, warping_response
from ars_magica_manager.actions import NodeKind
from ars_magica_manager.commands import Form, Then
from ars_magica_manager.forms import cast_ritual, more
from ars_magica_manager.forms.page import Page
from ars_magica_manager.models import (
    Ability,
    ArtScore,
    Book,
    Character,
    Characteristics,
    Covenant,
    KnownSpell,
    Laboratory,
    Saga,
    Spell,
)
from ars_magica_manager.rules import rituals, warping
from ars_magica_manager.rules.xp import ability_xp, art_xp


class _Dice(random.Random):
    """A Random whose d10s come out as given."""

    def __init__(self, *faces: int) -> None:
        super().__init__(0)
        self.faces = list(faces)

    def randrange(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        return self.faces.pop(0) if self.faces else 5


WALL = Spell("wall", "The Stone Wall", "Creo", "Terram", level=30, ritual=True)
TOWER = Spell("tower", "The Stone Tower", "Creo", "Terram", level=50, ritual=True)
BOLT = Spell("bolt", "Pilum of Fire", "Creo", "Ignem", level=20)


def _tablet(book_id: str, spell_id: str, kind: str, owner: str) -> Book:
    return Book(
        book_id,
        f"Casting Tablet: {spell_id}",
        "Casting Tablet",
        spell_id=spell_id,
        owner_kind=kind,
        owner_id=owner,
    )


def _saga() -> tuple[Saga, Character]:
    magus = Character(
        id="m",
        name="Terrena",
        type="magus",
        covenant_id="c",
        assigned_lab_id="lab",
        characteristics=Characteristics(stamina=2),
        arts={"creo": ArtScore(xp=art_xp(10)), "terram": ArtScore(xp=art_xp(4))},
        abilities=[
            Ability("Artes Liberales", xp=ability_xp(1)),
            Ability("Dead Language: Latin", xp=ability_xp(4)),
        ],
        raw_vis={"terram": 10, "creo": 10},
    )
    saga = Saga(
        id="s",
        name="S",
        covenants=[
            Covenant(id="c", saga_id="s", name="Keep", aura=3),
            Covenant(id="far", saga_id="s", name="Elsewhere"),
        ],
        characters=[magus],
        laboratories=[
            Laboratory(id="lab", name="Tower", owner_id="m", covenant_id="c")
        ],
        spells=[WALL, TOWER, BOLT],
    )
    saga.books = [
        _tablet("cov_wall", "wall", "covenant", "c"),
        _tablet("lab_tower", "tower", "laboratory", "lab"),
        _tablet("own_wall", "wall", "character", "m"),
        _tablet("bolt_tab", "bolt", "covenant", "c"),  # not a Ritual
        _tablet("far_wall", "wall", "covenant", "far"),  # not theirs
    ]
    return saga, magus


def _values(
    saga: Saga, magus: Character, tablet: str = "cov_wall", **kw: Any
) -> dict[str, Any]:
    values = {f.key: f.value for f in cast_ritual.fields(saga, magus)}
    return (
        values
        | {"cast_from": cast_ritual.TABLET, cast_ritual.tablet_key(magus): tablet}
        | kw
    )


# -- the form ------------------------------------------------------------------


def test_a_magus_who_knows_no_ritual_starts_on_their_tablets():
    saga, magus = _saga()
    fields = {f.key: f for f in cast_ritual.fields(saga, magus)}
    assert fields["cast_from"].value == cast_ritual.TABLET
    tablets = fields[cast_ritual.tablet_key(magus)]
    # Their own, their laboratory's and their covenant's Ritual tablets.
    assert sorted(value for _label, value in tablets.options) == [
        "cov_wall",
        "lab_tower",
        "own_wall",
    ]


def test_a_magus_who_knows_a_ritual_starts_on_it_and_may_choose_a_tablet():
    saga, magus = _saga()
    magus.spells_known = [KnownSpell("wall")]
    fields = {f.key: f for f in cast_ritual.fields(saga, magus)}
    assert fields["cast_from"].value == cast_ritual.KNOWN
    assert [v for _label, v in fields["cast_from"].options] == [
        cast_ritual.KNOWN,
        cast_ritual.TABLET,
    ]


def test_choosing_a_caster_who_knows_no_ritual_turns_to_their_tablets():
    saga, magus = _saga()
    magus.spells_known = [KnownSpell("wall")]
    other = Character(id="o", name="Petra", type="magus", covenant_id="c")
    saga.characters.append(other)
    caster = next(f for f in cast_ritual.fields(saga, magus) if f.key == "caster")
    assert caster.fills is not None
    values = {f.key: f.value for f in cast_ritual.fields(saga, magus)}
    filled = caster.fills(values | {"caster": "o"})
    assert filled["cast_from"] == cast_ritual.TABLET
    back = caster.fills(values | {"caster": "m", "cast_from": cast_ritual.TABLET})
    assert back["cast_from"] == cast_ritual.KNOWN


def test_a_general_ritual_s_tablet_is_cast_at_the_tablet_s_level():
    saga, magus = _saga()
    aegis = Spell(
        "aegis", "Aegis of the Hearth", "Rego", "Vim", level=None, ritual=True
    )
    saga.spells.append(aegis)
    magus.arts |= {"rego": ArtScore(xp=art_xp(10)), "vim": ArtScore(xp=art_xp(10))}
    magus.raw_vis = {"rego": 10, "vim": 10}
    tablet = _tablet("aegis_tab", "aegis", "covenant", "c")
    tablet.level = 20
    saga.books.append(tablet)
    values = _values(saga, magus, tablet="aegis_tab")
    assert cast_ritual.problem(saga, values) is None
    line = cast_ritual.live(saga, values)
    assert "level 20" in line and "4 pawns of vis" in line


def test_a_general_ritual_s_tablet_with_no_level_is_refused():
    saga, magus = _saga()
    saga.spells.append(
        Spell("aegis", "Aegis of the Hearth", "Rego", "Vim", level=None, ritual=True)
    )
    saga.books.append(_tablet("aegis_tab", "aegis", "covenant", "c"))
    why = cast_ritual.problem(saga, _values(saga, magus, tablet="aegis_tab")) or ""
    assert "tablet has no level" in why


def test_no_one_without_opened_arts_casts_from_a_tablet():
    saga, _magus = _saga()
    grog = Character(
        id="g",
        name="Hild",
        type="grog",
        covenant_id="c",
        abilities=[
            Ability("Artes Liberales", xp=ability_xp(1)),
            Ability("Dead Language: Latin", xp=ability_xp(4)),
        ],
    )
    saga.characters.append(grog)
    assert rituals.ritual_tablets(saga, grog) == []
    assert grog not in cast_ritual.casters(saga)


def test_a_tablet_they_can_t_read_is_refused_with_the_reason():
    saga, magus = _saga()
    magus.abilities = [Ability("Artes Liberales", xp=ability_xp(1))]
    why = cast_ritual.problem(saga, _values(saga, magus)) or ""
    assert "Artes Liberales 1 and Latin 4" in why


def test_the_live_line_shows_the_tablet_s_total_its_level_and_its_vis():
    saga, magus = _saga()
    line = cast_ritual.live(saga, _values(saga, magus))
    # Stamina 2 + Creo 10 + Terram 4 + aura 3 = 19: no Mastery or Philosophiae.
    assert "Casting Score 19 + stress die" in line
    assert "level 30" in line
    assert "Casting Tablet" in line
    # 6 pawns, fixed by the tablet: Terram 4 caps the Form, Creo the rest.
    assert "6 pawns of vis (4 Terram, 2 Creo)" in line


def test_the_tablet_s_vis_is_fixed_and_must_be_in_the_pool():
    saga, magus = _saga()
    magus.raw_vis = {"terram": 1, "creo": 1}
    why = cast_ritual.problem(saga, _values(saga, magus)) or ""
    assert "6 pawns" in why


def test_mastery_of_a_known_spell_doesn_t_help_a_tablet():
    saga, magus = _saga()
    magus.spells_known = [KnownSpell("wall", mastery_score=3)]
    line = cast_ritual.live(saga, _values(saga, magus))
    assert "Casting Score 19 + stress die" in line


# -- casting it ----------------------------------------------------------------


def test_casting_a_tablet_costs_fatigue_even_when_it_works():
    saga, magus = _saga()
    told = cast_ritual.cast(saga, _values(saga, magus), _Dice(9))
    # 19 + 9 = 28, two short: cast, two long-term Fatigue levels (DE p. 263).
    assert "is cast" in told[0] and "28" in told[0]
    assert magus.long_term_fatigue == 2
    assert magus.raw_vis == {"terram": 6, "creo": 8}
    assert warping.total_points(magus) == 0
    assert magus.diary[-1].name == "Cast a Ritual: The Stone Wall"
    assert "Casting Tablet" in magus.diary[-1].details


def test_far_short_of_the_tablet_s_level_costs_a_warping_point():
    saga, magus = _saga()
    magus.raw_vis = {"terram": 10, "creo": 10}
    # The Stone Tower, level 50: 19 + 1 = 20, thirty short: cast, four
    # long-term Fatigue levels and a Warping Point.
    told = cast_ritual.cast(saga, _values(saga, magus, tablet="lab_tower"), _Dice(1))
    assert "is cast" in told[0]
    assert warping.total_points(magus) == 1
    assert "1 Warping Point" in told[0]
    assert "Twilight" not in told[0]


def test_further_short_warps_by_the_magnitude_and_asks_about_twilight():
    saga, magus = _saga()
    # A 0 with no zero among the botch dice: 19, thirty-one short.
    result = cast_ritual.cast(
        saga, _values(saga, magus, tablet="lab_tower"), _Dice(0, *[5] * 11)
    )
    # Level 50 is magnitude 10: ten Warping Points, which risk Wizard's
    # Twilight: Resist or Enter is asked next (DE pp. 228, 263).
    assert isinstance(result, Then) and isinstance(result.step, Form)
    told = " ".join(result.told)
    assert "fails" in told
    assert "Terrena gains 10 Warping Points from the Casting Tablet's table." in told
    assert warping.total_points(magus) == 10
    assert result.step.title == warping_response.ROLL


def test_the_tablet_is_paid_from_the_laboratory_when_chosen():
    saga, magus = _saga()
    magus.raw_vis = {}
    saga.laboratories[0].raw_vis = {"terram": 9, "creo": 9}
    values = _values(saga, magus, vis_from=vis.LABORATORY)
    assert cast_ritual.problem(saga, values) is None
    cast_ritual.cast(saga, values, _Dice(9))
    assert saga.laboratories[0].raw_vis == {"terram": 5, "creo": 7}


# -- where it is ---------------------------------------------------------------


def test_it_is_offered_to_a_magus_who_holds_a_ritual_tablet():
    saga, magus = _saga()
    on_sheet = Page(saga, NodeKind.CHARACTER, character=magus)
    assert more.available("cast_ritual", on_sheet)
    lab = Page(saga, NodeKind.LABORATORY, laboratory=saga.laboratories[0])
    assert more.available("cast_ritual", lab)
    # Offered though they can't read it: the form says why.
    magus.abilities = []
    assert more.available("cast_ritual", on_sheet)
    saga.books = [b for b in saga.books if b.spell_id == "bolt"]
    assert not more.available("cast_ritual", on_sheet)
