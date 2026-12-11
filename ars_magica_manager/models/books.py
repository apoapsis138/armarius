"""Books, Lab Texts and the Hermetic range/duration/target tables."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Final, Literal, get_args

from ..arts import ART_BY_NAME, Art, SpellForm, Technique
from .common import ExperimentalEffect, experimental_effects, known_fields
from .devices import DeviceType
from .holdings import HolderKind

#: How a copy is made: book_kinds.PHYSICAL_FORMS's keys, in its order.
PhysicalForm = Literal[
    "Exemplar",
    "Flap-bound",
    "Juvenilia",
    "Edition de luxe",
    "Treasure-bound",
    "Ex libris",
    "Holographic",
    "Huge codex",
    "Congregational",
    "Unbound",
    "Damaged",
]

#: Standard Hermetic Ranges, Durations and Targets (ArM5 Chapter Nine), in the
#: book's order. Supplements add their own (Road, Bargain...), kept as typed.
SPELL_RANGES: tuple[str, ...] = (
    "Personal",
    "Touch",
    "Eye",
    "Voice",
    "Sight",
    "Arcane Connection",
)
SPELL_DURATIONS: tuple[str, ...] = (
    "Momentary",
    "Concentration",
    "Diameter",
    "Sun",
    "Ring",
    "Moon",
    "Year",
)
SPELL_TARGETS: tuple[str, ...] = (
    "Individual",
    "Circle",
    "Part",
    "Group",
    "Room",
    "Structure",
    "Boundary",
    "Taste",
    "Touch",
    "Smell",
    "Hearing",
    "Vision",
)
#: The kinds of book a library holds.
BookType = Literal[
    "Art Summa",
    "Ability Summa",
    "Tractatus",
    "Lab Text",
    "Casting Tablet",
    "Other",
]
BOOK_TYPES: tuple[BookType, ...] = get_args(BookType)


def summa_type(art: object) -> BookType:
    """A summa's type by its subject: on an Art (`art` set), or an Ability."""
    return "Art Summa" if art else "Ability Summa"


#: Each kind of book in the plural, as a picker's Kind filter names it.
BOOK_TYPE_PLURALS: dict[str, str] = {
    "Art Summa": "Art Summae",
    "Ability Summa": "Ability Summae",
    "Tractatus": "Tractatus",
    "Lab Text": "Lab Texts",
    "Casting Tablet": "Casting Tablets",
    "Other": "Other books",
}
#: What a Lab Text records (`Book.text_kind`): a spell, an
#: enchanted device's effect, a Longevity Ritual, or anything else (a tamed
#: creature, a Discovery, a familiar's bond power).
TEXT_SPELL: Final = "Spell"
TEXT_ENCHANTMENT: Final = "Enchantment"
TEXT_LONGEVITY: Final = "Longevity Ritual"
TEXT_OTHER: Final = "Other"
LabTextKind = Literal["Spell", "Enchantment", "Longevity Ritual", "Other"]
LAB_TEXT_KINDS: tuple[LabTextKind, ...] = get_args(LabTextKind)
#: The kind of device an enchantment's Lab Text was written from: a
#: device's type, or a Talisman (whose texts only its maker can use).
TextDeviceType = DeviceType | Literal["Talisman"]
TEXT_DEVICE_TYPES: tuple[TextDeviceType, ...] = (*get_args(DeviceType), "Talisman")
#: What a Tractatus is written on.
TractatusSubject = Literal["Art", "Ability"]
TRACTATUS_SUBJECTS: tuple[TractatusSubject, ...] = get_args(TractatusSubject)
#: Who can own a book (`Book.owner_kind`). A book with no owner is unassigned
#: and files under the saga.
BOOK_OWNER_KINDS: tuple[HolderKind, ...] = get_args(HolderKind)


