"""A closed set of words is a `Literal` alias with its tuple read from it
(get_args), so the two can't drift; an alias written out beside the dict
or table it keys is checked against that dict here. A saga file holding a
stray word opens with it reset (test_value_repair has the repair itself)."""

from __future__ import annotations

import json
import typing
from dataclasses import asdict
from typing import Literal

import pytest
from support import everything_saga

from ars_magica_manager import (
    ahead,
    atlas,
    book_kinds,
    chronicle,
    index_locorum,
    medallions,
    players,
    research_text,
    scenes,
    storage,
    transfer,
)
from ars_magica_manager import books as book_rules
from ars_magica_manager import seasons as season_rules
from ars_magica_manager.forms import advance as advance_forms
from ars_magica_manager.forms import agents as agent_form
from ars_magica_manager.forms import device as device_form
from ars_magica_manager.models import (
    Agent,
    Breakthrough,
    Character,
    Creature,
    InstilledEffect,
    SceneUse,
    Session,
    agents,
    ancient_magic,
    artwork,
    books,
    clergy,
    common,
    conflicts,
    covenant,
    creature,
    definitions,
    devices,
    goods,
    hermetic_projects,
    holdings,
    laboratory,
    land_shaping,
    marriage,
    menagerie,
    mystery_cults,
    philosophy,
    polemic,
    religion,
    saga,
    ships,
    tmre_alchemy,
    traits,
    tribunal,
    world,
)
from ars_magica_manager.models import character as character_model
from ars_magica_manager.models.atlas import PinKind
from ars_magica_manager.models.checked import one_of, ordered
from ars_magica_manager.models.common import Realm, is_one_of, value_for, value_of
from ars_magica_manager.models.covenant import PowerLevelName
from ars_magica_manager.rules import agents as agent_rules
from ars_magica_manager.rules import (
    animal_grogs,
    battle,
    creation_covenant,
    enchantment,
    experiment,
    faerie_build,
    group_morale,
    hermetic_law,
    lunar,
    scores,
    siege,
    sites,
    warping,
)
from ars_magica_manager.rules import clergy as clergy_rules
from ars_magica_manager.rules import land_shaping as land_rules
from ars_magica_manager.rules import philosophy as philosophy_rules
from ars_magica_manager.rules import ships as ship_rules
from ars_magica_manager.seasons import defaults


def _words(alias: object) -> set[str]:
    """Every word a Literal alias (or a union of them) allows."""
    found: set[str] = set()
    for arg in typing.get_args(alias):
        found |= _words(arg) if typing.get_args(arg) else {arg}
    return found


