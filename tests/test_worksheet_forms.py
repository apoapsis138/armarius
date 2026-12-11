"""The Creation Worksheet's Commands (forms/worksheet.py) at the core:
each built for a sample saga, filled and applied, its change to the saga
checked, and its refusal where it validates."""

from __future__ import annotations

from typing import Any

import pytest

from ars_magica_manager import commands, creation, form_spec, sourcebooks, worksheet
from ars_magica_manager import covenant_templates as templates
from ars_magica_manager import covenants as cov_rules
from ars_magica_manager.arts import ART_DESCRIPTIONS
from ars_magica_manager.forms import worksheet as wf
from ars_magica_manager.markup import plain
from ars_magica_manager.models import (
    CRAFT_FIELDS,
    Ability,
    Book,
    Character,
    Covenant,
    CovenantSituationDef,
    CreationXp,
    Saga,
    Spell,
    VirtueFlawInstance,
)
from ars_magica_manager.rules import base_covenants, library
from ars_magica_manager.rules import creation as rules
from ars_magica_manager.rules import creation_later as later
from ars_magica_manager.rules import creation_packages as packages
from ars_magica_manager.rules import creation_xp as cx

YEAR = 1220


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


def _pick(step: Any, label: str) -> Any:
    """Apply the choice of `step` whose label starts with `label`."""
    assert isinstance(step, commands.Choose)
    choice = next(c for c in step.choices() if c.label.startswith(label))
    return step.apply(choice.value)


def _companion(*vf_ids: str) -> Character:
    character = Character(
        id="c", name="Agnes", type="companion", covenant_id="cov", in_creation=True
    )
    character.background.year_born = YEAR - 25
    character.virtues_flaws = [VirtueFlawInstance(vf_id) for vf_id in vf_ids]
    return character


def _magus(house: str = "") -> Character:
    magus = Character(id="m", name="Tiberius", type="magus", in_creation=True)
    magus.hermetic.house = house
    return magus


def _saga(*characters: Character) -> Saga:
    return Saga(
        id="s",
        name="S",
        current_year=YEAR,
        covenants=[Covenant(id="cov", saga_id="s", name="Keep", in_creation=True)],
        characters=list(characters),
    )


def test_batch_virtues_preview_matches_worksheet_after_one_add():
    character = _companion()
    saga = _saga(character)
    chooser = worksheet.batch_virtues_flaws(saga, character, "Virtue")
    assert isinstance(chooser, commands.Choose) and chooser.batch is not None
    picks = []
    for name in ("Improved Characteristics", "Tough"):
        choice = next(c for c in chooser.choices() if c.label.startswith(name))
        picked = chooser.batch.prepare(choice.value, picks)
        assert isinstance(picked, commands.Picked)
        picks.append(picked.value)

    preview = chooser.batch.preview(picks)
    assert isinstance(preview, str)
    preview = plain(preview)
    assert "Virtue points balance Flaw points" in preview
    assert "✘" in preview
    assert not character.virtues_flaws
    assert commands.drive(chooser, lambda _: commands.CANCELLED) == commands.CANCELLED
    assert not character.virtues_flaws

    assert commands.saves(commands.drive(chooser, lambda _: picks))
    assert [vf.vf_id for vf in character.virtues_flaws] == [
        "vf_improved_characteristics",
        "vf_tough",
    ]
    open_checks = [
        check
        for check in rules.checks(saga, character, "virtues_flaws")
        if check.status != "pass"
    ]
    for found in open_checks:
        assert plain(worksheet.check_lines([found])) in preview


def test_batch_virtues_preview_shows_what_is_not_done_yet():
    saga = Saga(id="s", name="S")
    character = creation.add_character(saga, "Agnes", "companion", None)
    chooser = worksheet.batch_virtues_flaws(saga, character, "Virtue")
    assert isinstance(chooser, commands.Choose) and chooser.batch is not None
    preview = chooser.batch.preview([])
    assert isinstance(preview, str)
    assert "A Social Status: not done yet" in plain(preview)


def test_a_virtue_or_flaw_row_edits_what_it_names_and_only_then():
    character = _companion("vf_tough", "vf_educated", "vf_ambitious")
    character.virtues_flaws[1].params = {"school": "cathedral school"}
    character.virtues_flaws[2].params = {"detail": "a bishopric"}
    saga = _saga(character)
    virtues = worksheet.virtue_flaw_rows(saga, character, "Virtue")
    assert virtues[0].edit is None
    edit = virtues[1].edit
    assert edit is not None
    _save(edit(), {"school": "Monastic School"})
    assert character.virtues_flaws[1].params == {"school": "monastic school"}
    flaws = worksheet.virtue_flaw_rows(saga, character, "Flaw")
    edit = flaws[0].edit
    assert edit is not None
    _save(edit(), {"detail": "a seat on the council"})
    assert character.virtues_flaws[2].params == {"detail": "a seat on the council"}


