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

from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import replace
from functools import partial
from typing import Final

from ..calendarium import season_of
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
    art_kind,
)
from ..commands import RecordsRead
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
    TakenEntry,
    ordered,
)
from ..rules import (
    ABILITY_STEP,
    ART_STEP,
    Breakdown,
    RuleContext,
    ability_score,
    age,
    art_score,
    art_total,
    bare_casting_score,
    casting_score,
    characteristic_total,
    confidence_points,
    confidence_score,
    counted_art_xp,
    counted_xp,
    halved_arts,
    in_points,
    is_dead,
    is_given_free,
    next_ability_score_xp,
    next_art_score_xp,
    no_confidence,
    points_held,
    score_progress,
    shared_art_xp,
    short_arts,
    size_total,
    with_copy_ids,
)
from ..seats import FIELDS, SeenCharacter, Viewer, seen
from ..seats.fields import reaches
from ..store import SagaReads
from .almanac import full_date
from .biography import with_biography_act, with_notes_act
from .books import BOOK_COLUMNS, BOOK_FIGURES, books_of, with_books, would_teach
from .casting_notes import marked, with_casting_notes
from .creation import MoveToCreationForm, MoveToPlayForm, called, checks_of, signed
from .death import events_on
from .deleting import delete_act
from .description import (
    DESCRIPTION,
    OUT_OF_PLAY,
    SECRETS,
    UNKNOWN,
    tradition_line,
    why_out_of_play,
)
from .entry_choices import given_by_copy
from .forms import Act, actor_for
from .goals import with_goal_acts
from .health import HEALTH, header_labels, health_added
from .houses import sigil_holder, with_sigil
from .identity import header_acts, score_edits
from .in_play import with_virtue_acts
from .known import known_seal
from .known_names import known_by_name_to
from .learned import (
    ability_in_use,
    changed,
    row_key,
    score_cell,
    with_ability_acts,
    with_art_acts,
    with_spell_acts,
)
from .medics import medics_of
from .move_forms import date_panel
from .parens import filii, parens_fact, with_lineage
from .personal_gear import (
    ARMOR_COLUMNS,
    ITEM_COLUMNS,
    WEAPON_COLUMNS,
    armor,
    encumbrance,
    figures_among,
    other_items,
    weapons,
    with_gear_acts,
    with_gear_notes,
)
from .planning import PLANNING, planning_added
from .portrait import portrait_edits
from .raw_vis import NO_VIS, VIS_COLUMNS, VIS_FIGURES, raw_vis, with_raw_vis
from .recovery_forms import stays_well_waits
from .season_plans import read_plans, seasons_planned
from .secret_forms import with_secret_acts
from .sheet import (
    Confidence,
    Entry,
    Fact,
    Group,
    Remark,
    Section,
    SectionView,
    SeenContext,
    SheetView,
    Summary,
    for_magi,
    stacked,
    with_text,
)
from .spell_choices import spell_facets
from .spell_focus import counted, spell_focus
from .staying_well import season_remark
from .subject import Subject, character_read
from .teaching_requests import requests_listed, requests_made
from .traditions import (
    abilities_of_tradition,
    as_chapter,
    belongs,
    with_choose_act,
)
from .traits import with_reputation_acts, with_trait_acts
from .vis_used import VIS_USED, with_count_acts

ADVANCEMENT = Citation(book=DE_BOOK, page=49, verified=True)
#: What a Formulaic spell needs of its Casting Score (DE p. 213).
FORMULAIC = (
    "Formulaic: score + die >= level casts it; up to 10 short costs a Fatigue level."
)


