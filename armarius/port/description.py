"""What a character's sheet says of who they are, apart from their powers:
what the troupe has written of them, and their Secrets.

Pattern: Strategy, as every section of a sheet is (`port/views.py`): each
`Section` says what it reads and who is given it.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import replace
from itertools import zip_longest
from textwrap import shorten
from typing import Final

from ..calendarium import season_of
from ..catalog import (
    Catalog,
    CitedTable,
    EntryRef,
    House,
    MagicalTradition,
    OutOfPlay,
    VirtueOrFlaw,
)
from ..records import MOST_TRAIT, Reputation, Secret
from ..rules import (
    PERSONALITY_CITATION,
    HeldReputation,
    HeldTrait,
    RuleContext,
    goal_aim,
    goal_met,
    held_reputations,
    held_traits,
    is_of_the_order,
    next_reputation_xp,
    other_house,
    replaced_by,
)
from ..seats import SeenCharacter
from .creation import signed
from .sheet import Entry, Fact, Group, Section, SeenContext, Summary, with_text

NOTHING = "Nothing recorded yet."
NONE = "None recorded."
#: What the House they were created in is called.
ORIGIN: Final = "House of Origin"
#: What is said beside an entry of a source that is out of play.
OUT_OF_PLAY = "Out of play"
#: What an entry says when the saga holds an id the catalog has nothing for.
UNKNOWN = "Not in the catalog"
#: How many letters of its own words an untitled Secret is called by.
MOST_WORDS = 34


def why_out_of_play(out: OutOfPlay) -> str:
    why = "doesn't pass this version's checks" if out.problem else "is disabled"
    return f"Out of play: {out.title} {why}, so this has no effect."


def house_marked(house: House, catalog: Catalog) -> str:
    """The name of their House, and that it is out of play if it is."""
    out = catalog.set_aside(house.id)
    return f"{house.label()}  ·  {OUT_OF_PLAY}" if out else house.label()


def house_summary(house: House, catalog: Catalog) -> Summary:
    """What the sheet, Worksheet and House picker show of `house`."""
    out = catalog.set_aside(house.id)
    facts: list[Fact] = []
    if house.leader:
        facts.append(Fact(label=house.leader_title, value=house.leader))
    if house.domus_magna_in_full:
        facts.append(Fact(label="Domus Magna", value=house.domus_magna_in_full))
    details = Summary(
        title=f"House {house.label()}",
        subtitle="Hermetic House",
        facts=tuple(facts),
        note=why_out_of_play(out) if out else "",
    )
    return with_text(details, house)


OF_THEIR_OWN: Final = "A tradition of their own."


def tradition_marked(tradition: MagicalTradition, catalog: Catalog) -> str:
    """The name of their tradition, and that it is out of play if it is."""
    out = catalog.set_aside(tradition.id)
    return f"{tradition.label()}  ·  {OUT_OF_PLAY}" if out else tradition.label()


def tradition_summary(
    tradition: MagicalTradition, catalog: Catalog, *, in_full: bool = False
) -> Summary:
    """What the sheet, Worksheet and tradition picker show of `tradition`, or
    all there is to say of it."""
    out, required = catalog.set_aside(tradition.id), tradition.required

    def named(refs: Iterable[EntryRef]) -> str:
        return ", ".join(map(catalog.label, refs))

    also = (
        named(
            (
                *required.entries,
                *(flaw.entry for flaw in required.flaws),
                *required.abilities,
            )
        ),
        *(choice.name for choice in required.picks),
        *(
            f"{slot.name} ({slot.about})" if in_full and slot.about else slot.name
            for slot in required.slots
        ),
    )
    gives = (
        f"{catalog.label(gift.entry)} (or similar)"
        if in_full and gift.or_similar
        else catalog.label(gift.entry)
        for gift in tradition.house_gifts
    )
    facts = {
        "House Ex Miscellanea gives": ", ".join(gives),
        "Also required": ", ".join(filter(None, also)),
        "Suggested": named(tradition.suggested),
        "Founder": tradition.founder,
        "Founded": tradition.year_founded if in_full else "",
        "Culture": tradition.culture,
        "Favored Tribunals": tradition.favored_tribunals if in_full else "",
        "History": tradition.history if in_full else "",
    }
    details = Summary(
        title=tradition.label(),
        subtitle="Magical Tradition",
        facts=tuple(Fact(label=l, value=said) for l, said in facts.items() if said),
        note=why_out_of_play(out) if out else "",
    )
    return with_text(details, tradition)


def tradition_fact(context: SeenContext, *, empty: str = "") -> Fact:
    """The tradition they belong to: a listed one linked to its summary, or
    the name of one of their own."""
    character, catalog = context.character, context.catalog
    found = catalog.known(character.tradition_id or "")
    if not isinstance(found, MagicalTradition):
        name = character.tradition_name or character.tradition_id or empty
        return Fact(label="Tradition", value=name)
    return Fact(
        label="Tradition",
        value=tradition_marked(found, catalog),
        citation=found.citation,
        details=tradition_summary(found, catalog),
    )


def tradition_line(context: SeenContext) -> tuple[Entry, ...]:
    """The one tradition they belong to, if they do."""
    fact, character = tradition_fact(context), context.character
    unlisted = "Not in the catalog." if character.tradition_id else OF_THEIR_OWN
    note = "" if fact.details else unlisted
    return tuple(replace(each, note=note) for each in _told((fact,)) if fact.value)


def _told(facts: Iterable[Fact]) -> tuple[Entry, ...]:
    """Facts as entries, each known by its label; one nobody has recorded has
    an empty value."""
    return tuple(
        Entry(
            key=f.label,
            cells=(f.label, f.value),
            citation=f.citation,
            details=f.details,
        )
        for f in facts
    )


def house_fact(catalog: Catalog, house_id: str | None, *, empty: str = "") -> Fact:
    """The House fact for the sheet and Creation Worksheet, linking known
    Houses to their Inspector summary and showing unknown ids as plain text."""
    found = catalog.known(house_id or "")
    house = found if isinstance(found, House) else None
    return Fact(
        label="House",
        value=house_marked(house, catalog) if house is not None else house_id or empty,
        citation=house.text_citation if house is not None else None,
        details=house_summary(house, catalog) if house is not None else None,
    )


def origin_fact(context: SeenContext, *, empty: str = "") -> Fact | None:
    """The House whose rules they were created by, for someone that what they
    hold puts in another, as Guest of House Criamon does (DE p. 84)."""
    other = other_house(context.rules)
    if other is None or other.house != context.character.house:
        return None
    return replace(house_fact(context.catalog, other.origin, empty=empty), label=ORIGIN)


def hermetic_background(context: SeenContext) -> tuple[Entry, ...]:
    character = context.character
    found = context.catalog.known(character.house or "")
    house = found if isinstance(found, House) else None
    age = character.apprenticed_at
    facts: list[Fact] = [house_fact(context.catalog, character.house)]
    if house is not None and house.leader:
        facts.append(Fact(label=house.leader_title, value=house.leader))
    if house is not None and house.domus_magna:
        facts.append(Fact(label="Domus Magna", value=house.domus_magna))
    # After what is said of the House they are of, so none of it reads as this
    # one's. In the sheet's three columns, that is right under House.
    origin = origin_fact(context)
    if origin and origin.value:
        facts.append(origin)
    facts.append(
        Fact(label="Age of Apprenticeship", value="" if age is None else str(age))
    )
    entries = _told(facts)
    if character.type == "magus":
        sigil = Entry(
            key="Wizard's Sigil",
            cells=("Wizard's Sigil", character.wizard_sigil),
            group="Wizard's Sigil",
        )
        return (*entries, sigil)
    return entries


def _given(catalog: Catalog, ref: EntryRef) -> tuple[str, str]:
    """That a held entry gives a thing, and that it goes with that entry."""
    entry = catalog.known(ref.id)
    page = f" ({catalog.cite(entry.citation)})" if entry else ""
    kind = entry.kind.capitalize() if isinstance(entry, VirtueOrFlaw) else "entry"
    return (
        f"Given by: {catalog.label(ref)}{page}",
        f", so it can't be edited or deleted here. It goes if that {kind} does.",
    )


def _of_a_trait(context: SeenContext, trait: HeldTrait) -> str:
    """What to know of a Personality Trait: what it does, or else what gives it
    and, for whoever may change it, what of it is theirs to change."""
    if trait.given_by is None:
        return (
            "Added to a stress die to see whether it decides what they do "
            f"({PERSONALITY_CITATION.printed})."
        )
    giver, fixed = _given(context.catalog, trait.given_by)
    if context.standing == "anyone":
        return f"{giver}."
    if trait.kept is not None:
        return (
            f"{giver}. It is also recorded at {signed(trait.kept.score)}: Edit and "
            "Delete change only that."
        )
    if not trait.or_more or abs(trait.score) >= MOST_TRAIT:
        return giver + fixed
    way, change = ("higher", "raise") if trait.score > 0 else ("lower", "lower")
    a = "an" if trait.name[0].casefold() in "aeiou" else "a"
    return (
        f"{giver}{fixed} It may be {way}: add {a} {trait.name} of your own to "
        f"{change} it."
    )


def personality_traits(context: SeenContext) -> tuple[Entry, ...]:
    return tuple(
        Entry(
            key=trait.name,
            cells=(trait.name, signed(trait.score)),
            score=trait.score,
            details=Summary(
                title=trait.name,
                subtitle="Personality Trait",
                facts=(Fact(label="Score", value=signed(trait.score)),),
                note=_of_a_trait(context, trait),
            ),
        )
        for trait in held_traits(context.rules)
    )


def keyed_reputations(
    context: RuleContext,
) -> dict[str, tuple[HeldReputation, Reputation | None]]:
    """Each of their Reputations by its entry's key: those kept, as saved, then
    those their Virtues and Flaws give, which aren't."""
    keyed: dict[str, tuple[HeldReputation, Reputation | None]] = {}
    kept = context.character.reputations
    for held, saved in zip_longest(held_reputations(context), kept):
        key = f"{held.type} {held.content}"
        if held.given_by is not None:
            # No type starts with "#", so one given never takes a kept one's key.
            key = f"#{held.given_copy or held.given_by.id} {key}"
        while key in keyed:
            key += "#"
        keyed[key] = (held, saved)
    return keyed


