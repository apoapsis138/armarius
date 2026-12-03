"""What the user can do where they are, independent of how it is shown.

Each sheet section supports some of the four verbs (add, remove, edit,
restore), and the More and New menus offer commands only where they
apply. This module declares all of that and decides it; a front-end binds
each verb or command to its own handler (a key, a button, a menu entry) and
asks `available` whether to offer it.

The front-end answers the questions `available` needs through the
ActionFacts protocol: what is selected, where focus is, and the few facts
only it knows (which device row is chosen, whether files can be sent)."""

from __future__ import annotations

from enum import StrEnum
from typing import TYPE_CHECKING, NamedTuple, Protocol

from . import (
    giving,
    inhabitants,
    possessions,
    seasons,
    traditions,
)
from .markup import plural_kind
from .models import (
    INHABITANT_KINDS,
    POSSESSION_KINDS,
    Character,
    Covenant,
    Creature,
    Familiar,
    Laboratory,
    Neighbour,
    Saga,
    Session,
    Tribunal,
)
from .rules import (
    covenfolk,
)
from .sections import (
    ARMARIUM_SECTION,
    ATTITUDE_SECTION,
    BESTIARY_SECTION,
    BOOK_SECTIONS,
    BOOKS_SECTION,
    CATALOGS_SECTION,
    CHAR_AHEAD_SECTION,
    CORE_SECTIONS,
    CREATURE_INFO_SECTION,
    CUSTODIA_SECTION,
    DEVICE_SECTIONS,
    GOODS_SECTION,
    HANDOUTS_SECTION,
    HIDDEN_SECTION,
    HOUSE_RULES_SECTION,
    INVITED_SECTION,
    LAB_VF_SECTIONS,
    LIBRARY_SUBJECTS_SECTION,
    NEIGHBOUR_INFO_SECTION,
    PLAYERS_SECTION,
    REGION_CHURCH_SECTION,
    REGION_CUSTOMS_SECTION,
    REGION_FACTIONS_SECTION,
    REGION_LORDS_SECTION,
    REGION_PLACES_SECTION,
    REGION_UNIVERSITIES_SECTION,
    SCENES_SECTION,
    SESSION_INFO_SECTION,
    SESSION_SCENES_SECTION,
    SESSIONS_SECTION,
    SILVER_SECTIONS,
    SOURCES_SECTION,
    SPELL_SECTION,
    STORIES_SECTION,
    TRADITIONS_SECTION,
    TRAIT_SECTIONS,
    TRIBUNAL_INFO_SECTION,
)

if TYPE_CHECKING:
    from .transfer import Record


class NodeKind(StrEnum):
    """What the selected item of the saga's navigation stands for."""

    SAGA = "saga"
    COVENANT = "covenant"
    CHARACTER_GROUP = "character_group"
    CHARACTER = "character"
    FAMILIAR = "familiar"
    LABORATORY_GROUP = "laboratory_group"
    LABORATORY = "laboratory"
    SAGA_CONTENT = "saga_content"
    SEASONS = "seasons"
    #: The saga's stores (stores.py): every book, every enchanted device.
    ARMARIUM = "armarium"
    CUSTODIA = "custodia"
    REGION = "region"
    TRIBUNAL = "tribunal"
    NEIGHBOUR_GROUP = "neighbour_group"
    NEIGHBOUR = "neighbour"
    BESTIARY = "bestiary"
    CREATURE = "creature"
    CONFLICTS = "conflicts"
    #: One Session's own page (sheets/session.py).
    SESSION = "session"


# -- the section verbs: a / d / e, and More's Restore --

#: The four things a section can let the user do to its rows.
VERBS: tuple[str, ...] = ("add", "remove", "edit", "restore")

_EDIT = frozenset({"edit"})
_ALL3 = frozenset({"add", "remove", "edit"})
_ADD_REMOVE = frozenset({"add", "remove"})


