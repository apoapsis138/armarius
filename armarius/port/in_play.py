"""The form for what a character gains and loses during the saga: a Virtue or
Flaw gained, a Flaw lost, a change of Social Status, and one chosen wrongly
exchanged (DE p. 63, Grogs pp. 61-63)."""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from typing import Final, cast

from ..catalog import Catalog, Held, VirtueKind, VirtueOrFlaw
from ..commands import ChangeVirtuesAndFlaws, Take
from ..diary_lines import MOST_LONGER_TEXT
from ..records import TROUPE, UNNAMED, TakenEntry
from ..rules import (
    CAUSES,
    Cause,
    InPlayChange,
    RuleContext,
    drop_entry,
    exchange_refusal,
    gain_notes,
    gain_refusal,
    is_a,
    moves_characteristics,
    status_refusal,
    touches_abilities,
)
from ..seats import Viewer, may_take
from ..store import SagaReads
from .entry_choices import Asking, tick_from
from .forms import Act, Answer, Asked, FormRequest
from .sheet import SectionView
from .subject import Subject
from .taking import (
    SIDES,
    AddVirtuesForm,
    asked_of,
    changing,
    entry_acts,
    own_entry,
    refusal,
    sized,
    taker,
    with_room,
)

#: Picked for how it came about while nobody has said.
_UNSAID: Final = "(unsaid)"


@dataclass(frozen=True, slots=True, kw_only=True)
class GainOrLoseForm:
    """What changed among their Virtues and Flaws during the saga."""

    character_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = taker(saga, viewer, self.character_id, catalog)
        if found is None or found.character.play_state != "In Play":
            return None

        def asks(given: Mapping[str, Answer]) -> Asked:
            told = _InPlay(found, given)
            return Asked(
                questions=tuple(told.asking.questions),
                says="\n".join((*told.asking.says, *told.lines)),
                problem=told.problem,
                advice="\n".join(told.asking.advice),
            )

        def build(answers: Mapping[str, Answer]) -> ChangeVirtuesAndFlaws:
            return _InPlay(found, answers).change

        return FormRequest(
            title=f"Gain or Lose in Play: {found.character.name}",
            asks=asks,
            build=build,
            tick=lambda given, key, value, others: tick_from(
                _InPlay(found, given).asking, key, value, others
            ),
            confirm="Save",
        )