def _listed[T: (TakenEntry, AbilityXp), E: CatalogEntry](
    context: SeenContext,
    taken: Iterable[T],
    kind: type[E],
    shown: Callable[[E, T], Entry],
    *,
    out_too: bool = False,
) -> tuple[Entry, ...]:
    """An entry for each id the character holds, as saved, and one of a source
    that is out of play `shown` as the rest are only if `out_too`. One the
    catalog has nothing of that `kind` for is kept, named by its id and whatever
    fills its blank. A saved Virtue or Flaw has a copy id to know it by, and
    the rest are held once for each id and detail."""
    entries: dict[str, Entry] = {}
    for held in taken:
        catalog = context.catalog
        found = catalog.known(held.id) if out_too else catalog.get(held.id)
        name = context.catalog.label(held)
        if isinstance(found, kind):
            entry = shown(found, held)
        elif out := context.catalog.set_aside(held.id):
            entry = Entry(
                key=held.id,
                cells=(name,),
                note=OUT_OF_PLAY,
                details=Summary(title=name, note=why_out_of_play(out)),
            )
        else:
            # One of the book's that what they are gave them is shown by its
            # name alone, though the catalog hasn't got it.
            given = isinstance(held, TakenEntry) and held.grant and held.grant.by
            note = "" if given and held.id.startswith("vf_") else UNKNOWN
            entry = Entry(
                key=held.id,
                cells=(name,),
                note=note,
                details=Summary(title=name, note=note),
            )
        copy_id = held.copy_id if isinstance(held, TakenEntry) else ""
        # No id has a space or "#" in it, so neither kind of key can be the other.
        key = f"#{copy_id}" if copy_id else row_key(held)
        while key in entries:
            key += "#"
        entries[key] = replace(entry, key=key)
    return tuple(entries.values())


def plain_label(key: str) -> str:
    return key.replace("_", " ").title()


def _used_at(made: Breakdown | None) -> tuple[Fact, ...]:
    if made is None:
        return ()
    added = made.total - made.lines[0].amount
    sources = ", ".join(line.label for line in made.lines[1:])
    return (Fact(label="Used at", value=f"{made.total} ({added:+d} from {sources})"),)


def _bought(
    score: int, xp: int, next_xp: int, made: Breakdown | None, *shared: Fact
) -> tuple[Fact, ...]:
    """A score, the experience it and the next one take, any of it that was
    `shared`, and its use."""
    added = made.total - score if made else 0
    return (
        Fact(label="Score", value=f"{score}{added:+d}" if added else str(score)),
        Fact(label="XP", value=f"{xp} (score {score + 1} at {next_xp} xp)"),
        *shared,
        *_used_at(made),
    )


#: In pairs, each beside the one it goes with.
PAIRED: tuple[Characteristic, ...] = ordered(
    Characteristic,
    (
        "intelligence",
        "perception",
        "strength",
        "stamina",
        "presence",
        "communication",
        "dexterity",
        "quickness",
    ),
)


def characteristics(context: SeenContext) -> tuple[Entry, ...]:
    rules = context.rules
    entries: list[Entry] = []
    for name in PAIRED:
        checked = characteristic_total(rules, name)
        saved, made = checked.lines[0], changed(checked)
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


def ability_entry(context: SeenContext, ability: Ability, held: AbilityXp) -> Entry:
    """An Ability at the experience `held` has in it."""
    label = ability.label(held.detail)
    rules = context.rules
    score, xp = ability_score(rules, held), counted_xp(rules, held)
    next_xp = next_ability_score_xp(rules, held)
    kind_line = f"{plain_label(ability.type)} Ability"
    subtitle = f"{kind_line}  ·  {held.specialty}" if held.specialty else kind_line
    made = ability_in_use(rules, ability, held)
    return Entry(
        key=ability.id,
        cells=(
            label,
            held.specialty,
            score_cell(score, made),
            f"{xp} / {next_xp} xp",
        ),
        group=ability.type,
        progress=score_progress(xp, ABILITY_STEP),
        citation=ability.citation,
        breakdown=made,
        details=with_text(
            Summary(
                title=label,
                subtitle=subtitle,
                facts=_bought(score, xp, next_xp, made),
            ),
            ability,
        ),
    )


def abilities(context: SeenContext) -> tuple[Entry, ...]:
    def shown(ability: Ability, held: AbilityXp) -> Entry:
        return ability_entry(context, ability, held)

    listed = _listed(context, context.character.abilities, Ability, shown)
    order = (*ABILITY_TYPES, "")
    return tuple(sorted(listed, key=lambda entry: order.index(entry.group)))