def reputation_name(held: HeldReputation) -> str:
    return f"{held.content} (bad)" if held.bad else held.content


def type_name(table: CitedTable | None, id: str) -> str:
    """A type of Reputation in a word, such as "Local"."""
    return table.name.removesuffix(" Reputation") if table else id


def told_apart(held: HeldReputation, bad: Iterable[HeldReputation]) -> str:
    """One of the `bad` Reputations by its name, with its type if another of
    them has the same name in any case."""
    name, _ = held.key
    alike = sum(each.key[0] == name for each in bad)
    return (
        f"{held.content} ({type_name(held.table, held.type)})"
        if alike > 1
        else held.content
    )


def reputations(context: SeenContext) -> tuple[Entry, ...]:
    """Those kept, with the experience in them, then those their Virtues and
    Flaws give, which no experience buys."""
    rules = context.rules
    return tuple(
        Entry(
            key=key,
            cells=(
                reputation_name(held),
                signed(held.line.amount),
                f"{saved.xp}/{next_reputation_xp(saved)}" if saved else "",
            ),
            score=held.line.amount,
            details=_known_for(rules, held, saved),
        )
        for key, (held, saved) in keyed_reputations(rules).items()
    )


def _known_for(
    context: RuleContext, held: HeldReputation, saved: Reputation | None
) -> Summary:
    old = replaced_by(context, saved) if saved else None
    bad = {e.key: e for e in held_reputations(context) if e.bad}
    facts = (
        ("Score", signed(held.line.amount)),
        ("Reaches", saved.reach if saved else ""),
        ("Good or bad", "bad" if held.bad else "good"),
        ("Replaces", told_apart(old, bad.values()) if old else ""),
    )
    note = "".join(_given(context.catalog, held.given_by)) if held.given_by else ""
    return Summary(
        title=held.content,
        subtitle=held.table.name if held.table else held.type,
        facts=tuple(Fact(label=label, value=value) for label, value in facts if value),
        note=note,
    )