def test_a_free_house_virtue_row_offers_no_edit():
    """Changing what it names could stop it being the House's free Virtue,
    and it would start to cost a point unasked."""
    magus = _magus("house_flambeau")
    magus.virtues_flaws = [
        VirtueFlawInstance("vf_puissant_art", {"art": "ignem"}),
        VirtueFlawInstance("vf_affinity_with_art", {"art": "creo"}),
    ]
    rows = worksheet.virtue_flaw_rows(_saga(magus), magus, "Virtue")
    assert [row.edit is None for row in rows] == [True, False]


# -- spending a step's xp --


def test_spend_xp_adds_the_xp_and_the_specialty():
    character = _companion()
    saga = _saga(character)
    form = wf.spend_xp(saga, character, "later_life", ["Brawl", "Creo"])
    assert form.save_label == "Spend"
    _save(form, {"target": "Brawl", "xp": 15, "specialty": " Fists "})
    assert creation.target_xp(character, "Brawl") == 15
    [entry] = character.creation_xp
    assert (entry.step, entry.target, entry.xp) == ("later_life", "Brawl", 15)
    assert next(a for a in character.abilities if a.name == "Brawl").specialty == (
        "Fists"
    )


def test_spend_xp_asks_which_one_of_a_family_and_refuses_without_it():
    character = _companion()
    saga = _saga(character)
    targets = ["Area Lore: {region}"]
    form = wf.spend_xp(saga, character, "later_life", targets)
    _, problem = _answer(form, {"target": targets[0], "detail": " ", "xp": 5})
    assert problem == "Say which Area Lore."
    _save(form, {"target": targets[0], "detail": "Rhine", "xp": 5})
    assert creation.target_xp(character, "Area Lore: Rhine") == 5


def test_covenant_upbringing_lets_a_companion_buy_latin_in_later_life():
    character = _companion("vf_covenant_upbringing")
    saga = _saga(character)
    saga.books_in_play = []
    latin = "Dead Language: Latin"
    targets = later.later_life_targets(character)
    assert latin in targets
    assert "Dead Language: {language}" not in targets
    assert "Organization Lore: Order of Hermes" not in targets
    assert latin not in later.later_life_targets(_companion())

    _save(
        wf.spend_xp(saga, character, "later_life", targets), {"target": latin, "xp": 5}
    )
    assert creation.target_xp(character, latin) == 5
    assert all(
        check.label != "Only Abilities the character may learn"
        for check in rules.checks(saga, character, "later_life")
    )


def test_spend_xp_refuses_less_than_one_xp():
    character = _companion()
    form = wf.spend_xp(_saga(character), character, "later_life", ["Brawl"])
    _, problem = _answer(form, {"target": "Brawl", "xp": 0})
    assert problem == "xp must be at least 1."


def test_the_spend_forms_live_lines():
    character = _companion()
    saga = _saga(character)
    form = wf.spend_xp(saga, character, "later_life", ["Brawl", "Creo"])
    assert form.live is not None
    live = form.live

    def lines(target: str | None, xp: int) -> list[str]:
        return plain(live({"target": target, "xp": xp})).splitlines()

    assert lines(None, 5) == ["Choose an Ability or Art."]
    brawl = lines("Brawl", 15)
    assert brawl[0] == "Brawl: gains 15 xp"
    assert "more pool xp" in brawl[1]
    assert not any("creation cap" in line for line in brawl)
    assert any(
        line.startswith("Over the creation cap of") for line in lines("Brawl", 500)
    )
    creo = lines("Creo", 5)
    assert creo[0] == "Creo: gains 5 xp"
    assert creo[-1].startswith(ART_DESCRIPTIONS["Creo"][:40])


def test_change_xp_moves_the_xp_and_prefills_a_familys_detail():
    character = _companion()
    saga = _saga(character)
    entry = CreationXp("later_life", "Area Lore: Rhine", 10)
    creation.spend_creation_xp(character, entry)
    targets = ["Area Lore: {region}", "Athletics"]
    form = wf.change_xp(saga, character, entry, targets)
    assert (form.title, form.save_label) == ("Change xp", "Save")
    fields = {f.key: f.value for f in form.fields()}
    assert (fields["target"], fields["detail"], fields["xp"]) == (
        "Area Lore: {region}",
        "Rhine",
        10,
    )
    _save(form, {"target": "Athletics", "xp": 20, "specialty": "Running"})
    assert creation.target_xp(character, "Area Lore: Rhine") == 0
    assert creation.target_xp(character, "Athletics") == 20
    assert (entry.target, entry.xp) == ("Athletics", 20)
    assert next(a for a in character.abilities if a.name == "Athletics").specialty == (
        "Running"
    )


def test_change_xp_keeps_a_target_the_list_no_longer_offers():
    character = _companion()
    entry = CreationXp("later_life", "Swim", 5)
    creation.spend_creation_xp(character, entry)
    form = wf.change_xp(_saga(character), character, entry, ["Brawl"])
    target = next(f for f in form.fields() if f.key == "target")
    assert target.value == "Swim"
    assert ("Swim", "Swim") in target.options


