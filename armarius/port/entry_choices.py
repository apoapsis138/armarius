"""What a Virtue or Flaw asks of whoever takes it, as a form's questions: what
fills each of its blanks, and each choice of what it gives for free. A House
and a kind of Mythic Companion ask the last of these too.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from functools import lru_cache
from typing import Final

from ..catalog import (
    NAME_BLANK,
    REALM_BLANK,
    Ability,
    Blank,
    Catalog,
    Closes,
    EntryRef,
    Grants,
    Held,
    OpenSlot,
    PickOne,
    RequiredFlaw,
    VirtueOrFlaw,
    VirtueSize,
)
from ..catalog import (
    Choice as GiftChoice,
)
from ..records import (
    MAX_CHOICE_LENGTH,
    SUPERNATURAL_REALMS,
    AbilityKey,
    Chosen,
    SupernaturalRealm,
    TakenEntry,
    ordered,
    realm_named,
)
from ..rules import (
    Pick,
    RuleContext,
    advice_on,
    covered,
    fits_slot,
    joined,
    limit_reached,
)
from .creation import WHICH, number, text
from .forms import Answer, Asked, Choice, FormRequest, Question, Ticked
from .sheet import Entry, Fact, SectionView, Summary, with_text

#: What a list of each kind of thing to choose is headed.
LISTS: Final[Mapping[str, str]] = {
    "Virtue": "Virtues",
    "Flaw": "Flaws",
    "Social Status": "Social Statuses",
}

#: The value of picking no character from a list of them.
NOBODY: Final = "nobody"
#: The value of a pick nobody has answered, which no record has for an id.
UNSAID: Final = "(unsaid)"

#: The longest name of a choice that fits an empty blank.
_NAME_FITS: Final = 40

#: What they hold already in answer to the choice with that key.
type GivenFor = Callable[[str], Sequence[TakenEntry]]


def given_by_copy(
    had: Iterable[TakenEntry], giver: TakenEntry | None
) -> tuple[TakenEntry, ...]:
    """What that copy gave them, of all they `had`."""
    if giver is None or not giver.copy_id:
        return ()
    return tuple(t for t in had if t.grant and t.grant.by_copy == giver.copy_id)


def _nothing(_key: str) -> Sequence[TakenEntry]:
    return ()


def unfilled(entry: VirtueOrFlaw) -> str:
    """Its name, each of its blanks said by the blank's own word."""
    return NAME_BLANK.sub(lambda blank: blank[1].title(), entry.name)


def standing_alone(catalog: Catalog, entry: VirtueOrFlaw) -> str:
    """As `unfilled`, with its tier where the name alone wouldn't say it."""
    return catalog.with_tier(entry, unfilled(entry))


#: A name's tiers in the order a list has them, the lesser first.
_LESSER_FIRST: Final = ordered(VirtueSize, ("free", "minor", "major"))


def by_name(entry: VirtueOrFlaw) -> tuple[str, int, str]:
    """Its place in a list by name, where the tiers of one name come together."""
    return unfilled(entry).casefold(), _LESSER_FIRST.index(entry.size), entry.id


def sort_of(entry: VirtueOrFlaw) -> str:
    """As the book heads it: "Minor Virtue, General"."""
    return f"{entry.size.capitalize()} {entry.kind.capitalize()}, {types_of(entry)}"


def types_of(entry: VirtueOrFlaw) -> str:
    said = [each.replace("_", " ").title() for each in entry.all_categories]
    return (" or " if entry.or_categories else ", ").join(said)


def listing(
    entries: Iterable[VirtueOrFlaw],
    title: str,
    catalog: Catalog,
) -> SectionView:
    """The `entries` by name, as a list to search and narrow."""
    return SectionView(
        key=title,
        title=title,
        columns=("Name", "Sort"),
        entries=tuple(
            listed_entry(entry, catalog) for entry in sorted(entries, key=by_name)
        ),
    )


def listed_entry(entry: VirtueOrFlaw, catalog: Catalog) -> Entry:
    """What a long list shows of `entry`, not yet taken."""
    return _entry_row(
        entry,
        standing_alone(catalog, entry),
        catalog.book_code(entry.citation),
        catalog.cite(entry.citation),
    )