@pytest.mark.parametrize(
    ("alias", "tuple_"),
    [
        (hermetic_projects.StagedKind, hermetic_projects.STAGED_KINDS),
        (hermetic_projects.ProjectKind, hermetic_projects.PROJECT_KINDS),
        (hermetic_projects.WorkQuality, hermetic_projects.QUALITIES),
        (hermetic_projects.WorkKind, hermetic_projects.WORK_KINDS),
        (hermetic_projects.StressOutcome, hermetic_projects.STRESS_OUTCOMES),
        (hermetic_projects.DeviceKind, hermetic_projects.DEVICE_KINDS),
        (menagerie.BeastKind, menagerie.BEAST_KINDS),
        (menagerie.Sex, menagerie.SEXES),
        (menagerie.Diet, menagerie.DIETS),
        (menagerie.BreedingAim, menagerie.AIMS),
        (polemic.PolemicKind, polemic.TEXT_KINDS),
        (polemic.Reach, polemic.REACHES),
        (polemic.Audience, polemic.AUDIENCES),
        (polemic.Side, polemic.SIDES),
        (polemic.DebateOutcome, polemic.OUTCOMES),
        (clergy.ChurchStanding, clergy.STANDINGS),
        (laboratory.LabActivitySpecialization, laboratory.LAB_ACTIVITY_SPECIALIZATIONS),
        (laboratory.LabSpecialization, laboratory.LAB_SPECIALIZATIONS),
        (saga.SceneState, scenes.STATES),
        (saga.AheadShow, ahead.SHOWS),
        (saga.PlayerRole, players.ROLES),
        (common.AuraRealm, common.AURA_REALMS),
        (siege.SiegeQuality, siege.QUALITIES),
        (PinKind, atlas.PIN_KINDS),
        (artwork.ArtworkBase, artwork.ARTWORK_BASES),
        (artwork.ArtWound, artwork.ART_WOUNDS),
        (character_model.CertamenStyle, character_model.CERTAMEN_STYLES),
        (character_model.TraditionEffectKind, character_model.TRADITION_EFFECT_KINDS),
        (character_model.TraditionItemKind, character_model.TRADITION_ITEM_KINDS),
        (character_model.CoverKind, character_model.COVER_KINDS),
        (character_model.CoverContact, character_model.COVER_CONTACTS),
        (character_model.BondApplies, character_model.BOND_APPLIES),
        (clergy.PetitionMethod, clergy.PETITION_METHODS),
        (clergy.CaseRole, clergy.CASE_ROLES),
        (clergy.Verdict, clergy.VERDICTS),
        (common.ExperimentalKind, common.EXPERIMENTAL_KINDS),
        (covenant.CensurePenalty, covenant.CENSURES),
        (definitions.RollCharacteristic, definitions.ROLL_CHARACTERISTICS),
        (definitions.TraditionCategory, definitions.TRADITION_CATEGORIES),
        (definitions.TraditionRealm, definitions.TRADITION_REALMS),
        (definitions.TraditionGift, definitions.TRADITION_GIFT),
        (definitions.CastingKind, definitions.CASTING_KINDS),
        (definitions.CastingDie, definitions.CASTING_DICE),
        (definitions.VisCap, definitions.VIS_CAPS),
        (definitions.BotchRule, definitions.BOTCH_RULES),
        (definitions.WarpingKind, definitions.WARPING_KINDS),
        (definitions.LevelSteps, definitions.LEVEL_STEPS),
        (goods.GoodKind, goods.GOOD_KINDS),
        (land_shaping.LandShape, land_shaping.SHAPES),
        (land_shaping.WallMaterial, land_shaping.WALL_MATERIALS),
        (land_shaping.LandFill, land_shaping.FILLS),
        (marriage.MarriageState, marriage.MARRIAGE_STATES),
        (marriage.MarriageFamily, marriage.MARRIAGE_FAMILIES),
        (marriage.MerchantStanding, marriage.MERCHANT_STANDINGS),
        (marriage.MarriageCustom, marriage.MARRIAGE_CUSTOMS),
        (mystery_cults.CultCharacteristic, mystery_cults.CULT_CHARACTERISTICS),
        (mystery_cults.CultWho, mystery_cults.CULT_WHO),
        (philosophy.FormulaKind, philosophy.FORMULA_KINDS),
        (tmre_alchemy.DigestProduct, tmre_alchemy.DIGEST_PRODUCTS),
        (tribunal.DocketKind, tribunal.DOCKET_KINDS),
        (tribunal.LawCaseKind, tribunal.LAW_CASE_KINDS),
        (tribunal.CaseKind, tribunal.CASE_KINDS),
        (index_locorum.PlaceKind, index_locorum.PLACE_KINDS),
        (world.DetailLevel, world.DETAIL_LEVELS),
        (world.LinkKind, world.LINK_KINDS),
        (common.XpTable, common.XP_TABLES),
        (common.FatigueLevel, common.FATIGUE_LEVELS),
        (common.WoundSource, common.WOUND_SOURCES),
        (common.AbilityCategory, common.ABILITY_CATEGORIES),
        (devices.HolderKind, devices.DEVICE_HOLDER_KINDS),
        (traits.SpellEffectKind, traits.EFFECT_KINDS),
        (traits.WoundLevel, traits.WOUND_LEVELS),
        (saga.WhoRolls, saga.WHO_ROLLS),
        (saga.AudienceKind, saga.AUDIENCE_KINDS),
        (saga.Star, saga.STARS),
        (saga.Grant, saga.GRANTS),
        (saga.TeachStatus, saga.TEACH_STATUSES),
        (character_model.Parity, character_model.PARITIES),
        (character_model.WoundSeverity, character_model.WOUND_SEVERITIES),
        (character_model.OrdealSize, character_model.ORDEAL_SIZES),
        (character_model.CoverStatus, character_model.COVER_STATUSES),
        (conflicts.FighterKind, conflicts.FIGHTER_KINDS),
        (conflicts.GroupBonus, conflicts.GROUP_BONUSES),
        (conflicts.GroupState, conflicts.GROUP_STATES),
        (conflicts.GroupState, [k for k in group_morale.STATES if k]),
        (marriage.MarriageEnding, marriage.MARRIAGE_ENDINGS),
        (character_model.BruiseSeverity, character_model.BRUISE_SEVERITIES),
        (common.VirtueFlawAudience, common.VIRTUE_FLAW_AUDIENCES),
        (common.LabCharacteristic, common.LAB_CHARACTERISTICS),
        (common.LabVfParameter, common.LAB_VF_PARAMETERS),
        (covenant.CovenantPrivilege, covenant.PRIVILEGES),
        (definitions.BoonHookCategory, definitions.COVENANT_BOON_HOOK_CATEGORIES),
        (definitions.DefenseKind, definitions.DEFENSE_KINDS),
        (definitions.EffectParameterKind, definitions.EFFECT_PARAMETER_KINDS),
        (definitions.WeaponTable, definitions.WEAPON_TABLES),
        (holdings.IncomeEffect, holdings.INCOME_EFFECTS),
        (land_shaping.WallFeature, land_shaping.FEATURE_KEYS),
    ],
)
def test_each_sets_tuple_holds_its_aliass_words(alias: object, tuple_: tuple):
    assert len(set(tuple_)) == len(tuple_)
    assert set(tuple_) == _words(alias)


