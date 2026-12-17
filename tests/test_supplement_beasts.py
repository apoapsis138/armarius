"""The supplements' mundane animals, as the books give them."""

import pytest

from ars_magica_manager import bestiary_book, sourcebooks
from ars_magica_manager.models import Creature

#: By catalog key: book, page, Size, Soak and Characteristics (Cun, Per, Pre,
#: Com, Str, Sta, Dex, Qik). A kind of fish is the template (ML p. 58) with
#: the changes its line prints.
FULL_BLOCKS = {
    "ml_fish": ("ML", 58, -4, 1, (-3, -2, -5, -6, -8, 3, 0, 4)),
    "ml_crab": ("ML", 58, -5, 5, (-2, -2, -5, -6, -7, 3, 0, 5)),
    "ml_dogfish": ("ML", 58, -3, 1, (-2, -2, -5, -6, -6, 3, 0, 3)),
    "ml_dolphin": ("ML", 58, 0, 1, (0, -2, -5, -6, 0, 3, 0, 0)),
    "ml_eel": ("ML", 58, -5, 1, (-3, -2, -5, -6, -10, 3, 0, 5)),
    "ml_grey_mullet": ("ML", 58, -4, 1, (-3, -2, -5, -6, -8, 3, 0, 6)),
    "ml_mackerel": ("ML", 58, -4, 1, (-3, -2, -5, -6, -8, 3, 0, 4)),
    "ml_octopus": ("ML", 58, -4, 1, (-3, -2, -5, -6, -8, 3, 0, 4)),
    "ml_salmon": ("ML", 58, -2, 1, (-3, -2, -5, -6, -4, 3, 0, 2)),
    "ml_sole": ("ML", 58, -4, 1, (-3, -2, -5, -6, -8, 3, 0, 4)),
    "ml_grey_seal": ("ML", 59, 1, 5, (0, 0, -2, -5, 2, 3, 1, 1)),
    "moh_asp": ("MoH", 10, -3, 2, (-1, -2, -6, -6, -6, 2, 2, 2)),
    "moh_bat": ("MoH", 10, -9, 0, (-1, 3, 0, -2, -18, 0, 2, 11)),
    "ttt_spider_swarm": ("TTT", 120, 1, 0, (-1, -2, -5, -6, 2, 0, 2, 4)),
    "bss_camel": ("BS&S", 136, 2, 3, (-2, 0, -4, -5, 1, 3, 0, -2)),
    "bss_painted_dog": ("BS&S", 137, -1, 2, (0, 0, -2, -4, -3, 2, 3, 2)),
    "bss_fox": ("BS&S", 138, -4, -1, (1, 0, -2, -5, -6, -1, 2, 6)),
    "bss_goat": ("BS&S", 138, -1, 1, (-1, 1, -4, -5, 0, 1, 2, 1)),
    "bss_hyena": ("BS&S", 139, -1, 3, (1, 2, -4, -1, -1, 2, 1, 2)),
    "bss_jackal": ("BS&S", 140, -2, 2, (0, 0, -2, -4, -3, 2, 3, 3)),
    "bss_waral": ("BS&S", 140, 2, 8, (1, 0, -6, -6, 5, 2, 2, -1)),
    "bss_ostrich": ("BS&S", 140, 1, 3, (-2, 2, -1, -2, 2, 2, 2, 3)),
    "bss_scorpion": ("BS&S", 141, -5, 4, (-2, -2, -5, -6, -10, 2, 2, 6)),
    "bss_karkadann": ("BS&S", 142, 4, 11, (-1, 0, -4, -5, 8, 1, 0, -1)),
    "bss_vulture": ("BS&S", 143, -4, 3, (0, 4, -6, -2, -4, 3, 1, 4)),
    "lotn_hippopotamus": ("LotN", 18, 4, 6, (-1, 0, -4, -5, 8, 3, 1, -4)),
    "lotn_crocodile": ("LotN", 19, 3, 12, (1, 0, -2, -5, 6, 2, 1, 1)),
    "lotn_elephant": ("LotN", 20, 5, 10, (1, 1, 1, -5, 12, 3, 0, -3)),
    "lotn_mongoose": ("LotN", 21, -4, 3, (1, 0, -2, -5, -5, 2, 1, 4)),
    "lotn_baboon": ("LotN", 22, -2, 1, (2, 0, -2, 0, -4, 0, 2, 1)),
    "lotn_serpent": ("LotN", 23, 4, 3, (0, -2, -6, -6, 8, 2, 2, 0)),
    "lotn_scorpion_fish": ("LotN", 97, 5, 10, (-2, -2, -5, -6, 10, 3, 1, 0)),
    "tctc_gazelle": ("TC&TC", 155, -1, 4, (-2, 1, -4, -4, -2, 3, 1, 3)),
    "tctc_bactrian_camel": ("TC&TC", 170, 2, 4, (-2, -1, -4, -5, 3, 4, -1, -2)),
    "tctc_asian_elephant": ("TC&TC", 173, 4, 9, (0, 1, -4, -5, 10, 3, 0, -2)),
    "tctc_steppe_pony": ("TC&TC", 179, 1, 4, (-2, 0, 0, -4, 2, 4, -2, 3)),
    "loh_scorpion_swarm": ("LoH", 44, 1, 0, (-1, -2, -5, -6, 2, 0, 2, 4)),
    "loh_large_fish": ("LoH", 105, 0, 5, (-3, -2, -5, -6, 0, 4, 0, -2)),
    "loh_shark": ("LoH", 105, 2, 6, (-3, -2, -5, -6, 4, 4, 1, -3)),
    "ff_sarda_whale": ("F&F", 66, 9, 10, (-3, -2, 2, 0, 19, 5, 2, -4)),
    "mc_badger": ("HoH:MC", 41, -3, 3, (1, 0, -2, -5, -4, 3, -1, 3)),
    "mc_crow": ("HoH:MC", 41, -4, 0, (0, 3, -1, 1, -8, 0, 1, 7)),
    "mc_dove": ("HoH:MC", 41, -5, 0, (-1, 2, -2, -2, -10, 0, 3, 6)),
    "mc_eagle": ("HoH:MC", 41, -2, 0, (-1, 3, -1, -2, -4, 0, 1, 5)),
    "mc_lizard": ("HoH:MC", 41, -6, 2, (-3, -2, -5, -6, -12, 2, 2, 5)),
    "mc_otter": ("HoH:MC", 41, -3, 0, (0, 0, -2, -5, -3, 0, 1, 3)),
    "mc_swan": ("HoH:MC", 41, -1, 3, (-1, 2, -2, 1, -2, 3, 2, 3)),
    "mc_weasel": ("HoH:MC", 41, -7, 0, (1, 0, -2, -5, -11, 0, 1, 7)),
    "bss_sheep": ("BS&S", 138, -2, 1, (-2, 1, -4, -5, -2, 1, 2, 2)),
    "lotn_leopard": ("LotN", 87, 1, 8, (2, 0, 0, 0, 4, 3, 2, 2)),
    "tctc_golden_eagle": ("TC&TC", 177, -2, -2, (-1, 3, 1, -2, -6, 2, 1, 6)),
    "lotn_giant_eel": ("LotN", 97, 4, 3, (0, -2, -6, -6, 8, 2, 2, 0)),
    "tctc_saluqi": ("TC&TC", 104, -2, 3, (0, 1, 1, -4, -4, 3, 1, 5)),
    "tctc_saqr": ("TC&TC", 106, -3, -2, (-1, 3, -1, -2, -6, 2, 1, 6)),
    "tctc_shahin": ("TC&TC", 106, -4, -2, (-1, 3, -1, -2, -8, 2, 1, 7)),
    "tctc_arabian_racehorse": ("TC&TC", 104, 2, 3, (-2, 0, 1, -4, 4, 3, -2, 3)),
    "tctc_flying_serpent": ("TC&TC", 117, -4, 2, (-1, -2, -6, -6, -8, 2, 2, 4)),
    "lotn_cercopithecus": ("LotN", 22, -4, 1, (2, 0, -3, 0, -8, 0, 2, 4)),
    "lotn_callithrix": ("LotN", 22, -3, 1, (2, 0, -2, 0, -6, 0, 2, 3)),
    "lotn_sphinx": ("LotN", 22, -2, 1, (2, 0, -2, 0, -4, 0, 2, 1)),
}