def test_refund_xp_takes_the_xp_back():
    character = _companion()
    entry = CreationXp("later_life", "Brawl", 15)
    creation.spend_creation_xp(character, entry)
    confirm = wf.refund_xp(character, entry)
    assert confirm.question == "Take back the 15 xp spent on Brawl?"
    confirm.apply()
    assert character.creation_xp == []
    assert creation.target_xp(character, "Brawl") == 0


# -- Early Childhood and training packages --


def test_the_native_language_is_set_then_changed():
    character = _companion()
    _save(wf.native_language(character), {"language": "German"})
    assert wf.native_entry(character) is not None
    assert creation.target_xp(character, "Living Language: German") == cx.NATIVE_XP
    form = wf.native_language(character)
    assert form.fields()[0].value == "German"
    _save(form, {"language": "French"})
    assert creation.target_xp(character, "Living Language: German") == 0
    assert creation.target_xp(character, "Living Language: French") == cx.NATIVE_XP
    assert len(character.creation_xp) == 1


@pytest.mark.parametrize("language", ["Latin", " lAtIn ", "Dead Language: Latin"])
def test_covenant_upbringing_refuses_latin_as_the_native_language(language: str):
    character = _companion("vf_covenant_upbringing")
    form = wf.native_language(character)
    _, problem = _answer(form, {"language": language})
    assert problem == "Latin cannot be the Native Language."


def test_childhood_checks_flag_latin_already_recorded_as_the_native_language():
    character = _companion("vf_covenant_upbringing")
    character.creation_xp.append(
        CreationXp("childhood", "Living Language: Latin", cx.NATIVE_XP, cx.NATIVE)
    )
    checks = rules.checks(_saga(character), character, "childhood")
    assert any(
        check.label == "Latin cannot be the Native Language" and check.status == "warn"
        for check in checks
    )


def _ability(character: Character, name: str) -> Ability | None:
    return next((a for a in character.abilities if a.name == name), None)


def test_the_native_language_form_sets_and_shows_its_specialty():
    character = _companion()
    _save(wf.native_language(character), {"language": "German", "specialty": ""})
    _save(wf.native_language(character), {"specialty": "Swabian"})
    german = _ability(character, "Living Language: German")
    assert german is not None and german.specialty == "Swabian"
    shown = {f.key: f.value for f in wf.native_language(character).fields()}
    assert shown["specialty"] == "Swabian"
    assert creation.target_xp(character, "Living Language: German") == cx.NATIVE_XP


def test_a_renamed_native_language_takes_its_specialty_along():
    character = _companion()
    _save(wf.native_language(character), {"language": "German", "specialty": "Swabian"})
    _save(wf.native_language(character), {"language": "French"})
    french = _ability(character, "Living Language: French")
    assert french is not None and french.specialty == "Swabian"
    assert _ability(character, "Living Language: German") is None


def test_an_older_saves_native_specialty_is_shown_and_kept():
    character = _companion()
    _save(wf.native_language(character), {"language": "German"})
    german = _ability(character, "Living Language: German")
    assert german is not None
    german.specialty = "Swabian"
    form = wf.native_language(character)
    assert {f.key: f.value for f in form.fields()}["specialty"] == "Swabian"
    _save(form, {})
    assert german.specialty == "Swabian"


def test_changing_an_xp_row_to_another_ability_takes_its_specialty_along():
    character = _companion()
    saga = _saga(character)
    entry = CreationXp("later_life", "Brawl", 15)
    creation.spend_creation_xp(character, entry)
    creation.set_specialty(character, "Brawl", "Fists")
    targets = ["Brawl", "Athletics"]
    _save(wf.change_xp(saga, character, entry, targets), {"target": "Athletics"})
    athletics = _ability(character, "Athletics")
    assert athletics is not None and athletics.specialty == "Fists"
    assert _ability(character, "Brawl") is None


def test_a_feral_childhood_drops_the_native_language_and_its_specialty():
    character = _companion()
    _save(wf.native_language(character), {"language": "German", "specialty": "Swabian"})
    character.virtues_flaws.append(VirtueFlawInstance(cx.FERAL_UPBRINGING))
    wild = cx.Childhood("Wild", (("Athletics", 60), ("Survival", 60)))
    act = wf.use_childhood(character, wild)
    assert isinstance(act, commands.Act)
    act.apply()
    assert wf.native_entry(character) is None
    assert _ability(character, "Living Language: German") is None


def test_a_sample_childhood_keeps_the_native_languages_specialty():
    character = _companion()
    saga = _saga(character)
    _save(wf.native_language(character), {"language": "German", "specialty": "Swabian"})
    act = _pick(wf.sample_childhood(saga, character), "Athletic")
    assert isinstance(act, commands.Act)
    act.apply()
    german = _ability(character, "Living Language: German")
    assert german is not None and german.specialty == "Swabian"


