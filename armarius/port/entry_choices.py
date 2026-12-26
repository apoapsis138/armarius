"""What a Virtue or Flaw asks of whoever takes it, as a form's questions: what
fills each of its blanks, and each choice of what it gives for free. A House
and a kind of Mythic Companion ask the last of these too.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Final

from ..catalog import (
    BOOK_CODES,
    NAME_BLANK,
    Ability,
    Blank,
    Catalog,
    EntryRef,
    Held,
    OpenSlot,
    PickOne,
    RequiredFlaw,
    VirtueOrFlaw,
)
from ..catalog import (
    Choice as GiftChoice,
)
from ..records import Chosen, TakenEntry
from ..rules import Pick, RuleContext, fits_slot, limit_reached
from .creation import WHICH, number, text
from .forms import Answer, Choice, Question
from .sheet import Entry, Fact, SectionView, Summary, with_text

#: What a list of each kind of thing to choose is headed.
LISTS: Final[Mapping[str, str]] = {
    "Virtue": "Virtues",
    "Flaw": "Flaws",
    "Social Status": "Social Statuses",
}

#: What they hold already in answer to the choice with that key.
type GivenFor = Callable[[str], Sequence[TakenEntry]]


def _nothing(_key: str) -> Sequence[TakenEntry]:
    return ()


def unfilled(entry: VirtueOrFlaw) -> str:
    """Its name, each of its blanks said by the blank's own word."""
    return NAME_BLANK.sub(lambda blank: blank[1].title(), entry.name)


def sort_of(entry: VirtueOrFlaw) -> str:
    """As the book heads it: "Minor Virtue, General"."""
    return f"{entry.size.capitalize()} {entry.kind.capitalize()}, {types_of(entry)}"


def types_of(entry: VirtueOrFlaw) -> str:
    said = [each.replace("_", " ").title() for each in entry.all_categories]
    return (" or " if entry.or_categories else ", ").join(said)


def listing(entries: Iterable[VirtueOrFlaw], title: str) -> SectionView:
    """The `entries` by name, as a list to search and narrow."""
    return SectionView(
        key=title,
        title=title,
        columns=("Name", "Sort"),
        entries=tuple(map(listed_entry, sorted(entries, key=unfilled))),
    )


def listed_entry(entry: VirtueOrFlaw) -> Entry:
    """What a long list shows of `entry`, not yet taken."""
    name, book = unfilled(entry), entry.citation.book
    source = BOOK_CODES.get(book, book)
    size = entry.size.capitalize()
    return Entry(
        key=entry.id,
        cells=(name, sort_of(entry)),
        facets=(
            Fact(label="Tier", value=size),
            *(
                Fact(label="Category", value=each.replace("_", " ").title())
                for each in entry.all_categories
            ),
            Fact(label="Book", value=source),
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
    #: The first thing wrong with the answers; empty while nothing is.
    problem: str = ""
    #: Whether something is still to be picked.
    unmade: bool = False

    @property
    def _catalog(self) -> Catalog:
        return self.context.catalog

    def entry(
        self, entry: VirtueOrFlaw, before: Held | None = None, under: str = ""
    ) -> EntryRef | None:
        """What fills each blank of `entry`, starting from what `before` has in
        it. Every question's key starts with `under`."""
        filled: list[Chosen] = []
        for blank in entry.asks:
            was = entry.answer(before, blank.name) if before else None
            if made := self._fill(entry, blank, was, f"{under}{blank.name}"):
                filled.append(made)
        if len(filled) < len(entry.asks):
            return None
        return EntryRef(id=entry.id, choices=tuple(filled))

    def _fill(
        self, entry: VirtueOrFlaw, blank: Blank, was: Chosen | None, key: str
    ) -> Chosen | None:
        label, value = blank.name.capitalize(), was.value if was else ""
        if blank.kind == "words":
            said = self.words(key, label, value, f"Say which {blank.name}.")
            return self._chosen(blank, said)
        abilities = self._abilities(blank) if blank.kind == "ability" else {}
        named = {id: each.label(f"({each.blank})") for id, each in abilities.items()}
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

    def _abilities(self, blank: Blank) -> dict[str, Ability]:
        found = (
            each
            for each in self._catalog.entries.values()
            if isinstance(each, Ability)
            and (not blank.types or each.type in blank.types)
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
            for ref in self._gift(choice, held, key):
                same = next((t for t in held if self._catalog.ref_of(t) == ref), None)
                realm = same.realm if same else None
                made.append(Pick(choice=choice.key, entry=ref, realm=realm))
        return tuple(made)

    def _gift(
        self, choice: GiftChoice, held: Sequence[TakenEntry], key: str
    ) -> Iterator[EntryRef]:
        if isinstance(choice, PickOne):
            named = {self._catalog.label(ref): ref for ref in choice.options}
            now = self._catalog.label(held[0]) if held else ""
            picked = self.pick(key, choice.name, {name: name for name in named}, now)
            if picked:
                yield named[picked]
            return
        if isinstance(choice, RequiredFlaw) and not choice.substitute:
            return  # It comes by itself.
        fitting = self._fitting(choice)
        own = choice.entry if isinstance(choice, RequiredFlaw) else None
        if own is not None and held and held[0].id == own.id and held[0].choices:
            # The answer they gave stands before the one the book prints.
            own = replace(own, choices=held[0].choices)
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
                yield own
                return
            if picked not in fitting:
                return
            entry = fitting[picked]
            same = was if was and was.id == picked else None
            if ref := self.entry(entry, same, f"{here}:{picked}:"):
                if not fits_slot(choice, entry, ref):
                    self.wrong(f"{self._catalog.label(ref)} can't be that.")
                yield ref
            if entry.size != "minor":
                return

    def _offered(
        self, entries: Iterable[VirtueOrFlaw], own: EntryRef | None
    ) -> SectionView:
        """The list of `entries`, after the one that comes by itself, if one
        does, as it comes."""
        listed = listing(entries, "Virtues and Flaws")
        if own is None:
            return listed
        known = self._catalog.get(own.id)
        name = self._catalog.label(own)
        first = Entry(key=own.id, cells=(name,))
        if isinstance(known, VirtueOrFlaw):
            entry = listed_entry(known)
            first = replace(entry, cells=(name, *entry.cells[1:]))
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
                key=unfilled,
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
        self, key: str, label: str, entries: Iterable[VirtueOrFlaw], what: str
    ) -> str:
        """Ask for one of `entries`, a long list, each of them a `what`: the id
        of the one picked, or empty while none is."""
        return self._from_list(key, label, what, listing(entries, LISTS[what]))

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
            example=f"(choose the {what}...)",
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
        return ""

    def yes(self, key: str, label: str, note: str = "", now: bool = False) -> bool:
        """Ask a yes or no, which is `now` until it is answered."""
        self.questions.append(
            Question(key=key, label=label, kind="yes_no", now=now, note=note)
        )
        answer = self.given.get(key, now)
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