def _ability_groups(context: SeenContext) -> tuple[Group, ...]:
    """The types they have an Ability of, in the book's order."""
    held = (context.catalog.get(held.id) for held in context.character.abilities)
    types = {entry.type for entry in held if isinstance(entry, Ability)}
    return tuple(
        Group(key=each, title=plain_label(each))
        for each in ABILITY_TYPES
        if each in types
    )


def _tradition_abilities(context: SeenContext) -> tuple[Entry, ...]:
    return abilities_of_tradition(context, abilities(context))


def _tradition_groups(context: SeenContext) -> tuple[Group, ...]:
    types = {entry.group for entry in _tradition_abilities(context)}
    return tuple(each for each in _ability_groups(context) if each.key in types)


def virtues_and_flaws(context: SeenContext) -> tuple[Entry, ...]:
    rules = context.rules

    def shown(entry: VirtueOrFlaw, held: TakenEntry) -> Entry:
        free = is_given_free(rules, held)
        # A "Free" badge leaves the name to say which of two sizes it is.
        label = context.catalog.label(held, tiered=free)
        out = context.catalog.set_aside(entry.id)
        category = ", ".join(map(plain_label, entry.categories(held)))
        size = "Free" if free else entry.size.capitalize()
        facts = (
            Fact(label="Category", value=category),
            Fact(label="Tier", value=size),
            *(
                Fact(label=name.capitalize(), value=said)
                for name, said in rules.catalog.left_unsaid(held)
            ),
            *_associated_with(entry, held),
            *_how_it_came(rules, held),
        )
        return Entry(
            key=entry.id,
            cells=(label, size, OUT_OF_PLAY if out else category),
            alone=context.catalog.label(held),
            group=entry.kind,
            citation=entry.citation,
            details=with_text(
                Summary(
                    title=label,
                    subtitle=f"{size}  ·  {category}",
                    facts=facts,
                    note=why_out_of_play(out) if out else "",
                ),
                entry,
            ),
        )

    held = context.character.virtues_and_flaws
    listed = _listed(context, held, VirtueOrFlaw, shown, out_too=True)
    return tuple(
        replace(
            entry,
            details=entry.details and replace(entry.details, remarks=remarks),
            apart=(_apart(context.catalog, held, taken),),
        )
        for entry, taken, remarks in zip(listed, held, _remarks(rules), strict=True)
    )


def _apart(
    catalog: Catalog, held: tuple[TakenEntry, ...], taken: TakenEntry, slot: str = ""
) -> str:
    """What sets that copy apart from another of its name: what was chosen for
    it, its realm and what it gave, of all they `held`. Not how it came."""
    chosen = catalog.as_chosen(taken)
    rest = tuple(each for each in held if each is not taken)
    gave = sorted(
        repr(gift.id) + _apart(catalog, rest, gift, gift.grant.choice)
        for gift in given_by_copy(rest, taken)
        if gift.grant
    )
    return repr((chosen.detail, chosen.choices, chosen.realm, slot, gave))


def _remarks(context: RuleContext) -> tuple[tuple[Remark, ...], ...]:
    """What is broken or advised of each Virtue and Flaw they hold, in order."""
    # One in a damaged save may have no copy id for a check to know it by.
    character = with_copy_ids(context.character)
    found: defaultdict[str, list[Remark]] = defaultdict(list)
    for check in checks_of(replace(context, character=character), "virtues"):
        if check.mark in ("✘", "☞"):
            for each in check.about:
                found[each.copy_id].append(Remark(mark=check.mark, words=each.words))
    return tuple(tuple(found[each.copy_id]) for each in character.virtues_and_flaws)


def _associated_with(entry: VirtueOrFlaw, held: TakenEntry) -> Iterator[Fact]:
    """The realm a Supernatural one is of (DE p. 64)."""
    if realm := entry.realm_of(held):
        yield Fact(label="Associated with", value=realm.capitalize())