def goals(context: SeenContext) -> tuple[Entry, ...]:
    rules = context.rules
    entries: list[Entry] = []
    for goal in context.character.goals:
        aim = goal_aim(rules, goal)
        met = "✔ Met" if goal_met(rules, goal) else ""
        readers = "The troupe" if goal.shared else "Private"
        facts = (Fact(label="Aim", value=aim), Fact(label="Read by", value=readers))
        entries.append(
            Entry(
                key=goal.id,
                cells=(met, goal.words, aim, readers),
                alone=goal.words,
                details=Summary(
                    title=goal.words,
                    subtitle="Goal  ·  Met" if met else "Goal",
                    facts=tuple(fact for fact in facts if fact.value),
                ),
            )
        )
    return tuple(entries)


def notes(context: SeenContext) -> tuple[Entry, ...]:
    words = context.character.private_notes
    return (Entry(key="notes", cells=(words,)),) if words.strip() else ()


def _measured(value: float | None) -> str:
    return "" if value is None else f"{value + 0:g}"


def biographical_detail(context: SeenContext) -> tuple[Entry, ...]:
    """The short facts, then what is written at length, each of those in a
    group of its own if there is any."""
    who = context.character
    born = who.year_of_birth
    at_length = {"Appearance": who.appearance, "Biography": who.biography}
    return (
        *_told(
            Fact(label=label, value=value)
            for label, value in (
                ("Player", who.player_name),
                ("Birth Name", who.birth_name),
                ("Year Born", "" if born is None else str(born)),
                ("Race/Nationality", who.race_nationality),
                ("Place of Origin", who.place_of_origin),
                ("Religion", who.religion),
                ("Title/Profession", who.title_profession),
                ("Height", _measured(who.height)),
                ("Weight", _measured(who.weight)),
                ("Hair", who.hair),
                ("Eyes", who.eyes),
                ("Handedness", who.handedness.capitalize()),
            )
        ),
        *(
            Entry(key=title, cells=(title, words), group=title)
            for title, words in at_length.items()
            if words.strip()
        ),
    )