def _section_verbs() -> dict[str, frozenset[str]]:
    verbs: dict[str, frozenset[str]] = {
        SPELL_SECTION: _ALL3,
        HOUSE_RULES_SECTION: _ALL3,
        PLAYERS_SECTION: _ALL3,
        SESSIONS_SECTION: _ALL3,
        SESSION_INFO_SECTION: _EDIT,
        SCENES_SECTION: _ALL3,
        SESSION_SCENES_SECTION: _ALL3,
        HANDOUTS_SECTION: _ALL3,
        BOOKS_SECTION: _EDIT,
        TRADITIONS_SECTION: _EDIT,
        SOURCES_SECTION: _ALL3,
        CATALOGS_SECTION: _EDIT,
        HIDDEN_SECTION: _ADD_REMOVE,
        # Character sheet
        "section-char-info": _EDIT,
        "section-char-characteristics": _EDIT,
        "section-char-biographical": _EDIT,
        "tab-abilities": _ALL3,
        "section-aging": _EDIT,
        # Health has two dialogs (Wounds and Fatigue); Edit opens Wounds,
        # Fatigue is in More.
        "section-char-health": _EDIT,
        "section-arts": _EDIT,
        "section-hermetic-background": _EDIT,
        "section-known-spells": _ALL3,
        "section-research-goals": _ALL3,
        "section-inventory": _ALL3,
        "section-raw-vis-hermetic": _ALL3,
        "section-raw-vis-inventory": _ALL3,
        "section-char-season": _ALL3,
        CHAR_AHEAD_SECTION: _ALL3,
        "tab-diary": _ALL3,
        # Familiar sheet
        "section-fam-info": _EDIT,
        "section-fam-binding": _EDIT,
        "section-fam-characteristics": _EDIT,
        "section-fam-health": _EDIT,
        "section-fam-natural-weapons": _ALL3,
        "tab-fam-abilities": _ALL3,
        "tab-fam-powers": _ALL3,
        # Laboratory sheet
        "section-lab-identity": _EDIT,
        "section-lab-characteristics": _EDIT,
        "section-lab-specialties": _ALL3,
        "section-lab-features": _ALL3,
        "section-lab-raw-vis": _ALL3,
        "tab-lab-planning": _ALL3,
        "tab-lab-diary": _ALL3,
        "section-lab-connections": _ALL3,
        "section-lab-rooms": _ALL3,
        "section-lab-items": _ALL3,
        # Covenant sheet
        "section-cov-info": _EDIT,
        "section-cov-description": _EDIT,
        "section-cov-boons": _ALL3,
        "section-cov-hooks": _ALL3,
        "section-eco-wealth": _EDIT,
        "section-eco-income": _ALL3,
        "section-eco-expenditure": _EDIT,
        "section-eco-savings": _EDIT,
        "section-inh-loyalty": _EDIT,
        "section-inh-population": _EDIT,
        "section-inh-misc": _EDIT,
        "tab-cov-diary": _ALL3,
        **CORE_SECTIONS,
    }
    for section in TRAIT_SECTIONS:
        verbs[section] = _ALL3
    # Editing a Virtue or Flaw changes only what it names (Puissant's
    # Ability); which Virtue it is stays.
    for section in (
        "section-vf-virtues",
        "section-vf-flaws",
        "section-fam-vf-virtues",
        "section-fam-vf-flaws",
        *LAB_VF_SECTIONS,
    ):
        verbs[section] = _ALL3
    for section in BOOK_SECTIONS:
        # The Library summary lists no books of its own: only Add.
        verbs[section] = (
            frozenset({"add"}) if section == "section-lib-summary" else _ALL3
        )
    # The Library by subject lists subjects, not books: only Add.
    verbs[LIBRARY_SUBJECTS_SECTION] = frozenset({"add"})
    for kind in INHABITANT_KINDS:
        # Only Magi and Companions can be departed, and so restored.
        verbs[f"section-inh-{kind}"] = (
            _ALL3 | {"restore"} if kind in covenfolk.AUTO_KINDS else _ALL3
        )
    for kind, _ in seasons.SEASON_KINDS:
        verbs[f"section-cov-seasons-{kind}"] = _ALL3
    for section in DEVICE_SECTIONS:
        verbs[section] = _ALL3
    for kind in POSSESSION_KINDS:
        verbs[f"section-pos-{kind}"] = _ALL3
    for tradition in traditions.all_traditions():
        verbs[traditions.tradition_section(tradition.id)] = _ALL3
        verbs[traditions.effects_section(tradition.id)] = _ALL3
        verbs[traditions.bonds_section(tradition.id)] = _ALL3
        verbs[traditions.pools_section(tradition.id)] = _EDIT
    return verbs


