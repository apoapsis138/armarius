"""Cast the Aegis of the Hearth with Cast a Ritual: a success raises the
covenant's Aegis at the spell's level, with its Penetration (Casting Total
- level + Penetration, or Casting Total - level from a tablet), the date
cast and who took part, its natives (DE pp. 370-371; errata p. 32). A new
casting replaces all four; a failure leaves the Aegis as it was."""

from __future__ import annotations

import dataclasses
import random
from typing import Any

import pytest

from ars_magica_manager import aegis, mobile_covenants, record_links, seat, viewing
from ars_magica_manager.commands import Then
from ars_magica_manager.forms import cast_ritual
from ars_magica_manager.models import (
    Ability,
    ArtScore,
    Book,
    Character,
    Characteristics,
    Covenant,
    KnownSpell,
    MasteryAbility,
    Saga,
    Spell,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import general_spells, ritual_effects
from ars_magica_manager.rules.xp import ability_xp, art_xp
from ars_magica_manager.sheets import covenant as covenant_sheet


class _Dice(random.Random):
    """A Random whose d10s come out as given."""

    def __init__(self, *faces: int) -> None:
        super().__init__(0)
        self.faces = list(faces)

    def randrange(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        return self.faces.pop(0) if self.faces else 5


AEGIS = Spell(
    "spell_aegis_of_the_hearth",
    "Aegis of the Hearth",
    "Rego",
    "Vim",
    level=None,
    ritual=True,
)
AEGIS_20 = Spell("aegis20", "Aegis of the Hearth (20)", "Rego", "Vim", 20, ritual=True)
AEGIS_50 = Spell("aegis50", "Aegis of the Hearth (50)", "Rego", "Vim", 50, ritual=True)
WALL = Spell("wall", "The Stone Wall", "Creo", "Terram", level=20, ritual=True)


def _saga() -> tuple[Saga, Character]:
    magus = Character(
        id="m",
        name="Custos",
        type="magus",
        covenant_id="c",
        characteristics=Characteristics(stamina=2),
        arts={
            "rego": ArtScore(xp=art_xp(10)),
            "vim": ArtScore(xp=art_xp(10)),
            "creo": ArtScore(xp=art_xp(10)),
            "terram": ArtScore(xp=art_xp(10)),
        },
        abilities=[
            Ability("Penetration", xp=ability_xp(3)),
            Ability("Artes Liberales", xp=ability_xp(1)),
            Ability("Dead Language: Latin", xp=ability_xp(4)),
        ],
        spells_known=[KnownSpell("aegis20"), KnownSpell("aegis50"), KnownSpell("wall")],
        raw_vis={"vim": 20, "rego": 20, "terram": 20, "creo": 20},
    )
    grog = Character(id="g", name="Bruna", type="grog", covenant_id="c")
    saga = Saga(
        id="s",
        name="S",
        covenants=[
            Covenant(id="c", saga_id="s", name="Keep", aura=3),
            Covenant(id="far", saga_id="s", name="Elsewhere"),
        ],
        characters=[magus, grog],
        spells=[AEGIS, AEGIS_20, AEGIS_50, WALL],
        current_year=1220,
        current_season="Winter",
    )
    return saga, magus


def _values(
    saga: Saga,
    magus: Character,
    spell: str = "aegis20",
    changes: dict[str, Any] | None = None,
) -> dict[str, Any]:
    values = {f.key: f.value for f in cast_ritual.fields(saga, magus)}
    values |= {cast_ritual.spell_key(magus): spell}
    values |= cast_ritual._suggested(saga, values)
    return values | (changes or {})


# -- the form ------------------------------------------------------------------


def test_the_aegis_asks_which_covenant_and_who_takes_part():
    saga, magus = _saga()
    fields = {f.key: f for f in cast_ritual.fields(saga, magus)}
    covenant = fields[cast_ritual.AEGIS_COVENANT]
    # The caster's covenant to start; any of the saga's.
    assert covenant.value == "c"
    assert [value for _label, value in covenant.options] == ["c", "far"]
    natives = fields[cast_ritual.AEGIS_PARTICIPANTS]
    assert natives.kind == "picker" and natives.value == []
    aegis = _values(saga, magus)
    wall = _values(saga, magus, spell="wall")
    for field in (covenant, natives):
        assert field.show_if is not None
        assert field.show_if(aegis) and not field.show_if(wall)


def test_from_a_row_the_aegis_still_asks_which_covenant_and_who_takes_part():
    saga, magus = _saga()
    for spell, asked in (("aegis20", True), ("wall", False)):
        form = cast_ritual.spell_form(saga, magus, spell)
        fields = form.fields()
        values = {f.key: f.value for f in fields}
        shown = {f.key for f in fields if f.show_if is None or f.show_if(values)}
        aegis_keys = {cast_ritual.AEGIS_COVENANT, cast_ritual.AEGIS_PARTICIPANTS}
        assert (aegis_keys <= shown) is asked


def test_the_aegis_needs_a_covenant():
    saga, magus = _saga()
    values = _values(saga, magus, changes={cast_ritual.AEGIS_COVENANT: None})
    assert "covenant" in (cast_ritual.problem(saga, values) or "")


def test_an_aegis_spell_or_tablet_below_level_20_cant_be_cast():
    saga, magus = _saga()
    low = Spell("aegis15", "Aegis of the Hearth (15)", "Rego", "Vim", 15, ritual=True)
    saga.spells.append(low)
    magus.spells_known.append(KnownSpell(low.id))
    why = cast_ritual.problem(saga, _values(saga, magus, spell=low.id)) or ""
    assert "at least level 20 (DE p. 311)" in why
    saga.books = [
        Book(
            "tab",
            "Aegis tablet",
            "Casting Tablet",
            spell_id=AEGIS.id,
            level=15,
            owner_kind="covenant",
            owner_id="c",
        )
    ]
    values = {f.key: f.value for f in cast_ritual.fields(saga, magus)}
    values |= {"cast_from": cast_ritual.TABLET, cast_ritual.tablet_key(magus): "tab"}
    assert "at least level 20" in (cast_ritual.problem(saga, values) or "")
    assert cast_ritual.problem(saga, _values(saga, magus)) is None


def test_a_general_ritual_known_at_no_level_says_to_set_it():
    saga, magus = _saga()
    magus.spells_known.append(KnownSpell(AEGIS.id))
    why = cast_ritual.problem(saga, _values(saga, magus, spell=AEGIS.id)) or ""
    assert "Known Spells, Edit" in why


# -- the casting ---------------------------------------------------------------


def test_a_success_raises_the_aegis_with_its_penetration_date_and_natives():
    saga, magus = _saga()
    values = _values(saga, magus, changes={cast_ritual.AEGIS_PARTICIPANTS: ["g"]})
    # Rego 10 + Vim 10 + Stamina 2 + Artes Liberales 1 + aura 3 + die 5.
    told = cast_ritual.cast(saga, values, _Dice(5))
    keep = saga.covenants[0]
    assert keep.aegis_of_the_hearth == 20
    # 31 - 20 + Penetration 3.
    assert keep.aegis_penetration == 14
    assert (keep.aegis_cast_year, keep.aegis_cast_season) == (1220, "Winter")
    # The caster is always one of its natives.
    assert keep.aegis_participant_ids == ["m", "g"]
    assert "Aegis of the Hearth" in told[0] and "Penetration 14" in told[0]
    assert any("Penetration 14" in e.details for e in keep.diary)
    assert any("Penetration 14" in e.details for e in magus.diary)


def test_it_protects_the_covenant_chosen():
    saga, magus = _saga()
    values = _values(saga, magus, changes={cast_ritual.AEGIS_COVENANT: "far"})
    cast_ritual.cast(saga, values, _Dice(5))
    assert saga.covenants[1].aegis_of_the_hearth == 20
    assert saga.covenants[0].aegis_of_the_hearth == 0


def test_recasting_replaces_the_level_penetration_date_and_natives():
    saga, magus = _saga()
    keep = saga.covenants[0]
    keep.aegis_of_the_hearth, keep.aegis_penetration = 30, 40
    keep.aegis_cast_year, keep.aegis_cast_season = 1210, "Spring"
    keep.aegis_participant_ids = ["old"]
    cast_ritual.cast(saga, _values(saga, magus), _Dice(5))
    assert keep.aegis_of_the_hearth == 20 and keep.aegis_penetration == 14
    assert (keep.aegis_cast_year, keep.aegis_cast_season) == (1220, "Winter")
    assert keep.aegis_participant_ids == ["m"]


def test_a_failure_leaves_the_aegis_as_it_was():
    saga, magus = _saga()
    keep = saga.covenants[0]
    keep.aegis_of_the_hearth, keep.aegis_penetration = 15, 5
    # 26 + 2 = 28 against 50: far short.
    told = cast_ritual.cast(saga, _values(saga, magus, spell="aegis50"), _Dice(2))
    assert "fails" in told[0]
    assert (keep.aegis_of_the_hearth, keep.aegis_penetration) == (15, 5)
    assert keep.aegis_cast_year is None and keep.aegis_participant_ids == []


def test_another_ritual_leaves_the_aegis_alone():
    saga, magus = _saga()
    cast_ritual.cast(saga, _values(saga, magus, spell="wall"), _Dice(5))
    assert saga.covenants[0].aegis_of_the_hearth == 0


def test_from_a_tablet_its_penetration_is_the_total_less_the_level():
    saga, magus = _saga()
    saga.books = [
        Book(
            "tab",
            "Aegis tablet",
            "Casting Tablet",
            spell_id=AEGIS.id,
            level=20,
            owner_kind="covenant",
            owner_id="c",
        )
    ]
    values = {f.key: f.value for f in cast_ritual.fields(saga, magus)}
    values |= {"cast_from": cast_ritual.TABLET, cast_ritual.tablet_key(magus): "tab"}
    # Stamina 2 + Rego 10 + Vim 10 + aura 3 + die 5 = 30; no Penetration.
    cast_ritual.cast(saga, values, _Dice(5))
    keep = saga.covenants[0]
    assert (keep.aegis_of_the_hearth, keep.aegis_penetration) == (20, 10)


# -- the effects ---------------------------------------------------------------


def test_a_known_version_of_a_general_spell_has_its_effect():
    assert ritual_effects.effect_of(AEGIS_20) is not None
    assert ritual_effects.effect_of(AEGIS) is not None
    assert ritual_effects.effect_of(WALL) is None


def test_an_aegis_is_at_least_a_level_20_ritual():
    for level in (20, 35):
        assert ritual_effects.aegis_level_problem(level) == ""
    for level in (0, 1, 15, 19):
        assert "at least level 20 (DE p. 311)" in ritual_effects.aegis_level_problem(
            level
        )


def test_the_covenant_page_shows_when_it_was_cast_and_its_natives():
    saga, magus = _saga()
    values = _values(saga, magus, changes={cast_ritual.AEGIS_PARTICIPANTS: ["g"]})
    cast_ritual.cast(saga, values, _Dice(5))
    keep = saga.covenants[0]
    facts = {f.label: f.value for f in covenant_sheet.aegis_facts(saga, keep)}
    assert facts["Cast"] == "Winter 1220"
    assert facts["Participants"] == "Custos, Bruna"


def test_an_undated_aegis_shows_no_date():
    saga, _magus = _saga()
    saga.covenants[0].aegis_of_the_hearth = 20
    facts = {
        f.label: f.value for f in covenant_sheet.aegis_facts(saga, saga.covenants[0])
    }
    assert facts["Cast"] == "not dated"


def test_a_botch_leaves_the_aegis_as_it_was():
    saga, magus = _saga()
    keep = saga.covenants[0]
    keep.aegis_of_the_hearth, keep.aegis_penetration = 15, 5
    result = cast_ritual.cast(saga, _values(saga, magus), _Dice(*[0] * 12))
    assert isinstance(result, Then)
    assert "botched" in result.told[0]
    assert (keep.aegis_of_the_hearth, keep.aegis_penetration) == (15, 5)
    assert keep.aegis_cast_year is None


def test_penetration_mastery_adds_to_its_penetration():
    magus = _saga()[1]
    magus.spells_known[0] = KnownSpell(
        "aegis20", mastery_score=2, mastery_abilities=[MasteryAbility("Penetration")]
    )
    known = magus.spells_known[0]
    # 31 - 20 + Penetration 3 + Mastery 2.
    assert ritual_effects.penetration(magus, AEGIS_20, 31, known) == 16


def test_weak_magic_halves_a_tablets_penetration_too():
    magus = _saga()[1]
    magus.virtues_flaws.append(VirtueFlawInstance("vf_weak_magic"))
    assert ritual_effects.penetration(magus, AEGIS_20, 30, None) == 5


def test_a_ship_covenant_that_cant_hold_an_aegis_is_refused(
    monkeypatch: pytest.MonkeyPatch,
):
    saga, magus = _saga()
    monkeypatch.setattr(
        mobile_covenants, "aegis_refused", lambda _saga, _cov: "Not at sea."
    )
    assert cast_ritual.problem(saga, _values(saga, magus)) == "Not at sea."
    assert cast_ritual.problem(saga, _values(saga, magus, spell="wall")) is None


def test_only_covenants_whoever_sits_here_may_change_are_offered(
    monkeypatch: pytest.MonkeyPatch,
):
    saga, magus = _saga()
    far = saga.covenants[1]
    monkeypatch.setattr(
        seat, "may_change", lambda _saga, record=None: record is not far
    )
    fields = {f.key: f for f in cast_ritual.fields(saga, magus)}
    options = fields[cast_ritual.AEGIS_COVENANT].options
    assert [value for _label, value in options] == ["c"]
    values = _values(saga, magus, changes={cast_ritual.AEGIS_COVENANT: "far"})
    assert "Elsewhere" in (cast_ritual.problem(saga, values) or "")


def test_losing_the_aegis_forgets_when_it_was_cast_and_its_natives():
    saga, magus = _saga()
    cast_ritual.cast(saga, _values(saga, magus), _Dice(5))
    keep = saga.covenants[0]
    aegis.lost(keep, 1221, "Spring", "it sailed.")
    assert keep.aegis_cast_year is None and keep.aegis_cast_season == ""
    assert keep.aegis_participant_ids == []


def test_no_aegis_shows_no_date_or_natives():
    saga, _magus = _saga()
    keep = saga.covenants[0]
    keep.aegis_cast_year, keep.aegis_cast_season = 1220, "Winter"
    keep.aegis_participant_ids = ["m"]
    facts = {f.label for f in covenant_sheet.aegis_facts(saga, keep)}
    assert "Cast" not in facts and "Participants" not in facts


def test_a_native_the_reader_cant_see_is_left_out(monkeypatch: pytest.MonkeyPatch):
    saga, magus = _saga()
    values = _values(saga, magus, changes={cast_ritual.AEGIS_PARTICIPANTS: ["g"]})
    cast_ritual.cast(saga, values, _Dice(5))
    grog = saga.character("g")
    monkeypatch.setattr(
        viewing, "reads", lambda record=None, part="": record is not grog
    )
    keep = saga.covenants[0]
    facts = {f.label: f.value for f in covenant_sheet.aegis_facts(saga, keep)}
    assert facts["Participants"] == "Custos"


def test_a_deleted_native_is_forgotten():
    saga, magus = _saga()
    values = _values(saga, magus, changes={cast_ritual.AEGIS_PARTICIPANTS: ["g"]})
    cast_ritual.cast(saga, values, _Dice(5))
    grog = saga.character("g")
    saga.characters.remove(grog)
    record_links.forget(saga, record_links.CHARACTERS, grog)
    assert saga.covenants[0].aegis_participant_ids == ["m"]


def test_a_general_spells_version_name_parses_back():
    assert general_spells.base_name("Aegis of the Hearth (20)") == "Aegis of the Hearth"
    assert general_spells.base_name("Aegis of the Hearth") == "Aegis of the Hearth"
    assert general_spells.base_name("Ward (15) of Stone") == "Ward (15) of Stone"


def test_the_new_fields_round_trip_and_old_saves_load_without_them():
    saga, magus = _saga()
    cast_ritual.cast(saga, _values(saga, magus), _Dice(5))
    keep = saga.covenants[0]
    again = Covenant.from_dict(dataclasses.asdict(keep))
    assert (again.aegis_cast_year, again.aegis_cast_season) == (1220, "Winter")
    assert again.aegis_participant_ids == ["m"]
    old = dataclasses.asdict(keep)
    for key in ("aegis_cast_year", "aegis_cast_season", "aegis_participant_ids"):
        old.pop(key)
    loaded = Covenant.from_dict(old)
    assert loaded.aegis_cast_year is None and loaded.aegis_participant_ids == []
