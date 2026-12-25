"""What a sheet shows one viewer: sections of entries under named columns,
each with the page it is printed on and, where the rules work a total out
for it, its `Breakdown`.

Pattern: Read Model, as the seat view is. It is worked out afresh from the
saga for one viewer and says nothing of how it is drawn; a front-end that
draws two sections differently tells them apart by their `key`. The sections
themselves are a Strategy kept as a plain dict (`SECTIONS`): a feature adds
its own `Section`, and the sheet works without it.
"""

from __future__ import annotations

from collections.abc import Callable, Container, Iterable
from dataclasses import dataclass, replace
from typing import Protocol

from ..catalog import (
    ABILITY_TYPES,
    DE_BOOK,
    Ability,
    Catalog,
    CatalogEntry,
    CharacteristicEntry,
    Citation,
    House,
    Spell,
    VirtueKind,
    VirtueOrFlaw,
)
from ..records import (
    ARTS,
    CHARACTERISTICS,
    FORMS,
    TECHNIQUES,
    AbilityXp,
    Art,
    Character,
    Characteristic,
    Covenant,
    PlayState,
    TakenEntry,
)
from ..rules import (
    ABILITY_STEP,
    ART_STEP,
    Breakdown,
    RuleContext,
    ability_score,
    ability_score_total,
    age,
    art_score,
    art_total,
    bare_casting_score,
    casting_score,
    characteristic_total,
    in_points,
    is_given_free,
    next_ability_score_xp,
    next_art_score_xp,
    points_held,
    score_progress,
    short_arts,
)
from ..seats import FIELDS, Standing, Viewer, as_seen, seen
from ..seats.fields import reaches
from ..store import SagaReads
from .creation import MoveToCreationForm, MoveToPlayForm, character_read, signed
from .forms import Act

#: What an entry says when the saga holds an id the catalog has nothing for.
UNKNOWN = "Not in the catalog"
#: What a record with no name is called.
UNNAMED = "(unnamed)"

#: Above this length, a book description shows its short summary first.
LONG_TEXT = 750