@pytest.mark.parametrize(
    ("alias", "keys"),
    [
        (ships.ShipTypeKey, ship_rules.SHIP_TYPES),
        (devices.EnchantSize, devices.ENCHANT_SIZES),
        (devices.EnchantMaterial, devices.ENCHANT_MATERIALS),
        (devices.UsesPerDay, devices.EFFECT_FREQUENCIES),
        (devices.EffectExpiry, devices.EFFECT_EXPIRIES),
        (conflicts.BattleSize, battle.SIZES),
        (conflicts.BattleManeuver, battle.MANEUVERS),
        (conflicts.BattleEnemy, battle.ENEMIES),
        (conflicts.BattleEnemy, battle.ENEMY_UNITS),
        (conflicts.SiegeQuality, siege.DEFENSES),
        (conflicts.SiegeQuality, siege.SUPPLIES),
        (creature.FaerieRole, faerie_build.ROLES),
        (character_model.AnimalKind, animal_grogs.KINDS),
        (chronicle.EntryKind, chronicle.KINDS),
        (books.PhysicalForm, book_kinds.PHYSICAL_FORMS),
        (agents.AgentStatus, agent_rules.STATUS_RESISTANCE),
        (character_model.AuraTime, warping.AURA_TIMES),
        (character_model.ResearchKind, research_text._KINDS),
        (saga.MedallionSet, medallions.KEYS),
        (saga.PuissantLimits, scores.PUISSANT_LIMITS),
        (saga.Unplanned, [value for _label, value in defaults.OPTIONS]),
        (PowerLevelName, [p.name for p in creation_covenant.POWER_LEVELS]),
        (common.AuraRealm, lunar.REALMS),
        (hermetic_projects.WorkKind, hermetic_projects.WORK_KIND_LABELS),
        (hermetic_projects.DeviceKind, hermetic_projects.DEVICE_KIND_LABELS),
        (menagerie.BreedingAim, menagerie.AIM_LABELS),
        (saga.SceneState, scenes.STATE_LABELS),
        (saga.SceneState, scenes.ALLOWS),
        (saga.PlayerRole, players.ROLE_LABELS),
        (clergy.ChurchStanding, clergy_rules.STANDING_LABELS),
        (ancient_magic.BreakthroughKind, experiment.KINDS),
        (holdings.GearType, holdings.GEAR_POINTS),
        (philosophy.FormulaKind, philosophy_rules.KIND_ABILITY),
        (tribunal.LawCaseKind, [k.key for k in hermetic_law.KINDS]),
        (season_rules.AdvanceState, advance_forms.MARKS),
        (holdings.IncomeEffect, holdings.INCOME_EFFECT_MULTIPLIERS),
        (land_shaping.WallFeature, [f.key for f in land_rules.WALL_FEATURES]),
    ],
)
def test_each_written_out_alias_matches_the_table_it_keys(
    alias: object, keys: typing.Iterable[str]
):
    assert set(keys) == _words(alias)


