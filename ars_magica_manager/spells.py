"""Logic behind spells -- no UI in here.

Where a spell id resolves to (the shared catalog, the saga's own spells, a
magus's invented spells), the figures worked out from a spell (magnitude, the
"CrIg 20" shorthand, a Ritual's vis cost and casting time), and reading the
Range/Duration/Target notation the rulebook and the Grand Grimoire use.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from pathlib import Path

from . import catalog, experiment_text, sourcebooks, storage
from . import catalog_filters as cf
from .arts import (
    ART_LOOKUP,
    FORMS,
    TECHNIQUES,
    Art,
    SpellForm,
    Technique,
    abbreviation,
)
from .catalog import name_key
from .csv_import import parse_rows, read_text_any, skipped_preview
from .markup import escape, fit, markdown_text
from .models import (
    SPELL_DURATIONS,
    SPELL_RANGES,
    SPELL_TARGETS,
    Character,
    KnownSpell,
    Saga,
    Spell,
)
from .rules import general_spells, mythic_locations, spell_levels
from .rules.rounding import round_up

# ------------------------------------------------------------ where they live


#: Where the saga's own spells are from, as pickable_spells and their
#: Source column name it.
SAGA = "Saga"


def pickable_spells(saga: Saga) -> list[tuple[Spell, str]]:
    """Every spell a book or a magus can point at, with where it's from:
    the catalog, the saga's own, then each magus's invented spells."""
    found = [(s, s.source) for s in catalog.load_spell_catalog()]
    found += [(s, SAGA) for s in saga.spells]
    for character in saga.characters:
        found += [(s, f"{character.name}'s") for s in character.invented_spells]
    return found


def facets(spell: Spell, origin: str, saga: Saga | None) -> tuple[tuple[str, str], ...]:
    """A spell's value for each of the spells catalog's filters
    (catalog_filters.CATALOGS), `origin` being where it's from as
    pickable_spells gives it: a book's title, SAGA or a magus's. A spell
    of `saga`'s own that cites a saga source is under that source's
    title, beside the books, as its Source column names the source
    (source_label). `saga` None: a catalog spell, with no saga's own."""
    return (
        (cf.TECHNIQUE, spell.technique),
        (cf.FORM, spell.form),
        (cf.LEVEL, "" if spell.level is None else str(spell.level)),
        (cf.TYPE, cf.RITUAL if spell.ritual else cf.FORMULAIC),
        (cf.BOOK, _book_facet(spell, origin, saga)),
    )


def _book_facet(spell: Spell, origin: str, saga: Saga | None) -> str:
    """A spell's Book filter value (facets): for one of the saga's own
    citing a saga source, that source's title (its abbreviation if it has
    none), with the abbreviation added where the title is a book's, SAGA
    or another source's, so the source is a value of its own; else its
    book's title or `origin`."""
    if (
        saga is None
        or origin != SAGA
        or spell.source not in sourcebooks.saga_sources(saga)
    ):
        return sourcebooks.SOURCEBOOKS.get(origin, origin)
    title = sourcebooks.title_of(spell.source, saga)
    others = {
        s.title or s.abbreviation
        for s in saga.sources
        if s.abbreviation != spell.source
    }
    if title in {*sourcebooks.SOURCEBOOKS.values(), SAGA, *others}:
        return f"{title} ({spell.source})"
    return title


def learn(character: Character, spell_id: str) -> bool:
    """Put a spell on `character`'s Known Spells, unless they know it
    already: a spell is known once, its Mastery with it, so learning it
    again is quietly refused. Whether it was learnt. (A General spell
    known at another level is another spell, with its own id: DE p. 314.)"""
    if any(k.spell_id == spell_id for k in character.spells_known):
        return False
    character.spells_known.append(KnownSpell(spell_id=spell_id))
    return True


def all_spell_ids(saga: Saga) -> set[str]:
    """Every spell id in use, for generating a new unique one."""
    ids = set(catalog.load_spell_catalog_by_id())
    ids.update(s.id for s in saga.spells)
    ids.update(s.id for c in saga.characters for s in c.invented_spells)
    return ids


# ------------------------------------------------------------------ figures


