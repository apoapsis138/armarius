"""The book form, independent of how it is drawn: its fields, what it
shows as it is filled in, the book it builds, and a book list's Add, Edit
and Delete (commands.SectionOps); and the covenant library's research
bonuses, as one form or a walkthrough of a step per subject.

The form's Spell is a "picker" field: a searchable list of every spell
there is."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any

from .. import book_kinds, catalog, record_links, sourcebooks
from .. import book_value as bv
from .. import books as bk
from .. import library_holding as lh
from .. import spells as spl
from ..arts import ARTS, FORMS, TECHNIQUES
from ..commands import (
    SPELL_SEARCH_HINT,
    Choose,
    Command,
    Confirm,
    Form,
    Picked,
    PickerKind,
    Refuse,
    SectionOps,
    confirm_delete,
)
from ..form_spec import DialogField, attr, description_field, pairs
from ..markup import escape, problem
from ..models import (
    BOOK_TYPES,
    LAB_TEXT_KINDS,
    TEXT_ENCHANTMENT,
    TEXT_LONGEVITY,
    TEXT_OTHER,
    TEXT_SPELL,
    TRACTATUS_SUBJECTS,
    Book,
    Codex,
    Covenant,
    Saga,
)
from ..models.books import TEXT_DEVICE_TYPES
from ..rules import hybrid_magic as hybrid
from ..rules import library
from . import spell as spell_forms

#: The Codex select's value for binding the book into a new codex.
NEW_CODEX = "__new__"
#: The Epitome select's value for enchanting the book as a new device.
NEW_EPITOME = "__new_epitome__"


#: A book on a spell's Mastery: the spell's name goes in the detail.
MASTERY_TEMPLATE = book_kinds.MASTERY_PREFIX + "{spell}"


def _ability_template_prefix(name: str) -> str | None:
    """ "Area Lore: " for a templated catalog name like "Area Lore: {region}"."""
    return name.split("{", 1)[0] if "{" in name else None


def _book_ability_choice(ability: str, names: list[str]) -> tuple[str, str]:
    """(Ability select value, Ability detail) for a book's stored ability: a
    catalog name as is, or a templated family plus the filled-in blank."""
    if not ability or ability in names:
        return ability, ""
    for name in names:
        prefix = _ability_template_prefix(name)
        if prefix and ability.startswith(prefix):
            return name, ability[len(prefix) :]
    return ability, ""  # not in the catalog: kept as its own option


class _BookShows:
    """When the book form's fields show: which follows the Type (and a
    Tractatus's Subject) live, and a Lab Text's Kind too."""

    def __init__(self, saga: Saga, book: Book | None) -> None:
        self.saga = saga
        self.book = book

    def book_type(self, values: dict[str, Any]) -> str:
        return values.get("type") or ""

    def art_book(self, values: dict[str, Any]) -> bool:
        return library.is_art_book(
            self.book_type(values), values.get("subject_kind") or ""
        )

    def ability_book(self, values: dict[str, Any]) -> bool:
        return library.is_ability_book(
            self.book_type(values), values.get("subject_kind") or ""
        )

    def templated(self, values: dict[str, Any]) -> bool:
        return self.ability_book(values) and "{" in (values.get("ability") or "")

    def lab_text(self, values: dict[str, Any]) -> bool:
        return self.book_type(values) == "Lab Text"

    def text_kind(self, values: dict[str, Any]) -> str:
        return (values.get("text_kind") or TEXT_SPELL) if self.lab_text(values) else ""

    def of_spell(self, values: dict[str, Any]) -> bool:
        return bk.records_spell(self.book_type(values), self.text_kind(values))

    def needs_level(self, values: dict[str, Any]) -> bool:
        kind = self.book_type(values)
        if kind not in library.SPELL_TYPES:
            return bk.has_level(kind)
        if not self.of_spell(values):
            return True  # an enchantment's, a ritual's: the text's own
        spell = catalog.find_spell(self.saga, values.get("spell_id"))
        if spell is None:
            # No spell chosen: ask for the spell first -- unless this is a book
            # whose typed spell is unknown, which keeps its own Level.
            return bool(attr(self.book, "spell_name", ""))
        return spell.level is None


def _book_identity_fields(
    book: Book | None, default_type: str, shows: _BookShows
) -> list[DialogField]:
    """Name, Type and a Lab Text's Kind."""
    return [
        DialogField("name", "Name", "text", attr(book, "name", ""), required=True),
        DialogField(
            "type",
            "Type",
            "select",
            attr(book, "type", default_type),
            options=pairs(BOOK_TYPES),
            required=True,
            allow_blank=True,
            placeholder="(choose a Type)",
        ),
        DialogField(
            "text_kind",
            "Kind",
            "select",
            attr(book, "text_kind", "") or TEXT_SPELL,
            options=pairs(LAB_TEXT_KINDS),
            show_if=shows.lab_text,
        ),
    ]