def _field_words(hint: object) -> set[str]:
    """Every word a field's type allows, through its lists, its dict's
    values and its unions; "" (unset) left out."""
    found: set[str] = set()
    for arg in typing.get_args(hint):
        found |= {arg} if isinstance(arg, str) else _field_words(arg)
    return found - {""}


@pytest.mark.parametrize(
    ("record", "name", "tuple_"),
    [
        (Character, "detail", world.DETAIL_LEVELS),
        (covenant.Covenant, "detail", world.DETAIL_LEVELS),
        (Creature, "detail", world.DETAIL_LEVELS),
        (world.Neighbour, "detail", world.DETAIL_LEVELS),
        (traits.Ability, "xp_table", common.XP_TABLES),
        (definitions.AbilityDef, "xp_table", common.XP_TABLES),
        (traits.Ability, "category", common.ABILITY_CATEGORIES),
        (saga.Saga, "who_rolls", saga.WHO_ROLLS),
        (saga.AccountLine, "audience", saga.AUDIENCE_KINDS),
        (saga.AccountLine, "pick", saga.STARS),
        (saga.Handout, "grants", saga.GRANTS),
        (saga.TeachRequest, "status", saga.TEACH_STATUSES),
        (character_model.Background, "fortune_wealthy_in", character_model.PARITIES),
        (character_model.WoundState, "severity", character_model.WOUND_SEVERITIES),
        (character_model.WoundState, "source", common.WOUND_SOURCES),
        (character_model.Ordeal, "size", character_model.ORDEAL_SIZES),
        (character_model.DeepCover, "status", character_model.COVER_STATUSES),
        (conflicts.Combatant, "kind", conflicts.FIGHTER_KINDS),
        (conflicts.FightGroup, "bonus_to", conflicts.GROUP_BONUSES),
        (conflicts.FightGroup, "state", conflicts.GROUP_STATES),
        (marriage.Marriage, "ended", marriage.MARRIAGE_ENDINGS),
        (traits.SpellEffect, "kind", traits.EFFECT_KINDS),
        (traits.SpellEffect, "wound", traits.WOUND_LEVELS),
        (traits.SpellEffect, "sources", common.WOUND_SOURCES),
        (character_model.Wounds, "bruises", character_model.BRUISE_SEVERITIES),
        (character_model.Wounds, "spent_bruises", character_model.BRUISE_SEVERITIES),
        (definitions.VirtueFlawDef, "audience", common.VIRTUE_FLAW_AUDIENCES),
        (definitions.LabVirtueFlawDef, "parameters", common.LAB_VF_PARAMETERS),
        (covenant.Censure, "withheld", covenant.PRIVILEGES),
        (
            definitions.CovenantBoonHookDef,
            "category",
            definitions.COVENANT_BOON_HOOK_CATEGORIES,
        ),
        (definitions.MagicalDefense, "kind", definitions.DEFENSE_KINDS),
        (definitions.EffectParameter, "kind", definitions.EFFECT_PARAMETER_KINDS),
        (definitions.WeaponDef, "table", definitions.WEAPON_TABLES),
        (land_shaping.LandProject, "features", land_shaping.FEATURE_KEYS),
    ],
)
def test_a_closed_set_field_is_typed_with_its_set(
    record: type, name: str, tuple_: tuple[str, ...]
):
    assert _field_words(typing.get_type_hints(record)[name]) == set(tuple_)