def magnitude(spell: Spell) -> int | None:
    """Level / 5, rounded up (levels 1-5 are magnitude 1); None for a General
    spell, whose magnitude depends on the level it's cast at."""
    if spell.level is None:
        return None
    return level_magnitude(spell.level)


def level_magnitude(level: int) -> int:
    """A level's magnitude: level / 5, rounded up, at least 1."""
    return max(1, round_up(level / 5))


def shorthand(spell: Spell) -> str:
    """Standard Hermetic notation: "CrIg 20", "Mu(Re)Te 15", "ReCo(Me) 10",
    "ReVi Gen". A requisite Technique follows the Technique and a requisite
    Form follows the Form."""

    def abbr(art: str) -> str:
        return abbreviation(art, art[:2])

    technique_reqs = [r for r in spell.requisites if r in TECHNIQUES]
    form_reqs = [r for r in spell.requisites if r not in TECHNIQUES]

    def reqs(arts: list[str]) -> str:
        return f"({'/'.join(abbr(a) for a in arts)})" if arts else ""

    arts = (
        f"{abbr(spell.technique)}{reqs(technique_reqs)}"
        f"{abbr(spell.form)}{reqs(form_reqs)}"
    )
    return f"{arts} {'Gen' if spell.level is None else spell.level}"


def vis_cost(spell: Spell) -> int | None:
    """Pawns of vis a Ritual needs: one per magnitude (0 for a Formulaic
    spell; None for a General Ritual, which depends on the level cast)."""
    if not spell.ritual:
        return 0
    return magnitude(spell)


def casting_time(spell: Spell) -> str:
    """A Formulaic spell takes a round; a Ritual 15 minutes per magnitude."""
    if not spell.ritual:
        return "1 round"
    mag = magnitude(spell)
    if mag is None:
        return "15 minutes per magnitude"
    return f"{mag * 15} minutes"


# ------------------------------------------------- Range / Duration / Target

#: Abbreviations and variant spellings used by the rulebook and the Grand
#: Grimoire, mapped to the standard names (lower case keys).
_RANGE_NAMES = {r.lower(): r for r in SPELL_RANGES} | {
    "per": "Personal",
    "pers": "Personal",
    "arc": "Arcane Connection",
    "arcane": "Arcane Connection",
    "arcane connection": "Arcane Connection",
}
_DURATION_NAMES = {d.lower(): d for d in SPELL_DURATIONS} | {
    "mom": "Momentary",
    "conc": "Concentration",
    "diam": "Diameter",
    "spec": "Special",
    "special": "Special",
}
_TARGET_NAMES = {t.lower(): t for t in SPELL_TARGETS} | {
    "ind": "Individual",
    "indiv": "Individual",
    "bound": "Boundary",
    "str": "Structure",
    "spec": "Special",
    "special": "Special",
}


def _normalise(value: str, names: dict[str, str]) -> str:
    cleaned = value.strip().strip(".").strip()
    return names.get(cleaned.lower(), cleaned)


def normalise_range(value: str) -> str:
    return _normalise(value, _RANGE_NAMES)


def normalise_duration(value: str) -> str:
    return _normalise(value, _DURATION_NAMES)


def normalise_target(value: str) -> str:
    return _normalise(value, _TARGET_NAMES)


def _requisite_tokens(text: str) -> list[str]:
    return [
        t.strip().strip(".")
        for t in re.split(r"[,;/&]|\band\b|\s+", text)
        if t.strip().strip(".")
    ]


def unknown_requisites(text: str) -> list[str]:
    """The words of a typed requisites list that aren't Arts ("Magic" in
    "Rego Magic"), for rejecting user input."""
    return [t for t in _requisite_tokens(text) if t.lower() not in ART_LOOKUP]


def parse_requisites(text: str) -> list[str]:
    """The Arts named in a requisites list ("Rego", "Perdo, Corpus", "Au/Im"),
    in order; anything that isn't an Art is ignored."""
    found = []
    for token in re.split(r"[,;/&]|\band\b|\s+", text):
        art = ART_LOOKUP.get(token.strip().strip(".").lower())
        if art and art not in found:
            found.append(art)
    return found