def _book_subject_fields(
    saga: Saga,
    book: Book | None,
    shows: _BookShows,
) -> list[DialogField]:
    """What the book is about: its Art, Ability or spell, or a Lab Text's own
    Technique and Form."""
    ability_names = [a.name for a in catalog.load_ability_catalog()]
    ability, ability_detail = _book_ability_choice(
        attr(book, "ability", ""), ability_names
    )
    ability_names.append(MASTERY_TEMPLATE)
    ability_options = [(catalog.blank_name(n), n) for n in ability_names]
    if ability and ability not in ability_names:
        ability_options.insert(0, (ability, ability))

    # A Lab Text / Casting Tablet takes its spell's Level; only a General (or
    # not yet chosen) spell needs the book's own.
    linked = library.book_spell(saga, book) if book is not None else None
    spell_id = linked.id if linked is not None else None

    def spell_display(chosen_id: str) -> str:
        spell = catalog.find_spell(saga, chosen_id)
        if spell is None:
            return chosen_id
        return f"{spell.name}  ({spl.shorthand(spell)})"

    return [
        DialogField(
            "subject_kind",
            "Subject",
            "select",
            attr(book, "subject_kind", ""),
            options=pairs(TRACTATUS_SUBJECTS),
            required=True,
            allow_blank=True,
            placeholder="(Art or Ability)",
            show_if=lambda v: shows.book_type(v) == "Tractatus",
        ),
        DialogField(
            "art",
            "Art",
            "select",
            attr(book, "art", ""),
            options=pairs(ARTS),
            required=True,
            allow_blank=True,
            placeholder="(choose an Art)",
            show_if=shows.art_book,
        ),
        DialogField(
            "ability",
            "Ability",
            "select",
            ability,
            options=ability_options,
            required=True,
            allow_blank=True,
            placeholder="(choose an Ability)",
            show_if=shows.ability_book,
        ),
        DialogField(
            "ability_detail",
            "Ability detail",
            "text",
            ability_detail,
            placeholder="fills the blank, e.g. Rhine Tribunal",
            show_if=shows.templated,
        ),
        _spell_field(saga, book, spell_id, spell_display, shows),
        DialogField(
            "technique",
            "Technique",
            "select",
            attr(book, "technique", ""),
            options=pairs(TECHNIQUES),
            allow_blank=True,
            placeholder="(not recorded)",
            show_if=lambda v: shows.text_kind(v) in (TEXT_ENCHANTMENT, TEXT_OTHER),
        ),
        DialogField(
            "form",
            "Form",
            "select",
            attr(book, "form", ""),
            options=pairs(FORMS),
            allow_blank=True,
            placeholder="(not recorded)",
            show_if=lambda v: shows.text_kind(v) in (TEXT_ENCHANTMENT, TEXT_OTHER),
        ),
    ]


def _spell_field(
    saga: Saga,
    book: Book | None,
    spell_id: str | None,
    spell_display: Callable[[str], str],
    shows: _BookShows,
) -> DialogField:
    """The spell a Lab Text or Casting Tablet records, chosen from every
    spell there is, by a searchable list (spell_forms.spell_choices)."""
    unknown = spell_id is None and attr(book, "spell_name", "")

    def choose(_current: Any) -> Choose:
        return Choose(
            "Choose the spell",
            lambda: spell_forms.spell_choices(saga, set()),
            Picked,
            empty="No spells to choose.",
            others=lambda: spell_forms.spell_choices(saga, set(), in_play=False),
            things="spells",
            search_hint=SPELL_SEARCH_HINT,
            kind=PickerKind.CATALOG,
            picker="library_spell",
            catalog="spells",
        )

    return DialogField(
        "spell_id",
        "Spell",
        "picker",
        spell_id,
        placeholder=(
            f"Unknown: {attr(book, 'spell_name', '')} — choose the spell..."
            if unknown
            else "(choose the spell...)"
        ),
        choose=choose,
        display=spell_display,
        show_if=shows.of_spell,
    )


def _book_level_fields(book: Book | None, shows: _BookShows) -> list[DialogField]:
    """Level and Quality, for the types that have them."""
    return [
        DialogField(
            "level",
            "Level",
            "optint",
            attr(book, "level", None),
            required=True,
            hint="",
            show_if=shows.needs_level,
        ),
        DialogField(
            "quality",
            "Quality",
            "optint",
            attr(book, "quality", None),
            required=True,
            show_if=lambda v: library.has_quality(shows.book_type(v)),
        ),
    ]