def _state(secret: Secret) -> str:
    if secret.revealed is None:
        return "Not revealed"
    return f"Revealed {season_of(secret.revealed)}"


def secret_name(secret: Secret) -> str:
    """Its title, or for an untitled one its first words."""
    first = shorten(secret.text, MOST_WORDS, placeholder="…")
    return secret.title.strip() or first or "(untitled)"


def _listed(held: Iterable[Secret]) -> tuple[Entry, ...]:
    return tuple(
        Entry(
            key=secret.id,
            cells=(secret_name(secret), _state(secret)),
            details=Summary(
                title=secret_name(secret),
                subtitle=_state(secret),
                description=secret.text,
            ),
        )
        for secret in held
    )


def _revealed(seen_character: SeenCharacter) -> tuple[Secret, ...]:
    return tuple(s for s in seen_character.character.secrets if s.revealed is not None)


def secrets(context: SeenContext) -> tuple[Entry, ...]:
    return _listed(context.character.secrets)


def known_secrets(context: SeenContext) -> tuple[Entry, ...]:
    return _listed(_revealed(context.seen))


def _runs_them(context: SeenContext) -> bool:
    return context.standing == "storyguide"


def _knows_some(context: SeenContext) -> bool:
    """With none revealed, a player isn't told that there might be any."""
    return bool(_revealed(context.seen)) and context.standing != "storyguide"


DESCRIPTION: dict[str, Section] = {
    "goals": Section(
        title="Goals",
        columns=("Met", "Goal", "Aim", "Read by"),
        reads=("goals",),
        entries=goals,
        empty=NONE,
        # Whoever neither plays nor runs them is shown no empty list, which would
        # raise the question of what it leaves out.
        given=lambda context: (
            context.standing != "anyone" or bool(context.character.goals)
        ),
    ),
    "hermetic_background": Section(
        title="Hermetic Background",
        columns=("Fact", "Value"),
        reads=(
            "type",
            "house",
            "apprenticed_at",
            "virtues_and_flaws",
            "sigil_holder_id",
            "wizard_sigil",
        ),
        entries=hermetic_background,
        groups=lambda context: (
            (Group(key="Wizard's Sigil", title="Wizard's Sigil"),)
            if context.character.type == "magus"
            else ()
        ),
        given=lambda context: is_of_the_order(context.rules),
    ),
    "personality_traits": Section(
        title="Personality Traits",
        columns=("Personality Trait", "Score"),
        reads=("personality_traits", "virtues_and_flaws"),
        entries=personality_traits,
        empty=NONE,
    ),
    "reputations": Section(
        title="Reputations",
        columns=("Reputation", "Score", "Experience"),
        reads=("reputations", "virtues_and_flaws"),
        entries=reputations,
        empty=NONE,
    ),
    "notes": Section(
        title="Notes",
        columns=("Notes",),
        reads=("private_notes",),
        entries=notes,
        empty=NOTHING,
    ),
    "biographical_detail": Section(
        title="Biographical Detail",
        columns=("Fact", "Value"),
        reads=(
            "player_name",
            "birth_name",
            "year_of_birth",
            "race_nationality",
            "place_of_origin",
            "religion",
            "title_profession",
            "height",
            "weight",
            "hair",
            "eyes",
            "handedness",
            "appearance",
            "biography",
        ),
        entries=biographical_detail,
        groups=lambda _: (
            Group(key="Appearance", title="Appearance", empty=NOTHING),
            Group(key="Biography", title="Biography", empty=NOTHING),
        ),
    ),
}

#: One set of Secrets under two names: all of them for whoever runs the
#: character, and what has been revealed for everyone else.
SECRETS: dict[str, Section] = {
    "secrets": Section(
        title="Secrets",
        columns=("Secret", "Revealed"),
        reads=("secrets",),
        entries=secrets,
        empty="No secrets yet: add what only you should know, one secret at a time.",
        given=_runs_them,
    ),
    "known_secrets": Section(
        title="Known",
        columns=("Secret", "Revealed"),
        reads=("secrets",),
        entries=known_secrets,
        given=_knows_some,
    ),
}