def test_the_native_rows_change_its_xp_offers_the_specialty():
    character = _companion()
    saga = _saga(character)
    _save(wf.native_language(character), {"language": "German", "specialty": "Swabian"})
    step_list = worksheet.PANELS[("character", "childhood")].list
    assert step_list is not None
    [native] = step_list.rows(saga, character)
    assert native.edit is not None
    form = native.edit()
    assert isinstance(form, commands.Form)
    keys = {f.key for f in form.fields()}
    assert keys >= {"language", "specialty"}


def test_a_sample_childhood_replaces_the_childhood_xp_but_not_the_native_language():
    character = _companion()
    saga = _saga(character)
    _save(wf.native_language(character), {"language": "German"})
    creation.spend_creation_xp(character, CreationXp("childhood", "Ride", 15))
    act = _pick(wf.sample_childhood(saga, character), "Athletic")
    assert isinstance(act, commands.Act)
    act.apply()
    spent = sorted((x.target, x.xp) for x in cx.entries(character, "childhood"))
    assert spent == [
        ("Athletics", 15),
        ("Brawl", 15),
        ("Living Language: German", cx.NATIVE_XP),
        ("Swim", 15),
    ]
    assert creation.target_xp(character, "Ride") == 0


def test_a_sample_childhood_asks_for_the_names_it_leaves_blank():
    character = _companion()
    form = _pick(wf.sample_childhood(_saga(character), character), "Exploring")
    assert isinstance(form, commands.Form)
    assert form.save_label == "Use"
    _save(form, {"area": "Rhine"})
    assert creation.target_xp(character, "Area Lore: Rhine") == 15
    assert creation.target_xp(character, "Survival") == 15


def test_a_training_package_spends_its_xp_and_drops_whole():
    character = _companion()
    step = wf.training_package(character)
    labels = [c.label for c in step.choices()]
    assert any(label.startswith("Advocate") for label in labels)
    advocate = next(p for p in packages.PACKAGES if p.name == "Advocate")
    act = step.apply((advocate, 5))
    assert isinstance(act, commands.Act)
    act.apply()
    assert creation.target_xp(character, "Civil and Canon Law") == 40
    [taken] = packages.taken(character)
    confirm = wf.drop_package(character, taken.note)
    assert isinstance(confirm, commands.Confirm)
    assert confirm.yes_label == "Drop"
    confirm.apply()
    assert cx.entries(character, "package") == []
    assert creation.target_xp(character, "Civil and Canon Law") == 0


def test_a_training_package_with_a_blank_asks_for_it():
    character = _companion()
    apothecary = next(p for p in packages.PACKAGES if p.name == "Apothecary")
    form = wf.training_package(character).apply((apothecary, 3))
    assert isinstance(form, commands.Form)
    _save(form, {"area": "Paris"})
    assert creation.target_xp(character, "Area Lore: Paris") == 5
    assert creation.target_xp(character, "Profession: Apothecary") == 30


def test_dropping_a_package_not_taken_is_refused():
    refused = wf.drop_package(_companion(), "no such package")
    assert isinstance(refused, commands.Refuse)


def test_record_free_scores_gives_each_supernatural_ability_its_free_xp():
    character = _companion("vf_second_sight")
    missing = later.free_scores_missing(character)
    assert missing
    wf.record_free_scores(character).apply()
    assert later.free_scores_missing(character) == []
    for name in missing:
        assert creation.target_xp(character, name) == later.FREE_SUPERNATURAL_XP


# -- Concept and Characteristics --


def test_add_type_virtues_gives_a_magus_the_gift_and_hermetic_magus():
    magus = _magus()
    wf.add_type_virtues(magus).apply()
    assert {vf.vf_id for vf in magus.virtues_flaws} >= {
        "vf_the_gift",
        "vf_hermetic_magus",
    }


def test_a_mythic_status_replaces_any_other():
    character = _companion()
    saga = _saga(character)
    wf.mythic_status(saga, character).apply("vf_blood_of_heroes")
    wf.mythic_status(saga, character).apply("vf_faerie_doctor")
    assert [vf.vf_id for vf in character.virtues_flaws] == ["vf_faerie_doctor"]


def test_a_house_with_one_virtue_adds_it_at_once():
    magus = _magus("house_bjornaer")
    act = wf.add_house_virtue(_saga(magus), magus)
    assert isinstance(act, commands.Act)
    act.apply()
    assert [vf.vf_id for vf in magus.virtues_flaws] == ["vf_heartbeast"]


def test_a_house_with_a_choice_adds_the_one_chosen():
    magus = _magus("house_flambeau")
    step = wf.add_house_virtue(_saga(magus), magus)
    assert isinstance(step, commands.Choose)
    [ignem] = [c for c in step.choices() if "Ignem" in c.label]
    step.apply(ignem.value)
    [added] = magus.virtues_flaws
    assert (added.vf_id, added.params) == ("vf_puissant_art", {"art": "ignem"})