@dataclass(slots=True)
class _InPlay:
    """The change the answers so far describe, and what the form says of it.

    Pattern: Strategy. Each kind of change is a method, chosen in `CHANGES`.
    """

    found: Subject
    given: Mapping[str, Answer]
    asking: Asking = field(init=False)
    change: ChangeVirtuesAndFlaws = field(init=False)
    #: What it would do, and what the books say of it.
    lines: list[str] = field(default_factory=list[str])
    #: Why it can't be made; empty once it can.
    problem: str = ""

    def __post_init__(self) -> None:
        self.asking = Asking(self._context, self.given)
        self.change = changing(self.found)
        named = {str(key): label for key, (label, _) in CHANGES.items()}
        first = "gain_flaw"
        picked = self.asking.pick("change", "What changes", named, first) or first
        kind = cast("InPlayChange", picked)
        cause = self._how(kind)
        CHANGES[kind][1](self)
        story = self.asking.long_words(
            "what_happened",
            "What happened",
            "",
            f"Up to {MOST_LONGER_TEXT:,} letters. {self._readers()} will read it, in "
            "the Diary.",
        )
        if not (self.change.takes or self.change.drops):
            return
        self.change = replace(self.change, cause=cause, story=story)
        if not self.problem:
            try:
                self.change.check_account(self._context)
            except ValueError as error:
                self.problem = str(error)
        if cause and not self.problem:
            self.lines.append(CAUSES[kind][cause].note)

    def _how(self, kind: InPlayChange) -> Cause | None:
        ways = CAUSES[kind]
        if not ways:
            return None
        # The line can't be edited after, so it says only a way somebody picked.
        named = {_UNSAID: "Not said"} | {
            str(key): way.label for key, way in ways.items()
        }
        # Asked of each kind apart, so one's answer is never taken for another's.
        key = f"came_about:{kind}"
        picked = self.asking.pick(key, "How it came about", named, _UNSAID)
        return cast("Cause", picked) if picked in ways else None

    def _readers(self) -> str:
        who = self.found.character
        if who.owner == TROUPE:
            return "Every player"
        return f"{who.name or UNNAMED}'s player"

    @property
    def _context(self) -> RuleContext:
        return self.found.context

    @property
    def _catalog(self) -> Catalog:
        return self._context.catalog

    def gain(self, kind: VirtueKind) -> None:
        side = kind.capitalize()
        entry = self._one_of(
            self._context, f"{side} gained", side, lambda each: each.kind == kind
        )
        if entry is None:
            self.problem = f"Choose the {side} gained."
        elif take := self._taking(self._context, entry):
            self.problem = gain_refusal(self._context, entry, take.entry)
            self.lines += [
                f"{sized(self._catalog, take.entry)} is added.",
                *gain_notes(self._context, entry, take.entry),
            ]
            self._make(changing(self.found, take))

    def lose_flaw(self) -> None:
        own = self._one_held(
            "Flaw lost",
            "(choose one of their Flaws)",
            lambda entry, _: entry.kind == "flaw",
        )
        if own is None:
            self.problem = "Choose the Flaw lost."
            return
        self.lines.append(f"{self._catalog.label(own[1])} is taken off the sheet.")
        self._make(changing(self.found, drops=(own[1].copy_id,)))

    def social_status(self) -> None:
        own = self._one_held(
            "Old Social Status",
            "(choose their Social Status)",
            lambda entry, held: is_a("social_status", entry, held),
        )
        then = self._without(own[1]) if own else self._context
        new = self._one_of(
            then,
            "New Social Status",
            "Social Status",
            lambda each: "social_status" in each.all_categories,
        )
        if own is None:
            self.problem = "Choose their old Social Status."
        elif new is None:
            self.problem = "Choose the new Social Status."
        elif take := self._taking(then, new):
            old = self._catalog.label(own[1])
            self.problem = status_refusal(self._context, own[1], take.entry)
            if not is_a("social_status", new, take.entry):
                name = self._catalog.label(take.entry)
                self.problem = f"{name} is not a Social Status."
            keeps = self._keeps_the_old()
            does = f"is added beside {old}." if keeps else f"replaces {old}."
            self.lines += [
                f"{sized(self._catalog, take.entry)} {does}",
                "The old Social Status is replaced by the new; only one whose "
                "description says so is kept as well (Grogs p. 61).",
            ]
            drops = () if keeps else (own[1].copy_id,)
            self._make(changing(self.found, take, drops=drops))
            return
        self._keeps_the_old()

    def _keeps_the_old(self) -> bool:
        return self.asking.yes(
            "keep_old",
            "Keep the old status too (if allowed)",
            "Only a status whose description says so is kept beside the new one "
            "(Grogs p. 61).",
        )

    def exchange(self) -> None:
        own = self._one_held(
            "Chosen wrongly",
            "(choose one of their Virtues or Flaws)",
            lambda _entry, _held: True,
        )
        if own is None:
            self.problem = "Choose the Virtue or Flaw chosen wrongly."
            self._is_new_to_the_saga()
            return
        entry, held = own
        side = entry.kind.capitalize()
        then = self._without(held)
        new = self._one_of(
            then, "Exchanged for", side, lambda each: each.kind == entry.kind
        )
        if new is None:
            self.problem = f"Choose the {side} it is exchanged for."
            self._is_new_to_the_saga()
            return
        take = self._taking(then, new)
        new_to_saga = self._is_new_to_the_saga()
        if take is None:
            return
        self.problem = exchange_refusal(
            self._context, own, (new, take.entry), new_to_saga=new_to_saga
        )
        self.lines += [
            f"{self._catalog.label(held)} becomes {self._catalog.label(take.entry)}.",
            *(
                f"{self._catalog.label(as_held)} touches the character's "
                "Abilities: such changes should not be made (Grogs p. 61)."
                for each, as_held in (own, (new, take.entry))
                if touches_abilities(each, as_held)
            ),
            "Never discard one that has been a major feature of a story (Grogs p. 61).",
        ]
        take = replace(take, instead_of=held.copy_id, exchange=True)
        self._make(changing(self.found, take))
        if not self.problem and moves_characteristics(
            self._context, self.change.changed(self._context)
        ):
            self.problem = (
                "An exchange shouldn't change the character's Characteristics "
                "(Grogs p. 61)."
            )

    def _is_new_to_the_saga(self) -> bool:
        return self.asking.yes(
            "new_to_saga",
            "New to the saga (bigger changes)",
            "An established character exchanges only like for like: Minor for "
            "Minor, Major for Major (Grogs p. 61).",
        )

    def _make(self, change: ChangeVirtuesAndFlaws) -> None:
        """Have the answers become `change`, unless something is wrong."""
        self.change = change
        self.problem = self.problem or refusal(self._context, change)

    def _without(self, held: TakenEntry) -> RuleContext:
        kept = drop_entry(self.found.character, held.copy_id)
        return replace(self._context, character=kept)

    def _one_held(
        self, label: str, unmade: str, may: Callable[[VirtueOrFlaw, Held], bool]
    ) -> tuple[VirtueOrFlaw, TakenEntry] | None:
        """Ask for one of those they took themselves that `may` lets through."""
        owned = {
            held.copy_id: own
            for held in self.found.character.virtues_and_flaws
            if (own := own_entry(self.found, held.copy_id)) and may(*own)
        }
        named = {
            copy_id: sized(self._catalog, own[1]) for copy_id, own in owned.items()
        }
        return owned.get(self.asking.pick(label, label, named, unmade=unmade))

    def _one_of(
        self,
        context: RuleContext,
        label: str,
        what: str,
        may: Callable[[VirtueOrFlaw], bool],
    ) -> VirtueOrFlaw | None:
        """Ask for one there is room for in `context` that `may` lets through."""
        offered = {each.id: each for each in with_room(context) if may(each)}
        # Asked of each apart, so a Virtue picked is never taken for a Flaw.
        key = f"{label}+{what}"
        return offered.get(self.asking.one_of(key, label, offered.values(), what))

    def _taking(self, context: RuleContext, entry: VirtueOrFlaw) -> Take | None:
        """What `entry` takes once it is asked all it asks."""
        asked, take = asked_of(context, entry, self.given, under=f"{entry.id}:")
        self.asking.take_in(asked)
        self.problem = asked.problem
        return take