def _how_it_came(context: RuleContext, held: TakenEntry) -> Iterator[Fact]:
    """What gave it to them for free, and whether they gained it in play."""
    if (grant := held.grant) is None:
        return
    if is_given_free(context, held):
        reason = f"{grant.reason[:1].upper()}{grant.reason[1:]}"
        where = context.catalog.cite(
            context.catalog.grant_citation(grant.by, grant.book, grant.page)
        )
        yield Fact(label="Why it is free", value=f"{reason} ({where})")
    if grant.gained:
        how = "In Play, so it doesn't count toward the points for creation"
        yield Fact(label="How it was gained", value=how)


def _virtue_and_flaw_groups(context: SeenContext) -> tuple[Group, ...]:
    rules = context.rules
    kinds: tuple[VirtueKind, ...] = ("virtue", "flaw")
    return tuple(
        Group(
            key=kind,
            title=f"{kind.capitalize()}s  ·  {in_points(points_held(rules, kind))}",
            empty=f"No {kind.capitalize()}s.",
        )
        for kind in kinds
    )


def _shared(rules: RuleContext, art: Art) -> Iterator[Fact]:
    """The experience other Arts share with it, by what has them share it."""
    for entry, by_art in shared_art_xp(rules, art):
        each = ", ".join(f"{other.capitalize()} {xp}" for other, xp in by_art.items())
        label = rules.catalog.with_tier(entry, entry.name)
        yield Fact(label=label, value=f"+{sum(by_art.values())} xp ({each})")


def arts(context: SeenContext) -> tuple[Entry, ...]:
    """All fifteen, whether or not the character has studied each."""
    rules = context.rules
    entries: list[Entry] = []
    for art in ARTS:
        score, xp = art_score(rules, art), counted_art_xp(rules, art)
        next_xp = next_art_score_xp(rules, art)
        made = changed(art_total(rules, art, ADVANCEMENT))
        found = context.catalog.art(art)
        kind = art_kind(art)
        name = art.capitalize()
        facts = _bought(score, xp, next_xp, made, *_shared(rules, art))
        if found is not None:
            subtitle = (
                f"{found.type.capitalize()}  ·  {found.abbreviation}  ·  "
                f"\u201c{found.meaning}\u201d  ·  said {found.pronunciation}"
            )
            details = with_text(
                Summary(title=found.name, subtitle=subtitle, facts=facts), found
            )
        else:
            details = Summary(
                title=name, subtitle=f"{kind.capitalize()}  ·  {name[:2]}", facts=facts
            )
        entries.append(
            Entry(
                key=art,
                group=kind,
                art=art,
                cells=(name, score_cell(score, made), f"{xp} / {next_xp} xp"),
                progress=score_progress(xp, ART_STEP),
                citation=found.citation if found is not None else None,
                breakdown=made,
                details=details,
            )
        )
    return tuple(entries)