def _virtue_picker(which: str, *books: str) -> commands.Choose:
    """Mythic status for a companion, or Add a House Virtue for a magus of
    Flambeau (a choice of two), in a saga with `books` in play (or all)."""
    character = _companion() if which == "mythic_status" else _magus("house_flambeau")
    saga = _saga(character)
    if books:
        saga.books_in_play = list(books)
    step = getattr(wf, which)(saga, character)
    assert isinstance(step, commands.Choose)
    return step


@pytest.mark.parametrize(
    ("which", "title", "picker"),
    [
        (
            "mythic_status",
            "Choose the Mythic Companion status Virtue",
            "mythic_companion_virtue",
        ),
        ("add_house_virtue", "House Flambeau's free Virtue", "house_virtue"),
    ],
)
def test_a_virtue_picker_is_the_virtue_catalogs(
    which: str, title: str, picker: str
) -> None:
    step = _virtue_picker(which)
    assert (step.title, step.picker, step.catalog, step.kind) == (
        title,
        picker,
        "virtues_flaws",
        commands.PickerKind.CATALOG,
    )
    choices = step.choices()
    assert choices
    assert [f.name for f in commands.bar(step, choices)] == [
        "Type",
        "Tier",
        "Category",
        "Book",
    ]


def test_mythic_status_lists_a_status_out_of_play_under_show_everything() -> None:
    step = _virtue_picker("mythic_status", sourcebooks.CORE)
    assert "vf_faerie_doctor" in {c.value for c in step.choices()}
    assert step.others is not None
    others = {c.value: c for c in step.others()}
    # Blood of Heroes is The Lineages' (HoH:TL).
    assert "(book not in play)" in others["vf_blood_of_heroes"].label
    assert "vf_faerie_doctor" not in others


def test_a_house_virtue_in_play_is_offered_and_none_waits() -> None:
    step = _virtue_picker("add_house_virtue", sourcebooks.CORE)
    arts = [c.value["params"]["art"] for c in step.choices()]
    assert sorted(arts) == ["ignem", "perdo"]
    assert step.others is not None
    assert step.others() == []


def test_a_characteristic_array_is_placed_each_value_once():
    character = _companion()
    form = _pick(wf.characteristic_array(character), "+2 +2 +2 +2 +1 +1 -1 -3")
    assert isinstance(form, commands.Form)
    # All at 0, so the array is prefilled in book order, highest first.
    values, problem = _answer(form, {})
    assert problem is None
    assert (values["intelligence"], values["quickness"]) == ("2", "-3")
    _, problem = _answer(form, {"intelligence": "-3", "perception": "-3"})
    assert problem == (
        "Each of the array's values goes on one Characteristic; used too often: "
        "-3 (2 times); left out: +2 (2 times)"
    )
    _save(form, {"intelligence": "-3", "quickness": "2"})
    assert (
        character.characteristics.intelligence,
        character.characteristics.quickness,
        character.characteristics.perception,
    ) == (-3, 2, 2)


# -- spells learned at creation, the years past Gauntlet --


def test_forget_spell_takes_a_creation_spell_off():
    magus = _magus()
    saga = _saga(magus)
    saga.spells = [Spell("bolt", "Bolt", "Creo", "Ignem", level=15)]
    creation.learn_creation_spell(saga, magus, "gauntlet_spells", "bolt", 15)
    [entry] = magus.creation_xp
    confirm = wf.forget_spell(saga, magus, entry)
    assert confirm.question == "Forget Bolt?"
    confirm.apply()
    assert magus.spells_known == [] and magus.creation_xp == []


def test_the_years_past_gauntlet_are_saved_and_refused_below_zero():
    magus = _magus()
    form = wf.gauntlet_conditions(magus)
    _, problem = _answer(form, {"lab_seasons": -1})
    assert problem == "Lab seasons can't be negative."
    _save(form, {"lab_seasons": 4, "aura": 5, "lab_quality": 2, "living_conditions": 1})
    conditions = magus.creation_conditions
    assert (
        conditions.lab_seasons,
        conditions.aura,
        conditions.lab_quality,
        conditions.living_conditions,
    ) == (4, 5, 2, 1)


def test_clearing_the_parents_vocation_clears_its_score():
    character = _companion()
    _save(
        wf.parent_vocation(character), {"vocation": "Craft: Smith", "vocation_score": 6}
    )
    form = wf.parent_vocation(character)
    fields = {f.key: f.value for f in form.fields()}
    assert fields == {"vocation": "Craft: Smith", "vocation_score": 6}
    _, problem = _answer(form, {"vocation": ""})
    assert problem == "Name the parent's vocation, or leave the score at 0."
    _save(form, {"vocation": "", "vocation_score": 0})
    assert (
        character.creation_conditions.vocation,
        character.creation_conditions.vocation_score,
    ) == ("", 0)