#: What each sheet section lets the user do to its rows, by section id. A
#: front-end offers a verb in a section only if it is listed here, and must
#: have a handler for every verb listed.
SECTION_VERBS: dict[str, frozenset[str]] = _section_verbs()


class SectionWords(NamedTuple):
    """How the dialogs name a section's rows: `kind` is one of them
    ("Clause"), which titles its Add's form (markup.add_title: "Add a
    Clause") and a refused Add ("Can't add a Clause")."""

    kind: str


def _section_words() -> dict[str, SectionWords]:
    kinds: dict[str, str] = {
        # Character sheet
        "tab-abilities": "Ability",
        "section-known-spells": "Spell",
        "section-research-goals": "Research Goal",
        "section-inventory": "Item",
        "tab-diary": "Diary Entry",
        "section-raw-vis-hermetic": "Raw Vis",
        "section-raw-vis-inventory": "Raw Vis",
        "section-personality-traits": "Personality Trait",
        "section-reputations": "Reputation",
        "section-vf-virtues": "Virtue",
        "section-vf-flaws": "Flaw",
        "section-char-notes": "Goal",
        "section-char-constant-effects": "Constant Effect",
        "section-char-covers": "Cover",
        "section-char-powers": "Power",
        "section-char-agents": "Agent",
        "section-char-ordinations": "Ordination",
        "section-char-canon": "Canon Case",
        "section-char-stigmata": "Stigma",
        # Familiar sheet
        "section-fam-personality-traits": "Personality Trait",
        "section-fam-reputations": "Reputation",
        "section-fam-natural-weapons": "Natural Weapon",
        "tab-fam-abilities": "Ability",
        "tab-fam-powers": "Bond Power",
        "section-fam-vf-virtues": "Virtue",
        "section-fam-vf-flaws": "Flaw",
        # Laboratory sheet
        "section-lab-specialties": "Specialization Source",
        "section-lab-features": "Feature",
        "section-lab-raw-vis": "Raw Vis",
        "tab-lab-diary": "Diary Entry",
        "section-lab-connections": "Arcane Connection",
        "section-lab-personality-traits": "Personality Trait",
        "section-lab-magic-items": "Magic Item",
        "section-lab-rooms": "Room",
        "section-lab-items": "Equipment & Stores Entry",
        "section-lab-vf-virtues": "Laboratory Virtue",
        "section-lab-vf-flaws": "Laboratory Flaw",
        # Covenant sheet
        "section-cov-magi": "Magus",
        "section-cov-ahead": "Calendar Entry",
        "section-cov-charter-lords": "Charter Lord",
        "section-cov-history": "Diary Entry",
        "section-cov-eras": "Era",
        "section-cov-clauses": "Clause",
        "section-cov-whereabouts": "Stop",
        "section-cov-projects": "Project",
        "section-cov-tower-works": "Work",
        "section-cov-tower-devices": "Device",
        "section-cov-boons": "Boon",
        "section-cov-hooks": "Hook",
        "section-cov-reputations": "Reputation",
        "section-eco-income": "Source of Income",
        "tab-cov-diary": "Diary Entry",
        # Any record's sheet
        "section-attitudes": "Reason",
        "section-favours": "Favour",
        "section-links": "Link",
        "section-secrets": "Secret",
        "section-manors": "Manor",
        "section-establishments": "Establishment",
        # Tribunal sheet
        "section-trib-cases": "Case",
        "section-trib-code": "Ruling",
        "section-trib-treasury": "Treasury Entry",
        "section-trib-diary": "Diary Entry",
        "section-trib-gilds": "Gild",
        "section-trib-tokens": "Magus's Tokens",
        "section-trib-archai": "Office",
        "section-trib-tenure": "Vis Tenure",
        "section-trib-tourney": "Tourney Result",
        "section-trib-privileges": "Magus's Privilege",
        "section-trib-ostracism": "Ostracism",
        "section-trib-ambassadors": "Ambassador",
        "section-trib-treaties": "Treaty",
        # Neighbour sheet
        "section-nb-castles": "Castle",
        "section-nb-gratitude": "Debt of Gratitude",
        "section-nb-battles": "Battle",
        "section-nb-sieges": "Siege",
        "section-nb-tables": "Roll Table",
        "section-nb-place-diary": "Diary Entry",
        "section-nb-relics": "Relic",
        "section-nb-members": "Member",
        "section-nb-stages": "Stage",
        "section-nb-faculties": "Faculty",
        "section-nb-masters": "Master",
        "section-nb-fairs": "Fair or Market",
        "section-nb-charter-lords": "Charter Lord",
        "section-nb-citizens": "Citizen",
        "section-nb-guilds": "Guild",
        "section-nb-guild-members": "Member",
        "section-nb-court-cases": "Case",
        "section-nb-levels": "Regio Level",
        "section-nb-effects": "Effect",
        "section-nb-vis-sites": "Vis Source",
        "section-nb-triggers": "Trigger",
        "section-nb-tomb-curses": "Curse",
        "section-nb-tomb-wards": "Talisman or Ward",
        "section-nb-tomb-traps": "Trap",
        # Creature sheet
        "section-cr-virtues-flaws": "Virtue or Flaw",
        "section-cr-personality-traits": "Personality Trait",
        "section-cr-reputations": "Reputation",
        "section-cr-attacks": "Attack",
        "section-cr-abilities": "Ability",
        "section-cr-powers": "Power",
        "section-cr-vis": "Vis",
        # The saga's sheets
        "section-ahead": "Calendar Entry",
        "section-conflict-battles": "Battle",
        "section-fights": "Fight",
        "section-sieges": "Siege",
        GOODS_SECTION: "Good",
        SOURCES_SECTION: "Saga Source",
        HOUSE_RULES_SECTION: "House Rule",
        PLAYERS_SECTION: "Player",
        SESSIONS_SECTION: "Session",
        SCENES_SECTION: "Scene",
        HANDOUTS_SECTION: "Handout",
        ARMARIUM_SECTION: "Book",
        CUSTODIA_SECTION: "Enchanted Device",
        **dict.fromkeys(DEVICE_SECTIONS, "Enchanted Device"),
    }
    for kind, singular in inhabitants.KIND_SINGULAR.items():
        kinds[f"section-inh-{kind}"] = singular
    for kind, singular in possessions.KIND_SINGULAR.items():
        kinds[f"section-pos-{kind}"] = singular
    for tradition in traditions.all_traditions():
        kinds[traditions.tradition_section(tradition.id)] = "Ability"
        kinds[traditions.effects_section(tradition.id)] = "Effect or Item"
        kinds[traditions.bonds_section(tradition.id)] = "Bound Being"
    return {section: SectionWords(kind) for section, kind in kinds.items()}


