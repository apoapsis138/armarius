import re
from collections import defaultdict

from ars_magica_manager import catalog, sourcebooks
from ars_magica_manager.rules import options


def test_every_entry_names_a_known_book_pages_family_kind_and_subject():
    bad = [
        o.key
        for o in options.OPTIONS
        if not (o.book == "" or o.book in sourcebooks.SOURCEBOOKS)
        or not re.fullmatch(r"\d+(-\d+)?(, \d+(-\d+)?)*", o.pages)
        or not o.chapter.startswith("Chapter ")
        or o.family not in options.FAMILIES
        or o.kind not in options.KINDS
        or o.subject not in options.SUBJECTS
    ]
    assert bad == []


def test_every_subject_is_settled_by_an_entry():
    unused = set(options.SUBJECTS) - {o.subject for o in options.OPTIONS}
    assert unused == set()


def test_the_entries_of_a_system_share_a_book_and_have_one_switch():
    books: defaultdict[str, set[str]] = defaultdict(set)
    for o in options.OPTIONS:
        books[o.system].add(o.book)
    assert {s: b for s, b in books.items() if len(b) > 1} == {}
    assert {o.key for o in options.SWITCHES} == set(books)


def test_a_virtue_that_needs_a_rule_is_in_the_catalog():
    known = catalog.load_virtue_flaw_catalog_by_id()
    missing = {v for o in options.OPTIONS for v in o.needed_by} - set(known)
    assert missing == set()


def test_a_books_switches_on_one_subject_are_each_others_alternatives():
    systems: defaultdict[tuple[str, str], set[str]] = defaultdict(set)
    for o in options.OPTIONS:
        if o.book:
            systems[o.book, o.subject].add(o.system)
    missing = {
        system: others - {system} - {a.system for a in options.alternatives(system)}
        for others in systems.values()
        for system in others
    }
    assert {s: m for s, m in missing.items() if m} == {}


def test_every_book_has_its_year_and_books_of_a_year_an_order():
    assert set(sourcebooks.PUBLISHED) | sourcebooks.UNDATED == set(
        sourcebooks.SOURCEBOOKS
    )
    assert not set(sourcebooks.PUBLISHED) & sourcebooks.UNDATED
    by_year: defaultdict[int, list[int]] = defaultdict(list)
    for year, order in sourcebooks.PUBLISHED.values():
        by_year[year].append(order)
    assert {y: o for y, o in by_year.items() if len(o) != len(set(o))} == {}


def test_option_tables_reexport_every_option_and_subject_by_family():
    from ars_magica_manager.rules import option_tables

    from_modules = [o.key for mod in option_tables.FAMILY_MODULES for o in mod.OPTIONS]
    assert set(from_modules) == {o.key for o in options.OPTIONS}
    assert len(from_modules) == len(options.OPTIONS)
    for mod in option_tables.FAMILY_MODULES:
        families = {o.family for o in mod.OPTIONS}
        assert len(families) == 1, f"{mod.__name__} mixes families: {families}"
        assert set(mod.SUBJECTS) == {o.subject for o in mod.OPTIONS}

    # Display order on Saga Settings (per heading) and book sheets.
    assert [o.key for o in options.OPTIONS[:29]] == [
        options.SIMPLE_DICE_ONLY,
        options.CONFIRM_SPELL_EFFECTS,
        options.DOMINION_MAGIC_RESISTANCE,
        options.HARSHER_INFERNAL_VIS,
        options.INCOME_PER_MAGUS,
        options.STRICT_CREATION,
        options.ANY_SPELL_PARAMETER,
        options.LONGEVITY_SUBSTITUTE_VIS,
        options.EXTENDED_BOOK_QUALITY,
        options.RESEARCH_AIDS_STACK,
        options.BRUISES,
        options.ART_ACADEME_MEDICINE,
        options.ART_ACADEME_WOUND_RECOVERY,
        options.ART_ACADEME_LASTING_DAMAGE,
        options.DOMINION_GROWTH,
        options.AURA_CHANGE,
        options.INFERNAL_AURA_CHANGE,
        options.STANDARD_APPRENTICESHIP,
        options.CANTATIONS_IN_PLAY,
        options.HAZARDOUS_LAB_TEXTS,
        options.NO_MAGICAL_LAB_TEXTS,
        options.LARGE_LIBRARY,
        options.MORALE_DISCIPLINE,
        options.CHARTER_STRENGTH,
        options.FOUR_FOOTED_ENCUMBRANCE,
        options.DIVINE_ASCENT,
        options.FAERIE_CALLING,
        options.VITUPERATION,
        options.INSTANT_TRANSPORT_TRAITS,
    ]
    assert [o.key for o in options.SETTINGS if o.group == options.DICE] == [
        options.SIMPLE_DICE_ONLY,
        options.CONFIRM_SPELL_EFFECTS,
    ]
    assert [o.key for o in options.SETTINGS if o.group == options.MAGI] == [
        options.STRICT_CREATION,
        options.ANY_SPELL_PARAMETER,
        options.LONGEVITY_SUBSTITUTE_VIS,
    ]
    assert [o.key for o in options.SETTINGS if o.group == options.REALMS] == [
        options.DOMINION_MAGIC_RESISTANCE,
    ]
    assert [o.key for o in options.SETTINGS if o.group == options.LIBRARY] == [
        options.RESEARCH_AIDS_STACK,
    ]
    assert [o.key for o in options.SETTINGS if o.group == options.COVENANTS] == [
        options.INCOME_PER_MAGUS,
    ]