@pytest.mark.parametrize(
    ("record", "name", "hint"),
    [
        (covenant.Covenant, "history", covenant.CovenantHistory),
        (covenant.Covenant, "arms", common.ArmsData),
        (world.Neighbour, "arms", common.ArmsData),
        (saga.Saga, "ruling_templates", list[saga.RulingTemplate] | None),
    ],
)
def test_a_saved_dict_with_fixed_keys_is_typed_by_them(
    record: type, name: str, hint: object
):
    assert typing.get_type_hints(record)[name] == hint


def _data() -> dict:
    return json.loads(json.dumps(asdict(everything_saga())))


def test_a_stray_detail_level_is_reset_on_open():
    data = _data()
    data["characters"][0]["detail"] = "Huge"
    opened, resets = storage.opened_from_data(data)
    assert opened.characters[0].detail == "Full"
    assert [(r.field, r.old) for r in resets] == [("detail", "Huge")]


def test_who_rolls_is_one_set_of_words_in_the_saga_and_the_dice():
    from ars_magica_manager import entered_dice

    assert {str(w) for w in entered_dice.WhoRolls} == set(saga.WHO_ROLLS)


def test_a_stray_handout_grant_gives_no_access_on_open():
    data = _data()
    data["handouts"] = [{"id": "h1", "grants": {"p2": "none", "p3": "reads"}}]
    opened, _ = storage.opened_from_data(data)
    assert opened.handouts[0].grants == {"p3": "reads"}


def test_a_stray_account_audience_is_the_storyguides_alone_on_open():
    data = _data()
    line = {"kind": "note", "text": "The traitor is Brother Ivo", "audience": "sg"}
    data["sessions"] = [{"id": "s1", "account": [line]}]
    opened, _ = storage.opened_from_data(data)
    assert opened.sessions[0].account[0].audience == "storyguide"


def test_a_stray_power_level_is_cleared_on_open():
    data = _data()
    data["covenants"][0]["power_level"] = "Mighty"
    opened, resets = storage.opened_from_data(data)
    assert opened.covenants[0].power_level == ""
    assert [(r.field, r.old, r.new) for r in resets] == [("power_level", "Mighty", "")]


def test_a_stray_bruise_severity_is_dropped_on_open():
    data = _data()
    data["characters"][0]["wounds"]["bruises"] = {"light": 1, "grazing": 2}
    opened, resets = storage.opened_from_data(data)
    assert opened.characters[0].wounds.bruises == {"light": 1}
    assert [(r.field, r.old, r.new) for r in resets] == [
        ("wounds.bruises[grazing]", "grazing", "")
    ]


def test_a_stray_bruise_is_named_as_written_but_never_saved():
    from ars_magica_manager.rules import harm

    assert harm.bruise_name("grazing") == "grazing"
    with pytest.raises(ValueError, match="grazing"):
        harm.add_bruise(character_model.Wounds(), "grazing")