#: The words of each section whose Add makes a new row of a kind, by
#: section id. A section whose Add is an action (Plan, Petition, a roll) or
#: creates a whole record as the New menu does is not here: its forms keep
#: their own words. Only these sections' Add forms say Add
#: (section_verbs.ops_of).
SECTION_WORDS: dict[str, SectionWords] = _section_words()


class EmptyWords(NamedTuple):
    """What a section with no rows says (empty_sentence): `things`, its
    rows counted in the plural ("Clauses"); `then`, a second sentence, if
    it has one; `button`, the desktop's control that adds the first where
    it isn't the section's Add (the Bestiary's New Creature card), "" for
    none."""

    things: str
    then: str = ""
    button: str = "Add"


#: The second sentences, by section: what the first row will be.
_THEN: dict[str, str] = {
    "section-char-agents": (
        "An Agent is someone won over through a personal bond (LoM p. 22)."
    ),
    "section-char-powers": (
        "A Greater, Lesser, Personal, Ritual or Focus Power Virtue grants them."
    ),
    "section-char-stigmata": (
        "The first usually appears when they answer the Riddle of the Magus."
    ),
    "section-lab-personality-traits": (
        "A laboratory with Warping has traits adding up to it (DE p. 289)."
    ),
    "section-cov-eras": (
        "The history is told before and after the founding; an Era names a "
        "stretch of years."
    ),
    "section-manors": (
        "A manor is about 600 acres and yields its lord 20 pounds a year (LoM p. 72)."
    ),
    "section-establishments": (
        "Every noble keeps Standard stables as part of their estate; kennels "
        "and mews must be built (LoM p. 58)."
    ),
    "section-trib-code": "The Peripheral Code's rulings go here.",
    "section-nb-tables": "Roll rolls one.",
    "section-nb-members": "A member is a character, a creature or a neighbour.",
    "section-nb-charter-lords": "Whoever claims the land grants it (C&G p. 9).",
    "section-nb-vis-sites": (
        "One no covenant holds yet goes here, or name this place on a "
        "covenant's vis source."
    ),
    SCENES_SECTION: "A Session loads one to play it.",
    HANDOUTS_SECTION: "Each is written to show the players.",
    ATTITUDE_SECTION: "There is no player covenant to have an attitude toward.",
}