@pytest.mark.parametrize("key", sorted(FULL_BLOCKS))
def test_the_animal_is_in_the_bestiary_as_printed(key: str) -> None:
    book_key, page, size, soak, chars = FULL_BLOCKS[key]
    entry = bestiary_book.by_key(key)
    assert entry is not None
    assert (entry.group, entry.book, entry.page) == ("Mundane Beasts", book_key, page)
    creature = bestiary_book.build(entry)
    assert (creature.size, creature.soak) == (size, soak)
    c = creature.characteristics
    assert (
        c.intelligence,
        c.perception,
        c.presence,
        c.communication,
        c.strength,
        c.stamina,
        c.dexterity,
        c.quickness,
    ) == chars


@pytest.mark.parametrize(
    "key, extra",
    [
        ("ml_salmon", 2),
        ("ml_dolphin", 1),
        ("tctc_saqr", 3),
        ("tctc_shahin", 0),
    ],
)
def test_the_animal_has_the_fatigue_levels_its_qualities_give(key: str, extra: int):
    # HoH:MC p. 42: Tireless two more levels, Pursuit Predator one.
    creature = _built(key)
    assert creature.fatigue_levels.count("/") == extra


@pytest.mark.parametrize(
    "key, attack",
    [
        ("ml_octopus", ("Dodge", 2, None, 7, None)),
        ("bss_sheep", ("Hooves", 4, 6, 6, -1)),
        ("mc_badger", ("Grapple", 3, 4, 8, None)),
    ],
)
def test_the_animal_attacks_as_its_changes_give(key: str, attack: tuple):
    found = {
        (a.name, a.init, a.attack, a.defense, a.damage) for a in _built(key).attacks
    }
    assert attack in found


