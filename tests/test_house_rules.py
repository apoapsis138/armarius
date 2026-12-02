"""User-made catalog entries kept with the saga."""

from __future__ import annotations

from dataclasses import asdict

from support import strip_markup

from ars_magica_manager import catalog, storage
from ars_magica_manager import house_rules as hr
from ars_magica_manager.models import (
    Character,
    Covenant,
    Laboratory,
    Saga,
    VirtueFlawInstance,
)


def _saga() -> Saga:
    return Saga(
        id="test_saga",
        name="Saga",
        covenants=[Covenant(id="cov1", saga_id="test_saga", name="Keep")],
        characters=[Character(id="c1", name="Ana", type="companion")],
        laboratories=[Laboratory(id="lab1", covenant_id="cov1", name="Tower")],
    )


def _values(name: str, entry_type: str, tier: str = "Minor", **more) -> dict:
    return {"name": name, "type": entry_type, "tier": tier, **more}


def test_points_follow_the_tier_and_flaws_and_hooks_give_them():
    assert hr.cost("Virtue", "Minor") == 1
    assert hr.cost("Flaw", "Major") == -3
    assert hr.cost("Boon", "Free") == 0
    assert hr.cost("Hook", "Minor") == -1
    assert hr.points_text("Flaw", "Minor") == "Minor Flaw: gives 1 point"
    assert hr.points_text("Boon", "Major") == "Major Boon: costs 3 points"
    assert hr.points_text("Virtue", "Free") == "Free Virtue: no points"


def test_entries_join_the_catalogs_of_the_saga_in_use():
    saga = _saga()
    shared = len(catalog.load_virtue_flaw_catalog())
    virtue = hr.add(saga, hr.CHARACTER, _values("Storm-Touched", "Virtue"))
    flaw = hr.add(saga, hr.LABORATORY, _values("Leaky Roof", "Flaw", "Free"))
    hook = hr.add(
        saga, hr.COVENANT, _values("Feuding Abbot", "Hook", "Major", category="Site")
    )
    assert (virtue.id, virtue.cost, virtue.category, virtue.source) == (
        "custom_vf_storm_touched",
        1,
        "General",
        "",
    )
    assert (flaw.cost, flaw.category) == (0, "Structure")
    assert (hook.cost, hook.category) == (-3, "Site")
    # Adding registers them: every lookup and picker now sees them.
    assert len(catalog.load_virtue_flaw_catalog()) == shared + 1
    assert catalog.load_virtue_flaw_catalog_by_id()[virtue.id] is virtue
    assert catalog.load_lab_virtue_flaw_catalog_by_id()[flaw.id] is flaw
    assert catalog.load_covenant_boon_hook_catalog()[-1] is hook
    held = VirtueFlawInstance(virtue.id)
    assert (
        catalog.describe_virtue_flaw(held, catalog.load_virtue_flaw_catalog_by_id())
        == "Storm-Touched"
    )
    # With no saga in use, only the shared catalogs.
    catalog.use_saga(None)
    assert virtue.id not in catalog.load_virtue_flaw_catalog_by_id()
    assert len(catalog.load_virtue_flaw_catalog()) == shared


def test_names_are_needed_and_cant_repeat_within_a_kind():
    saga = _saga()
    first = hr.add(saga, hr.CHARACTER, _values("Storm-Touched", "Virtue"))
    assert hr.form_problem(saga, hr.CHARACTER, _values(" ", "Virtue")) == (
        "Name is required."
    )
    assert hr.form_problem(saga, hr.CHARACTER, _values("storm-touched", "Virtue")) == (
        "There is already a Minor Virtue called Storm-Touched."
    )
    # Another tier, another kind, or the entry being edited itself is fine.
    assert hr.form_problem(saga, hr.CHARACTER, _values("Storm-Touched", "Flaw")) is None
    assert (
        hr.form_problem(saga, hr.LABORATORY, _values("Storm-Touched", "Virtue")) is None
    )
    assert (
        hr.form_problem(saga, hr.CHARACTER, _values("Storm-Touched", "Virtue"), first)
        is None
    )
    # Two of a name get different ids.
    second = hr.add(saga, hr.CHARACTER, _values("Storm-Touched", "Flaw"))
    assert second.id != first.id


