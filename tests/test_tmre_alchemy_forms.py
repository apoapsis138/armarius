"""More's Philosophic Alchemy and Test the Great Elixir
(forms/tmre_alchemy.py) at the core: a digestion settled for vis or for a
device's open spaces, the one running abandoned, and the refusals; and
the Great Elixir's inspector and refusal, each built for a sample magus,
filled and applied, the change to the character checked."""

from __future__ import annotations

from typing import Any

import pytest
from chronicle_support import Faces

from ars_magica_manager import commands, form_spec
from ars_magica_manager.forms import tmre_alchemy as af
from ars_magica_manager.markup import plain
from ars_magica_manager.models import (
    DIGEST_SPACES,
    DIGEST_VIS,
    INVESTED,
    Ability,
    ArtScore,
    Character,
    Characteristics,
    Covenant,
    EnchantedDevice,
    Laboratory,
    Saga,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import tmre_alchemy as alchemy
from ars_magica_manager.rules.xp import ability_xp, art_xp


def _answer(form: Any, typed: dict[str, Any]) -> tuple[dict[str, Any], str | None]:
    """The values `form` saves with `typed` over its fields' own, shown
    fields only, and its validation's refusal (or None)."""
    assert isinstance(form, commands.Form)
    fields = form.fields()
    raw = {f.key: f.value for f in fields} | typed
    shown = [f for f in fields if f.kind != "info" and form_spec.shown(f, raw)]
    values = form_spec.result(shown, lambda f: raw[f.key])
    problem = form.validate(values) if form.validate else None
    return values, problem


def _save(form: Any, typed: dict[str, Any]) -> Any:
    values, problem = _answer(form, typed)
    assert problem is None, problem
    return form.apply(values)


def _saga(*virtues: str) -> Saga:
    """Parella (Hermetic Alchemy, CrVi 10 + 4, Magic Theory 3) in her lab
    at a covenant of aura 1; a coral she holds, invested and unopened."""
    magus = Character(id="m", name="Parella", type="magus", covenant_id="cov")
    magus.characteristics = Characteristics(intelligence=2, stamina=2)
    magus.abilities = [Ability("Magic Theory", xp=ability_xp(3))]
    magus.arts = {"creo": ArtScore(xp=art_xp(10)), "vim": ArtScore(xp=art_xp(4))}
    magus.virtues_flaws = [
        VirtueFlawInstance(v) for v in ("vf_hermetic_alchemy", *virtues)
    ]
    magus.assigned_lab_id = "lab"
    covenant = Covenant(id="cov", saga_id="s", name="Keep")
    covenant.aura = 1
    saga = Saga(
        id="s",
        name="S",
        covenants=[covenant],
        characters=[magus],
        laboratories=[
            Laboratory(id="lab", covenant_id="cov", name="Athanor", owner_id="m")
        ],
    )
    saga.enchanted_devices = [
        EnchantedDevice(
            "coral",
            "Red Coral",
            type=INVESTED,
            holder_kind="character",
            holder_id="m",
        ),
        EnchantedDevice("other", "Not Hers", type=INVESTED, holder_id="x"),
    ]
    return saga


def _alchemist() -> tuple[Saga, Character]:
    saga = _saga(alchemy.PHILOSOPHIC_MINOR)
    return saga, saga.characters[0]


# -- Philosophic Alchemy --


def test_philosophic_alchemy_is_refused_without_the_virtue_or_a_lab():
    saga = _saga()
    assert isinstance(af.digestion_form(saga, None), commands.Refuse)
    assert not af.offers(saga, saga.characters[0])
    step = af.digestion_form(saga, saga.characters[0])
    assert isinstance(step, commands.Refuse) and "hasn't Philosophic" in step.why
    saga, magus = _alchemist()
    magus.assigned_lab_id = None
    step = af.digestion_form(saga, magus)
    assert isinstance(step, commands.Refuse)
    assert step.why == "Parella needs a laboratory to work in."


def test_settling_a_vis_digestion_previews_it_then_records_it():
    saga, magus = _alchemist()
    form = af.digestion_form(saga, magus)
    assert isinstance(form, commands.Form) and form.live is not None
    values, _ = _answer(form, {"vis_from": "laboratory"})
    assert "device" not in values and values["vis_from"] == "laboratory"
    preview = plain(form.live(values))
    assert "this season:" in preview and "pawn(s) of Vim vis" in preview
    assert "It digests for 4 seasons" in preview

    said = _save(form, {"vis_from": "laboratory", "shape": 2})
    digestion = magus.alchemy.digestion if magus.alchemy else None
    assert digestion is not None
    assert (digestion.product, digestion.vis_from, digestion.shape_bonus) == (
        DIGEST_VIS,
        "laboratory",
        2,
    )
    assert (digestion.season, digestion.year, digestion.seasons) == (
        saga.current_season,
        saga.current_year,
        4,
    )
    assert plain(said[0]).startswith("Settled a digestion (Vim vis) for 4 season(s)")
    assert magus.diary[-1].name == af.TITLE


@pytest.mark.parametrize("product", ["vis:", DIGEST_SPACES])
def test_the_creo_or_vim_specialty_is_offered_counted_and_saved(product: str):
    saga, magus = _alchemist()
    magus.abilities = [Ability("Magic Theory", xp=ability_xp(3), specialty="Creo")]
    form = af.digestion_form(saga, magus)
    assert isinstance(form, commands.Form) and form.live is not None
    field = next(f for f in form.fields() if f.key == "specialty")
    assert (field.label, field.value) == ("Magic Theory (Creo)", False)
    plain_values, _ = _answer(form, {"product": product})
    ticked, _ = _answer(form, {"product": product, "specialty": True})
    # CrVi 14 + Int 2 + Magic Theory 3 + aura 1 = 20; the specialty adds 1.
    assert "Lab Total 20 " in plain(form.live(plain_values))
    assert "Lab Total 21 " in plain(form.live(ticked))
    _save(form, {"product": product, "specialty": True})
    assert magus.alchemy is not None and magus.alchemy.digestion is not None
    assert magus.alchemy.digestion.theory_specialty is True


@pytest.mark.parametrize("specialty", ["", "Ignem", "inventing spells"])
def test_no_specialty_tick_without_a_creo_or_vim_one(specialty: str):
    saga, magus = _alchemist()
    magus.abilities = [Ability("Magic Theory", xp=ability_xp(3), specialty=specialty)]
    form = af.digestion_form(saga, magus)
    assert isinstance(form, commands.Form)
    assert "specialty" not in [f.key for f in form.fields()]


def test_a_digestion_for_open_spaces_names_an_unopened_device_of_hers():
    saga, magus = _alchemist()
    assert [d.id for d in af.devices(saga, magus)] == ["coral"]
    form = af.digestion_form(saga, magus)
    values, problem = _answer(form, {"product": DIGEST_SPACES, "device": ""})
    assert "vis_from" not in values
    assert problem == (
        "Choose the device the spaces open (record it on Inventory first)."
    )
    _, problem = _answer(form, {"shape": -1})
    assert problem == "The bonus can't be below 0."
    _save(form, {"product": DIGEST_SPACES, "spaces_as": "extra"})
    digestion = magus.alchemy.digestion if magus.alchemy else None
    assert digestion is not None
    assert (digestion.product, digestion.device_id, digestion.extra_room) == (
        DIGEST_SPACES,
        "coral",
        True,
    )


def test_the_digestion_running_is_shown_and_may_be_abandoned():
    saga, magus = _alchemist()
    _save(af.digestion_form(saga, magus), {})
    assert af.status(saga, magus).startswith(
        f"Vim vis, settled {saga.current_season} {saga.current_year}: season Lab "
        "Totals none yet (0 of 4)"
    )
    form = af.digestion_form(saga, magus)
    assert isinstance(form, commands.Form) and form.live is not None
    assert [f.key for f in form.fields()] == ["status", "abandon"]
    assert "Abandoned, it gives nothing." in plain(form.live({"abandon": True}))
    assert "Vim vis, settled" in plain(form.live({"abandon": False}))
    assert _save(form, {"abandon": False}) == commands.notes("Nothing changed.")
    assert magus.alchemy is not None and magus.alchemy.digestion is not None
    said = _save(form, {"abandon": True})
    assert plain(said[0]) == "Abandoned the digestion (Vim vis)."
    assert magus.alchemy.digestion is None
    assert af.status(saga, magus) == "None."


# -- Test the Great Elixir --


def test_the_great_elixirs_inspector_and_refusal():
    saga, magus = _alchemist()
    magus.background.year_born = 1200
    magus.virtues_flaws += [
        VirtueFlawInstance(alchemy.LESSER_ELIXIR),
        VirtueFlawInstance(alchemy.UNAGING),
        VirtueFlawInstance(alchemy.GREAT_ELIXIR),
    ]
    form = af.great_elixir_form(saga, magus, Faces(3))
    assert isinstance(form, commands.Form) and form.live is not None
    _, problem = _answer(form, {"grant_level": -5})
    assert problem == "A level can't be below 0."
    live = plain(form.live({"grant_level": 40}))
    assert "Grant Might level 40: Magic Might 10." in live
    assert "Already immortal" not in live