#: The desktop's adding button where a section names its Add otherwise;
#: "" where the list is empty only while its Add refuses (Attitude lists
#: a Started row per player covenant, and has nothing to add toward
#: without one).
_BUTTONS: dict[str, str] = {
    HANDOUTS_SECTION: "Add a Handout",
    ATTITUDE_SECTION: "",
}

_NEW_NEIGHBOUR = "New Neighbour"

#: Lists whose Add makes a whole record, as the New menu does: their
#: things, second sentence and the desktop's New card.
_NEW_RECORDS: dict[str, EmptyWords] = {
    BESTIARY_SECTION: EmptyWords(
        "Creatures", "A beast, a spirit, a faerie or a demon goes here.", "New Creature"
    ),
    REGION_LORDS_SECTION: EmptyWords("Lords or Towns", button=_NEW_NEIGHBOUR),
    REGION_CHURCH_SECTION: EmptyWords("Churches or Clergy", button=_NEW_NEIGHBOUR),
    REGION_UNIVERSITIES_SECTION: EmptyWords("Universities", button=_NEW_NEIGHBOUR),
    REGION_FACTIONS_SECTION: EmptyWords("Factions", button=_NEW_NEIGHBOUR),
    STORIES_SECTION: EmptyWords(
        "Stories",
        "A tale, a threat or an opportunity goes here.",
        "New Story",
    ),
    REGION_PLACES_SECTION: EmptyWords(
        "Places", "A forest, a ruin or a regio goes here.", _NEW_NEIGHBOUR
    ),
    REGION_CUSTOMS_SECTION: EmptyWords(
        "Customs or Lore",
        "A custom, a law or a piece of lore goes here.",
        _NEW_NEIGHBOUR,
    ),
}


#: Lists whose Add is an action of its own, named for it (an Aegis'
#: Invited, added to by Invite).
_OWN_ADDS: dict[str, EmptyWords] = {
    INVITED_SECTION: EmptyWords(
        "Invited Natives",
        "A participating magus gives someone a token of the Aegis (DE p. 371).",
        "Invite",
    ),
}


def _empty_words() -> dict[str, EmptyWords]:
    table = {
        section: EmptyWords(
            plural_kind(words.kind),
            _THEN.get(section, ""),
            _BUTTONS.get(section, "Add"),
        )
        for section, words in SECTION_WORDS.items()
    }
    return table | _NEW_RECORDS | _OWN_ADDS


#: What each list says while it has no rows, by section id: every section
#: of SECTION_WORDS, its things the plural of its kind, and the lists the
#: New menu adds to. Both front-ends show it (empty_sentence).
EMPTY_WORDS: dict[str, EmptyWords] = _empty_words()


def empty_sentence(section: str, adds: str = "") -> str:
    """ "No Clauses yet: Add adds the first.": what `section` says with
    no rows, `adds` naming the button that adds one (EmptyWords.button),
    or "" where nothing on offer adds one ("No Clauses yet."). A second
    sentence follows, if the section has one. A section with no button
    (EmptyWords.button "") names no control either way."""
    words = EMPTY_WORDS[section]
    adds = adds if words.button else ""
    first = f"No {words.things} yet" + (f": {adds} adds the first." if adds else ".")
    return f"{first} {words.then}" if words.then else first


# -- the More and New menus --


class MenuItem(NamedTuple):
    """One entry of the More or New menu: the letter that picks it, the
    action `available` is asked about, and its label."""

    letter: str
    action: str
    label: str