_RDT = re.compile(r"^\s*R:\s*(?P<r>[^,]+),\s*D:\s*(?P<d>[^,]+),\s*T:\s*(?P<rest>.+)$")
_REQUISITE = re.compile(r"\bReq(?:uisites?)?\s*:\s*(?P<arts>.*)$", re.IGNORECASE)


def parse_rdt(line: str) -> dict | None:
    """Read an "R: Voice, D: Mom, T: Ind, Ritual; Req: Rego" line into range,
    duration, target, ritual and requisites; None if it isn't one."""
    match = _RDT.match(line)
    if match is None:
        return None
    rest = match.group("rest")
    requisites: list[str] = []
    req = _REQUISITE.search(rest)
    if req is not None:
        requisites = parse_requisites(req.group("arts"))
        rest = rest[: req.start()]
    ritual = bool(re.search(r"\bRitual\b", rest, re.IGNORECASE))
    rest = re.sub(r"\bRitual\b", "", rest, flags=re.IGNORECASE)
    target = re.split(r"[,;]", rest)[0]
    return {
        "range": normalise_range(match.group("r")),
        "duration": normalise_duration(match.group("d")),
        "target": normalise_target(target),
        "ritual": ritual,
        "requisites": requisites,
    }


# ------------------------------------------------------------ the list view

#: The short forms used in a list row ("Voice/Mom/Ind").
_SHORT_NAMES = {
    "Personal": "Per",
    "Arcane Connection": "Arc",
    "Momentary": "Mom",
    "Concentration": "Conc",
    "Diameter": "Diam",
    "Individual": "Ind",
    "Structure": "Str",
    "Boundary": "Bound",
}


def source_label(saga: Saga, spell: Spell) -> str:
    """A spell's Source column: its book, or for the saga's own the saga
    source it cites, else "Saga"."""
    if not is_own(saga, spell):
        return spell.source
    return spell.source if spell.source in sourcebooks.saga_sources(saga) else SAGA


def source_text(spell: Spell) -> str:
    """Where a spell is printed: "Magi of Hermes, p. 56"."""
    title = sourcebooks.titles(spell.source)
    return f"{title}, p. {spell.page}" if spell.page else title


def all_spells(saga: Saga) -> list[Spell]:
    """What the Spells view lists: the catalog, then the saga's own spells."""
    return catalog.load_spell_catalog() + list(saga.spells)


def is_own(saga: Saga, spell: Spell) -> bool:
    """A spell of the saga's own (editable), rather than the catalog's."""
    return any(s is spell for s in saga.spells)


def out_of_play(saga: Saga, spell: Spell) -> str:
    """Why the saga leaves a spell out ("book not in play", "hidden in this
    saga", "source not in play"), or "" if it's in play. The saga's own
    spells are, unless they cite one of its own sources out of play."""
    if is_own(saga, spell):
        return (
            cf.SOURCE_OUT_OF_PLAY
            if sourcebooks.own_source_out(saga, spell.source)
            else ""
        )
    if not sourcebooks.in_play(spell.source, sourcebooks.saga_books(saga)):
        return cf.OUT_OF_PLAY
    if catalog.hidden(spell):
        return cf.HIDDEN_HERE
    return ""


def why_not_pickable(
    saga: Saga, spell: Spell, origin: str, books: frozenset[str] | None
) -> str:
    """Why a spell picker leaves out a spell pickable_spells gives with
    `origin`, `books` in play, or "" if it offers it: a catalog spell's
    book out of play; one of the saga's own citing a saga source out of
    play, as Saga Content has it (out_of_play). A magus's invented spell
    is always in play."""
    if origin == SAGA:
        return out_of_play(saga, spell)
    if origin == spell.source and not sourcebooks.in_play(spell.source, books):
        return cf.OUT_OF_PLAY
    return ""


def _short(value: str) -> str:
    return _SHORT_NAMES.get(value, value)


def rdt_text(spell: Spell) -> str:
    """Range/Duration/Target in short: "Voice/Mom/Ind"."""
    if spell.details_missing:
        return "(details missing)"
    return "/".join(_short(v) for v in (spell.range, spell.duration, spell.target))


_NAME_WIDTH = 30
_ARTS_WIDTH = 16
_LEVEL_WIDTH = 5
_RDT_WIDTH = 22
_RITUAL_WIDTH = 7


