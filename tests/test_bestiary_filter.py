"""The Bestiary's page list: each creature's realm (Mundane for none), the
Form of its Might and the region it is found in, its search words, the
realm headings with their counts, and Group by kept beside the filters."""

from __future__ import annotations

from ars_magica_manager import bestiary_book, creatures, settings, viewing
from ars_magica_manager import bestiary_filter as bf
from ars_magica_manager import page_lists as pls
from ars_magica_manager.commands import Facet
from ars_magica_manager.creatures import MUNDANE
from ars_magica_manager.filter_state import facet_values, facet_words
from ars_magica_manager.models import Creature, Neighbour, Saga
from ars_magica_manager.models.common import REALMS
from ars_magica_manager.sheets import creature as crs


def _saga() -> Saga:
    # Two deserts of one name; an oasis inside the first. The ghul is at the
    # oasis, the jinn in the second desert, the hound nowhere. The demon is
    # kept from the players, and so is the second desert.
    saga = Saga(id="s", name="S")
    saga.neighbours += [
        Neighbour(id="desert", name="The Great Desert", kind="place"),
        Neighbour(id="oasis", name="An Oasis", kind="place", place_id="desert"),
        Neighbour(id="desert2", name="The Great Desert", kind="place"),
        Neighbour(id="atlas", name="The Atlas", kind="place"),
    ]
    saga.creatures += [
        Creature(
            id="ghul",
            name="Ghul",
            realm="Infernal",
            might_form="Corpus",
            place_id="oasis",
            source="Realms of Power: The Infernal p. 90",
        ),
        Creature(id="jinn", name="Jinn", realm="Magic", place_id="desert2"),
        Creature(
            id="hound",
            name="Hound",
            many=True,
            how_many="Packs",
            source="Lords of Men p. 50",
        ),
        Creature(
            id="demon",
            name="Demon of Thirst",
            realm="Infernal",
            might_form="Aquam",
            place_id="atlas",
            known=False,
        ),
    ]
    desert2 = saga.neighbour("desert2")
    assert desert2 is not None
    desert2.known = False
    return saga


def _entry(saga: Saga, value: str):
    return next(e for e in bf.entries(saga) if e.value == value)


def test_each_creature_has_its_realm_or_mundane_and_its_form() -> None:
    saga = _saga()
    assert [e.label for e in bf.entries(saga)] == [
        "Demon of Thirst",
        "Ghul",
        "Hound",
        "Jinn",
    ]
    assert facet_values(_entry(saga, "ghul"), bf.REALM) == ["Infernal"]
    assert facet_values(_entry(saga, "ghul"), bf.FORM) == ["Corpus"]
    assert facet_values(_entry(saga, "hound"), bf.REALM) == ["Mundane"]
    # A realm creature with no Form passes any Form, and none once chosen.
    assert facet_values(_entry(saga, "jinn"), bf.FORM) == []


def test_a_creature_lies_in_the_region_round_its_place() -> None:
    saga = _saga()
    assert facet_values(_entry(saga, "ghul"), bf.REGION) == ["desert"]
    assert facet_values(_entry(saga, "hound"), bf.REGION) == []
    # Two of one name are told apart, as the Region's are.
    assert facet_words(bf.entries(saga), bf.REGION) == {
        "desert": "The Great Desert (1)",
        "desert2": "The Great Desert (2)",
        "atlas": "The Atlas",
    }


def test_the_search_finds_the_many_words_and_the_source() -> None:
    saga = _saga()
    entries = bf.entries(saga)
    assert [e.label for e in pls.matching(bf.PAGE, entries, "packs", {})] == ["Hound"]
    assert [e.label for e in pls.matching(bf.PAGE, entries, "infernal p. 90", {})] == [
        "Ghul"
    ]


def test_a_seat_is_offered_nothing_of_a_hidden_creature_or_place() -> None:
    saga = _saga()
    with viewing.reading_as(viewing.TABLE_VIEWER, saga):
        entries = bf.entries(saga)
    assert [e.label for e in entries] == ["Ghul", "Hound", "Jinn"]
    assert facet_words(entries, bf.REGION) == {"desert": "The Great Desert"}
    assert facet_values(next(e for e in entries if e.value == "jinn"), bf.REGION) == []
    assert "Aquam" not in [v for e in entries for v in facet_values(e, bf.FORM)]


def test_a_realm_creature_with_no_form_drops_out_once_a_form_is_chosen() -> None:
    entries = bf.entries(_saga())
    passing = pls.matching(bf.PAGE, entries, "", {bf.FORM: "Corpus"})
    assert [e.label for e in passing] == ["Ghul"]


def test_the_realm_filter_offers_every_realm_and_mundane() -> None:
    [realm] = [f for f in bf.PAGE.filters if f.name == bf.REALM]
    assert isinstance(realm, Facet)
    assert set(realm.order) == {*REALMS, MUNDANE}


def test_the_headings_follow_the_book_and_count_what_shows() -> None:
    listed = creatures.listed(_saga())
    every = [c.id for c in listed]
    groups = crs.bestiary_groups(listed, every, narrowed=False)
    assert [(g, t) for g, t, _cs in groups] == [
        (bestiary_book.MUNDANE_BEASTS, "Mundane Beasts (1)"),
        ("Magic", "Magic (1)"),
        ("Infernal", "Infernal (2)"),
    ]
    groups = crs.bestiary_groups(listed, ["ghul"], narrowed=True)
    assert [(t, [c.name for c in cs]) for _g, t, cs in groups] == [
        ("Infernal (1 of 2)", ["Ghul"])
    ]


def test_keeping_the_filters_drops_a_stale_key_but_keeps_group_by() -> None:
    settings.update_settings(
        **{pls.SETTING: {bf.PAGE.key: {"Size": "-1", bf.GROUP_BY: bf.BY_NONE}}}
    )
    pls.keep(bf.PAGE, {bf.REALM: "Magic"})
    saved = settings.load_settings()[pls.SETTING]
    assert isinstance(saved, dict)
    assert saved[bf.PAGE.key] == {bf.GROUP_BY: bf.BY_NONE, bf.REALM: "Magic"}


def test_group_by_is_kept_beside_the_filters_and_read_back() -> None:
    assert bf.group_by() == bf.BY_REALM
    pls.keep(bf.PAGE, {bf.REALM: "Magic"})
    bf.choose_group_by(bf.BY_NONE)
    assert bf.group_by() == bf.BY_NONE
    # Choosing filters again (or clearing them) leaves Group by alone, as
    # the bar keeps them too (only the filters on show).
    pls.keep(bf.PAGE, {}, {bf.REALM, bf.FORM})
    assert bf.group_by() == bf.BY_NONE
    saved = settings.load_settings()[pls.SETTING]
    assert isinstance(saved, dict)
    assert saved[bf.PAGE.key] == {bf.GROUP_BY: bf.BY_NONE}


def test_a_missing_or_damaged_group_by_reads_as_realm() -> None:
    settings.update_settings(**{pls.SETTING: {bf.PAGE.key: {bf.GROUP_BY: "size"}}})
    assert bf.group_by() == bf.BY_REALM
    settings.update_settings(**{pls.SETTING: {bf.PAGE.key: "damaged"}})
    assert bf.group_by() == bf.BY_REALM
    bf.choose_group_by(bf.BY_NONE)
    assert bf.group_by() == bf.BY_NONE
