"""The spells a character may choose from, wherever some are added: under their
Forms, each with the highest level this character may have it at.

Pattern: Presentation Model. The rules give the limit and the page draws it.
"""

from __future__ import annotations

from collections.abc import Callable, Container, Mapping

from ..catalog import Catalog, Spell
from ..records import FORMS, TECHNIQUES, parse_catalog_id
from ..rules import Breakdown, magnitude, short_arts
from .forms import Answer, Asked, FormRequest, Question, Ticked
from .sheet import Entry, Fact, Filter, Group, SectionView, Summary, with_text

NONE_TICKED = "Tick the spells to add."

#: What every list of spells is narrowed by, in this order.
SPELL_FILTERS = (
    Filter(facet="Technique"),
    Filter(facet="Form"),
    Filter(facet="Type", values=("Ritual", "Formulaic")),
    Filter(facet="Book"),
)


def arts_of(spell: Spell) -> str:
    return short_arts(spell.technique, spell.form, spell.requisites)


def spell_facets(spell: Spell, catalog: Catalog) -> tuple[Fact, ...]:
    """What `SPELL_FILTERS` narrows by."""
    return (
        Fact(label="Technique", value=spell.technique.capitalize()),
        Fact(label="Form", value=spell.form.capitalize()),
        Fact(label="Type", value="Ritual" if spell.ritual else "Formulaic"),
        Fact(label="Book", value=catalog.book_code(spell.citation)),
    )


def over_limit(spell: Spell, limit: Breakdown) -> str:
    """What is wrong with a spell over its limit; empty for one within it."""
    if spell.level <= limit.total:
        return ""
    return f"✘ level {spell.level}, limit {limit.total}"


def spells_offered(catalog: Catalog, had: Container[str]) -> dict[str, Spell]:
    """Each spell but those they `had`, by Form, Technique and level."""
    spells = (
        entry
        for entry in catalog.entries.values()
        if isinstance(entry, Spell) and entry.id not in had
    )

    def place(spell: Spell) -> tuple[int, int, int, str]:
        form, technique = FORMS.index(spell.form), TECHNIQUES.index(spell.technique)
        return form, technique, spell.level, spell.name

    return {spell.id: spell for spell in sorted(spells, key=place)}


def spells_listed(
    offered: Mapping[str, Spell],
    limit_of: Callable[[Spell], Breakdown],
    catalog: Catalog,
) -> SectionView:
    forms = {spell.form for spell in offered.values()}
    return SectionView(
        key="Spells",
        title="Spells",
        columns=("Name", "Arts and level", "Book"),
        entries=tuple(
            _choice(each, limit_of(each), catalog) for each in offered.values()
        ),
        groups=tuple(
            Group(key=form, title=form.capitalize()) for form in FORMS if form in forms
        ),
        filters=SPELL_FILTERS,
    )


def _choice(spell: Spell, limit: Breakdown, catalog: Catalog) -> Entry:
    name, arts = spell.label(), f"{arts_of(spell)} {spell.level}"
    over = over_limit(spell, limit)
    level = f"{spell.level} (magnitude {magnitude(spell.level)})"
    under = f"{arts}  Ritual" if spell.ritual else arts
    facts = (
        Fact(label="Range", value=spell.range),
        Fact(label="Duration", value=spell.duration, runs_on=True),
        Fact(label="Target", value=spell.target, runs_on=True),
        Fact(label="Level", value=level),
        Fact(label="Your limit", value=over or str(limit.total)),
    )
    kind = (
        "House rule"
        if parse_catalog_id(spell.id).prefix
        else "catalog spell, read-only"
    )
    source = f"From {spell.citation.in_full} ({kind})."
    return Entry(
        key=spell.id,
        group=spell.form,
        cells=(f"✘ {name}" if over else name, arts, catalog.book_code(spell.citation)),
        facets=spell_facets(spell, catalog),
        is_beyond=bool(over),
        citation=spell.citation,
        details=with_text(
            Summary(title=name, subtitle=under, facts=facts, note=source), spell
        ),
    )


def spells_ticked(
    offered: Mapping[str, Spell], given: Mapping[str, Answer]
) -> tuple[Ticked, ...]:
    """Those ticked that are still offered, each once."""
    answer = given.get("entries", ())
    ticks = answer if isinstance(answer, tuple) else ()
    once = {each.value: each for each in ticks}
    return tuple(each for value, each in once.items() if value in offered)


def asked_which(
    offered: Mapping[str, Spell], listed: SectionView, given: Mapping[str, Answer]
) -> Asked:
    """Which spells to add, and what is ticked by name."""
    now = spells_ticked(offered, given)
    names = ", ".join(offered[each.value].label() for each in now)
    question = Question(
        key="entries", label="Spells", kind="several", now=now, listing=listed
    )
    return Asked(
        questions=(question,), says=names or NONE_TICKED, confirm=f"Add {len(now)}"
    )


def ticking(spell: Spell) -> FormRequest[Ticked]:
    """Ticking a spell asks nothing."""
    return FormRequest(
        title=spell.label(),
        asks=lambda _: Asked(questions=()),
        build=lambda _: Ticked(value=spell.id),
    )