def _book_kind_fields(
    saga: Saga, book: Book | None, shows: _BookShows
) -> list[DialogField]:
    """What kind of work and copy it is (book_kinds): a tractatus can be a
    commentary on a summa; any book can be an exemplar, flap-bound..."""
    summae = [
        (b.name or "(untitled)", b.id)
        for b in saga.books
        if b.type in library.SUMMA_TYPES and b is not book
    ]

    def commentary(values: dict[str, Any]) -> bool:
        return (
            shows.book_type(values) == "Tractatus"
            and values.get("opus") == book_kinds.COMMENTARY
        )

    books = sourcebooks.rule_books(saga)
    opus = book_kinds.offered(book_kinds.OPUS_TYPES, books, attr(book, "opus", ""))
    forms = book_kinds.offered(
        book_kinds.PHYSICAL_FORMS, books, attr(book, "physical_form", "")
    )
    # What a book out of play adds is left off, unless this book uses it.
    hidden: set[str] = set()
    if not opus:
        hidden |= {"opus", "commentary_on"}
    if not forms:
        hidden.add("physical_form")
    if not (
        sourcebooks.rules_apply_in(books, book_kinds.EPITOME_BOOK)
        or attr(book, "device_id", None)
    ):
        hidden.add("epitome")
    if not (
        sourcebooks.rules_apply_in(books, book_kinds.GLOSS.book)
        or attr(book, "glossed", False)
    ):
        hidden.add("glossed")
    fields = [
        DialogField(
            "opus",
            "Opus",
            "select",
            attr(book, "opus", "") or None,
            options=[(k.name, k.name) for k in opus],
            allow_blank=True,
            placeholder="(an ordinary tractatus)",
            hint=" ".join(f"{k.name}: {k.summary}" for k in opus),
            show_if=lambda v: shows.book_type(v) == "Tractatus",
        ),
        DialogField(
            "commentary_on",
            "Commentary on",
            "select",
            attr(book, "commentary_on", None),
            options=summae,
            allow_blank=True,
            placeholder="(its summa isn't in the saga)",
            show_if=commentary,
        ),
        DialogField(
            "epitome",
            "Epitome",
            "select",
            attr(book, "device_id", None),
            options=[(d.name, d.id) for d in saga.enchanted_devices]
            + [("(enchant it: a new invested device)", NEW_EPITOME)],
            allow_blank=True,
            placeholder="(not enchanted)",
            hint="A book enchanted as an item: material level 2, size x4; the "
            "Book shape gives +6 changing thoughts or images, +4 numerology, "
            "+3 divination.",
        ),
        DialogField(
            "glossed",
            "Glossed (+1)",
            "check",
            bool(attr(book, "glossed", False)),
            hint="Annotated by a reader at least half as skilled as its Level, "
            "with better Communication than the author (a Read season can do "
            "it); +1 once.",
            show_if=lambda v: library.has_quality(shows.book_type(v)),
        ),
        DialogField(
            "exhibit",
            "An exhibit (hundreds of objects)",
            "check",
            bool(attr(book, "exhibit", False)),
            hint="A realia exhibit of hundreds of objects is a lab Study Requirement or"
            " Bonus for an Art under 15 (Against the Dark p. 61).",
            show_if=lambda v: (
                shows.book_type(v) == "Tractatus" and v.get("opus") == book_kinds.REALIA
            ),
        ),
        DialogField(
            "physical_form",
            "Physical form",
            "select",
            attr(book, "physical_form", "") or None,
            options=[
                (f"{k.name} ({k.quality:+d} Quality)" if k.quality else k.name, k.name)
                for k in forms
            ],
            allow_blank=True,
            placeholder="(an ordinary bound book)",
        ),
        *_craft_fields(saga, book, shows),
    ]
    return [f for f in fields if f.key not in hidden]


#: The book form's craftsmanship checkboxes (book_kinds.CRAFT keys), by
#: field key; resonant materials are a choice of their own.
_CRAFT_CHECKS: dict[str, str] = {
    "craft_scribe": "scribe",
    "craft_binder": "binder",
    "craft_illuminator": "illuminator",
    "craft_clarified": "clarified",
}


def _craft_fields(
    saga: Saga, book: Book | None, shows: _BookShows
) -> list[DialogField]:
    """Under the extended book Quality rule: who made the book, and how
    (book_kinds.CRAFT), each adding to its Quality."""
    if not library.extended_quality(saga):
        return []
    craft = list(attr(book, "craft", []) or [])

    def has_quality(values: dict[str, Any]) -> bool:
        return library.has_quality(shows.book_type(values))

    fields = [
        DialogField(
            key,
            book_kinds.CRAFT[part].name + f" (+{book_kinds.CRAFT[part].quality})",
            "check",
            part in craft,
            hint="A professional with a Profession score of 6 or more."
            if key == "craft_scribe"
            else "",
            show_if=has_quality,
        )
        for key, part in _CRAFT_CHECKS.items()
        if part != "clarified"
    ]
    resonance = next((p for p in book_kinds.RESONANCE if p in craft), None)
    fields.append(
        DialogField(
            "craft_resonance",
            "Resonant materials",
            "select",
            resonance,
            options=[
                (f"{book_kinds.CRAFT[p].name} +{book_kinds.CRAFT[p].quality}", p)
                for p in book_kinds.RESONANCE
            ],
            allow_blank=True,
            placeholder="(none)",
            show_if=has_quality,
        )
    )
    fields += [
        DialogField(
            key,
            book_kinds.CRAFT[part].name + f" (+{book_kinds.CRAFT[part].quality})",
            "check",
            part in craft,
            hint="Enchanted to express its resonances: needs resonant "
            "materials and an author with the Art at 15.",
            show_if=has_quality,
        )
        for key, part in _CRAFT_CHECKS.items()
        if part == "clarified"
    ]
    return fields