def arts(spell: Spell) -> str:
    """The shorthand without the level: "Mu(Re)Te"."""
    return shorthand(spell).rsplit(" ", 1)[0]


def table_header() -> str:
    """Column titles over the list; the two-character indent is the list's
    selector marker."""
    return (
        f"  {'Name':<{_NAME_WIDTH}} {'Arts':<{_ARTS_WIDTH}}{'Level':>{_LEVEL_WIDTH}}  "
        f"{'Range/Duration/Target':<{_RDT_WIDTH}} {'Ritual':<{_RITUAL_WIDTH}}Source"
    )


def row_label(saga: Saga, spell: Spell) -> str:
    """One list row (markup), lined up with `table_header`."""
    level = "Gen" if spell.level is None else str(spell.level)
    rdt = rdt_text(spell)
    source = source_label(saga, spell)
    row = (
        f"{escape(fit(spell.name, _NAME_WIDTH))} {escape(fit(arts(spell), _ARTS_WIDTH))}"
        f"{level:>{_LEVEL_WIDTH}}  {escape(fit(rdt, _RDT_WIDTH))} "
        f"{('Ritual' if spell.ritual else ''):<{_RITUAL_WIDTH}}{escape(source)}"
    )
    return f"{row}  [dim](not in play)[/]" if out_of_play(saga, spell) else row


def design_text(spell: Spell) -> str:
    """The spell's level worked out from its base and Range/Duration/Target
    (rules.spell_levels), as a stat block's design line: "Base 4, +1 Touch,
    +3 Moon, +0 Individual = 20". Any magnitudes the listed level carries
    beyond those are size or requisites. "" without a base or a level."""
    if spell.base_level is None or spell.level is None:
        return ""
    design = spell_levels.spell_level(
        spell.base_level, spell.range, spell.duration, spell.target, ritual=spell.ritual
    )
    if design is None:
        return "non-standard Range, Duration or Target (the troupe sets the level)"
    extra = spell_levels.extra_magnitudes(
        spell.base_level,
        spell.range,
        spell.duration,
        spell.target,
        spell.level,
        ritual=spell.ritual,
    )
    text = design.design_line(spell.base_level)
    if extra and extra > 0 and design.level < spell.level:
        text += f", {extra:+d} size/requisites"
        worked = spell_levels.add_magnitudes(design.level, extra)
    else:
        worked = design.level
    text += f" = {worked}"
    if worked != spell.level:
        text += f" (listed at {spell.level})"
    return text


def detail_text(saga: Saga, spell: Spell | None) -> str:
    """The details panel (markup): everything about the spell, the figures
    worked out from it, then its description."""
    if spell is None:
        return "[dim]Select a spell to see its details.[/]"

    def line(label: str, value: object) -> str:
        return f"[b]{label}:[/] {escape(str(value))}"

    mag = magnitude(spell)
    lines = [
        f"[b]{escape(spell.name)}[/]  {escape(shorthand(spell))}"
        + ("  [b]Ritual[/]" if spell.ritual else ""),
    ]
    if spell.details_missing:
        lines.append("[dim]The source lists this spell without its details.[/]")
    else:
        lines.append(
            line("Range", spell.range)
            + "   "
            + line("Duration", spell.duration)
            + "   "
            + line("Target", spell.target)
        )
    level = (
        "General (cast at any level)"
        if spell.level is None
        else f"{spell.level} (magnitude {mag})"
    )
    parts = [line("Level", level)]
    if spell.base_level is not None:
        parts.append(line("Base", spell.base_level))
    if spell.requisites:
        parts.append(line("Requisites", ", ".join(spell.requisites)))
    lines.append("   ".join(parts))
    design = design_text(spell)
    if design:
        lines.append(line("Design", design))
    if spell.ritual:
        vis = vis_cost(spell)
        vis_text = "1 pawn per magnitude" if vis is None else f"{vis} pawn(s)"
        lines.append(
            line("Vis", vis_text) + "   " + line("Casting time", casting_time(spell))
        )
    if is_own(saga, spell):
        origin = f"The saga's own spell{f' ({spell.source})' if spell.source else ''}"
        lines.append(f"[dim]{escape(origin)}.[/]")
    else:
        lines.append(
            f"[dim]From {escape(source_text(spell))} (catalog spell, read-only).[/]"
        )
    if why := out_of_play(saga, spell):
        lines.append(
            f"[b]Not in play[/] ({why}): the saga's pickers leave it out; "
            "a magus who knows it keeps it."
        )
    lines += [escape(text) for text in mythic_locations.spell_lines(spell)]
    if spell.description.strip():
        lines += ["", markdown_text(spell.description.strip())]
    lines += experiment_text.effect_lines(
        spell.experimental_effects, "Experimental effects (learned with it)"
    )
    return "\n".join(lines)


