"""Everything a supplement adds switches off with its book: season
activities, optional rules, and the library's book kinds."""

import re

from ars_magica_manager import book_kinds, sourcebooks
from ars_magica_manager.models import Character
from ars_magica_manager.rules import activities, options


def _words(text: str) -> str:
    return re.sub(r"[^a-z0-9&]+", " ", text.lower()).strip()


def _cited_book(citation: str) -> str:
    """The book a rules citation opens with ("Covenants, Chapter Seven..." ->
    "Covenants"), matching titles whatever their punctuation."""
    cited = _words(citation)
    found = [
        abbreviation
        for abbreviation, title in sourcebooks.SOURCEBOOKS.items()
        if cited.startswith(_words(title))
    ]
    assert found, f"no known book opens {citation!r}"
    return max(found, key=lambda b: len(sourcebooks.SOURCEBOOKS[b]))


def test_every_activity_carries_the_book_its_rule_cites():
    wrong = {
        key: (activity.book, _cited_book(activity.source))
        for key, activity in activities.ACTIVITIES.items()
        if (activity.book or sourcebooks.CORE) != _cited_book(activity.source)
    }
    assert wrong == {}


def test_every_rule_option_carries_the_book_its_rule_cites():
    wrong = {
        option.key: (option.book, _cited_book(option.source))
        for option in options.OPTIONS
        if (option.book or sourcebooks.CORE) != _cited_book(option.source)
    }
    assert wrong == {}


def test_every_book_kind_names_a_known_book():
    kinds = [
        *book_kinds.OPUS_TYPES.values(),
        *book_kinds.PHYSICAL_FORMS.values(),
        *book_kinds.COLLECTIONS.values(),
        book_kinds.GLOSS,
    ]
    books = {k.book for k in kinds} | {
        book_kinds.PALIMPSEST_BOOK,
        book_kinds.ENCYCLOPEDIA_BOOK,
        book_kinds.EPITOME_BOOK,
    }
    assert books <= set(sourcebooks.SOURCEBOOKS)


def test_supplement_activities_leave_the_menu_with_their_book():
    magus = Character(id="m", name="M", type="magus")
    core = {sourcebooks.CORE}
    offered = {a.key for a in activities.activities_for(magus, books=core)} | {
        a.key for a in activities.activities_for(magus, lab=True, books=core)
    }
    for key in (
        "edit_florilegium",
        "translate_book",
        "take_over_lab",
        "move_lab",
        "hermetic_taming",
    ):
        assert key not in offered
    # The Definitive Edition's own Mystery Initiation and original research
    # stay.
    assert "undergo_initiation" in offered
    assert {"stabilize_discovery", "integrate_insight"} <= offered
    assert "quest_season" not in offered
    # A plan already using one keeps it.
    kept = activities.activities_for(magus, books=core, keep="translate_book")
    assert "translate_book" in {a.key for a in kept}
