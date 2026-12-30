"""The spells a character may choose from, wherever some are added: in Form
order, each with the highest level this character may have it at.

Pattern: Presentation Model. The rules give the limit and the page draws it.
"""

from __future__ import annotations

from collections.abc import Callable, Container, Mapping
from dataclasses import dataclass, replace
from functools import cached_property

from ..catalog import Catalog, Spell
from ..records import FORMS, TECHNIQUES, parse_catalog_id
from ..rules import Breakdown, magnitude, short_arts
from .forms import AlsoAsked, Answer, Asked, FormRequest, Question, Ticked
from .sheet import Entry, Fact, Filter, Group, SectionView, Summary, with_text
from .spell_focus import WITHIN, SpellFocus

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


type LimitOf = Callable[[Spell, bool], Breakdown]


def _limit_said(
    spell: Spell, limit: Breakdown, focused: Breakdown | None, *, within: bool
) -> str:
    """The highest level it may be, and with a Magical Focus what it may be
    within that."""
    said = over_limit(spell, limit) or str(limit.total)
    if focused is None:
        return said
    if within:
        return f"{said} within my Focus"
    return f"{said}; {focused.total} within my Focus"


@dataclass(frozen=True, kw_only=True)
class SpellChoices:
    """The spells one character may add several of at once, and which of those
    ticked are within their Magical Focus."""

    catalog: Catalog
    offered: Mapping[str, Spell]
    #: The highest level a spell may be, outside their Focus and within it.
    limit_of: LimitOf
    #: None if they have none, and it isn't asked.
    focus: SpellFocus | None

    @cached_property
    def _listed(self) -> SectionView:
        forms = {spell.form for spell in self.offered.values()}
        return SectionView(
            key="Spells",
            title="Spells",
            columns=("Name", "Arts and level", "Book"),
            entries=tuple(map(self._row, self.offered.values())),
            groups=tuple(
                Group(key=form, title=form.capitalize())
                for form in FORMS
                if form in forms
            ),
            headed=False,
            filters=SPELL_FILTERS,
        )

    def _row(self, spell: Spell, *, within: bool = False) -> Entry:
        """What the list has of a spell. One over its limit waits for all to be
        asked for, unless their Focus could bring it within."""
        catalog, name = self.catalog, spell.label()
        arts = f"{arts_of(spell)} {spell.level}"
        focused = self.limit_of(spell, True) if self.focus else None
        limit = focused if within and focused else self.limit_of(spell, False)
        over = over_limit(spell, limit)
        level = f"{spell.level} (magnitude {magnitude(spell.level)})"
        under = f"{arts}  Ritual" if spell.ritual else arts
        said = _limit_said(spell, limit, focused, within=within)
        facts = (
            Fact(label="Range", value=spell.range),
            Fact(label="Duration", value=spell.duration, runs_on=True),
            Fact(label="Target", value=spell.target, runs_on=True),
            Fact(label="Level", value=level),
            Fact(label="Your limit", value=said),
        )
        kind = (
            "House rule"
            if parse_catalog_id(spell.id).prefix
            else "catalog spell, read-only"
        )
        source = f"From {spell.citation.in_full} ({kind})."
        book = catalog.book_code(spell.citation)
        return Entry(
            key=spell.id,
            group=spell.form,
            cells=(
                f"✘ {name}" if over else name,
                arts,
                f"{book}  · Focus" if within else book,
            ),
            facets=spell_facets(spell, catalog),
            is_beyond=bool(over_limit(spell, focused or limit)),
            citation=spell.citation,
            details=with_text(
                Summary(title=name, subtitle=under, facts=facts, note=source), spell
            ),
        )

    def ticked(self, given: Mapping[str, Answer]) -> tuple[Ticked, ...]:
        """Those ticked that are still offered, each once."""
        answer = given.get("entries", ())
        ticks = answer if isinstance(answer, tuple) else ()
        once = {each.value: each for each in ticks if each.value in self.offered}
        return tuple(once.values())

    def within(self, given: Mapping[str, Answer]) -> frozenset[str]:
        """Those ticked as within their Focus."""
        if self.focus is None:
            return frozenset()
        return frozenset(it.value for it in self.ticked(given) if it.says(WITHIN))

    def asked(self, given: Mapping[str, Answer]) -> Asked:
        """Which spells to add, with what is ticked by name: in what it says, or
        under what is asked of each where they have a Focus."""
        now, within, listed = self.ticked(given), self.within(given), self._listed
        if within:
            entries = (
                self._row(self.offered[row.key], within=True)
                if row.key in within
                else row
                for row in listed.entries
            )
            listed = replace(listed, entries=tuple(entries))
        names = {each.value: self.offered[each.value].label() for each in now}
        also = (
            AlsoAsked(key=WITHIN, heading=self.focus.heading, names=names)
            if self.focus and names
            else None
        )
        question = Question(
            key="entries",
            label="Spells",
            kind="several",
            now=now,
            listing=listed,
            also=also,
        )
        says = "" if also else ", ".join(names.values()) or NONE_TICKED
        return Asked(questions=(question,), says=says, confirm=f"Add {len(now)}")

    def tick(
        self,
        _given: Mapping[str, Answer],
        _key: str,
        value: str,
        _others: tuple[Ticked, ...],
    ) -> FormRequest[Ticked]:
        """Ticking a spell asks nothing."""
        return FormRequest(
            title=self.offered[value].label(),
            asks=lambda _: Asked(questions=()),
            build=lambda _: Ticked(value=value),
        )