# ------------------------------------------------------------- CSV import

#: Columns a spell import reads (any case, any order); `name`, `technique` and
#: `form` are required.
CSV_COLUMNS: tuple[str, ...] = (
    "name",
    "technique",
    "form",
    "level",
    "requisites",
    "range",
    "duration",
    "target",
    "ritual",
    "base_level",
    "description",
    "source",
)

#: What each column holds, for the Import Spells helper.
CSV_COLUMN_HELP: tuple[tuple[str, str], ...] = (
    ("name", "the spell's name (required)"),
    ("technique", "Creo, Intellego, Muto, Perdo or Rego, or Cr/In/Mu/Pe/Re (required)"),
    ("form", "one of the ten Forms, or its abbreviation (required)"),
    ("level", "a number, or Gen (or blank) for a General spell"),
    ("requisites", "extra Arts, e.g. Rego, Corpus"),
    ("range", "Personal, Touch, Eye, Voice, Sight, Arcane Connection (or Per, Arc...)"),
    (
        "duration",
        "Momentary, Concentration, Diameter, Sun, Ring, Moon, Year (or Mom...)",
    ),
    (
        "target",
        "Individual, Circle, Part, Group, Room, Structure, Boundary, a sense...",
    ),
    ("ritual", "yes or no (blank is no)"),
    ("base_level", "the guideline level before R/D/T (optional)"),
    ("description", "the spell's effect"),
    ("source", "where it's from, e.g. a house rule"),
)

#: The file "Save example CSV" writes.
EXAMPLE_CSV = (
    "name,technique,form,level,requisites,range,duration,target,ritual,"
    "base_level,description,source\n"
    "Palm of Warming Flame,Creo,Ignem,5,,Touch,Diameter,Individual,no,2,"
    '"A gentle flame dances in your palm, warming but never burning.",House rule\n'
    "Ward of the Quiet Hearth,Rego,Vim,Gen,Mentem,Touch,Year,Boundary,yes,,"
    '"A general ward over the covenant hall, cast at any level.",House rule\n'
)

_YES = {"yes", "y", "true", "1", "x", "ritual"}
_NO = {"", "no", "n", "false", "0", "formulaic"}


@dataclass
class SpellCsvImport:
    """What a spell CSV holds: the spells (not yet given ids), the rows that
    couldn't be read and why, and the columns that weren't used."""

    spells: list[Spell] = field(default_factory=list)
    skipped: list[str] = field(default_factory=list)
    unused_columns: list[str] = field(default_factory=list)


def _art[A: Art](raw: str, kind: tuple[A, ...], label: str) -> A:
    art = ART_LOOKUP.get(raw.strip().lower())
    for each in kind:
        if each == art:
            return each
    if raw.strip():
        raise ValueError(f"unknown {label} {raw.strip()!r}")
    raise ValueError(f"no {label}")


