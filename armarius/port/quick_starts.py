"""The choices of a quick start: a character's first Virtues and Flaws, as the
book's quick guidelines (DE p. 47) or a kind of Mythic Companion (DE pp. 56-58)
have them."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, replace

from ..catalog import (
    DE_BOOK,
    Ability,
    Catalog,
    EntryRef,
    MythicCompanionKind,
    OpenSlot,
    QuickBlank,
    QuickSlot,
    QuickStart,
    VirtueKind,
    VirtueOrFlaw,
)
from ..commands import CreateAndTake, Take
from ..records import Character, Chosen
from ..rules import (
    ABILITY_STEP,
    NO_AURA,
    Pick,
    RuleContext,
    details_asked,
    fits_slot,
    given_by_kind,
    xp_for_score,
)
from ..seats import Viewer
from ..store import SagaReads
from .creation import SIDES, WHICH
from .entry_choices import Asking, bare, listing, tick_from
from .forms import Answer, Asked, FormRequest, Question, actor_for
from .houses import asked_with
from .taking import asked_of, has_room, ticking, ticks_taken, with_room, with_take


def kind_of(catalog: Catalog, quick: QuickStart) -> MythicCompanionKind | None:
    kind = catalog.get(quick.mythic_kind) if quick.mythic_kind else None
    return kind if isinstance(kind, MythicCompanionKind) else None


def told_of(catalog: Catalog, quick: QuickStart) -> Iterator[str]:
    """What it is, where the book has it, and what comes with it."""
    cited = quick.citation
    book = cited.book.removeprefix(DE_BOOK.partition(": ")[0]).removeprefix(": ")
    yield f"{quick.name} ({book}, page {cited.page})"
    yield quick.concept
    yield from (f"With it: a {s.name}." for s in quick.slots if s.kind == "flaw")
    if (kind := kind_of(catalog, quick)) and kind.minimums:
        yield f"Minimum Abilities: {_least_scores(catalog, kind)}."
    if quick.advice:
        yield quick.advice


def _least_scores(catalog: Catalog, kind: MythicCompanionKind) -> str:
    """As "Dowsing 1, Faerie Lore 3 (35 xp)", which counts a point given free,
    as the book does (DE p. 55)."""
    named = [
        f"{ability.label(need.detail) if need.detail else bare(ability)} {need.score}"
        for need in kind.minimums
        if isinstance(ability := catalog.get(need.id), Ability)
    ]
    xp = sum(xp_for_score(need.score, ABILITY_STEP) for need in kind.minimums)
    return f"{', '.join(named)} ({xp} xp)"


@dataclass(slots=True)
class _Filling:
    """What a quick start asks, and what its answers so far take.

    Pattern: Builder. Each step asks beside what the ones before it took."""

    asking: Asking
    #: What makes someone who has taken nothing yet, and them before it.
    alone: CreateAndTake
    nobody: RuleContext
    takes: list[Take] = field(default_factory=list[Take])

    @property
    def catalog(self) -> Catalog:
        return self.asking.context.catalog

    def _take(self, take: Take) -> None:
        context = self.asking.context
        try:
            taken = with_take(context, take)
        except ValueError as error:
            self.asking.wrong(str(error))
            return
        self.asking.context = replace(context, character=taken)
        self.takes.append(take)

    def entry(self, entry_id: str, under: str = "") -> EntryRef | None:
        """Take that Virtue or Flaw, once all it asks is answered."""
        entry = self.catalog.get(entry_id)
        if not isinstance(entry, VirtueOrFlaw):
            return None
        asked, take = asked_of(
            self.asking.context, entry, self.asking.given, under=under
        )
        self.asking.take_in(asked)
        self.asking.wrong(asked.problem)
        if take is None:
            return None
        self._take(take)
        return take.entry

    def kind(
        self, kind: MythicCompanionKind, notes: tuple[str, ...]
    ) -> tuple[Pick, ...]:
        """All that kind of Mythic Companion leaves to choose. Each Flaw it
        requires is asked for by that Flaw's own name."""
        grants = given_by_kind(kind)
        picks = self.asking.all_given(grants, lambda _: (), kind.id)
        flaws = [flaw for each in grants for flaw in each.flaws]
        of_flaw = {
            f"{kind.id}+{flaw.key}:0": (self.catalog.label(flaw.entry), note)
            for flaw, note in zip(flaws, notes, strict=True)
        }
        for at, question in enumerate(self.asking.questions):
            if question.key in of_flaw:
                label, note = of_flaw[question.key]
                self.asking.questions[at] = replace(question, label=label, note=note)
        of_kind = replace(self.alone, kind=kind.id, picks=picks)
        try:
            chosen = of_kind.changed(self.nobody)
        except ValueError as error:
            self.asking.wrong(str(error))
        else:
            self.asking.context = replace(self.nobody, character=chosen)
        return picks

    def version(self, quick: QuickStart) -> None:
        picked = ""
        if quick.version_label:
            names = {each.name: each.name for each in quick.versions}
            picked = self.asking.pick("version", quick.version_label, names)
        for version in quick.versions:
            if version.name != picked:
                continue
            for entry_id in version.entries:
                self.entry(entry_id)
            said: dict[str, str] = {}
            for at, blank in enumerate(version.blanks):
                answer = self.blank(blank, f"blank:{version.name}:{at}:")
                if answer and answer == said.get(blank.differs_from):
                    self.asking.wrong(
                        f"The {blank.name} can't be the {blank.differs_from}."
                    )
                said[blank.name] = answer

    def blank(self, blank: QuickBlank, under: str) -> str:
        """Take everything one answer fills: that answer, or empty while there
        is none."""
        first = self.catalog.get(blank.takes[0])
        if not isinstance(first, VirtueOrFlaw):
            return ""
        allowed = self.catalog.grouped(*blank.ability_groups)
        barred = [
            each.id
            for each in self.catalog.entries.values()
            if isinstance(each, Ability)
            and blank.ability_groups
            and each.id not in allowed
        ]
        narrowed = replace(
            first.blanks[0],
            kind=blank.kind,
            types=blank.types,
            leaves_out=tuple(barred),
        )
        at = len(self.asking.questions)
        ref = self.asking.entry(replace(first, blanks=(narrowed,)), under=under)
        question = self.asking.questions[at]
        self.asking.questions[at] = replace(question, label=blank.name, note=blank.note)
        if ref is None:
            return ""
        self._fill_all(blank.takes, ref.choices[0])
        return ref.choices[0].value

    def _fill_all(self, ids: tuple[str, ...], answer: Chosen) -> None:
        for each in ids:
            entry = self.catalog.get(each)
            if isinstance(entry, VirtueOrFlaw):
                chosen = replace(answer, blank=entry.blanks[0].name)
                self._take(Take(entry=EntryRef(id=each, choices=(chosen,))))

    def slot(self, slot: QuickSlot, key: str) -> None:
        """Take a Virtue or Flaw of that sort, and what goes beside it."""
        sorts = [
            OpenSlot(
                key="slot",
                name=slot.name,
                kind=slot.kind,
                size=slot.size,
                category=category,
            )
            for category in slot.categories
        ]
        offered = [
            entry
            for entry in with_room(self.asking.context)
            if entry.id in slot.options
            or (
                any(fits_slot(sort, entry) for sort in sorts)
                and (entry.grants.abilities or not slot.beside)
            )
        ]
        what = "Flaw" if slot.kind == "flaw" else "Virtue"
        picked = self.asking.one_of(key, slot.name, offered, what)
        had = {row.key for row in self.asking.context.character.abilities}
        ref = self.entry(picked, f"{key}:{picked}:") if picked else None
        if ref is None:
            return
        entry = self.catalog.get(ref.id)
        if sorts and not (
            isinstance(entry, VirtueOrFlaw)
            and any(fits_slot(sort, entry, ref) for sort in sorts)
        ):
            self.asking.wrong(f"{self.catalog.label(ref)} can't be that.")
        if not slot.beside:
            return
        for row in self.asking.context.character.abilities:
            if row.key not in had:
                answer = Chosen(blank="ability", value=row.id, detail=row.detail)
                self._fill_all(slot.beside, answer)

    def status(self, first: str) -> None:
        what = "Social Status"
        statuses = [
            entry
            for entry in with_room(self.asking.context)
            if "social_status" in entry.all_categories
        ]
        if picked := self.asking.one_of("status", what, statuses, what, first):
            self.entry(picked, f"status:{picked}:")

    def more(self, kind: VirtueKind, most: int) -> None:
        """As many more as may be ticked in a list."""
        context, side, key = self.asking.context, SIDES[kind], f"more_{kind}"
        offered = {e.id: e for e in with_room(context) if e.kind == kind}
        answer = self.asking.given.get(key, ())
        ticked = answer if isinstance(answer, tuple) else ()
        now = ticks_taken(context, offered, ticked)
        self.asking.ticks[key] = lambda value, others: ticking(
            offered[value], ticks_taken(context, offered, others).then
        )
        self.asking.questions.append(
            Question(
                key=key,
                label=f"More {side} (up to {most})",
                kind="several",
                now=now.ticks,
                listing=listing(offered.values(), side, self.catalog),
                again=frozenset(
                    each.value
                    for each in now.ticks
                    if has_room(now.then, offered[each.value])
                ),
                opens=f"Choose more {side}",
                example="None chosen",
                ticked=", ".join(self.catalog.label(t.entry) for t in now.takes),
                may_be_empty=True,
            )
        )
        if len(now.takes) > most:
            self.asking.wrong(f"Choose at most {most} more {side}.")
        self.takes += now.takes
        self.asking.context = now.then

    def least(self, kind: MythicCompanionKind) -> Mapping[str, str] | None:
        """Which one each open Ability is, or None to have no least scores."""
        note = f"{_least_scores(self.catalog, kind)}, put on the worksheet."
        if not self.asking.yes("least", "The book's minimum Abilities", note, True):
            return None
        return {
            ability.id: self.asking.words(
                f"least:{ability.id}",
                bare(ability),
                "",
                f"Say which {ability.blank}.",
                example=WHICH,
            )
            for ability in details_asked(self.catalog, kind)
        }