def _lab_text_fields(book: Book | None, shows: _BookShows) -> list[DialogField]:
    """An enchantment's effect and device, or a Longevity Ritual's subject."""
    return [
        DialogField(
            "effect_rdt",
            "Range / Duration / Target",
            "text",
            attr(book, "effect_rdt", ""),
            placeholder="Touch / Sun / Individual",
            show_if=lambda v: shows.text_kind(v) == TEXT_ENCHANTMENT,
        ),
        DialogField(
            "device_type",
            "Device",
            "select",
            attr(book, "device_type", ""),
            options=pairs(TEXT_DEVICE_TYPES),
            allow_blank=True,
            placeholder="(not recorded)",
            show_if=lambda v: shows.text_kind(v) == TEXT_ENCHANTMENT,
        ),
        DialogField(
            "shape_material",
            "Shape and material",
            "text",
            attr(book, "shape_material", ""),
            show_if=lambda v: shows.text_kind(v) == TEXT_ENCHANTMENT,
        ),
        DialogField(
            "ritual_subject",
            "Ritual's subject",
            "text",
            attr(book, "ritual_subject", ""),
            show_if=lambda v: shows.text_kind(v) == TEXT_LONGEVITY,
        ),
        DialogField(
            "ritual_extra_vis",
            "Extra vis (each time)",
            "int",
            attr(book, "ritual_extra_vis", 0),
            hint="Pawns beyond age / 5 the ritual was first made with: spent "
            "again whenever it is performed.",
            show_if=lambda v: shows.text_kind(v) == TEXT_LONGEVITY,
        ),
    ]


def _book_authorship_fields(
    saga: Saga, book: Book | None, shows: _BookShows
) -> list[DialogField]:
    """Language, author and when it was written."""
    return [
        DialogField("language", "Language", "text", attr(book, "language", "Latin")),
        DialogField("author", "Author", "text", attr(book, "author", "")),
        DialogField(
            "author_id",
            "Author's sheet",
            "select",
            attr(book, "author_id", None),
            options=[(c.name, c.id) for c in saga.characters if c.type == "magus"],
            allow_blank=True,
            placeholder="(not a magus of this saga)",
            hint="Links the text to its author: the Sigil shown, and whose "
            "texts a reader has decoded.",
            show_if=shows.lab_text,
        ),
        DialogField(
            "raw",
            "Raw (author's shorthand)",
            "check",
            bool(attr(book, "raw", False)),
            hint="Only the author, and whoever has decoded their texts, can use it "
            "until they rewrite it.",
            show_if=shows.lab_text,
        ),
        *(
            [
                DialogField(
                    "holy",
                    "Holy (not Hermetic)",
                    "check",
                    bool(attr(book, "holy", False)),
                    hint="Holy magic: a holy magus learns from it at the full total, "
                    "not halved (RoP: The Divine p. 67); a saga holy magus's text "
                    "is holy anyway.",
                )
            ]
            if attr(book, "holy", False) or hybrid.any_holy_magus(saga)
            else []
        ),
        DialogField(
            "year_published",
            "Year Published",
            "optint",
            attr(book, "year_published", None),
        ),
    ]


def _codex_fills(saga: Saga, values: dict[str, Any]) -> dict[str, Any]:
    """Joining a codex: the book goes where the codex is kept."""
    chosen = next((c for c in saga.codices if c.id == values.get("codex")), None)
    if chosen is None:
        return {}
    mates = [b for b in saga.books if b.codex_id == chosen.id]
    fills: dict[str, Any] = {
        "palimpsest": chosen.palimpsest,
        "encyclopedia": chosen.encyclopedia,
        "collection": chosen.collection or None,
        "florilegium_bonus": str(chosen.florilegium_bonus),
    }
    if mates:
        fills["owner"] = (
            ""
            if bk.is_unassigned(saga, mates[0])
            else bk.owner_value(mates[0].owner_kind, mates[0].owner_id)
        )
    return fills


def _book_keeper_fields(
    saga: Saga, book: Book | None, default_owner: str, codex: Codex | None
) -> list[DialogField]:
    """Who keeps the book, and the codex it is bound in (or a new one)."""
    if book is None:
        owner = default_owner
    elif bk.is_unassigned(saga, book):
        owner = ""
    else:
        owner = bk.owner_value(book.owner_kind, book.owner_id)
    return [
        DialogField(
            "owner",
            "Owner",
            "select",
            owner,
            options=bk.owner_options(saga, keep=owner),
            hint="The books bound in its codex move with it.",
        ),
        DialogField(
            "codex",
            "Codex",
            "select",
            book.codex_id if book is not None and codex is not None else None,
            options=[(c.name, c.id) for c in saga.codices]
            + [("(a new codex)", NEW_CODEX)],
            allow_blank=True,
            placeholder="(bound on its own)",
            hint="Bound with other books: each is studied on its own, one "
            "reader a season for the whole codex.",
            fills=lambda values: _codex_fills(saga, values),
        ),
        DialogField(
            "codex_name",
            "New codex's name",
            "text",
            attr(book, "name", ""),
            show_if=lambda v: v.get("codex") == NEW_CODEX,
        ),
    ]