#: Each kind of change by its key, in the order they are offered: what it is
#: called, and what asks the rest of it.
CHANGES: Final[Mapping[InPlayChange, tuple[str, Callable[[_InPlay], None]]]] = {
    "gain_flaw": ("Gain a Flaw", lambda told: told.gain("flaw")),
    "gain_virtue": ("Gain a Virtue", lambda told: told.gain("virtue")),
    "lose_flaw": ("Lose a Flaw", _InPlay.lose_flaw),
    "social_status": ("A change of Social Status", _InPlay.social_status),
    "exchange": ("Exchange one chosen wrongly", _InPlay.exchange),
}


def with_virtue_acts(found: Subject, listed: SectionView) -> SectionView:
    """The Virtues and Flaws `listed` on a sheet, with what its viewer may do
    to each, on each side and during the saga."""
    character = found.character
    if not may_take(found.standing, found.character.play_state):
        return listed

    def added() -> Iterator[tuple[Act, ...]]:
        for kind, side in SIDES.items():
            form = AddVirtuesForm(
                character_id=character.id, kind=kind, play_state=character.play_state
            )
            yield (Act(label="Add", form=form, in_full=f"Add {side}"),)

    held = character.virtues_and_flaws
    gain = Act(
        label="Gain or Lose in Play", form=GainOrLoseForm(character_id=character.id)
    )
    return replace(
        listed,
        entries=tuple(
            replace(entry, acts=entry_acts(found, taken))
            for entry, taken in zip(listed.entries, held, strict=True)
        ),
        groups=tuple(
            replace(group, acts=acts, entry_acts=("Edit", "Delete"))
            for group, acts in zip(listed.groups, added(), strict=True)
        ),
        acts=(gain,) if character.play_state == "In Play" else (),
    )