ADVANCEMENT = Citation(book=DE_BOOK, page=49, verified=True)
#: What a Formulaic spell needs of its Casting Score (DE p. 213).
FORMULAIC = (
    "Formulaic: score + die >= level casts it; up to 10 short costs a Fatigue level."
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Fact:
    """One named fact of a record or entry, in plain words."""

    label: str
    value: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Summary:
    """A record or entry in brief: its title, line under it, named facts,
    description (if any) and note."""

    title: str
    subtitle: str = ""
    facts: tuple[Fact, ...] = ()
    description: str = ""
    #: True when `description` is the short summary of a longer book entry.
    abridged: bool = False
    #: The unabridged book entry text when `abridged` is True.
    full_description: str = ""
    note: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class Entry:
    """One thing a section lists."""

    #: What tells it from the rest of its section, the same each time the sheet
    #: is worked out for as long as the character holds it.
    key: str
    #: What it says under each of its section's columns, in their order,
    #: its name first. Columns it says nothing under are left off the end.
    cells: tuple[str, ...]
    #: What is said of it in place of the cells it lacks.
    note: str = ""
    #: The `key` of the group it is listed in; empty for none.
    group: str = ""
    #: The Art it is, or the Form of what it is.
    art: Art | None = None
    #: How far its experience has come from its score to the next one, 0 to 1;
    #: None for what no experience buys.
    progress: float | None = None
    #: What a long list of these may be narrowed by, in one order for them all.
    facets: tuple[Fact, ...] = ()
    #: Where it is printed; None for one the catalog lacks.
    citation: Citation | None = None
    #: A total among its cells as the rules work it out, term by term.
    breakdown: Breakdown | None = None
    #: What the entry says in full when chosen.
    details: Summary | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class Group:
    """A heading some of a section's entries are listed under."""

    key: str
    title: str
    #: What is said under it when it has no entries.
    empty: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class SectionView:
    #: Which section it is, as `SECTIONS` names it.
    key: str
    title: str
    #: What each cell of an entry is, in order.
    columns: tuple[str, ...]
    entries: tuple[Entry, ...]
    #: In the order they are shown; an entry in none comes after them all.
    groups: tuple[Group, ...] = ()

    def __post_init__(self) -> None:
        keys = [entry.key for entry in self.entries]
        groups = [group.key for group in self.groups]
        for each in (keys, groups):
            if "" in each or len(set(each)) < len(each):
                raise ValueError(f"{self.title} lists two that can't be told apart.")
        for entry in self.entries:
            if entry.group and entry.group not in groups:
                raise ValueError(f"{self.title} has no group {entry.group!r}.")
            # A note is said under the columns its entry has no cell for.
            if len(entry.cells) + bool(entry.note) > len(self.columns):
                raise ValueError(f"{self.title} lists more than it has columns for.")


@dataclass(frozen=True, slots=True, kw_only=True)
class SheetView:
    """A record's sheet as one viewer may have it."""

    id: str
    name: str
    subtitle: str
    summary: Summary
    sections: tuple[SectionView, ...]
    play_state: PlayState
    #: What moves them to the other state, for whoever may.
    move: Act | None = None
    #: Whether the viewer may open their Creation Worksheet.
    has_worksheet: bool = False


class SectionSlot(Protocol):
    """What one section of a character's sheet lists. The character in
    `context` holds only what the sheet's viewer may read."""

    def __call__(self, context: RuleContext) -> tuple[Entry, ...]: ...


@dataclass(frozen=True, slots=True, kw_only=True)
class Section:
    title: str
    #: What each cell of its entries is, in order.
    columns: tuple[str, ...]
    #: The `Character` fields it shows or works its totals out from: a viewer
    #: who may not read every one is shown no such section.
    reads: tuple[str, ...]
    entries: SectionSlot
    #: The groups its entries are in.
    groups: Callable[[RuleContext], tuple[Group, ...]] = lambda _: ()
    #: Whether only a magus has it.
    for_magi: bool = False

    def __post_init__(self) -> None:
        if not set(self.reads) <= set(FIELDS[Character].fields):
            raise ValueError(f"{self.title} reads what no character has.")


def _listed[T: (TakenEntry, AbilityXp), E: CatalogEntry](
    context: RuleContext,
    taken: Iterable[T],
    kind: type[E],
    shown: Callable[[E, T], Entry],
) -> tuple[Entry, ...]:
    """An entry for each id the character holds, as saved: one the catalog
    has nothing of that `kind` for is kept, named by its id and whatever
    fills its blank. A saved Virtue or Flaw has a copy id to know it by, and
    the rest are held once for each id and detail."""
    entries: dict[str, Entry] = {}
    for held in taken:
        found = context.catalog.get(held.id)
        if isinstance(found, kind):
            entry = shown(found, held)
        else:
            name = f"{held.id} ({held.detail})" if held.detail else held.id
            entry = Entry(
                key=held.id,
                cells=(name,),
                note=UNKNOWN,
                details=Summary(title=name, note=UNKNOWN),
            )
        copy_id = held.copy_id if isinstance(held, TakenEntry) else ""
        # No id has a space or "#" in it, so neither kind of key can be the other.
        key = f"#{copy_id}" if copy_id else f"{held.id} {held.detail}".rstrip()
        while key in entries:
            key += "#"
        entries[key] = replace(entry, key=key)
    return tuple(entries.values())


def _abridged(text: str, short: str) -> tuple[str, bool, str]:
    if len(text) > LONG_TEXT and short:
        return short, True, text
    return text, False, ""


def plain_label(key: str) -> str:
    return key.replace("_", " ").title()


def _changed(checked: Breakdown) -> Breakdown | None:
    """A score as it is in use, if anything changes it."""
    return checked if len(checked.lines) > 1 else None


def _used_at(made: Breakdown | None) -> tuple[Fact, ...]:
    if made is None:
        return ()
    added = made.total - made.lines[0].amount
    sources = ", ".join(line.label for line in made.lines[1:])
    return (Fact(label="Used at", value=f"{made.total} ({added:+d} from {sources})"),)


def _score_cell(score: int, made: Breakdown | None) -> str:
    """A score, and in brackets the one in use where that is another."""
    used = made.total if made else score
    return str(score) if used == score else f"{score} ({used})"


def _bought(
    score: int, xp: int, next_xp: int, made: Breakdown | None
) -> tuple[Fact, ...]:
    """A score, the experience it and the next one take, and its use."""
    added = made.total - score if made else 0
    return (
        Fact(label="Score", value=f"{score}{added:+d}" if added else str(score)),
        Fact(label="XP", value=f"{xp} (score {score + 1} at {next_xp} xp)"),
        *_used_at(made),
    )


#: In pairs, each beside the one it goes with.
PAIRED: tuple[Characteristic, ...] = (
    "intelligence",
    "perception",
    "strength",
    "stamina",
    "presence",
    "communication",
    "dexterity",
    "quickness",
)


def characteristics(context: RuleContext) -> tuple[Entry, ...]:
    entries: list[Entry] = []
    for name in PAIRED:
        checked = characteristic_total(context, name)
        saved, made = checked.lines[0], _changed(checked)
        score = signed(saved.amount)
        found = context.catalog.get(name)
        described = isinstance(found, CharacteristicEntry)
        entries.append(
            Entry(
                key=name,
                cells=(saved.label, score),
                citation=saved.citation,
                breakdown=made,
                details=Summary(
                    title=saved.label,
                    subtitle=f"Characteristic  ·  {score}",
                    facts=_used_at(made),
                    description=found.description if described else "",
                ),
            )
        )
    return tuple(entries)


def ability_entry(context: RuleContext, ability: Ability, held: AbilityXp) -> Entry:
    """An Ability at the experience `held` has in it."""
    label = ability.label(held.detail)
    score, next_xp = ability_score(held), next_ability_score_xp(held)
    kind_line = f"{plain_label(ability.type)} Ability"
    subtitle = f"{kind_line}  ·  {held.specialty}" if held.specialty else kind_line
    made: Breakdown | None = None
    if not (held.detail and not ability.has_blank) and (
        held.xp > 0 or (not ability.needs_experience and ability.type != "supernatural")
    ):
        made = _changed(ability_score_total(context, ability, detail=held.detail))
    description, abridged, full_description = _abridged(ability.text, ability.summary)
    return Entry(
        key=ability.id,
        cells=(
            label,
            held.specialty,
            _score_cell(score, made),
            f"{held.xp} / {next_xp} xp",
        ),
        group=ability.type,
        progress=score_progress(held.xp, ABILITY_STEP),
        citation=ability.citation,
        breakdown=made,
        details=Summary(
            title=label,
            subtitle=subtitle,
            facts=_bought(score, held.xp, next_xp, made),
            description=description,
            abridged=abridged,
            full_description=full_description,
        ),
    )


def abilities(context: RuleContext) -> tuple[Entry, ...]:
    def shown(ability: Ability, held: AbilityXp) -> Entry:
        return ability_entry(context, ability, held)

    listed = _listed(context, context.character.abilities, Ability, shown)
    order = (*ABILITY_TYPES, "")
    return tuple(sorted(listed, key=lambda entry: order.index(entry.group)))


def _ability_groups(context: RuleContext) -> tuple[Group, ...]:
    """The types they have an Ability of, in the book's order."""
    held = (context.catalog.get(held.id) for held in context.character.abilities)
    types = {entry.type for entry in held if isinstance(entry, Ability)}
    return tuple(
        Group(key=each, title=plain_label(each))
        for each in ABILITY_TYPES
        if each in types
    )


def virtues_and_flaws(context: RuleContext) -> tuple[Entry, ...]:
    def shown(entry: VirtueOrFlaw, held: TakenEntry) -> Entry:
        label = entry.label(held.detail)
        category = plain_label(entry.category)
        size = "Free" if is_given_free(context, held) else entry.size.capitalize()
        facts = (
            Fact(label="Category", value=category),
            Fact(label="Tier", value=f"{size} {entry.kind.capitalize()}"),
        )
        return Entry(
            key=entry.id,
            cells=(label, size, category),
            group=entry.kind,
            citation=entry.citation,
            details=Summary(
                title=label,
                subtitle=f"{size}  ·  {category}",
                facts=facts,
            ),
        )

    held = context.character.virtues_and_flaws
    return _listed(context, held, VirtueOrFlaw, shown)


def _virtue_and_flaw_groups(context: RuleContext) -> tuple[Group, ...]:
    kinds: tuple[VirtueKind, ...] = ("virtue", "flaw")
    return tuple(
        Group(
            key=kind,
            title=f"{kind.capitalize()}s  ·  {in_points(points_held(context, kind))}",
            empty=f"No {kind.capitalize()}s.",
        )
        for kind in kinds
    )


def arts(context: RuleContext) -> tuple[Entry, ...]:
    """All fifteen, whether or not the character has studied each."""
    studied = {held.art: held.xp for held in context.character.arts}
    entries: list[Entry] = []
    for art in ARTS:
        score, xp = art_score(context.character, art), studied.get(art, 0)
        next_xp = next_art_score_xp(context.character, art)
        made = _changed(art_total(context, art, ADVANCEMENT))
        kind = "technique" if art in TECHNIQUES else "form"
        name = art.capitalize()
        entries.append(
            Entry(
                key=art,
                group=kind,
                art=art,
                cells=(name, _score_cell(score, made), f"{xp} / {next_xp} xp"),
                progress=score_progress(xp, ART_STEP),
                breakdown=made,
                details=Summary(
                    title=name,
                    subtitle=f"{kind.capitalize()}  ·  {name[:2]}",
                    facts=_bought(score, xp, next_xp, made),
                ),
            )
        )
    return tuple(entries)


def casting_scores(context: RuleContext) -> tuple[Entry, ...]:
    """Every Technique with every Form."""
    entries: list[Entry] = []
    for technique in TECHNIQUES:
        for form in FORMS:
            made = bare_casting_score(context, technique, form)
            names = technique.capitalize(), form.capitalize()
            entries.append(
                Entry(
                    key=f"{technique} {form}",
                    art=form,
                    cells=(*names, str(made.total)),
                    breakdown=made,
                    details=Summary(
                        title=" ".join(names),
                        subtitle=f"{short_arts(technique, form)} Casting Score",
                        facts=(Fact(label="Casting Score", value=str(made.total)),),
                        note=FORMULAIC,
                    ),
                )
            )
    return tuple(entries)


def spells(context: RuleContext) -> tuple[Entry, ...]:
    def shown(spell: Spell, held: TakenEntry) -> Entry:
        label = spell.label(held.detail)
        arts = short_arts(spell.technique, spell.form, spell.requisites)
        made = casting_score(context, spell, within_focus=False)
        return Entry(
            key=spell.id,
            cells=(label, arts, str(spell.level), str(made.total)),
            art=spell.form,
            facets=(
                Fact(label="Technique", value=spell.technique.capitalize()),
                Fact(label="Form", value=spell.form.capitalize()),
                Fact(label="Level", value=str(spell.level)),
                Fact(label="Book", value=spell.citation.book),
            ),
            citation=spell.citation,
            breakdown=made,
            details=Summary(
                title=label,
                subtitle=arts,
                facts=(
                    Fact(label="Arts", value=arts),
                    Fact(label="Level", value=str(spell.level)),
                    Fact(label="Casting Score", value=str(made.total)),
                ),
            ),
        )

    return _listed(context, context.character.spells, Spell, shown)


def by_name[R: (Character, Covenant)](
    records: Iterable[R], viewer: Viewer, known: Container[str]
) -> list[R]:
    """What `viewer` may read of `records`, by name; two of one name go by
    id, so they keep one order. A link to a record whose id isn't
    `known` is left out."""
    read = [
        as_seen(each, viewer.standing(each), known.__contains__) for each in records
    ]
    return sorted(read, key=lambda each: (each.name.casefold(), each.id))


def what_they_are(character: Character, catalog: Catalog) -> str:
    """A character's type, with a magus's House."""
    kind = character.type[:1].upper() + character.type[1:]
    house = catalog.get(character.house or "")
    if character.type == "magus" and isinstance(house, House):
        return f"{kind} of House {house.name}"
    return kind


def _character_summary(context: RuleContext) -> Summary:
    """What the page's brief shows while nothing on the sheet is chosen."""
    character = context.character
    years = age(context)
    return Summary(
        title=character.name or UNNAMED,
        facts=(Fact(label="Age", value="—" if years is None else str(years)),),
    )


def _who_where_and_when(context: RuleContext, saga: SagaReads, viewer: Viewer) -> str:
    """What the character is, their covenant if `viewer` may know of it, and
    the season the saga has reached."""
    character, info = context.character, context.saga
    kind = what_they_are(character, context.catalog)
    home = seen(viewer, saga, character.covenant_id or "")
    named = ""
    if home and isinstance(home.record, Covenant):
        read = FIELDS[Covenant].fields["name"].read
        named = home.record.name if reaches(viewer.standing(home.record), read) else ""
    return f"{kind}  ·  {named or 'no covenant'}  ·  {info.season} {info.year}"


#: What decides which modifiers a character's totals have: their Virtues and
#: Flaws, and what one may apply only to or come free with.
_MODIFIED = ("virtues_and_flaws", "states", "type", "house", "mythic_kind")
_CAST = ("arts", "stamina", "year_of_birth", "encumbrance", *_MODIFIED)

#: A character sheet's sections by key, in the order they are shown.
SECTIONS: dict[str, Section] = {
    "characteristics": Section(
        title="Characteristics",
        columns=("Characteristic", "Score"),
        reads=(*CHARACTERISTICS, "year_of_birth", *_MODIFIED),
        entries=characteristics,
    ),
    "abilities": Section(
        title="Abilities",
        columns=("Ability", "Specialty", "Score", "Experience"),
        reads=("abilities", *_MODIFIED),
        entries=abilities,
        groups=_ability_groups,
    ),
    "virtues_and_flaws": Section(
        title="Virtues and Flaws",
        columns=("Virtue or Flaw", "Tier", "Category"),
        reads=_MODIFIED,
        entries=virtues_and_flaws,
        groups=_virtue_and_flaw_groups,
    ),
    "arts": Section(
        title="Magical Arts",
        columns=("Art", "Score", "Experience"),
        reads=("arts", *_MODIFIED),
        entries=arts,
        groups=lambda _: (
            Group(key="technique", title="Technique"),
            Group(key="form", title="Form"),
        ),
        for_magi=True,
    ),
    "casting_scores": Section(
        title="Casting Scores",
        columns=("Technique", "Form", "Casting Score"),
        reads=_CAST,
        entries=casting_scores,
        for_magi=True,
    ),
    "spells": Section(
        title="Known Spells",
        columns=("Spell", "Arts", "Level", "Casting Score"),
        reads=("spells", *_CAST),
        entries=spells,
        for_magi=True,
    ),
}


def has_worksheet(character: Character, standing: Standing) -> bool:
    """Whether they are still being made, before one who runs or plays them."""
    return standing != "anyone" and character.play_state == "In Creation"


def _move(character: Character, standing: Standing) -> Act | None:
    if has_worksheet(character, standing):
        form = MoveToPlayForm(character_id=character.id)
        return Act(label="Move to In Play", form=form)
    if standing == "storyguide":
        back = MoveToCreationForm(character_id=character.id)
        return Act(label="Move back to In Creation", form=back)
    return None


def character_sheet(
    saga: SagaReads, viewer: Viewer, character_id: str, catalog: Catalog
) -> SheetView | None:
    """The sheet of the character with that id as `viewer` may have it; None
    if there is none they may read, which says nothing of which."""
    with saga.snapshot():
        found = character_read(saga, viewer, character_id, catalog)
        if found is None:
            return None
        context, standing, _ = found
        subtitle = _who_where_and_when(context, saga, viewer)
    character = context.character
    may_read = FIELDS[Character].fields
    return SheetView(
        id=character.id,
        play_state=character.play_state,
        move=_move(character, standing),
        has_worksheet=has_worksheet(character, standing),
        name=character.name,
        subtitle=subtitle,
        summary=_character_summary(context),
        sections=tuple(
            SectionView(
                key=key,
                title=section.title,
                columns=section.columns,
                entries=section.entries(context),
                groups=section.groups(context),
            )
            for key, section in SECTIONS.items()
            if (character.type == "magus" or not section.for_magi)
            and all(reaches(standing, may_read[name].read) for name in section.reads)
        ),
    )