# -- a new covenant --


def test_the_power_level_is_saved_within_its_band():
    covenant = Covenant(id="cov", saga_id="s", name="Keep", in_creation=True)
    form = wf.power_level(covenant)
    options = next(f for f in form.fields() if f.key == "power_level").options
    assert ("Medium (300-1250 BP, level 40)", "Medium") in options
    assert ("Legendary (2500+ BP, any level)", "Legendary") in options
    _, problem = _answer(form, {"power_level": "Medium", "build_points_budget": "100"})
    assert problem == "Medium gives 300-1250 Build Points."
    _, problem = _answer(form, {"power_level": "Low", "magi_without_lab": -1})
    assert problem == "Magi without a laboratory can't be negative."
    _save(
        form,
        {
            "power_level": "Medium",
            "build_points_budget": "800",
            "magi_without_lab": 1,
            "year_founded": "1200",
        },
    )
    assert (
        covenant.power_level,
        covenant.build_points_budget,
        covenant.magi_without_lab,
        covenant.year_founded,
    ) == ("Medium", 800, 1, 1200)


def test_clearing_the_power_levels_optional_numbers():
    covenant = Covenant(
        id="cov",
        saga_id="s",
        name="Keep",
        in_creation=True,
        power_level="Low",
        build_points_budget=200,
        year_founded=1200,
    )
    _save(wf.power_level(covenant), {"build_points_budget": "", "year_founded": ""})
    assert covenant.build_points_budget is None and covenant.year_founded is None
    assert covenant.power_level == "Low"


def test_starting_income_sets_the_sources_then_replaces_them_after_asking():
    saga = _saga()
    covenant = saga.covenants[0]
    step = wf.starting_income(saga, covenant)
    assert _pick(step, "Two Lesser") is None
    sources = covenant.economics.income_sources
    assert [(s.name, s.type) for s in sources] == [
        ("Source of income 1", "Lesser"),
        ("Source of income 2", "Lesser"),
    ]
    confirm = _pick(wf.starting_income(saga, covenant), "One Typical")
    assert isinstance(confirm, commands.Confirm)
    assert confirm.question.startswith("Replace the covenant's 2 source(s)")
    confirm.apply()
    [typical] = covenant.economics.income_sources
    assert (typical.name, typical.type, typical.income) == (
        "Source of income",
        "Typical",
        None,
    )


def test_a_covenant_situation_adds_its_boons_and_hooks_and_replaces_an_earlier():
    saga = _saga()
    covenant = saga.covenants[0]
    step = wf.covenant_situation(saga, covenant)
    labels = [c.label for c in step.choices()]
    assert any("Hook," in label and "Boon points" in label for label in labels)
    confirm = _pick(step, "Struggling")
    assert isinstance(confirm, commands.Confirm)
    assert confirm.yes_label == "Add"
    confirm.apply()
    # The first of each name, as _pick picks (two books have a Struggling).
    situations: dict[str, CovenantSituationDef] = {}
    for choice in step.choices():
        situations.setdefault(choice.value.name, choice.value)
    struggling = cov_rules.situation_instances(situations["Struggling"])
    lord = cov_rules.situation_instances(situations["Mundane Lord"])
    assert len(covenant.boons_hooks) == len(struggling) > 0
    assert cov_rules.situation_in_use(covenant) == (
        situations["Struggling"].id,
        len(struggling),
    )
    again = _pick(wf.covenant_situation(saga, covenant), "Mundane Lord")
    assert again.yes_label == "Replace"
    assert again.question.startswith("Struggling is already applied.")
    again.apply()
    assert len(covenant.boons_hooks) == len(lord)
    assert cov_rules.situation_in_use(covenant) == (
        situations["Mundane Lord"].id,
        len(lord),
    )


def test_a_base_covenant_is_used_and_another_warns_it_replaces_it():
    saga = _saga()
    covenant = saga.covenants[0]
    confirm = _pick(wf.base_covenant(saga, covenant), "Weak Covenant")
    assert isinstance(confirm, commands.Confirm)
    assert confirm.yes_label == "Use it"
    confirm.apply()
    assert (covenant.base_covenant, covenant.power_level) == ("weak", "Low")
    again = _pick(wf.base_covenant(saga, covenant), "Medium Covenant")
    assert again.question.startswith("Weak Covenant is in use.")
    again.apply()
    assert (covenant.base_covenant, covenant.power_level) == ("medium", "Medium")
    # The Weak Covenant's unfilled placeholders went: only the Medium's stay.
    fresh = _saga()
    templates.apply(fresh, fresh.covenants[0], base_covenants.BASE_BY_KEY["medium"])
    books, vis = base_covenants.placeholders(saga, covenant)
    fresh_books, fresh_vis = base_covenants.placeholders(fresh, fresh.covenants[0])
    assert (len(books), len(vis)) == (len(fresh_books), len(fresh_vis))