def _codex_kind_fields(
    codex: Codex | None, collections: Sequence[book_kinds.Kind]
) -> list[DialogField]:
    """What kind of codex it is: a palimpsest, an encyclopedia, or one of
    the `collections` (a florilegium with its bonus)."""
    return [
        DialogField(
            "palimpsest",
            "Palimpsest",
            "check",
            bool(codex is not None and codex.palimpsest),
            hint="Written over a scraped text: each text in the codex is read "
            "at -3 Quality.",
            show_if=lambda v: bool(v.get("codex")),
        ),
        DialogField(
            "encyclopedia",
            "Encyclopedia",
            "check",
            bool(codex is not None and codex.encyclopedia),
            hint="A series of tractatus that also aids research: +1 per "
            "tractatus on the subject.",
            show_if=lambda v: bool(v.get("codex")),
        ),
        DialogField(
            "collection",
            "Collection",
            "select",
            (codex.collection or None) if codex is not None else None,
            options=[(k.name, k.name) for k in collections],
            allow_blank=True,
            placeholder="(neither)",
            hint=" ".join(f"{k.name}: {k.summary}" for k in collections),
            show_if=lambda v: bool(v.get("codex")),
        ),
        DialogField(
            "florilegium_bonus",
            "Florilegium bonus",
            "select",
            str(codex.florilegium_bonus if codex is not None else 1),
            options=[
                ("+1", "1"),
                ("+2 (edited by an authority, from a peerless collection)", "2"),
            ],
            show_if=lambda v: (
                bool(v.get("codex")) and v.get("collection") == book_kinds.FLORILEGIUM
            ),
        ),
    ]


def _book_ownership_fields(
    saga: Saga, book: Book | None, default_owner: str
) -> list[DialogField]:
    """Who keeps the book, and the codex it is bound in."""
    codex = library.codex_of(saga, book) if book is not None else None
    books = sourcebooks.rule_books(saga)
    collections = book_kinds.offered(
        book_kinds.COLLECTIONS, books, codex.collection if codex is not None else ""
    )
    # What a book out of play adds is left off, unless this codex uses it.
    hidden: set[str] = set()
    if not collections:
        hidden |= {"collection", "florilegium_bonus"}
    if not (
        sourcebooks.rules_apply_in(books, book_kinds.PALIMPSEST_BOOK)
        or (codex is not None and codex.palimpsest)
    ):
        hidden.add("palimpsest")
    if not (
        sourcebooks.rules_apply_in(books, book_kinds.ENCYCLOPEDIA_BOOK)
        or (codex is not None and codex.encyclopedia)
    ):
        hidden.add("encyclopedia")
    fields = [
        *_book_keeper_fields(saga, book, default_owner, codex),
        *_codex_kind_fields(codex, collections),
    ]
    return [f for f in fields if f.key not in hidden]


def book_fields(
    saga: Saga,
    book: Book | None,
    default_owner: str,
    default_type: str = "",
) -> list[DialogField]:
    """The add/edit form for a book. Which of Art/Ability/Spell, Level and
    Quality are shown follows the Type (and a Tractatus's Subject) live; a
    Lab Text's follow its Kind too: a spell's text names the
    spell, any other its own Technique, Form and Level, with an
    enchantment's effect and device or a Longevity Ritual's subject. A new
    book starts as `default_type` (the Lab Texts list adds Lab Texts)."""
    shows = _BookShows(saga, book)
    return [
        *_book_identity_fields(book, default_type, shows),
        *_book_subject_fields(saga, book, shows),
        *_book_level_fields(book, shows),
        *_book_kind_fields(saga, book, shows),
        *_lab_text_fields(book, shows),
        *_book_authorship_fields(saga, book, shows),
        *_book_ownership_fields(saga, book, default_owner),
        description_field(attr(book, "description", "")),
    ]


def _bind_from_values(book: Book, values: dict[str, Any], saga: Saga) -> None:
    """The form's Codex and Owner: bind the book (into a new codex, an
    existing one, or on its own), then give it -- and so its whole codex --
    the chosen owner."""
    chosen = values.get("codex") or None
    if chosen == NEW_CODEX:
        codex = bk.new_codex(saga, values.get("codex_name") or book.name)
    else:
        codex = next((c for c in saga.codices if c.id == chosen), None)
    book.codex_id = codex.id if codex is not None else None
    if codex is not None:
        # A field the form left off (its book out of play) keeps the codex's.
        if "palimpsest" in values:
            codex.palimpsest = bool(values["palimpsest"])
        if "encyclopedia" in values:
            codex.encyclopedia = bool(values["encyclopedia"])
        if "collection" in values:
            codex.collection = values["collection"] or ""
            codex.florilegium_bonus = int(values.get("florilegium_bonus") or 1)
    kind, owner_id = bk.parse_owner_value(values.get("owner"))
    bk.set_owner(saga, book, kind, owner_id)
    bk.prune_codices(saga)


