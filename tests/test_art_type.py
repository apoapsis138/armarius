"""An Art is a `Technique`, a `Form` or either (`Art`), each a `Literal`,
not any word: the type checker rules a typo out, and a saga file holding a
stray Art opens with it reset and noted (test_value_repair has the repair
itself)."""

from __future__ import annotations

import dataclasses
import importlib
import inspect
import json
import pkgutil
import types
import typing
from dataclasses import asdict

import pytest
from support import everything_saga

from ars_magica_manager import catalog, models, storage
from ars_magica_manager.arts import (
    ARTS,
    FORMS,
    TECHNIQUES,
    Art,
    Form,
    SpellForm,
    Technique,
    is_spell_form,
)
from ars_magica_manager.models.seasons import SeasonPlan, SpellDesign
from ars_magica_manager.rules import lab_seasons
from ars_magica_manager.seasons import plans


def test_the_arts_are_the_types_words_techniques_first():
    assert TECHNIQUES == typing.get_args(Technique)
    assert FORMS == typing.get_args(Form)
    assert ARTS == typing.get_args(Art) == (*TECHNIQUES, *FORMS)
    assert len(ARTS) == 15


_UNSET = typing.Literal[""]
_ART_TYPES = (
    Technique,
    Form,
    Art,
    Technique | _UNSET,
    Form | _UNSET,
    Art | _UNSET,
    SpellForm,
    SpellForm | _UNSET,
)


def _fields() -> list[tuple[str, str, object]]:
    """Each saved field of the models: (class, field, its type)."""
    found = []
    for info in pkgutil.iter_modules(models.__path__):
        module = importlib.import_module(f"{models.__name__}.{info.name}")
        for name, cls in inspect.getmembers(module, inspect.isclass):
            if cls.__module__ != module.__name__ or not dataclasses.is_dataclass(cls):
                continue
            hints = typing.get_type_hints(cls)
            found += [
                (f"{info.name}.{name}", f.name, hints[f.name])
                for f in dataclasses.fields(cls)
            ]
    return found


def _any_word(hint: object) -> bool:
    """`str`, or a union holding it (`str | None`)."""
    union = isinstance(hint, types.UnionType) or typing.get_origin(hint) is typing.Union
    return hint is str or (union and str in typing.get_args(hint))


#: Fields named for an Art that hold the book's own words, not one Art: a
#: creature power's Form ("Animal or Corpus", "Variable", "By weapon"), an
#: integration's Arts ("Rego Imaginem and Rego Mentem").
_FREE_TEXT = {
    ("creature.CreaturePower", "form"),
    ("ancient_magic.IntegrationNote", "arts"),
}

_ART_NAMES = ("technique", "form", "art", "might_form")


def _named_for_an_art(field: str) -> bool:
    return (
        field in _ART_NAMES
        or field.endswith(("_technique", "_form", "_art"))
        and field != "physical_form"
    )


def test_no_saved_art_is_left_any_word():
    """A field named for an Art and typed as any word slipped the typing."""
    loose = [
        (c, f)
        for c, f, t in _fields()
        if _named_for_an_art(f) and _any_word(t) and (c, f) not in _FREE_TEXT
    ]
    assert loose == []


def test_a_field_named_for_an_art_says_which_kind():
    """Each one holds a Technique, a Form, a spell's Form or any Art (or,
    where allowed, none), not some other type."""
    odd = [
        (c, f, t)
        for c, f, t in _fields()
        if _named_for_an_art(f) and (c, f) not in _FREE_TEXT and t not in _ART_TYPES
    ]
    assert odd == []


def _data() -> dict:
    return json.loads(json.dumps(asdict(everything_saga())))


def _a_spell(data: dict) -> dict:
    return data["spells"][0]


def test_a_spell_with_a_stray_form_opens_with_it_reset_and_noted():
    """A spell must have a Form: a stray one becomes the first."""
    data = _data()
    spell = _a_spell(data)
    spell["form"] = "Ignis"
    saga, resets = storage.opened_from_data(data)
    assert [(r.field.rsplit(".")[-1], r.old, r.new) for r in resets] == [
        ("form", "Ignis", "Animal")
    ]
    assert next(s for s in saga.spells if s.id == spell["id"]).form == "Animal"


def test_a_technique_that_may_be_unset_is_cleared_not_guessed():
    data = _data()
    book = data["books"][0]
    book["technique"] = "Crea"
    saga, resets = storage.opened_from_data(data)
    assert [(r.field.rsplit(".")[-1], r.old, r.new) for r in resets] == [
        ("technique", "Crea", "")
    ]
    assert next(b for b in saga.books if b.id == book["id"]).technique == ""


def test_a_form_given_where_a_technique_belongs_is_reset():
    """A Technique field holds only a Technique, not any Art."""
    data = _data()
    data["books"][0]["technique"] = "Vim"
    _saga, resets = storage.opened_from_data(data)
    assert [(r.old, r.new) for r in resets] == [("Vim", "")]


def test_an_old_vis_stock_of_no_art_is_reset_and_noted_on_open():
    """Not cleared out of sight as the covenant is read."""
    data = _data()
    data["covenants"][0]["vis_stock"] = {"Mystery": 1}
    saga, resets = storage.opened_from_data(data)
    assert [(r.old, r.new) for r in resets] == [("Mystery", "")]
    store = next(p for p in saga.covenants[0].possessions if p.name == "Mystery Vis")
    assert store.art == ""


def test_every_catalog_spell_fits_the_saved_types():
    """Dies Irae's spells are of its Form Aethera (DI p. 42), which isn't
    one of the ten Forms but is still a spell's Form: a saga holding one
    saves."""
    spells = catalog.load_spell_catalog()
    assert any(s.form == "Aethera" for s in spells)
    assert all(is_spell_form(s.form) for s in spells)
    data = _data()
    aether = next(s for s in spells if s.form == "Aethera")
    data["spells"].append(asdict(dataclasses.replace(aether, id="aether_copy")))
    saga, resets = storage.opened_from_data(data)
    assert resets == []
    storage.checked(saga)


def test_a_design_without_its_arts_is_no_spell_yet():
    """Not a Creo Animal spell the storyguide never chose."""
    half = SpellDesign(key="k", name="Half", technique="Creo")
    assert lab_seasons.design_spell(half) is None
    saga = everything_saga()
    magus = saga.characters[0]
    plan = SeasonPlan(magus.id, 1220, "Spring", lab_seasons.INVENT, design=half)
    assert plans.plan_subject(saga, magus, plan) == "Half"
    whole = SpellDesign(key="k", name="Whole", technique="Creo", form="Ignem")
    spell = lab_seasons.design_spell(whole)
    assert spell is not None and (spell.technique, spell.form) == ("Creo", "Ignem")


def test_strict_refuses_a_stray_art():
    data = _data()
    _a_spell(data)["technique"] = "Creeo"
    with pytest.raises(ValueError, match=r"technique: not one of"):
        storage.saga_from_data(data, strict=True)