def casting_scores(context: SeenContext) -> tuple[Entry, ...]:
    """Every Technique with every Form."""
    rules = context.rules
    halved, entries = halved_arts(rules), list[Entry]()
    for technique in TECHNIQUES:
        for form in FORMS:
            made = bare_casting_score(rules, technique, form)
            names = technique.capitalize(), form.capitalize()
            ratios = *halved.get(technique, ()), *halved.get(form, ())
            entries.append(
                Entry(
                    key=f"{technique} {form}",
                    art=form,
                    cells=(*names, marked(made.total, ratios)),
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


def spells(context: SeenContext) -> tuple[Entry, ...]:
    rules = context.rules
    has_focus = spell_focus(rules) is not None

    def shown(spell: Spell, held: TakenEntry) -> Entry:
        label = spell.label(held.detail)
        arts = short_arts(spell.technique, spell.form, spell.requisites)
        within = held.within_focus and has_focus
        made = casting_score(rules, spell, within_focus=within)
        total = counted(made.total, within=within)
        return Entry(
            key=spell.id,
            cells=(label, arts, str(spell.level), total),
            art=spell.form,
            facets=spell_facets(spell, context.catalog),
            citation=spell.citation,
            breakdown=made,
            details=Summary(
                title=label,
                subtitle=arts,
                facts=(
                    Fact(label="Arts", value=arts),
                    Fact(label="Level", value=str(spell.level)),
                    Fact(label="Casting Score", value=total),
                    *((Fact(label="Within my Focus", value="Yes"),) if within else ()),
                ),
            ),
        )

    return _listed(context, context.character.spells, Spell, shown)


def what_they_are(seen_character: SeenCharacter, catalog: Catalog) -> str:
    """A character's type, with a magus's House."""
    character = seen_character.character
    kind = character.type[:1].upper() + character.type[1:]
    house = catalog.known(character.house or "")
    if character.type == "magus" and isinstance(house, House):
        return f"{kind} of House {house.name}"
    return kind


def _aged(context: SeenContext) -> str:
    years = age(context.rules)
    return "—" if years is None else str(years)


def _character_summary(context: SeenContext) -> Summary:
    """What the page's brief shows while nothing on the sheet is chosen."""
    character = context.character
    work = character.title_profession if character.type != "magus" else ""
    return Summary(
        title=called(context.seen),
        facts=(
            Fact(label="Age", value=_aged(context)),
            *((Fact(label="Profession", value=work),) if work else ()),
        ),
    )


def _covenant_name(
    seen_character: SeenCharacter, saga: SagaReads, viewer: Viewer
) -> str:
    """Their covenant's name; empty if they have none `viewer` may know of."""
    home = seen(viewer, saga, seen_character.character.covenant_id or "")
    if not home or not isinstance(home.record, Covenant):
        return ""
    read = FIELDS[Covenant].fields["name"].read
    return home.record.name if reaches(viewer.standing(home.record), read) else ""


def _who_where_and_when(context: SeenContext, covenant: str) -> str:
    """What the character is, their covenant and the season the saga has
    reached, or the day they died."""
    kind, died = what_they_are(context.seen, context.catalog), context.character.dead_on
    when = f"Died {full_date(died)}" if died else season_of(context.saga.date)
    return f"{kind}  ·  {covenant or 'no covenant'}  ·  {when}"


def _glance(context: SeenContext, covenant: str) -> tuple[Fact, ...]:
    kind = context.character.type
    return (
        Fact(label="Age", value=_aged(context)),
        Fact(label="Covenant", value=covenant),
        Fact(label="Type", value=kind[:1].upper() + kind[1:]),
        Fact(label="Size", value=signed(size_total(context.rules).total)),
    )


def _confidence(context: SeenContext) -> Confidence | None:
    rules = context.rules
    if no_confidence(rules) is not None:
        return None
    return Confidence(
        score=confidence_score(rules).total, points=confidence_points(rules).total
    )


#: What decides which modifiers a character's totals have: their Virtues and
#: Flaws, and what one may apply only to or come free with.
_MODIFIED = ("virtues_and_flaws", "states", "type", "house", "mythic_kind")
#: What an Art's or an Ability's score is worked out from.
_SCORED = ("creation_ledger", *_MODIFIED)
_TRADITION = ("tradition_id", "tradition_name")
#: What gear weighs, and whether they are strong enough for it.
_GEAR = ("gear", "strength", "year_of_birth", *_MODIFIED)
_CAST = ("arts", "stamina", "strength", "year_of_birth", "gear", *_SCORED)

#: A character sheet's sections by key, in the order they are shown.
SECTIONS: dict[str, Section] = {
    "characteristics": Section(
        title="Characteristics",
        columns=("Characteristic", "Score"),
        reads=(*CHARACTERISTICS, "year_of_birth", *_MODIFIED),
        entries=characteristics,
    ),
    **HEALTH,
    **DESCRIPTION,
    "abilities": Section(
        title="Abilities",
        columns=("Ability", "Specialty", "Score", "Experience"),
        reads=("abilities", *_SCORED),
        entries=abilities,
        groups=_ability_groups,
    ),
    "virtues_and_flaws": Section(
        title="Virtues and Flaws",
        columns=("Virtue or Flaw", "Tier", "Category"),
        reads=(
            *CHARACTERISTICS,
            "year_of_birth",
            "abilities",
            "creation_ledger",
            "personality_traits",
            "reputations",
            *_MODIFIED,
        ),
        entries=virtues_and_flaws,
        groups=_virtue_and_flaw_groups,
    ),
    "arts": Section(
        title="Magical Arts",
        columns=("Art", "Score", "Experience"),
        reads=("arts", "spells", *_SCORED),
        entries=arts,
        groups=lambda _: (
            Group(key="technique", title="Technique"),
            Group(key="form", title="Form"),
        ),
        given=for_magi,
    ),
    "casting_scores": Section(
        title="Casting Scores",
        columns=("Technique", "Form", "Casting Score"),
        reads=("spells", *_CAST),
        entries=casting_scores,
        given=for_magi,
    ),
    "spells": Section(
        title="Known Spells",
        columns=("Spell", "Arts", "Level", "Casting Score"),
        numeric_columns=("Level", "Casting Score"),
        reads=("spells", *_CAST),
        entries=spells,
        given=for_magi,
    ),
    "tradition_line": Section(
        title="Magical Tradition",
        columns=("Fact", "Value", "Note"),
        reads=_TRADITION,
        entries=tradition_line,
    ),
    "tradition": Section(
        title="Magical Tradition",
        columns=("Ability", "Specialty", "Score", "Experience"),
        reads=(*_TRADITION, "abilities", *_SCORED),
        entries=_tradition_abilities,
        groups=_tradition_groups,
        given=belongs,
    ),
    "personal_gear": Section(
        title="Personal Gear",
        columns=("Fact", "Value"),
        reads=_GEAR,
        entries=encumbrance,
        empty="No gear yet.",
    ),
    "weapons": Section(
        title="Weapons",
        columns=WEAPON_COLUMNS,
        numeric_columns=figures_among(WEAPON_COLUMNS),
        reads=_GEAR,
        entries=weapons,
    ),
    "armor": Section(
        title="Armor",
        columns=ARMOR_COLUMNS,
        numeric_columns=figures_among(ARMOR_COLUMNS),
        reads=_GEAR,
        entries=armor,
    ),
    "other_items": Section(
        title="Other Items",
        columns=ITEM_COLUMNS,
        numeric_columns=figures_among(ITEM_COLUMNS),
        reads=_GEAR,
        entries=other_items,
    ),
    "raw_vis": Section(
        title="Raw Vis",
        columns=VIS_COLUMNS,
        numeric_columns=VIS_FIGURES,
        reads=("raw_vis", "vis_hungers", *_MODIFIED),
        entries=raw_vis,
        empty=NO_VIS,
    ),
    # Filled from the saga, as `with_books` is given them.
    "books": Section(
        title="Books",
        columns=BOOK_COLUMNS,
        numeric_columns=BOOK_FIGURES,
        reads=(),
        entries=lambda context: (),
        empty="No books yet.",
    ),
    **PLANNING,
    **SECRETS,
    **VIS_USED,
}


def has_worksheet(seen_character: SeenCharacter) -> bool:
    """Whether they are still being made, before one who runs or plays them."""
    return (
        seen_character.standing != "anyone"
        and seen_character.character.play_state == "In Creation"
    )


def _move(seen_character: SeenCharacter) -> Act | None:
    if has_worksheet(seen_character):
        form = MoveToPlayForm(character_id=seen_character.character.id)
        return Act(label="Move to In Play", form=form, intent="move_to_play")
    if seen_character.standing == "storyguide":
        back = MoveToCreationForm(character_id=seen_character.character.id)
        return Act(label="Move back to In Creation", form=back)
    return None


#: What adds to a section what its viewer may do there, or what to know of it as
#: a whole, by the section's key.
_ADDED: Final[Mapping[str, Callable[[Subject, SectionView], SectionView]]] = {
    "abilities": with_ability_acts,
    "virtues_and_flaws": with_virtue_acts,
    "arts": with_art_acts,
    "casting_scores": with_casting_notes,
    "spells": with_spell_acts,
    "personality_traits": with_trait_acts,
    "reputations": with_reputation_acts,
    "tradition_line": with_choose_act,
    "goals": with_goal_acts,
    "tradition": as_chapter,
    "notes": with_notes_act,
    "biographical_detail": with_biography_act,
    "personal_gear": with_gear_notes,
    "weapons": with_gear_acts,
    "armor": with_gear_acts,
    "other_items": with_gear_acts,
    "raw_vis": with_raw_vis,
    "secrets": with_secret_acts,
    "tainted_vis_used": with_count_acts,
}


def character_sheet(
    saga: SagaReads,
    viewer: Viewer,
    character_id: str,
    catalog: Catalog,
    *,
    for_players: bool = False,
    stacks: bool = True,
) -> SheetView | None:
    """The sheet of the character with that id as `viewer` may have it, or
    `for_players` as `character_read` reads it; None if there is none they may
    read, which says nothing of which. `stacks` lists Virtues and Flaws that
    read the same as one."""
    with saga.snapshot():
        found = character_read(
            saga, viewer, character_id, catalog, for_players=for_players
        )
        if found is None:
            return None
        if for_players:
            viewer = viewer.for_players()
        viewed, version = found
        covenant = _covenant_name(viewed.seen, saga, viewer)
        holder = sigil_holder(saga, viewer, viewed.seen, catalog)
        parens = parens_fact(saga, viewer, viewed.seen, catalog)
        trained = filii(saga, viewer, viewed.character, catalog)
        medics = medics_of(saga, viewer, viewed.character, catalog)
        panel = date_panel(saga, viewer)
        remark = season_remark(saga, viewer, viewed.seen, catalog)
        waits = stays_well_waits(saga, viewer, character_id, catalog)
        died = viewed.character.dead_on
        events = events_on(saga, viewer, died, catalog) if died else ()
        plans = read_plans(saga, viewer, viewed)
        made = requests_made(saga, viewer, viewed)
        books = books_of(saga, viewer, character_id, for_players=for_players)
        known_to = known_by_name_to(saga, viewer, viewed)
        plans_for_them = viewed.standing != "anyone"
        taught = books if plans_for_them else ()
        teaches = would_teach(saga, viewer, viewed.rules, taught)
    character, standing = viewed.character, viewed.standing
    may_read = FIELDS[Character].fields
    subject = Subject(
        viewed=viewed,
        read=RecordsRead({character_id: version}),
        actor=actor_for(viewer),
    )

    def background(found: Subject, view: SectionView) -> SectionView:
        return with_lineage(with_sigil(found, view, holder), parens, trained)

    added = {
        **_ADDED,
        **health_added(medics, events=events, stays_well_waits=waits),
        **planning_added(viewed, plans, made),
        "hermetic_background": background,
        "books": partial(with_books, held=books, teaches=teaches),
    }

    def listed(key: str, section: Section) -> SectionView:
        view = SectionView(
            key=key,
            title=section.title,
            columns=section.columns,
            numeric_columns=section.numeric_columns,
            entries=section.entries(viewed),
            groups=section.groups(viewed),
            empty=section.empty,
        )
        view = added[key](subject, view) if key in added else view
        if stacks and key == "virtues_and_flaws":
            view = replace(view, entries=tuple(e for e, _ in stacked(view.entries)))
        return view

    now = season_of(viewed.saga.date)
    return SheetView(
        saga_name=viewed.saga.name,
        season=now.season,
        year=now.year,
        panel=panel,
        book_codes=catalog.codes,
        medallions=viewed.saga.medallions,
        id=character.id,
        play_state=character.play_state,
        move=_move(viewed.seen),
        delete=delete_act(viewed.seen),
        has_worksheet=has_worksheet(viewed.seen),
        has_diary=viewed.seen.standing != "anyone",
        name=character.name,
        subtitle=_who_where_and_when(viewed, covenant),
        summary=_character_summary(viewed),
        sections=(
            *(
                listed(key, section)
                for key, section in SECTIONS.items()
                if section.given(viewed)
                and all(reaches(standing, may_read[x].read) for x in section.reads)
            ),
            *known_to,
            *requests_listed(made, seasons_planned(plans)),
        ),
        portrait=character.portrait or "",
        portraits=portrait_edits(subject),
        house=(character.house or "") if character.type == "magus" else "",
        confidence=_confidence(viewed),
        season_remark=remark,
        glance=_glance(viewed, covenant),
        labels=header_labels(viewed),
        is_dead=is_dead(character),
        acts=(*header_acts(subject),),
        scores=score_edits(subject),
        seal=known_seal(subject),
    )