# An open form asks for its long lists again at every answer, so each row is kept.
# The key holds what is read from the catalog, never the catalog: comparing two
# equal catalogs costs nearly as much as building the row.
@lru_cache(maxsize=8192)
def _entry_row(entry: VirtueOrFlaw, alone: str, book: str, source: str) -> Entry:
    name = unfilled(entry)
    size = entry.size.capitalize()
    return Entry(
        key=entry.id,
        cells=(name, sort_of(entry)),
        alone=alone,
        facets=(
            Fact(label="Tier", value=size),
            *(
                Fact(label="Category", value=each.replace("_", " ").title())
                for each in entry.all_categories
            ),
            Fact(label="Book", value=book),
        ),
        citation=entry.citation,
        details=with_text(
            Summary(
                title=name,
                facts=(
                    Fact(label="Name", value=name),
                    Fact(label="Category", value=types_of(entry)),
                    Fact(label="Tier", value=size),
                    Fact(label="Source", value=source),
                ),
            ),
            entry,
        ),
    )


def listed_ability(ability: Ability, catalog: Catalog) -> Entry:
    """What a long list shows of `ability`."""
    return _ability_row(
        ability, catalog.book_code(ability.citation), catalog.cite(ability.citation)
    )


@lru_cache(maxsize=1024)
def _ability_row(ability: Ability, book: str, source: str) -> Entry:
    name, sort = ability.unfilled(), f"{ability.type} Ability".title()
    return Entry(
        key=ability.id,
        cells=(name, sort),
        facets=(
            Fact(label="Type", value=sort),
            Fact(label="Book", value=book),
        ),
        citation=ability.citation,
        details=with_text(
            Summary(
                title=name,
                facts=(
                    Fact(label="Name", value=name),
                    Fact(label="Type", value=sort),
                    Fact(label="Source", value=source),
                ),
            ),
            ability,
        ),
    )


def bare(ability: Ability) -> str:
    """Its name without the blank: "Craft"."""
    return NAME_BLANK.sub("", ability.name).rstrip(": ")


#: The key of what says which kind of a ticked Ability is meant.
_KIND: Final = "kind"


def _tick_of(chosen: Chosen) -> Ticked:
    kind = ((_KIND, chosen.detail),) if chosen.detail else ()
    return Ticked(value=chosen.value, answers=kind)


def _ticked(blank: Blank, tick: Ticked) -> Chosen:
    detail = text(dict(tick.answers), _KIND).strip()
    return Chosen(blank=blank.name, value=tick.value, detail=detail)


def tick_ability(
    ability: Ability,
    others: tuple[Ticked, ...],
    *,
    key: str = _KIND,
    check: Callable[[str], str] | None = None,
) -> FormRequest[Ticked]:
    """Ask which kind of `ability` is meant for one with a `{blank}`, rejecting
    blanks, overlong values, and case-folded duplicates."""
    ticked = {
        AbilityKey(each.value, text(dict(each.answers), key).strip())
        for each in others
        if each.value == ability.id
    }

    def asks(given: Mapping[str, Answer]) -> Asked:
        if not ability.has_blank:
            return Asked(questions=())
        detail = text(given, key).strip()
        problem = ""
        if not detail:
            problem = f"Say which {ability.blank}."
        elif len(detail) > MAX_CHOICE_LENGTH:
            problem = "What is chosen is too long."
        elif check is not None and (bad := check(detail)):
            problem = bad
        elif AbilityKey(ability.id, detail) in ticked:
            problem = f"{ability.label(detail)} is ticked already."
        which = Question(key=key, label="Which one", kind="text", now="", example=WHICH)
        return Asked(questions=(which,), says=problem, problem=problem)

    def build(answers: Mapping[str, Answer]) -> Ticked:
        if not ability.has_blank:
            return Ticked(value=ability.id)
        detail = text(answers, key).strip()
        return Ticked(value=ability.id, answers=((key, detail),))

    return FormRequest(
        title=ability.unfilled(),
        asks=asks,
        build=build,
        confirm="Tick it",
    )


def _ticking(
    blank: Blank, ability: Ability, others: tuple[Ticked, ...]
) -> FormRequest[Ticked]:
    def check(detail: str) -> str:
        try:
            Chosen(blank=blank.name, value=ability.id, detail=detail)
        except ValueError as error:
            return str(error)
        return ""

    return tick_ability(ability, others, key=_KIND, check=check)