def test_an_entry_in_use_keeps_its_id_through_an_edit():
    saga = _saga()
    virtue = hr.add(saga, hr.CHARACTER, _values("Storm-Touched", "Virtue"))
    hook = hr.add(saga, hr.COVENANT, _values("Feuding Abbot", "Hook"))
    saga.characters[0].virtues_flaws.append(VirtueFlawInstance(virtue.id))
    saga.covenants[0].boons_hooks.append(VirtueFlawInstance(hook.id))
    assert hr.used_by(saga, hr.CHARACTER, virtue) == ["Ana"]
    assert hr.used_by(saga, hr.COVENANT, hook) == ["Keep"]
    virtue = hr.update(
        saga,
        hr.CHARACTER,
        virtue,
        _values("Storm-Born", "Virtue", "Major", description="Born in a *storm*."),
    )
    assert (virtue.id, virtue.name, virtue.cost) == (
        "custom_vf_storm_touched",
        "Storm-Born",
        3,
    )
    held = saga.characters[0].virtues_flaws[0]
    assert (
        catalog.describe_virtue_flaw(held, catalog.load_virtue_flaw_catalog_by_id())
        == "Storm-Born"
    )
    detail = strip_markup(hr.detail_text(saga, (hr.CHARACTER, virtue)))
    assert "Points: Major Virtue: costs 3 points" in detail
    assert "Held by: Ana" in detail and "Born in a storm." in detail
    assert strip_markup(hr.row_label(hr.COVENANT, hook)).split() == [
        "Feuding",
        "Abbot",
        "Covenant",
        "Hook",
        "Minor",
        "-1",
    ]


def test_entries_are_saved_with_the_saga():
    saga = _saga()
    hr.add(saga, hr.CHARACTER, _values("Storm-Touched", "Virtue", repeatable=True))
    hr.add(saga, hr.LABORATORY, _values("Leaky Roof", "Flaw"))
    hr.add(saga, hr.COVENANT, _values("Feuding Abbot", "Hook"))
    storage.save_saga(saga)
    loaded = storage.load_saga("test_saga")
    assert asdict(loaded.custom_virtues_flaws[0]) == asdict(
        saga.custom_virtues_flaws[0]
    )
    assert [(k, e.name) for k, e in hr.all_entries(loaded)] == [
        ("character", "Storm-Touched"),
        ("laboratory", "Leaky Roof"),
        ("covenant", "Feuding Abbot"),
    ]
    assert loaded.custom_virtues_flaws[0].repeatable
    # An older saga has none.
    old = asdict(saga)
    for key in (
        "custom_virtues_flaws",
        "custom_lab_virtues_flaws",
        "custom_boons_hooks",
    ):
        del old[key]
    assert hr.all_entries(Saga.from_dict(old)) == []


def test_a_character_or_covenant_entry_may_ask_for_choices():
    saga = _saga()
    virtue = hr.add(
        saga,
        hr.CHARACTER,
        _values("Storm-Touched", "Virtue", parameters=["form"]),
    )
    assert virtue.parameters == ["form"]
    assert hr.parse_choices(" Form, Old Ability ,") == ["form", "old ability"]
    assert hr.form_problem(
        saga, hr.LABORATORY, _values("Leaky", "Flaw", parameters=["art"])
    )
    assert hr.form_problem(
        saga, hr.COVENANT, _values("Spring", "Boon", parameters=["detail"])
    )
    assert hr.form_problem(
        saga, hr.CHARACTER, _values("Twice", "Virtue", parameters=["art", "art"])
    )
    assert hr.form_problem(
        saga, hr.CHARACTER, _values("Odd", "Virtue", parameters=["art2"])
    )
    assert "Asks for:" in hr.detail_text(saga, (hr.CHARACTER, virtue))