def _spell_from_row(row: dict[str, str]) -> Spell:
    """One CSV row as a Spell, or ValueError saying what's wrong with it."""
    name = row.get("name", "").strip()
    if not name:
        raise ValueError("no name")
    level_text = row.get("level", "").strip()
    if level_text.lower() in ("", "gen", "general"):
        level = None
    else:
        try:
            level = int(level_text)
        except ValueError:
            raise ValueError(f"Level {level_text!r} isn't a number or Gen") from None
        if level < 1:
            raise ValueError("a Level below 1")
    requisites_text = row.get("requisites", "")
    requisites = parse_requisites(requisites_text)
    if unknown_requisites(requisites_text):
        raise ValueError(f"requisites {requisites_text.strip()!r} aren't all Arts")
    ritual_text = row.get("ritual", "").strip().lower()
    if ritual_text not in _YES | _NO:
        raise ValueError(f"Ritual {row.get('ritual', '').strip()!r} isn't yes or no")
    base_text = row.get("base_level", "").strip()
    try:
        base_level = int(base_text) if base_text else None
    except ValueError:
        raise ValueError(f"base level {base_text!r} isn't a number") from None
    return Spell(
        id="",
        name=name,
        technique=_art(row.get("technique", ""), TECHNIQUES, "Technique"),
        form=_art(row.get("form", ""), FORMS, "Form"),
        level=level,
        requisites=requisites,
        range=normalise_range(row.get("range", "")),
        duration=normalise_duration(row.get("duration", "")),
        target=normalise_target(row.get("target", "")),
        ritual=ritual_text in _YES,
        base_level=base_level,
        description=row.get("description", "").strip(),
        source=row.get("source", "").strip(),
    )


def parse_spells_csv(text: str) -> SpellCsvImport:
    """Read spells from CSV text with a header row (see CSV_COLUMNS). Raises
    ValueError without a name, technique or form column; a bad row is skipped
    and reported, not fatal."""
    spells, skipped, unused = parse_rows(
        text, ("name", "technique", "form"), CSV_COLUMNS, _spell_from_row
    )
    return SpellCsvImport(spells, skipped, unused)


def read_spells_csv(path: Path) -> SpellCsvImport:
    """parse_spells_csv on a file (UTF-8, with or without a byte-order mark,
    or Windows-1252)."""
    return parse_spells_csv(read_text_any(path))


def spell_import_preview(
    result: SpellCsvImport, file_name: str, existing_names: set[str]
) -> str:
    """The confirmation shown before importing spells (markup)."""
    count = len(result.spells)
    lines = [
        f"Import {count} spell{'s' if count != 1 else ''} from "
        f"[b]{escape(file_name)}[/] into the saga's own spells?"
    ]
    if result.unused_columns:
        lines.append(
            "[dim]Unrecognised columns ignored: "
            f"{escape(', '.join(result.unused_columns))}.[/]"
        )
    seen = {name_key(n) for n in existing_names}
    repeats = 0
    for spell in result.spells:
        if name_key(spell.name) in seen:
            repeats += 1
        seen.add(name_key(spell.name))
    if repeats:
        verb = "has" if repeats == 1 else "have"
        lines.append(
            f"{repeats} {verb} the same name as another spell; you'll be asked "
            "whether to add or skip each."
        )
    general = sum(1 for s in result.spells if s.level is None)
    if general:
        lines.append(f"[dim]{general} General-level (no level given).[/]")
    lines += skipped_preview(result.skipped)
    return "\n".join(lines)


# ------------------------------------------------------------------ adding


def _own_spell_id(name: str, taken: set[str]) -> str:
    """The saga's own spells get ids like "saga_pilum_of_fire", so they
    can't clash with the catalog's "spell_..." ids."""
    return storage.generate_unique_id(f"saga {name}", taken)


def add_own_spell(
    saga: Saga, name: str, technique: Technique, form: SpellForm
) -> Spell:
    """A new spell of the saga's own, added to `saga.spells`."""
    spell = Spell(
        id=_own_spell_id(name, all_spell_ids(saga)),
        name=name,
        technique=technique,
        form=form,
    )
    saga.spells.append(spell)
    return spell


def add_invented_spell(
    saga: Saga, magus: Character, name: str, technique: Technique, form: SpellForm
) -> Spell:
    """A new spell design of `magus`'s own, added to their
    invented spells: it lives with the magus until invented and shared."""
    spell = Spell(
        id=_own_spell_id(name, all_spell_ids(saga)),
        name=name,
        technique=technique,
        form=form,
    )
    magus.invented_spells.append(spell)
    return spell