def test_a_stray_bruise_severity_from_a_seat_is_refused():
    data = _data()
    data["characters"][0]["wounds"]["bruises"] = {"grazing": 2}
    with pytest.raises(ValueError, match=r"bruises\[grazing\]"):
        storage.saga_from_data(data, strict=True)


def test_a_stray_lab_item_characteristic_never_moves_its_points_on_open():
    """A grant's points stay on the word saved, which no lab total reads,
    rather than being moved onto the set's first word (Size)."""
    data = _data()
    grant = {"characteristic": "Charm", "points": 2}
    data["laboratories"][0]["item_benefits"] = [
        {"id": "b1", "device_id": "d1", "effect_id": "e1", "characteristics": [grant]}
    ]
    opened, resets = storage.opened_from_data(data)
    kept = opened.laboratories[0].item_benefits[0].characteristics[0]
    assert kept.characteristic == "Charm"
    assert resets == []


def test_a_lunar_aura_survives_load():
    """Dies Irae's Lunar aura (p. 36) is an aura's realm, not a stray one."""
    data = _data()
    data["covenants"][0]["aura_realm"] = "Lunar"
    opened, resets = storage.opened_from_data(data)
    assert opened.covenants[0].aura_realm == "Lunar"
    assert resets == []


def test_strict_refuses_a_stray_power_level():
    data = _data()
    data["covenants"][0]["power_level"] = "Mighty"
    with pytest.raises(ValueError, match=r"power_level: not one of"):
        storage.saga_from_data(data, strict=True)


def test_is_one_of_says_whether_a_word_is_in_the_set():
    assert is_one_of("Ignem", laboratory.LAB_SPECIALIZATIONS)
    assert not is_one_of("ignem", laboratory.LAB_SPECIALIZATIONS)
    assert not is_one_of(None, laboratory.LAB_SPECIALIZATIONS)


def test_value_for_reads_a_table_by_a_word_read_from_text():
    table: dict[Realm, int] = {"Magic": 1, "Divine": 2}
    assert value_for(table, "Divine", 0) == 2
    assert value_for(table, "Faerie", 0) == 0
    assert value_for(table, "divine", None) is None


def test_value_of_reads_a_table_by_a_word_and_refuses_another():
    table: dict[Realm, int] = {"Magic": 1, "Divine": 2}
    assert value_of(table, "Divine") == 2
    with pytest.raises(KeyError):
        value_of(table, "Faerie")


def test_a_realm_is_named_whatever_its_case_and_lunar_counts():
    assert sites.named_realm("lunar") == "Lunar"
    assert sites.named_realm("Faerie") == "Faerie"
    assert sites.named_realm("Elysium") is None
    assert sites.realm_of("") == "Magic"
    assert sites.realm_of("", "Divine") == "Divine"


def test_an_exported_covenant_with_no_realm_is_refused():
    stub = {"name": "Nowhere", "aura": 3, "aura_realm": "Elysium"}
    with pytest.raises(ValueError, match="one of the realms"):
        transfer._read_stubs({"stubs": {transfer.COVENANT: {"c1": stub}}})


def test_a_scene_state_this_copy_doesnt_know_is_kept_and_counts_as_ended():
    data = _data()
    use = SceneUse("u", scene_id="a", state="paused")
    data["sessions"] = [asdict(Session("s", real_date="2026-12-05", scenes=[use]))]
    opened, resets = storage.opened_from_data(data)
    kept = opened.sessions[0].scenes[0]
    assert kept.state == "paused"
    assert scenes.state(opened.sessions[0], kept) == scenes.ENDED
    assert resets == []


def test_a_blank_frequency_or_expiry_keeps_the_effects_own():
    effect = InstilledEffect(id="e", name="Ward", uses_per_day="6", expiry="7 years")
    copy = device_form.effect_from_values(
        effect, {"uses_per_day": None, "expiry": None}
    )
    assert (copy.uses_per_day, copy.expiry) == ("6", "7 years")