def test_a_saga_book_is_copied_into_the_covenants_library():
    saga = _saga()
    covenant = saga.covenants[0]
    covenant.power_level = "Low"
    book = Book(
        id="b1", name="Of Fire", type="Art Summa", art="Ignem", level=12, quality=9
    )
    saga.books.append(book)
    told = _pick(wf.saga_book(saga, covenant), "Of Fire")
    assert told == commands.notes("Of Fire copied into Keep's Library.")
    [copy] = library.books_owned_by(saga, "covenant", "cov")
    assert copy.name == "Of Fire" and copy is not book


# -- Buy a Specialist --


def _ability_choice(saga: Saga, name: str) -> Any:
    step = wf.choose_ability(saga)
    return next(c.value for c in step.choices() if c.value.name == name)


def test_choosing_an_ability_picks_it_or_asks_for_its_blank():
    saga = _saga()
    step = wf.choose_ability(saga)
    picked = step.apply(_ability_choice(saga, "Brawl"))
    assert isinstance(picked, commands.Picked)
    assert picked.value.name == "Brawl"
    craft = next(c.value for c in step.choices() if c.value.parameters)
    form = step.apply(craft)
    assert isinstance(form, commands.Form)
    typed = {p: "Smith" for p in craft.parameters}
    picked = _save(form, typed)
    assert isinstance(picked, commands.Picked)
    assert "smith" in picked.value.name.lower()


def test_buying_a_martial_specialist_joins_the_turb():
    saga = _saga()
    covenant = saga.covenants[0]
    form = wf.buy_specialist(saga, covenant)
    assert form.live is not None
    assert form.live({"specialist_score": 3}) == "Costs 3 Build Points"
    _, problem = _answer(form, {"name": "Konrad"})
    assert problem == "Choose the Ability they serve the covenant with."
    weapon = Ability("Single Weapon", category="Martial")
    _, problem = _answer(
        form, {"name": "Konrad", "linked_ability": weapon, "specialist_score": -1}
    )
    assert problem == "The score can't be negative."
    live = form.live({"linked_ability": weapon, "specialist_score": 4})
    assert live == "Joins the Turb. Costs 4 Build Points"
    _save(form, {"name": "Konrad", "linked_ability": weapon, "specialist_score": 4})
    [bought] = covenant.inhabitants
    assert (bought.kind, bought.name, bought.linked_ability) == (
        "turb",
        "Konrad",
        "Single Weapon",
    )
    assert bought.teacher_communication is None


def test_buying_a_craftsperson_keeps_the_craft_and_its_field():
    saga = _saga()
    covenant = saga.covenants[0]
    form = wf.buy_specialist(saga, covenant)
    shown = {
        f.key
        for f in form.fields()
        if form_spec.shown(f, {"linked_ability": "Craft: Smith", "teacher": False})
    }
    assert {"rare", "field_of_work"} <= shown
    field = next(f for f in CRAFT_FIELDS if f != "None")
    smith = Ability("Craft: Smith", category="General")
    _save(
        form,
        {
            "name": "Hans",
            "linked_ability": smith,
            "specialist_score": 5,
            "rare": True,
            "field_of_work": field,
        },
    )
    [bought] = covenant.inhabitants
    assert (
        bought.kind,
        bought.linked_ability,
        bought.rare,
        bought.field_of_work,
        bought.skill_value,
    ) == ("craftsperson", "Craft: Smith", True, field, 5)


def test_buying_a_teacher_costs_communication_and_teaching_too():
    saga = _saga()
    covenant = saga.covenants[0]
    form = wf.buy_specialist(saga, covenant)
    typed = {
        "name": "Magister",
        "teacher": True,
        "linked_ability": "Artes Liberales",
        "specialist_score": 5,
        "teacher_communication": 2,
        "teacher_teaching": 3,
    }
    assert form.live is not None
    assert form.live(typed).startswith("Joins the Specialists. Costs 10 Build Points")
    assert "no Gift" in form.live(typed)
    _save(form, typed)
    [bought] = covenant.inhabitants
    assert (bought.kind, bought.role, bought.teacher_teaching) == (
        "specialist",
        "Teacher",
        3,
    )


# -- Move to In Play --


def test_move_to_play_moves_a_record_after_asking():
    character = _companion()
    saga = _saga(character)
    confirm = wf.move_to_play(saga, character)
    assert isinstance(confirm, commands.Confirm)
    assert confirm.title == "Move Agnes to In Play?"
    # The move is the emphasised button: turning back to In Creation
    # undoes it.
    assert confirm.default == "Move to In Play"
    confirm.apply()
    assert not character.in_creation
    refused = wf.move_to_play(saga, character)
    assert isinstance(refused, commands.Refuse)
    assert refused.why == "Agnes is already In Play."