def book_from_values(book: Book, values: dict[str, Any], saga: Saga) -> None:
    """Write a book form's result onto `book`. Fields the chosen Type doesn't
    use (hidden in the form, so absent from `values`) are cleared."""
    book.name = values["name"]
    book.type = values["type"]
    book.language = values.get("language", "")
    book.author = values.get("author", "")
    book.year_published = values.get("year_published")
    book.description = values.get("description", "")
    _bind_from_values(book, values, saga)
    book.subject_kind = values.get("subject_kind") or ""
    book.art = values.get("art") or ""
    ability = values.get("ability") or ""
    prefix = _ability_template_prefix(ability)
    if prefix is not None:
        ability = prefix + values.get("ability_detail", "")
    book.ability = ability
    lab_text = book.type == "Lab Text"
    book.text_kind = (values.get("text_kind") or TEXT_SPELL) if lab_text else ""
    of_spell = bk.needs_spell(book)
    book.spell_id = values.get("spell_id") if of_spell else None
    if not of_spell:
        book.spell_name = ""
    if ability.startswith(book_kinds.MASTERY_PREFIX):
        # A book on a spell's Mastery links the spell its name gives.
        spell = catalog.find_spell_by_name(
            saga, ability.removeprefix(book_kinds.MASTERY_PREFIX).strip()
        )
        book.spell_id = spell.id if spell is not None else None
        book.spell_name = spell.name if spell is not None else ""
    book.technique = values.get("technique") or ""
    book.form = values.get("form") or ""
    if book.text_kind == TEXT_LONGEVITY:
        # A Longevity Ritual is always Creo Corpus.
        book.technique, book.form = "Creo", "Corpus"
    book.effect_rdt = values.get("effect_rdt") or ""
    book.device_type = values.get("device_type") or ""
    book.shape_material = values.get("shape_material") or ""
    book.ritual_subject = values.get("ritual_subject") or ""
    book.ritual_extra_vis = max(0, values.get("ritual_extra_vis") or 0)
    book.author_id = (values.get("author_id") or None) if lab_text else None
    book.raw = bool(values.get("raw")) if lab_text else False
    book.holy = bool(values.get("holy"))
    author = saga.character(book.author_id)
    if author is not None and not book.author:
        book.author = author.name
    book.level = values.get("level")
    spell = catalog.find_spell(saga, book.spell_id)
    if spell is not None:
        # A copy for display without the saga; level_of() reads the spell.
        book.spell_name = spell.name
        if spell.level is not None:
            book.level = spell.level
    book.quality = values.get("quality")
    _kinds_from_values(book, values, saga)


def _kinds_from_values(book: Book, values: dict[str, Any], saga: Saga) -> None:
    """The form's opus type, physical form and (under the extended book
    Quality rule) craftsmanship, onto `book`."""
    book.opus = (values.get("opus") or "") if book.type == "Tractatus" else ""
    commentary = book.opus == book_kinds.COMMENTARY
    book.commentary_on = (values.get("commentary_on") or None) if commentary else None
    book.physical_form = values.get("physical_form") or ""
    book.glossed = bool(values.get("glossed")) and library.has_quality(book.type)
    book.exhibit = bool(values.get("exhibit")) and book.opus == book_kinds.REALIA
    epitome = values.get("epitome") or None
    if epitome == NEW_EPITOME:
        bk.enchant_as_epitome(saga, book)
    else:
        book.device_id = epitome
    if library.extended_quality(saga):
        craft = [part for key, part in _CRAFT_CHECKS.items() if values.get(key)]
        if values.get("craft_resonance"):
            craft.append(values["craft_resonance"])
        book.craft = craft if library.has_quality(book.type) else []


def book_live(values: dict[str, Any], saga: Saga, editing: Book | None = None) -> str:
    """The form's live line. For a covenant still In Creation: the Build
    Point cost (a Lab Text's or Casting Tablet's from its spell's level) and
    any covenant-creation limit the values go over (a warning, not an
    error). Otherwise Build Points don't matter: only the
    Level a spell gives the book."""
    owner_kind, owner_id = bk.parse_owner_value(values.get("owner"))
    probe = Book(
        id="",
        name="",
        type=values.get("type") or "Other",
        owner_kind=owner_kind,
        owner_id=owner_id,
    )
    probe.text_kind = values.get("text_kind") or ""
    probe.spell_id = values.get("spell_id") if bk.needs_spell(probe) else None
    spell = catalog.find_spell(saga, probe.spell_id)
    from_spell = (
        f"Level {spell.level}, from the spell"
        if spell is not None and spell.level is not None
        else ""
    )
    if not bk.priced(saga, probe):
        return f"[dim]{from_spell}[/]" if from_spell else ""
    if not values.get("type"):
        return "[dim]Cost: choose a Type.[/]"
    probe.level = values.get("level") if bk.has_level(probe.type) else None
    probe.quality = values.get("quality") if library.has_quality(probe.type) else None
    if bk.pooled(probe.type):
        # Bought as a pool: what the covenant's pool comes to with this one
        # (in place of `editing`, the book being edited).
        others = [
            b
            for b in library.books_owned_by(saga, "covenant", probe.owner_id or "")
            if b is not editing
        ]
        level = library.level_of(probe, saga) or 0
        pool = library.pool([*others, probe], probe.type, saga)
        lines = [
            f"[b]Cost:[/] part of the {probe.type} pool, which with these "
            f"{level} levels comes to {bk.pool_text(pool)}"
        ]
    else:
        lines = [f"[b]Cost:[/] {library.cost(probe, saga)} Build Points"]
    if from_spell:
        lines[0] += f"  [dim]({from_spell})[/]"
    lines += [problem(escape(w)) for w in bk.limit_warnings(probe)]
    return "\n".join(lines)


