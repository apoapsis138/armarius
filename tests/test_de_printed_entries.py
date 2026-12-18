"""Entries the Definitive Edition prints are offered with no supplement in
play (DE pp. 235-246, 293-297, 384-385, 438-440, 486-487)."""

from __future__ import annotations

import pytest

from ars_magica_manager import catalog, sourcebooks, traditions
from ars_magica_manager.models import (
    Character,
    LabFeatureDef,
    LabVirtueFlawDef,
    Saga,
    TraditionDef,
    VirtueFlawDef,
)
from ars_magica_manager.rules import activities, lab_seasons

DE_ONLY = Saga(id="s", name="S", books_in_play=[])
BOOKS = sourcebooks.content_books(DE_ONLY)

#: Mundane beast Qualities, DE pp. 438-440.
QUALITIES = (
    "vf_accomplished_flyer",
    "vf_aggressive",
    "vf_ambush_predator",
    "vf_amphibious",
    "vf_aquatic",
    "vf_camouflage",
    "vf_constriction",
    "vf_crafty",
    "vf_crushing_jaws",
    "vf_defensive_fighter",
    "vf_domesticated",
    "vf_extra_natural_weapons",
    "vf_eyes_of_the_bat",
    "vf_fast_runner",
    "vf_fast_flyer",
    "vf_fins",
    "vf_good_jumper",
    "vf_grapple",
    "vf_hardy",
    "vf_herd_animal",
    "vf_imposing_appearance",
    "vf_keen_eyesight",
    "vf_keen_sense_of_smell_quality",
    "vf_large_claws",
    "vf_large_horns_antlers",
    "vf_large_teeth",
    "vf_loathsome_appearance",
    "vf_mimicry",
    "vf_overrun",
    "vf_pack_animal",
    "vf_pack_herd_leader",
    "vf_pursuit_predator",
    "vf_roll_attack",
    "vf_sharp_ears_quality",
    "vf_shell",
    "vf_skilled_climber",
    "vf_slippery",
    "vf_smell_water",
    "vf_spiny",
    "vf_survive_without_water",
    "vf_swallow_whole",
    "vf_timid",
    "vf_tireless",
    "vf_thick_fur_thick_scales",
    "vf_tough_hide",
    "vf_venomous",
    "vf_vocal",
)

#: Mystery Virtues and Flaws (DE pp. 235, 239, 241-242) and Infernal ones
#: (DE pp. 486-487).
VIRTUES_FLAWS = (
    "vf_secret_name",
    "vf_spell_timing",
    "vf_hubris",
    "vf_corrupted_beast",
    "vf_demonic_weakness",
    "vf_greater_infernal_power",
    "vf_lesser_infernal_power",
    "vf_horrifying_appearance",
)


@pytest.mark.parametrize("vf_id", QUALITIES + VIRTUES_FLAWS)
def test_a_virtue_or_quality_printed_in_de_is_offered_with_de_alone(vf_id: str) -> None:
    entry = catalog.load_virtue_flaw_catalog_by_id()[vf_id]
    assert catalog.why_not_offered(entry, BOOKS) == ""


@pytest.mark.parametrize("tradition_id", ["trad_beast_masters", "trad_tempestaria"])
def test_an_ex_miscellanea_tradition_printed_in_de_is_offered_with_de_alone(
    tradition_id: str,
) -> None:
    assert tradition_id in {t.id for t in traditions.in_play(DE_ONLY)}


def test_hermetic_taming_is_offered_with_de_alone() -> None:
    magus = Character(id="m", name="M", type="magus")
    books = sourcebooks.rule_books(DE_ONLY)
    offered = activities.activities_for(magus, lab=True, books=books)
    assert lab_seasons.TAMING in {a.key for a in offered}


def test_des_54_laboratory_virtues_and_flaws_are_offered_with_de_alone() -> None:
    """DE pp. 293-296: 17 Structure, 20 Outfitting, 17 Supernatural."""
    offered = [
        e
        for e in catalog.load_lab_virtue_flaw_catalog()
        if not catalog.why_not_offered(e, BOOKS)
    ]
    assert len(offered) == 54


def test_des_36_laboratory_features_are_credited_to_it() -> None:
    """DE pp. 296-297."""
    credited = [e for e in catalog.load_lab_feature_catalog() if e.de_page]
    assert len(credited) == 36


def _de_paged() -> list[
    VirtueFlawDef | LabVirtueFlawDef | LabFeatureDef | TraditionDef
]:
    return [
        *catalog.load_virtue_flaw_catalog(),
        *catalog.load_lab_virtue_flaw_catalog(),
        *catalog.load_lab_feature_catalog(),
        *traditions.all_traditions(),
    ]


def test_an_entry_credited_to_de_first_has_a_de_page_and_is_offered_with_de_alone() -> (
    None
):
    for entry in _de_paged():
        credited = (
            sourcebooks.first_book(entry.source) == sourcebooks.CORE
            and len(sourcebooks.books_of(entry.source)) > 1
        )
        assert (entry.de_page is not None) == credited, entry
        if entry.de_page is not None:
            assert sourcebooks.content_offered_in(BOOKS, entry.source), entry


#: The pages of DE each catalog's credited entries are printed on.
DE_PAGES = {
    VirtueFlawDef: {235, 239, 241, 242, 438, 439, 440, 486, 487},
    LabVirtueFlawDef: set(range(293, 297)),
    LabFeatureDef: {296, 297},
    TraditionDef: {243, 245},
}


def test_a_de_page_is_one_the_entrys_kind_is_printed_on() -> None:
    for entry in _de_paged():
        if entry.de_page is not None:
            assert entry.de_page in DE_PAGES[type(entry)], entry


@pytest.mark.parametrize("vf_id", ["vf_trunk", "vf_fast_swimmer"])
def test_a_quality_de_does_not_print_still_needs_its_supplement(vf_id: str) -> None:
    entry = catalog.load_virtue_flaw_catalog_by_id()[vf_id]
    assert catalog.why_not_offered(entry, BOOKS)


def test_a_laboratory_virtue_de_does_not_print_still_needs_its_supplement() -> None:
    volcano = catalog.load_lab_virtue_flaw_catalog_by_id()["labvf_dormant_volcano"]
    assert catalog.why_not_offered(volcano, BOOKS)


@pytest.mark.parametrize(
    "vf_id",
    ["vf_demonic_weakness", "vf_greater_infernal_power", "vf_lesser_infernal_power"],
)
def test_an_infernal_beast_entry_does_not_send_de_alone_to_a_supplement_chapter(
    vf_id: str,
) -> None:
    """DE p. 487 designs the Power as a Hermetic spell, or by Realms of
    Power: The Infernal if it is in play."""
    description = catalog.load_virtue_flaw_catalog_by_id()[vf_id].description
    assert "Chapter" not in description


@pytest.mark.parametrize(
    ("tradition_id", "page"),
    [("trad_beast_masters", "DE pp. 243-244"), ("trad_tempestaria", "DE p. 246")],
)
def test_a_de_tradition_cites_des_guideline_page(tradition_id: str, page: str) -> None:
    assert page in catalog.load_tradition_catalog_by_id()[tradition_id].guideline_source