def test_move_to_play_moves_a_covenant():
    saga = _saga()
    covenant = saga.covenants[0]
    confirm = wf.move_to_play(saga, covenant)
    assert isinstance(confirm, commands.Confirm)
    confirm.apply()
    assert not covenant.in_creation


def _only_checks(monkeypatch: pytest.MonkeyPatch, *found: rules.Check) -> None:
    """Every character In Creation has just the checks `found`."""

    def checks(_saga: Saga, _record: Any) -> list[rules.Check]:
        return list(found)

    for step in rules.CHARACTER_CHECKS:
        monkeypatch.setitem(rules.CHARACTER_CHECKS, step, [])
    monkeypatch.setitem(rules.CHARACTER_CHECKS, "concept", [checks])


def test_strict_creation_refuses_a_record_that_breaks_a_must(
    monkeypatch: pytest.MonkeyPatch,
):
    _only_checks(
        monkeypatch, rules.Check("concept", "Has a concept", "warn", "none", "test")
    )
    character = _companion()
    saga = _saga(character)
    saga.rule_options["strict_creation"] = True
    refused = wf.move_to_play(saga, character)
    assert isinstance(refused, commands.Refuse)
    assert "1 creation rule(s) it must follow are broken or not done" in refused.why
    assert character.in_creation


@pytest.mark.parametrize("count", [1, 11])
def test_move_to_play_cuts_the_advice_short(
    monkeypatch: pytest.MonkeyPatch, count: int
):
    _only_checks(
        monkeypatch,
        *(
            rules.Check("concept", f"Check {n}", "advice", "none", "test")
            for n in range(count)
        ),
    )
    character = _companion()
    confirm = wf.move_to_play(_saga(character), character)
    assert isinstance(confirm, commands.Confirm)
    shown = [n for n in range(count) if f"Check {n}\n" in confirm.question + "\n"]
    assert shown == list(range(min(count, 10)))
    assert ("...and 1 more advice" in confirm.question) == (count == 11)


@pytest.mark.parametrize("status", ["warn", "todo"])
def test_move_to_play_keeps_a_long_list_short(
    monkeypatch: pytest.MonkeyPatch, status: rules.Status
):
    _only_checks(
        monkeypatch,
        *(
            rules.Check("concept", f"Check {n}", status, "none", "test")
            for n in range(14)
        ),
    )
    character = _companion()
    confirm = wf.move_to_play(_saga(character), character)
    assert isinstance(confirm, commands.Confirm)
    shown = [n for n in range(14) if f"Check {n}\n" in confirm.question + "\n"]
    assert shown == list(range(wf.MOVE_LINES))
    assert "...and 4 more\n" in confirm.question + "\n"


def _question(monkeypatch: pytest.MonkeyPatch, *found: rules.Check) -> str:
    _only_checks(monkeypatch, *found)
    character = _companion()
    confirm = wf.move_to_play(_saga(character), character)
    assert isinstance(confirm, commands.Confirm)
    return confirm.question


def test_move_to_play_lists_broken_rules_apart_from_what_is_not_done(
    monkeypatch: pytest.MonkeyPatch,
):
    question = _question(
        monkeypatch,
        rules.Check("concept", "Broken", "warn", "x", "test"),
        rules.Check("concept", "Advised", "advice", "x", "test"),
        rules.Check("concept", "Unstarted", "todo", "x", "test"),
        rules.Check("concept", "Fine", "pass", "x", "test"),
    )
    against, _, rest = question.partition("Not yet done (fine) (2)")
    assert "[b]Against the rules (1)[/]" in against
    assert f"{wf.MARKS['warn']} Broken" in against
    assert "Unstarted" not in against and "Advised" not in against
    # What isn't done comes before advice.
    assert rest.index("Unstarted") < rest.index("Advised")
    assert "Fine" not in question
    assert "Agnes can still move" in question


def test_move_to_play_with_nothing_broken_has_one_list(
    monkeypatch: pytest.MonkeyPatch,
):
    question = _question(
        monkeypatch, rules.Check("concept", "Advised", "advice", "x", "test")
    )
    assert "Against the rules" not in question
    assert "[b]Not yet done (fine) (1)[/]" in question
    assert "strictly" not in question


def test_move_to_play_with_every_check_passing_says_so(
    monkeypatch: pytest.MonkeyPatch,
):
    question = _question(
        monkeypatch, rules.Check("concept", "Fine", "pass", "x", "test")
    )
    assert question == "Every creation check passes."


def test_move_to_play_names_the_abilities_lacking_a_specialty(
    monkeypatch: pytest.MonkeyPatch,
):
    question = _question(
        monkeypatch,
        rules.Check(
            "childhood",
            "Each Ability has a specialty",
            "advice",
            "Brawl, Organization Lore: Durenmar",
            "test",
        ),
    )
    assert (
        "Each Ability has a specialty: [b]Brawl[/] and "
        "[b]Organization Lore: Durenmar[/] have none"
    ) in question
