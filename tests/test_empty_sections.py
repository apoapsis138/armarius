"""An empty section says what adds the first: "No Clauses yet: Add adds
the first." Each section's things come from one table beside the kinds
(actions.EMPTY_WORDS beside actions.SECTION_WORDS), and each front-end
names the control that adds one its own way (the desktop its button, the
terminal its key). Checked through the core's table, with no screen."""

from __future__ import annotations

from support import everything_saga

from ars_magica_manager import actions, section_verbs
from ars_magica_manager.commands import Refuse
from ars_magica_manager.markup import plural_kind
from ars_magica_manager.sections import ATTITUDE_SECTION, HANDOUTS_SECTION

#: Sections whose Add is an action, not a new row: their own words say
#: what it does (test_dialog_words.ACTION_ADDS has why).
ACTIONS = frozenset(
    {
        "section-char-season",
        "section-char-ahead",
        "section-char-petitions",
        "section-trib-library-credit",
        "section-trib-library-searches",
        "section-nb-marriages",
    }
)


def test_the_handouts_line_names_its_add_button():
    # Saga Content's Handouts button reads "Add a Handout".
    words = actions.EMPTY_WORDS[HANDOUTS_SECTION]
    assert words.button == "Add a Handout"


def test_a_kind_is_counted_in_the_plural():
    assert plural_kind("Clause") == "Clauses"
    assert plural_kind("Calendar Entry") == "Calendar Entries"
    assert plural_kind("Magus") == "Magi"
    assert plural_kind("Stigma") == "Stigmata"
    assert plural_kind("Debt of Gratitude") == "Debts of Gratitude"
    assert plural_kind("Virtue or Flaw") == "Virtues or Flaws"
    assert plural_kind("Raw Vis") == "Raw Vis"
    assert plural_kind("Ambassador") == "Ambassadors"
    assert plural_kind("Craftsperson") == "Craftspeople"
    assert plural_kind("Equipment & Stores Entry") == "Equipment & Stores Entries"


def test_the_sentence_names_what_adds_the_first():
    assert (
        actions.empty_sentence("section-cov-clauses", "Add")
        == "No Clauses yet: Add adds the first."
    )
    # The terminal names its key.
    assert (
        actions.empty_sentence("section-cov-clauses", "a")
        == "No Clauses yet: a adds the first."
    )
    # Nothing on offer adds one (a seat that may not change the record).
    assert actions.empty_sentence("section-cov-clauses") == "No Clauses yet."


def test_a_second_sentence_follows_the_first():
    words = actions.EMPTY_WORDS["section-bestiary"]
    assert words.then
    assert actions.empty_sentence("section-bestiary", "a") == (
        f"No Creatures yet: a adds the first. {words.then}"
    )


def test_a_list_empty_only_when_its_add_refuses_names_no_control():
    """Attitude lists a Started row per player covenant, so it is empty
    only when there is none, and then its Add refuses: the sentence says
    why instead of naming Add."""
    assert actions.empty_sentence(ATTITUDE_SECTION, "a") == (
        "No Reasons yet. There is no player covenant to have an attitude toward."
    )
    saga = everything_saga()
    for covenant in saga.covenants:
        covenant.played = False
    record = saga.neighbours[0]
    assert section_verbs.ops_of(saga, record)[ATTITUDE_SECTION].rows() == []
    add = section_verbs.ops_of(saga, record)[ATTITUDE_SECTION].add
    assert add is not None and isinstance(add(), Refuse)


def test_every_kind_has_its_empty_sentence():
    missing = sorted(set(actions.SECTION_WORDS) - set(actions.EMPTY_WORDS))
    assert not missing, missing


def test_an_empty_sentence_names_only_a_button_the_section_has():
    """Every section in the table has an Add, so the button the sentence
    names is there to press."""
    wrong = sorted(
        section
        for section in actions.EMPTY_WORDS
        if "add" not in actions.SECTION_VERBS.get(section, frozenset())
    )
    assert not wrong, wrong


def test_every_list_with_an_add_says_what_adds_the_first():
    """Every section the core's table hands an Add, on the everything
    saga, has its sentence, save the actions (Plan, Petition, a roll),
    whose Add makes no row of a kind."""
    saga = everything_saga()
    records = [
        *saga.characters,
        *saga.familiars,
        *saga.laboratories,
        *saga.covenants,
        *saga.tribunals,
        *saga.neighbours,
        *saga.creatures,
        *saga.sessions,
        saga,
    ]
    missing = set()
    for record in records:
        for section, ops in section_verbs.ops_of(saga, record).items():
            if ops.add is None or section in ACTIONS:
                continue
            if section not in actions.EMPTY_WORDS:
                missing.add(section)
    assert not missing, sorted(missing)