@dataclass(frozen=True, slots=True, kw_only=True)
class QuickStartForm:
    """What a new character with that name takes of a quick start."""

    quick_start_id: str
    name: str
    covenant_id: str | None

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        quick = catalog.get(self.quick_start_id)
        if not isinstance(quick, QuickStart):
            return None
        kind = kind_of(catalog, quick)
        nobody = RuleContext(
            saga=saga.info(),
            character=Character(id="", name=self.name, play_state="In Creation"),
            place=NO_AURA,
            catalog=catalog,
        )
        alone = CreateAndTake(
            actor=actor_for(viewer),
            type=quick.type,
            name=self.name,
            covenant_id=self.covenant_id,
        )
        new = replace(nobody, character=alone.changed(nobody))

        def answered(given: Mapping[str, Answer]) -> tuple[Asking, CreateAndTake]:
            filling = _Filling(Asking(new, given), alone, nobody)
            picks = filling.kind(kind, quick.flaw_notes) if kind else ()
            filling.version(quick)
            for at, slot in enumerate(quick.slots):
                filling.slot(slot, f"slot:{at}")
            if quick.social_status:
                filling.status(quick.social_status)
            filling.more("virtue", quick.more_virtues)
            filling.more("flaw", quick.more_flaws)
            least = filling.least(kind) if kind and kind.minimums else None
            return filling.asking, replace(
                alone,
                kind=kind.id if kind else None,
                picks=picks,
                takes=tuple(filling.takes),
                least=least,
            )

        def asks(given: Mapping[str, Answer]) -> Asked:
            asking, command = answered(given)

            def refused() -> Iterator[str]:
                command.changed(nobody)
                yield from ()

            about = "\n".join(told_of(catalog, quick))
            return replace(asked_with(asking, refused), about=about)

        return FormRequest(
            title=quick.name,
            asks=asks,
            build=lambda answers: answered(answers)[1],
            tick=lambda given, key, value, others: tick_from(
                answered(given)[0], key, value, others
            ),
            confirm="Use",
        )