#: Where in the navigation each record can be created: the saga, and
#: the covenant, group or record it would sit beside. A new character or
#: laboratory defaults to the covenant on show. Binding a Familiar also
#: needs a magus without one (and, on a character, that character to be a
#: magus).
CREATE_PLACES: dict[str, frozenset[NodeKind]] = {
    "create_covenant": frozenset({NodeKind.SAGA}),
    "create_tribunal": frozenset({NodeKind.SAGA, NodeKind.REGION, NodeKind.TRIBUNAL}),
    "create_neighbour": frozenset(
        {NodeKind.SAGA, NodeKind.REGION, NodeKind.NEIGHBOUR_GROUP, NodeKind.NEIGHBOUR}
    ),
    "create_story": frozenset({NodeKind.SAGA, NodeKind.REGION}),
    "create_creature": frozenset({NodeKind.SAGA, NodeKind.BESTIARY, NodeKind.CREATURE}),
    "create_character": frozenset(
        {NodeKind.SAGA, NodeKind.COVENANT, NodeKind.CHARACTER_GROUP, NodeKind.CHARACTER}
    ),
    "create_laboratory": frozenset(
        {
            NodeKind.SAGA,
            NodeKind.COVENANT,
            NodeKind.LABORATORY_GROUP,
            NodeKind.LABORATORY,
        }
    ),
    "create_familiar": frozenset(
        {NodeKind.SAGA, NodeKind.COVENANT, NodeKind.CHARACTER_GROUP, NodeKind.CHARACTER}
    ),
}

#: Each record sheet's own section: the top panel that names the record.
#: With focus there (or on the record in the navigation), Delete and More
#: act on the record itself.
RECORD_SECTION: dict[NodeKind, str] = {
    NodeKind.CHARACTER: "section-char-info",
    NodeKind.COVENANT: "section-cov-info",
    NodeKind.LABORATORY: "section-lab-identity",
    NodeKind.FAMILIAR: "section-fam-info",
    NodeKind.TRIBUNAL: TRIBUNAL_INFO_SECTION,
    NodeKind.NEIGHBOUR: NEIGHBOUR_INFO_SECTION,
    NodeKind.CREATURE: CREATURE_INFO_SECTION,
    NodeKind.SESSION: SESSION_INFO_SECTION,
}


# -- deciding what is available --


class ActionFacts(Protocol):
    """What `available` asks the front-end about where the user is."""

    @property
    def saga(self) -> Saga: ...

    @property
    def selected_kind(self) -> NodeKind | None: ...

    @property
    def selected_covenant(self) -> Covenant | None: ...

    @property
    def selected_character(self) -> Character | None: ...

    @property
    def selected_laboratory(self) -> Laboratory | None: ...

    @property
    def selected_session(self) -> Session | None:
        """The Session on show, on a Session's own page."""
        ...

    def active_section(self) -> str | None:
        """The id of the section focus is in, if any."""
        ...

    def player_may(self, action: str) -> bool:
        """Whether whoever is using the app may run `action` here."""
        ...

    def on_record(self) -> bool:
        """Whether focus is on the record itself rather than one of its
        sections."""
        ...

    def creation_record(self) -> Character | Covenant | Laboratory | None:
        """The record on show that has an In Creation / In Play mode."""
        ...

    def device_action_enabled(self, action: str) -> bool:
        """Whether Instill an Effect or Use a Charge can act on the chosen
        device."""
        ...

    def to_give(self) -> giving.Gift | None:
        """What Give would give: the chosen row of the section focus is
        in, if that section lists things that can be given away."""
        ...

    def record_to_export(self) -> Record | None: ...

    def record_to_delete(
        self,
    ) -> (
        Covenant
        | Character
        | Laboratory
        | Familiar
        | Tribunal
        | Neighbour
        | Creature
        | None
    ): ...

    def chosen_row(self, section: str) -> int | None:
        """The row chosen in `section`'s list (its index in the list the
        section shows), or None with none chosen or no such list."""
        ...


def silver_purse(facts: ActionFacts) -> giving.Holder | None:
    """Whose silver Give Silver gives in the section focus is in: the
    character's on Personal Gear, the covenant's on Wealth."""
    whose = SILVER_SECTIONS.get(facts.active_section() or "")
    if whose == "character":
        return facts.selected_character
    if whose == "covenant":
        return facts.selected_covenant
    return None