def test_the_flying_serpent_keeps_the_adders_venom():
    assert [p.name for p in _built("tctc_flying_serpent").powers] == [
        p.name for p in _built("adder").powers
    ]


def test_the_eagle_has_a_second_set_of_natural_weapons():
    book = bestiary_book.by_key("mc_eagle")
    assert book is not None
    assert "Extra Natural Weapons" in book.entry["block"]["virtues_flaws"]


@pytest.mark.parametrize("sourcebook", ["ML", "LotN", "TC&TC", "BS&S", "HoH:MC"])
def test_a_books_animals_are_offered_only_while_it_is_in_play(sourcebook: str):
    animals = {c.key for c in bestiary_book.catalog() if c.book == sourcebook}
    with_it = {k for _l, k in bestiary_book.options(frozenset({"DE", sourcebook}))}
    without = {k for _l, k in bestiary_book.options(frozenset({"DE"}))}
    assert animals and animals <= with_it
    assert not animals & without


def test_the_source_line_names_every_book_the_bestiary_cites():
    cited = {c.book for c in bestiary_book.catalog() if c.book}
    for abbreviation in cited:
        title = sourcebooks.SOURCEBOOKS[abbreviation]
        for subtitle in (": Mythic Africa", ": The Provençal Tribunal"):
            title = title.removesuffix(subtitle)
        assert title in bestiary_book.SOURCE, abbreviation


def _built(key: str) -> Creature:
    book = bestiary_book.by_key(key)
    assert book is not None, key
    return bestiary_book.build(book)