@dataclass(slots=True)
class Asking:
    """The questions a form asks of what is being taken, given its answers so
    far.

    Pattern: Builder. Each method asks what it must and answers with what the
    answers come to, or None while one is still missing.
    """

    context: RuleContext
    given: Mapping[str, Answer]
    questions: list[Question] = field(default_factory=list[Question])
    #: Sub-form builders for `several` questions, keyed by question key.
    ticks: dict[str, Callable[[str, tuple[Ticked, ...]], FormRequest[Ticked]]] = field(
        default_factory=dict[
            str, Callable[[str, tuple[Ticked, ...]], FormRequest[Ticked]]
        ]
    )
    #: The first thing wrong with the answers; empty while nothing is.
    problem: str = ""
    #: What to know of the answers as they are, and what they advise that no
    #: question of its own says.
    says: list[str] = field(default_factory=list[str])
    advice: list[str] = field(default_factory=list[str])
    #: Whether something is still to be picked.
    unmade: bool = False
    #: Pick questions still waiting for a valid choice.
    unanswered: list[Question] = field(default_factory=list[Question])
    #: All they held before what is being chosen again was set aside.
    had: Sequence[TakenEntry] = ()

    @property
    def _catalog(self) -> Catalog:
        return self.context.catalog

    def asked(self, refused: str = "") -> Asked:
        """All of it so far, and why the answers can't stand, if they can't:
        `refused`, or what is wrong with one."""
        problem = self.problem or refused
        return Asked(
            questions=tuple(self.questions),
            says=problem or "\n".join(self.says),
            problem=problem,
            advice="\n".join(self.advice),
        )

    def take_in(self, other: Asking) -> None:
        """Ask all that `other` does as well, beside what this asks."""
        self.questions += other.questions
        self.ticks |= other.ticks
        self.says += other.says
        self.advice += other.advice
        self.unmade |= other.unmade

    def entry(
        self, entry: VirtueOrFlaw, before: Held | None = None, under: str = ""
    ) -> EntryRef | None:
        """As `filled`, or None while a blank is empty."""
        ref, whole = self.filled(entry, before, under)
        return ref if whole else None

    def filled(
        self, entry: VirtueOrFlaw, before: Held | None = None, under: str = ""
    ) -> tuple[EntryRef, bool]:
        """What fills each blank of `entry`, starting from what `before` has in
        it, and whether all of them are filled. Every question's key starts
        with `under`. A blank for a House is asked with what that House gives,
        by `houses.origin_asked`."""
        ref, whole = EntryRef(id=entry.id), True
        #: Which question asks each blank with a list of answers.
        asked: dict[str, int] = {}
        for blank in entry.asks:
            if blank.kind == "house" or not entry.was_chosen(blank.if_chosen, ref):
                continue
            had = before.choices if before else ()
            was = tuple(chosen for chosen in had if chosen.blank == blank.name)
            key = f"{under}{blank.name}"
            if blank.several:
                made = self._several(blank, was, key)
            else:
                one = self._fill(entry, blank, was[0] if was else None, key)
                made = (one,) if one else ()
            whole = whole and bool(made or blank.may_be_short)
            ref = replace(ref, choices=(*ref.choices, *made))
            if made and blank.ids:
                asked[blank.name] = len(self.questions) - 1
        held = TakenEntry(id=ref.id, choices=ref.choices)
        for name, at in asked.items():
            self._advise(at, entry, held, name)
            if name == entry.realm_blank:
                self._advise(at, entry, held, REALM_BLANK)
        for blank in entry.asked_of(ref):
            if blank.several:
                advice = advice_on(self.context, entry, held, blank.name)
                self.advice += (f"☞ {words}" for words in advice)
        return ref, whole

    def _advise(
        self, at: int, entry: VirtueOrFlaw, held: TakenEntry, blank: str
    ) -> None:
        """Say under the question `at` what `entry` advises of its answer."""
        if advice := advice_on(self.context, entry, held, blank):
            question = self.questions[at]
            said = (question.note, *(f"☞ {words}" for words in advice))
            note = "\n".join(filter(None, said))
            self.questions[at] = replace(question, note=note)

    def realm(
        self,
        entry: VirtueOrFlaw,
        ref: EntryRef,
        was: TakenEntry | None,
        under: str,
        *,
        named: str = "",
        first: SupernaturalRealm | None = None,
    ) -> SupernaturalRealm | None:
        """Which realm `entry`, filled as `ref`, is of (DE p. 64), starting from
        the one it `was` of, then `first`. None if that isn't chosen apart from
        its blanks. `named` is the entry's name where it is given."""
        if not entry.asks_its_realm(ref):
            return None
        start = first or entry.first_realm(ref)
        if was and was.realm and entry.first_realm(was) == entry.first_realm(ref):
            start = was.realm
        picked = self.pick(
            f"{under}+{REALM_BLANK}",
            f"{named} associated with" if named else "Associated with",
            {each: each.capitalize() for each in SUPERNATURAL_REALMS},
            start,
        )
        realm = realm_named(picked)
        held = TakenEntry(id=ref.id, choices=ref.choices, realm=realm)
        self._advise(len(self.questions) - 1, entry, held, REALM_BLANK)
        return realm

    def all_given(
        self, grants: Sequence[Grants], before: GivenFor, under: str
    ) -> tuple[Pick, ...]:
        """What a House or a kind of Mythic Companion asks of all it `grants`,
        starting from what they hold of it."""
        choices = tuple(choice for each in grants for choice in each.choices)
        entries = tuple(ref for each in grants for ref in each.entries)
        picks = self.gifts(choices, before, under)
        return (*picks, *self._realms_of(entries, before(""), under))

    def only_entry(
        self, slot: OpenSlot, entry: VirtueOrFlaw, was: Held | None, under: str
    ) -> EntryRef | None:
        """Ask how `entry` fills `slot`, which takes nothing else. A lone blank
        goes by the slot's own name, and says what it must be about."""
        at = len(self.questions)
        ref = self.entry(entry, was, under)
        # A blank for a House asks nothing here.
        if len(entry.asks) == 1 and len(self.questions) > at:
            about = f"{slot.about[:1].upper()}{slot.about[1:]}." if slot.about else ""
            asked = self.questions[at]
            note = "\n".join(filter(None, (about, asked.note)))
            self.questions[at] = replace(asked, label=slot.name, note=note)
        return ref

    def one_or_similar(
        self,
        key: str,
        name: str,
        own: EntryRef,
        others: Iterable[VirtueOrFlaw],
        was: TakenEntry | None,
        note: str,
    ) -> EntryRef | None:
        """Ask whether `own` comes, or one of the `others` in its place,
        starting from the one that `was` there. None while a blank of the one
        picked is empty."""
        similar = {each.id: each for each in others}
        listed = self._offered(similar.values(), own)
        start = was.id if was and was.id in similar else own.id
        picked = self._from_list(key, name, name, listed, start, note)
        if picked not in similar:
            return own if picked else None
        same = was if was and was.id == picked else None
        return self.entry(similar[picked], same, f"{key}:{picked}:")

    def outright(
        self,
        entry: VirtueOrFlaw,
        ref: EntryRef,
        realm: SupernaturalRealm | None,
        was: TakenEntry | None,
        under: str,
    ) -> tuple[Pick, ...]:
        """Which realm each thing `entry` gives outright is of, starting from
        the giver's own: `realm`, or the one it is always of."""
        by_copy = given_by_copy(self.had, was)
        before = [t for t in by_copy if t.grant and not t.grant.choice]
        first = realm or entry.realm_of(ref)
        return self._realms_of(entry.grants.entries, before, under, first)

    def _realms_of(
        self,
        gifts: Sequence[EntryRef],
        held: Iterable[TakenEntry],
        under: str,
        first: SupernaturalRealm | None = None,
    ) -> tuple[Pick, ...]:
        """Which realm each of `gifts` is of, starting from the one it is `held`
        with, then from `first`."""
        gave = {self._catalog.ref_of(taken): taken for taken in held}
        # A held copy whose choices differ from the catalog's is known by its id.
        other = {ref.id: t for ref, t in gave.items() if ref not in gifts}
        made: list[Pick] = []
        for nth, gift in enumerate(gifts):
            known = self._catalog.get(gift.id)
            if not isinstance(known, VirtueOrFlaw):
                continue
            before = gave.get(gift) or other.get(gift.id)
            here = f"{under}+{gift.id}"
            name = self._catalog.filled(known, gift, known.name)
            name = self._catalog.with_tier(known, name)
            if any(each.id == gift.id for each in gifts[:nth]):
                here, name = f"{here}:{nth}", self._catalog.label(gift)
            if of := self.realm(known, gift, before, here, named=name, first=first):
                made.append(Pick(choice="", entry=gift, realm=of))
        return tuple(made)

    def _picked_for(
        self, choice: str, ref: EntryRef, was: TakenEntry | None, under: str
    ) -> Pick:
        """`ref` as the answer to `choice`, with its realm and that of what it
        gives, starting from the copy they had, if that `was` the same."""
        entry, realm = self._catalog.get(ref.id), None
        gives: tuple[Pick, ...] = ()
        if isinstance(entry, VirtueOrFlaw):
            same = was if was and was.id == ref.id else None
            named = standing_alone(self._catalog, entry)
            realm = self.realm(entry, ref, same, under, named=named)
            gives = self.outright(entry, ref, realm, same, under)
        # One that says no realm leaves what they are given again with its own.
        return Pick(choice=choice, entry=ref, realm=realm, gives=gives)

    def _fill(
        self, entry: VirtueOrFlaw, blank: Blank, was: Chosen | None, key: str
    ) -> Chosen | None:
        label, value = blank.name.capitalize(), was.value if was else blank.starts
        if blank.kind == "words":
            said = self.words(key, label, value, f"Say which {blank.name}.")
            return self._chosen(blank, said)
        abilities = self._abilities(blank) if blank.kind == "ability" else {}
        named = {id: each.unfilled() for id, each in abilities.items()}
        named = named or {id: blank.shown(id) for id in blank.ids}
        if len(entry.asks) == 1:
            # Only the answers there is still room for.
            named = {
                id: name
                for id, name in named.items()
                if not limit_reached(
                    self.context,
                    EntryRef(
                        id=entry.id, choices=(Chosen(blank=blank.name, value=id),)
                    ),
                )
            }
        picked = self.pick(key, label, named, value)
        if note := self._covers(entry, blank, picked):
            self.questions[-1] = replace(self.questions[-1], note=note)
        ability = abilities.get(picked)
        if ability is None or not ability.has_blank:
            return self._chosen(blank, picked)
        # An answer about one Ability is never taken for another's.
        detail = self.words(
            f"{key}:{picked}",
            "Which one",
            was.detail if was and was.value == picked else "",
            f"Say which {ability.blank}.",
            example=WHICH,
        )
        return self._chosen(blank, picked, detail) if detail else None

    def _covers(self, entry: VirtueOrFlaw, blank: Blank, picked: str) -> str:
        """Which Abilities that answer alone closes to them, if it does any."""
        closing = [
            fact
            for fact in entry.facts_of(Closes)
            if fact.if_chosen and fact.if_chosen.key == (blank.name, picked)
        ]
        names = [bare(each) for f in closing for each in covered(self.context, f)]
        if not names:
            return ""
        apart = {fact.apart_from: None for fact in closing if fact.apart_from}
        steps = [stage.name for id in apart if (stage := self._catalog.get(id))]
        but = f", but not what {joined(steps)} teaches" if steps else ""
        return f"It covers {joined(sorted(set(names)))}{but}."

    def _several(
        self, blank: Blank, was: Sequence[Chosen], key: str
    ) -> tuple[Chosen, ...]:
        """Ask for one or more different Abilities, ticked in a list."""
        abilities = self._abilities(blank)
        answer = self.given.get(key, tuple(map(_tick_of, was)))
        ticks = answer if isinstance(answer, tuple) else ()
        ticks = tuple(each for each in ticks if each.value in abilities)
        made = tuple(_ticked(blank, each) for each in ticks)
        self.ticks[key] = lambda value, others: _ticking(
            blank, abilities[value], others
        )
        self.questions.append(
            Question(
                key=key,
                label=blank.name.capitalize(),
                kind="several",
                now=ticks,
                listing=SectionView(
                    key="Abilities",
                    title="Abilities",
                    columns=("Name", "Sort"),
                    entries=tuple(
                        listed_ability(each, self._catalog)
                        for each in abilities.values()
                    ),
                ),
                again=frozenset(
                    each.value for each in ticks if abilities[each.value].has_blank
                ),
                opens="Choose the Abilities",
                example="(choose the Abilities...)",
                ticked=", ".join(
                    sorted(abilities[c.value].label(c.detail) for c in made)
                ),
                may_be_empty=bool(blank.or_none),
            )
        )
        if not made and blank.or_none:
            self.says.append(blank.or_none)
        elif not made and not blank.count:
            self.wrong(f"Choose the {blank.name}.")
        return made

    def _abilities(self, blank: Blank) -> dict[str, Ability]:
        found = (
            each
            for each in self._catalog.entries.values()
            if isinstance(each, Ability) and blank.takes(each)
        )
        return {each.id: each for each in sorted(found, key=lambda each: each.name)}

    def _chosen(self, blank: Blank, value: str, detail: str = "") -> Chosen | None:
        if not value:
            return None
        try:
            return Chosen(blank=blank.name, value=value, detail=detail)
        except ValueError as error:
            self.wrong(str(error))
            return None

    def gifts(
        self,
        choices: Iterable[GiftChoice],
        before: GivenFor = _nothing,
        under: str = "",
    ) -> tuple[Pick, ...]:
        """What answers each of `choices`, starting from what they hold."""
        made: list[Pick] = []
        for choice in choices:
            held = tuple(map(self._catalog.as_chosen, before(choice.key)))
            # No blank has a "+" in its name, so neither's key can be the other's.
            key = f"{under}+{choice.key}"
            made += self._gift(choice, held, key)
        return tuple(made)

    def _gift(
        self, choice: GiftChoice, held: Sequence[TakenEntry], key: str
    ) -> Iterator[Pick]:
        had = held[0] if held else None
        if isinstance(choice, PickOne):
            named = {self._catalog.label(ref): ref for ref in choice.options}
            now = self._catalog.label(had) if had else ""
            picked = self.pick(key, choice.name, {name: name for name in named}, now)
            if picked:
                under = f"{key}:{picked}:"
                yield self._picked_for(choice.key, named[picked], had, under)
            return
        if isinstance(choice, RequiredFlaw) and not choice.substitute:
            # It comes by itself, and only its realm is ever asked.
            yield self._picked_for(choice.key, choice.entry, had, f"{key}:")
            return
        fitting = self._fitting(choice)
        own = choice.entry if isinstance(choice, RequiredFlaw) else None
        if own is not None and had and had.id == own.id and had.choices:
            # The answer they gave stands before the one the book prints.
            own = replace(own, choices=had.choices)
        if not fitting and own is None:
            return  # The books in play have none, so it is left to be done.
        most = choice.or_minors if isinstance(choice, OpenSlot) else 0
        note = choice.about if isinstance(choice, OpenSlot) else ""
        for nth in range(max(1, most)):
            was = held[nth] if nth < len(held) else None
            start = was.id if was else own.id if own else ""
            here = f"{key}:{nth}"
            picked = self._from_list(
                here,
                f"{choice.name} {nth + 1}" if nth else choice.name,
                choice.name,
                self._offered(
                    (e for e in fitting.values() if not nth or e.size == "minor"), own
                ),
                start,
                note if not nth else "",
            )
            if own is not None and picked == own.id:
                under = f"{here}:{picked}:"
                yield self._picked_for(choice.key, own, was, under)
                return
            if picked not in fitting:
                return
            entry = fitting[picked]
            same = was if was and was.id == picked else None
            under = f"{here}:{picked}:"
            if ref := self.entry(entry, same, under):
                if not fits_slot(choice, entry, ref):
                    self.wrong(f"{self._catalog.label(ref)} can't be that.")
                yield self._picked_for(choice.key, ref, same, under)
            if entry.size != "minor":
                return

    def _offered(
        self, entries: Iterable[VirtueOrFlaw], own: EntryRef | None
    ) -> SectionView:
        """The list of `entries`, after the one that comes by itself, if one
        does, as it comes."""
        listed = listing(entries, "Virtues and Flaws", self._catalog)
        if own is None:
            return listed
        known = self._catalog.get(own.id)
        alone = self._catalog.label(own)
        name = self._catalog.label(own, tiered=False)
        first = Entry(key=own.id, cells=(name,), alone=alone)
        if isinstance(known, VirtueOrFlaw):
            entry = listed_entry(known, self._catalog)
            first = replace(entry, cells=(name, *entry.cells[1:]), alone=alone)
        others = (each for each in listed.entries if each.key != own.id)
        return replace(listed, entries=(first, *others))

    def _fitting(self, choice: OpenSlot | RequiredFlaw) -> dict[str, VirtueOrFlaw]:
        """Each entry that may answer it, but one with a choice of its own,
        which nothing could answer."""
        return {
            each.id: each
            for each in sorted(
                (
                    e
                    for e in self._catalog.entries.values()
                    if isinstance(e, VirtueOrFlaw)
                ),
                key=by_name,
            )
            if fits_slot(choice, each) and not each.grants.choices
        }

    def pick(
        self,
        key: str,
        label: str,
        named: Mapping[str, str],
        now: str = "",
        note: str = "",
        unmade: str = "",
    ) -> str:
        """Ask for one of `named`, by the value of each: the one picked, or
        empty while none is, when `unmade` is said in its place."""
        question = Question(
            key=key,
            label=label,
            kind="pick",
            now=now if now in named else "",
            choices=tuple(Choice(value=v, label=name) for v, name in named.items()),
            note=note,
            example=unmade,
        )
        return self.picked(question)

    def one_of(
        self,
        key: str,
        label: str,
        entries: Iterable[VirtueOrFlaw],
        what: str,
        now: str = "",
    ) -> str:
        """Ask for one of `entries`, a long list, each of them a `what`: the id
        of the one picked, starting from `now`, or empty while none is."""
        return self._from_list(
            key, label, what, listing(entries, LISTS[what], self._catalog), now
        )

    def _from_list(
        self,
        key: str,
        label: str,
        what: str,
        listed: SectionView,
        now: str = "",
        note: str = "",
    ) -> str:
        """Ask for the `what` among those `listed`, in a box of their own."""
        question = Question(
            key=key,
            label=label,
            kind="pick",
            now=now if any(now == each.key for each in listed.entries) else "",
            listing=listed,
            opens=f"Choose the {what}",
            example=f"(choose the {what}...)"
            if len(what) <= _NAME_FITS
            else "(choose one...)",
            note=note,
        )
        return self.picked(question)

    def picked(self, question: Question) -> str:
        """Ask `question`, a pick: the one picked, or empty while none is."""
        self.questions.append(question)
        picked = text(self.given, question.key, str(question.now))
        if picked in question.values:
            return picked
        self.unmade = True
        self.unanswered.append(question)
        return ""

    def yes(
        self,
        key: str,
        label: str,
        note: str = "",
        now: bool = False,
        fixed: str = "",
    ) -> bool:
        """Ask a yes or no, which is `now` until it is answered, or for good if
        `fixed` says why it can't be changed."""
        question = Question(
            key=key, label=label, kind="yes_no", now=now, note=note, fixed=fixed
        )
        self.questions.append(question)
        answer = now if fixed else self.given.get(key, now)
        return answer if isinstance(answer, bool) else now

    def number(self, key: str, label: str, now: int, note: str = "") -> int:
        """Ask for a whole number."""
        self.questions.append(
            Question(key=key, label=label, kind="number", now=now, note=note)
        )
        return number(self.given, key, now)

    def words(
        self,
        key: str,
        label: str,
        now: str,
        unsaid: str = "",
        example: str = "",
        note: str = "",
    ) -> str:
        """Ask for words; `unsaid` is what is wrong while there are none, if
        anything is."""
        question = Question(
            key=key, label=label, kind="text", now=now, example=example, note=note
        )
        self.questions.append(question)
        said = text(self.given, key, now).strip()
        if not said:
            self.wrong(unsaid)
        return said

    def long_words(self, key: str, label: str, now: str, note: str = "") -> str:
        """Ask for words of any length, on as many lines as they take."""
        self.questions.append(
            Question(key=key, label=label, kind="long_text", now=now, note=note)
        )
        said = text(self.given, key, now)
        return now if said == now else said.rstrip()

    def wrong(self, words: str) -> None:
        self.problem = self.problem or words


def asks_through(
    context: RuleContext, ask: Callable[[Asking], object]
) -> Callable[[Mapping[str, Answer]], Asked]:
    """A form's `asks` from `ask`, which puts the questions. What `ask` gives back
    is left to the form's `build`."""

    def asks(given: Mapping[str, Answer]) -> Asked:
        asking = Asking(context, given)
        ask(asking)
        return asking.asked()

    return asks


def tick_from(
    asking: Asking, key: str, value: str, others: tuple[Ticked, ...]
) -> FormRequest[Ticked]:
    """Sub-form for ticking `value` in `key`, collected by `asking`."""
    if key not in asking.ticks:
        raise ValueError(f"{key} has nothing to tick.")
    return asking.ticks[key](value, others)