def own_copy(saga: Saga, magus: Character, model: Spell, source: str) -> Spell:
    """A new spell of `magus`'s own, as `model` is, from `source`: the one
    factory for a character's own version of a spell (a General spell's
    version at a level, a clean copy of a flawed invention)."""
    spell = add_invented_spell(saga, magus, model.name, model.technique, model.form)
    for attribute in (
        "level",
        "description",
        "range",
        "duration",
        "target",
        "ritual",
        "base_level",
    ):
        setattr(spell, attribute, getattr(model, attribute))
    spell.requisites = list(model.requisites)
    # What it does is the spell's own, so every copy does it too.
    spell.effects = [
        replace(e, modifiers=[replace(m) for m in e.modifiers]) for e in model.effects
    ]
    spell.source = source
    return spell


def set_known_level(
    saga: Saga, character: Character, known: KnownSpell, level: int
) -> KnownSpell:
    """A General spell `character` knows at no level, known at `level`:
    their own version, "<spell> (<level>)" with its source kept, and the
    known spell pointing to it with its Mastery (DE pp. 313-314)."""
    spell = catalog.find_spell(saga, known.spell_id)
    if spell is None or spell.level is not None:
        raise ValueError(f"{known.spell_id} is not a General spell at no level")
    model = replace(
        spell, name=general_spells.version_name(spell.name, level), level=level
    )
    version = own_copy(saga, character, model, spell.source)
    # Unlike an invention's clean copy, the version keeps the General
    # spell's page and any effects it carries.
    version.page = spell.page
    version.experimental_effects = [replace(e) for e in spell.experimental_effects]
    return replace(known, spell_id=version.id)


def known_version(
    saga: Saga, character: Character, spell: Spell, level: int
) -> Spell | None:
    """`character`'s own version of the General `spell` at `level`, if they
    know one (another level is another spell: DE p. 314)."""
    name = general_spells.version_name(spell.name, level)
    for k in character.spells_known:
        version = catalog.find_spell(saga, k.spell_id)
        if version is not None and version.name == name:
            return version
    return None


def learn_at_level(
    saga: Saga, character: Character, spell_id: str, level: int | None = None
) -> str | None:
    """`character` learns the spell: a General one at `level`, as their own
    version (set_known_level), any other as it is. The id of the spell
    learned; None if they knew it already, so nothing was."""
    spell = catalog.find_spell(saga, spell_id)
    if level is None or not general_spells.at_no_level(spell):
        return spell_id if learn(character, spell_id) else None
    if known_version(saga, character, spell, level) is not None:
        return None
    learned = set_known_level(saga, character, KnownSpell(spell_id), level)
    character.spells_known.append(learned)
    return learned.spell_id


def shared_spells(saga: Saga, magus: Character) -> list[Spell]:
    """The saga's spells `magus` invented and shared (share_invented_spell
    names the inventor as the source)."""
    return [s for s in saga.spells if s.source == f"Invented by {magus.name}"]


def invention(saga: Saga, magus: Character, spell_id: str) -> str:
    """Whether `magus` invented the spell: "Shared" once it is the saga's,
    "Own" while it is still theirs alone, else ""."""
    if any(s.id == spell_id for s in magus.invented_spells):
        return "Own"
    if any(s.id == spell_id for s in shared_spells(saga, magus)):
        return "Shared"
    return ""


#: What a known spell's details say of one the magus invented.
SHARED = "Invented, and shared with the saga."
NOT_YET_SHARED = "Invented, not yet shared with the saga (Edit shares it)."


def invention_line(saga: Saga, magus: Character, spell_id: str) -> str:
    """The line a known spell's details give for one `magus` invented:
    shared with the saga, or not yet; "" for any other spell."""
    return {"Shared": SHARED, "Own": NOT_YET_SHARED}.get(
        invention(saga, magus, spell_id), ""
    )


def share_invented_spell(saga: Saga, magus: Character, spell: Spell) -> None:
    """Make an invented spell freely available: it moves from the magus's own
    spells to the saga's, keeping its id (so the magus still knows it and
    its Lab Texts still point at it) and naming its inventor as its
    source."""
    magus.invented_spells = [s for s in magus.invented_spells if s is not spell]
    spell.source = f"Invented by {magus.name}"
    saga.spells.append(spell)


def add_imported_spells(saga: Saga, spells: list[Spell]) -> None:
    """Give imported spells ids of the saga's own and add them."""
    ids = all_spell_ids(saga)
    for spell in spells:
        spell.id = _own_spell_id(spell.name, ids)
        ids.add(spell.id)
        saga.spells.append(spell)