def _book_line(book: Book) -> str:
    """A book backing a research bonus: its name, type, Level and Quality."""
    figures = [
        f"{label} {value}"
        for label, value in (("Level", book.level), ("Quality", book.quality))
        if value is not None
    ]
    return " · ".join([escape(book.name or "(untitled)"), book.type, *figures])


def _bonus_words(level: int) -> str:
    return f"+{level}" if level else "none"


def research_walkthrough(saga: Saga, covenant: Covenant, start: str = "") -> Command:
    """Set up the library's research bonuses a subject at a time: each
    step shows the books on the subject that back its bonus, the level
    and pictorial works to choose, and the bonuses chosen so far. Nothing
    changes until the last step is saved. `start`, a subject, comes first
    (the Library by subject's chosen row)."""
    subjects = bv.library_subjects(saga, covenant)
    if not subjects:
        return Refuse(
            "Set Up Research Library",
            "The covenant's shared library has no summa or tractatus yet: "
            "books its magi keep don't count toward research.",
        )
    order = list(subjects)
    if start in order:
        order.remove(start)
        order.insert(0, start)
    options = [(label, str(level)) for level, label in bv.RESEARCH_LEVELS]
    chosen: dict[str, tuple[int, bool]] = {
        subject: (
            covenant.library_research.get(subject, 0),
            subject in covenant.pictorial_works,
        )
        for subject in order
    }

    def bonus(subject: str, level: int, pictorial: bool) -> int:
        return bv.research_level(saga, covenant, subject, level, pictorial)

    def finish() -> None:
        levels = dict(covenant.library_research)
        pictorial = [s for s in covenant.pictorial_works if s not in chosen]
        for subject in order:
            level, drawn = chosen[subject]
            if level:
                levels[subject] = level
            else:
                levels.pop(subject, None)
            if drawn:
                pictorial.append(subject)
        covenant.library_research = levels
        covenant.pictorial_works = pictorial

    def step(index: int) -> Form:
        subject = order[index]
        level, pictorial = chosen[subject]
        earlier = [
            f"{escape(s)} {_bonus_words(bonus(s, *chosen[s]))}" for s in order[:index]
        ]
        fields = [
            DialogField(
                "_books",
                "Books",
                "info",
                "\n".join(_book_line(book) for book in subjects[subject]),
            ),
        ]
        found = bv.encyclopedias(saga, covenant, subject)
        if found:
            fields.append(
                DialogField(
                    "_encyclopedias",
                    "Encyclopedias",
                    "info",
                    ", ".join(f"{escape(e.name)} +{e.bonus}" for e in found),
                )
            )
        fields += [
            DialogField(
                "level", "Research bonus", "select", str(level), options=options
            ),
            DialogField("pictorial", "Pictorial works (+1)", "check", pictorial),
        ]
        if earlier:
            fields.append(DialogField("_so_far", "So far", "info", ", ".join(earlier)))

        def live(values: dict[str, Any]) -> str:
            got = bonus(
                subject, int(values.get("level") or 0), bool(values.get("pictorial"))
            )
            return f"Research on {escape(subject)}: [b]{_bonus_words(got)}[/]"

        def apply(values: dict[str, Any]) -> Form | None:
            chosen[subject] = (
                int(values.get("level") or 0),
                bool(values.get("pictorial")),
            )
            if index + 1 < len(order):
                return step(index + 1)
            finish()
            return None

        last = index + 1 == len(order)
        return Form(
            f"Research Library ({index + 1} of {len(order)}): {escape(subject)}",
            lambda: fields,
            apply,
            live=live,
            save_label="Finish" if last else "Next",
        )

    return step(0)


# A book list's Add, Edit and Delete


def book_title(book: Book | None) -> str:
    return "Add a Book" if book is None else f"Edit {escape(book.name or 'this book')}"


def book_form(
    saga: Saga,
    book: Book | None,
    default_owner: str,
    default_type: str = "",
    *,
    like: Book | None = None,
) -> Form:
    """Add (`book` None) or edit a book; a new one is kept by
    `default_owner` (books.owner_value) unless the form says otherwise,
    and starts with `like`'s fields when given (a prototype, such as
    library_holding.prototype: a summa on the chosen subject)."""

    def apply(values: dict[str, Any]) -> None:
        target = book
        if target is None:
            target = bk.add_book(saga, values["name"], values["type"])
        book_from_values(target, values, saga)

    return Form(
        book_title(book),
        lambda: book_fields(saga, book or like, default_owner, default_type),
        apply,
        validate=bk.form_problem,
        live=lambda values: book_live(values, saga, book),
    )


def subject_book_form(
    saga: Saga, covenant: Covenant, holding: lh.Holding | None
) -> Form:
    """Add from the Library by subject: a book in the covenant's library
    that starts as a summa on the chosen subject (library_holding.prototype),
    or as any book with none chosen."""
    return book_form(
        saga,
        None,
        bk.owner_value("covenant", covenant.id),
        like=lh.prototype(holding) if holding is not None else None,
    )