def test_a_set_put_in_another_order_keeps_every_word():
    Tier = Literal["Free", "Minor", "Major"]
    assert ordered(Tier, ("Minor", "Major", "Free")) == ("Minor", "Major", "Free")


def test_a_set_put_in_another_order_reads_only_the_aliass_words():
    """None beside the words, and a word two of its aliases share, are
    no words of their own."""
    Free = Literal["Free"]
    Pair = Literal["Free", "Minor"]
    Tier = Free | Pair | None
    assert ordered(Tier, ("Minor", "Free")) == ("Minor", "Free")


@pytest.mark.parametrize(
    "words", [("Minor", "Major"), ("Minor", "Major", "Free", "Free")]
)
def test_a_set_put_in_another_order_missing_or_doubling_a_word_is_refused(
    words: tuple[str, ...],
):
    Tier = Literal["Free", "Minor", "Major"]
    with pytest.raises(ValueError, match="Free, Minor, Major"):
        ordered(Tier, words)


def test_one_of_takes_a_value_by_its_text():
    assert one_of(6, devices.EFFECT_FREQUENCIES, "uses") == "6"


def test_a_pack_agent_with_a_stray_status_counts_as_free():
    agent = Agent.from_dict({"name": "Odo", "status": "lord"})
    assert agent_rules.resistance(agent.status, []) == 1
    assert agent_form.status_label(agent) == "Free Social Virtue"


def test_a_pack_creature_with_a_stray_role_shows_it_as_written():
    creature = Creature.from_dict(
        {"id": "f", "name": "Puck", "realm": "Faerie", "faerie_role": "Jester"}
    )
    assert faerie_build.role_text(creature).startswith("Jester")


def test_a_pack_ship_of_a_stray_type_has_no_book_cost():
    ship = ships.Ship.from_dict({"name": "Wave", "ship_type": "galleon"}, "Wave")
    assert ship_rules.book_cost(ship) is None


def test_a_goal_the_magus_lacks_counts_as_minor():
    magus = Character(id="m", name="Magus", type="magus")
    magus.breakthroughs.append(Breakthrough(name="Ward", kind="Major"))
    assert experiment.goal_kind(magus, "Ward") == "Major"
    assert experiment.goal_kind(magus, "Unknown") == "Minor"


@pytest.mark.parametrize(
    ("uses", "row"),
    [(1, "1"), (4, "6"), (50, "50"), (51, "Unlimited"), (0, "Unlimited")],
)
def test_a_bond_powers_uses_are_priced_at_the_row_at_or_above(uses: int, row: str):
    assert enchantment.frequency_of(uses) == row


def test_a_ship_type_is_found_by_key_or_not_at_all():
    assert ship_rules.ship_type("ferry") is ship_rules.SHIP_TYPES["ferry"]
    assert ship_rules.ship_type("galleon") is None


def test_a_physical_form_is_none_for_an_ordinary_book():
    assert book_kinds.physical_form("") is None
    assert book_kinds.physical_form("Exemplar") is book_kinds.PHYSICAL_FORMS["Exemplar"]


def test_a_chronicle_kind_this_version_doesnt_know_is_none():
    assert chronicle.kind_named("begin") is chronicle.KINDS["begin"]
    assert chronicle.kind_named("someday") is None


def test_an_owner_choice_splits_into_its_kind_and_id():
    assert book_rules.parse_owner_value("covenant:c1") == ("covenant", "c1")
    assert book_rules.parse_owner_value("") == (None, None)
    assert book_rules.parse_owner_value("dragon:d1") == (None, None)


@pytest.mark.parametrize(
    ("text", "found"),
    [("", ""), ("Roman Catholic", "Christian"), ("Sun and moon", "Other")],
)
def test_a_religion_saved_as_text_is_read_as_one_of_the_list(
    text: str, found: Literal["", "Christian", "Other"]
):
    assert religion.religion_from_text(text) == found