@dataclass
class Book:
    """One book. Fields a type doesn't use stay blank: `art` is for Art Summae
    and Art Tractatus, `ability` for Ability Summae and Ability Tractatus,
    `spell_id`/`spell_name` for Lab Texts and Casting Tablets. The Build Point
    cost is always calculated (rules.library.cost)."""

    id: str
    name: str
    #: "Other" is what a type this version doesn't know becomes on load.
    type: BookType = "Other"
    language: str = "Latin"
    author: str = ""
    owner_kind: HolderKind | None = None
    owner_id: str | None = None
    year_published: int | None = None
    description: str = ""
    #: What a Tractatus is on (TRACTATUS_SUBJECTS); "" for other books.
    subject_kind: TractatusSubject | Literal[""] = ""
    art: Art | Literal[""] = ""
    ability: str = ""
    level: int | None = None
    quality: int | None = None
    spell_name: str = ""
    #: A Lab Text's / Casting Tablet's spell (any spell id; see Spell). Its
    #: Level comes from the spell, unless the spell is General-level, when
    #: `level` is the book's own. `spell_name` stays as typed (imported books
    #: link by it until a spell is chosen).
    spell_id: str | None = None
    #: A Lab Text written raw by its author: only he, and whoever
    #: decoded his texts or learned his abbreviations, can use it until he
    #: rewrites it for general use. `author_id`: the author, when a
    #: character of the saga.
    raw: bool = False
    author_id: str | None = None
    #: A Lab Text's kind (one of LAB_TEXT_KINDS; "" for any other book),
    #: and what it records of an effect with no spell to take it from:
    #: its Technique and Form (a spell's text takes both, and
    #: its level, from the spell), and a snapshot taken when it was written
    #: -- an enchantment's requisites, Range / Duration / Target, kind of
    #: device and shape and material, or a Longevity Ritual's subject (not
    #: `subject`: that key marks a pre-Library-tab save, see from_dict).
    text_kind: LabTextKind | Literal[""] = ""
    technique: Technique | Literal[""] = ""
    form: SpellForm | Literal[""] = ""
    requisites: str = ""
    effect_rdt: str = ""
    device_type: TextDeviceType | Literal[""] = ""
    shape_material: str = ""
    ritual_subject: str = ""
    #: An enchantment's Lab Text: what experimenting left on the effect
    #: when it was written, which an effect instilled from it keeps.
    experimental_effects: list[ExperimentalEffect] = field(default_factory=list)
    #: A Longevity Ritual's extra vis: the pawns beyond age / 5 it was first
    #: made with, which must be spent again each time it is performed.
    ritual_extra_vis: int = 0
    #: The codex the book is bound in with other books (a Codex id); None:
    #: bound on its own.
    codex_id: str | None = None
    #: Its opus type beyond summa and tractatus (book_kinds.OPUS_TYPES:
    #: "Commentary"), or "".
    opus: str = ""
    #: A commentary's summa (a book id), when it is in the saga.
    commentary_on: str | None = None
    #: A copy or translation: the original it was made from (a book id).
    copy_of: str | None = None
    #: How the copy is made (book_kinds.PHYSICAL_FORMS: "Exemplar",
    #: "Flap-bound"...), or "" for an ordinary bound book.
    physical_form: PhysicalForm | Literal[""] = ""
    #: Its craftsmanship, under the extended book Quality rule
    #: (book_kinds.CRAFT keys: "scribe", "binder", "illuminator",
    #: "resonance", "story_resonance", "clarified").
    craft: list[str] = field(default_factory=list)
    #: Glossed by a skilled reader: +1 Quality, once (Covenants, Other Opus
    #: Types).
    glossed: bool = False
    #: An epitome: the book enchanted as a magical item (Covenants,
    #: Secondary Functions) -- the EnchantedDevice it is, held where the
    #: book is kept.
    device_id: str | None = None
    #: Written in holy magic, not Hermetic magic: a holy magus learns from
    #: it at the full total. A text by a holy magus of the saga is holy
    #: without the flag (rules.hybrid_magic.hermetic_source).
    holy: bool = False
    #: A realia that is an exhibit of hundreds of objects, which stands in
    #: for a lab's Study Requirement or Bonus up to an Art of 15.
    exhibit: bool = False
    #: A Great Library book lent to its reader: the seasons
    #: (models.seasons.season_order) the credit paid for it covers, the
    #: only ones it may be studied in; never copied or given away (GotF
    #: p. 55). None: not a loan.
    loan_seasons: list[int] | None = None

    @classmethod
    def from_dict(
        cls, data: dict[str, Any], spell_names: dict[str, str] | None = None
    ) -> Book:
        d = dict(data)
        craft = list(d.get("craft") or [])
        if "glossed" in craft:
            # A gloss was craftsmanship (the extended rule) before it became
            # a book's own flag.
            craft.remove("glossed")
            d["craft"], d["glossed"] = craft, True
        if d.get("type") == "Lab Text" and not d.get("text_kind"):
            # In older saves a Lab Text has no kind.
            d["text_kind"] = (
                TEXT_SPELL if d.get("spell_id") or d.get("spell_name") else TEXT_OTHER
            )
        if "subject" in d:
            # The pre-Library-tab stub: Summa/Tractatus/Lab Text on one `subject`.
            subject = str(d.pop("subject") or "")
            art = ART_BY_NAME.get(subject.lower())
            old_type = d.get("type")
            if old_type == "Summa":
                d["type"] = summa_type(art)
            if old_type in ("Summa", "Tractatus"):
                if art:
                    d["art"] = art
                else:
                    d["ability"] = subject
            if old_type == "Tractatus":
                d["subject_kind"] = "Art" if art else "Ability"
            if old_type == "Lab Text":
                d["spell_name"] = (spell_names or {}).get(d.get("spell_id") or "", "")
            d.setdefault("name", d.get("spell_name") or subject)
            if d.get("notes"):
                d.setdefault("description", d["notes"])
        elif d.get("type") == "Summa":
            # Packs once wrote a summa's type without its subject's kind.
            d["type"] = summa_type(d.get("art"))
        elif d.get("type") in ("Art Tractatus", "Ability Tractatus"):
            # ...and a tractatus's with it.
            d["subject_kind"] = str(d["type"]).split()[0]
            d["type"] = "Tractatus"
        d["experimental_effects"] = experimental_effects(d.get("experimental_effects"))
        loan = d.get("loan_seasons")
        if loan is not None:
            if not isinstance(loan, list) or not all(
                isinstance(n, int) and not isinstance(n, bool) for n in loan
            ):
                raise ValueError(
                    f"Book {d.get('name')!r}: loan_seasons must be a list of "
                    f"season numbers, not {loan!r}."
                )
            d["loan_seasons"] = list(loan)
        return cls(**known_fields(cls, d))


@dataclass
class Codex:
    """One physical tome binding several books together (Covenants,
    Varieties of Manuscript). Each book in it is still studied on its own,
    but only one reader can use the codex in a season, and its books are
    always kept together: they share one owner. The books point to it by
    `Book.codex_id`; a book with none is a codex of its own.

    A palimpsest is a codex whose first text was scraped away and written
    over: both texts can be read, each at -3 Quality."""

    id: str
    name: str
    palimpsest: bool = False
    #: An encyclopedia: a series of tractatus, each studied on its own, that
    #: also aids research like a library of its own (+1 per tractatus on
    #: the subject; Art & Academe, Encyclopedias).
    encyclopedia: bool = False
    #: A collection (book_kinds.COLLECTIONS): "Florilegium" (tractatus on
    #: one topic, each +florilegium_bonus Quality) or "Folio" (Lab Texts and
    #: tractatus that also teach Order of Hermes Lore); "" for neither.
    collection: str = ""
    #: A florilegium's Quality bonus: +1, or +2 edited by an authority.
    florilegium_bonus: int = 1

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Codex:
        return cls(**known_fields(cls, data))