def delete_book(saga: Saga, book: Book) -> Confirm:
    """Delete `book`, after confirming (a codex it leaves empty goes too)."""
    return confirm_delete(
        saga, book, bk.delete, f"Delete {escape(book.name or 'this book')}?"
    )


def _book_ticks(saga: Saga, books: Sequence[Book]) -> list[DialogField]:
    """A tick for each of `books`, keyed by its index."""
    return [
        DialogField(f"book_{index}", label, "check", False)
        for index, label in enumerate(_book_labels(saga, books))
    ]


def _book_labels(saga: Saga, books: Sequence[Book]) -> list[str]:
    """Each of `books` by name, with its holder (books.owner_label) when
    another of them has the same name."""
    names = [book.name or "(untitled)" for book in books]
    return [
        f"{name} ({bk.owner_label(saga, book)})" if names.count(name) > 1 else name
        for name, book in zip(names, books, strict=True)
    ]


def _ticked(books: Sequence[Book], values: dict[str, Any]) -> list[Book]:
    """The `books` whose ticks (_book_ticks) are ticked in `values`."""
    return [b for i, b in enumerate(books) if values.get(f"book_{i}")]


def _several_books_form(
    title: str,
    fields: Callable[[], list[DialogField]],
    books: Sequence[Book],
    apply: Callable[[list[Book], dict[str, Any]], Confirm],
    save_label: str,
) -> Form:
    """A form acting on the ticked ones of `books` (`fields` ends with
    their ticks), refusing none ticked and counting them as they're ticked."""
    return Form(
        title,
        fields,
        lambda values: apply(_ticked(books, values), values),
        validate=lambda values: (
            None if _ticked(books, values) else "Tick at least one book."
        ),
        live=lambda values: (
            f"{len(_ticked(books, values))} of {len(books)} books ticked"
        ),
        save_label=save_label,
    )


def change_owner_fields(saga: Saga, books: Sequence[Book]) -> list[DialogField]:
    """The new owner, then a tick for each of `books` to give them."""
    return [
        DialogField(
            "owner",
            "New owner",
            "select",
            None,
            options=bk.owner_options(saga),
            required=True,
            allow_blank=True,
            placeholder="(choose one)",
        ),
        *_book_ticks(saga, books),
    ]


def change_owner(saga: Saga, books: Sequence[Book]) -> Form:
    """Give several of `books` one new owner (the only edit that makes
    sense for many at once), confirming first."""

    def apply(chosen: list[Book], values: dict[str, Any]) -> Confirm:
        owner = values["owner"]
        label = next(lbl for lbl, value in bk.owner_options(saga) if value == owner)
        plural = "s" if len(chosen) != 1 else ""

        def move() -> None:
            kind, owner_id = bk.parse_owner_value(owner)
            for book in chosen:
                bk.set_owner(saga, book, kind, owner_id)

        return Confirm(
            f"Changing ownership of {len(chosen)} book{plural} to "
            f"[b]{escape(label)}[/]. Continue?",
            move,
            yes_label="Change",
        )

    return _several_books_form(
        "Change the owner of several books",
        lambda: change_owner_fields(saga, books),
        books,
        apply,
        "Change",
    )


def delete_books(saga: Saga, books: Sequence[Book]) -> Form:
    """Delete several of `books` at once, after one Confirm naming each
    ticked book with what deleting it changes besides, as its single
    Delete (delete_book) warns, each change told once
    (record_links.warnings); each goes through that same delete."""
    labels = dict(zip(map(id, books), _book_labels(saga, books), strict=True))

    def apply(chosen: list[Book], _values: dict[str, Any]) -> Confirm:
        plural = "s" if len(chosen) != 1 else ""
        lines = [f"Delete {len(chosen)} book{plural}?"]
        warned = record_links.warnings(saga, chosen, bk.delete)
        for book, warning in zip(chosen, warned, strict=True):
            lines += ["", f"[b]{escape(labels[id(book)])}[/]", *map(escape, warning)]

        def remove() -> None:
            for book in chosen:
                bk.delete(saga, book)

        return Confirm("\n".join(lines), remove, yes_label="Delete")

    return _several_books_form(
        "Delete several books",
        lambda: _book_ticks(saga, books),
        books,
        apply,
        "Delete",
    )


def book_ops(
    saga: Saga,
    books: Callable[[], Sequence[Book]],
    default_owner: str,
    default_type: str = "",
    *,
    listed: bool = True,
) -> SectionOps:
    """A book list's Add, Edit and Delete, by the row's index in `books()`
    (the books as the section lists them). A list that shows no books
    (`listed` False: the library's Summary) only adds."""
    if not listed:
        return SectionOps(
            add=lambda: book_form(saga, None, default_owner, default_type)
        )
    return SectionOps(
        add=lambda: book_form(saga, None, default_owner, default_type),
        edit=lambda index: book_form(saga, books()[index], default_owner, default_type),
        remove=lambda index: delete_book(saga, books()[index]),
        rows=lambda: [b.name or "(untitled)" for b in books()],
    )
