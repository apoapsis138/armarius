"""Progressive-disclosure full magical tradition form: authoring, editing
(warn-then-apply on held members), and quick-to-full handoff from Edit House
or Choose Tradition.

Pattern: Form Builder (`FormRequest` / `asks(given)` progressive disclosure
matching `house_rules.py` and `virtue_form.py`) + Command (`SaveHouseRule`,
`SaveTraditionAndJoin`).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from typing import Final, cast

from ..catalog import (
    HOUSE_SLOT_KEYS,
    TRADITION_HOUSE_SLOTS,
    Catalog,
    CatalogEntry,
    CatalogError,
    EntryRef,
    HouseSlotKey,
    MagicalTradition,
    VirtueOrFlaw,
    bulleted,
    entry_of,
    holder,
    holders,
    titled,
    told_of,
)
from ..commands import (
    Command,
    JoinHouse,
    SaveHouseRule,
    SaveTraditionAndJoin,
    TraditionDraft,
    TraditionGiftDraft,
    draft_of,
    draft_rules_changed,
    unexposed_tradition_parts,
)
from ..records import Character, Chosen, SagaInfo, SagaSource, SourceEntry
from ..rules import NO_AURA, Pick, RuleContext
from ..seats import Viewer, can_read
from ..store import SagaReads
from .creation import called, subject
from .entry_choices import Asking, joined, listed_entry, tick_from, unfilled
from .forms import ActForm, Answer, Asked, FormRequest, Question, Ticked, actor_for
from .house_rules import Box
from .sheet import Entry, Passage, SectionView
from .sources import agreeing, everyone, own_source

NONE: Final = "(none)"
_NONE_HOUSE_LABEL: Final = "(none — outside House Ex Miscellanea)"
_SECTION_PROMPT: Final = "_prompt"

_SLOT_LABELS: Final[Mapping[HouseSlotKey, str]] = {
    "minor_virtue": "Minor Hermetic Virtue",
    "major_virtue": "Major non-Hermetic Virtue",
    "major_flaw": "Major Hermetic Flaw",
}

_OPTIONAL_SECTIONS: Final[tuple[tuple[str, str, str], ...]] = (
    ("year_founded", "Year founded", "e.g. 1140"),
    ("culture", "Culture", "e.g. Fenland and Rhine marshes"),
    ("favored_tribunals", "Favored Tribunals", "e.g. Rhine, Stonehenge"),
)


def _blank_context(catalog: Catalog) -> RuleContext:
    """An empty context for asking Virtue/Flaw blanks inside catalog forms."""
    return RuleContext(
        saga=SagaInfo(name="", year=1220, season="Spring"),
        character=Character(id="", name=""),
        place=NO_AURA,
        catalog=catalog,
    )


def _kept(source: SagaSource | None, entry_id: str) -> SourceEntry | None:
    entries = source.entries if source else ()
    return next((each for each in entries if each.id == entry_id), None)


def _read_tradition(kept: SourceEntry) -> MagicalTradition | None:
    try:
        parsed: CatalogEntry = entry_of(kept)
    except CatalogError:
        return None
    return parsed if isinstance(parsed, MagicalTradition) else None


def _slot_listing(
    catalog: Catalog, slot: HouseSlotKey
) -> tuple[SectionView, dict[str, VirtueOrFlaw]]:
    spec = TRADITION_HOUSE_SLOTS[slot]
    fitting = sorted(
        (
            entry
            for entry in catalog.entries.values()
            if isinstance(entry, VirtueOrFlaw)
            and entry.fits_slot(spec)
            and not entry.grants.choices
        ),
        key=lambda entry: (unfilled(entry).casefold(), entry.id),
    )
    entries = (
        Entry(key=NONE, cells=(_NONE_HOUSE_LABEL,)),
        *(listed_entry(entry, catalog) for entry in fitting),
    )
    listing = SectionView(
        key=f"house_{slot}",
        title=_SLOT_LABELS[slot],
        columns=("Name", "Sort"),
        entries=entries,
    )
    return listing, {entry.id: entry for entry in fitting}


def _ask_house_gifts(
    box: Box,
    old: TraditionDraft | None,
    catalog: Catalog,
    asking: Asking,
    *,
    prefill: Mapping[HouseSlotKey, EntryRef] = {},
) -> tuple[TraditionGiftDraft, ...]:
    """Always-shown three House Ex Miscellanea pickers (blank for non-House
    traditions), with blanks asked inline and optional 'or similar' on the
    Major non-Hermetic Virtue."""
    by_slot = {gift.slot: gift for gift in (old.house_gifts if old else ())}
    chosen: list[TraditionGiftDraft] = []
    for slot in HOUSE_SLOT_KEYS:
        listing, entries = _slot_listing(catalog, slot)
        prior_gift = by_slot.get(slot)
        prior_ref = prior_gift.entry if prior_gift else prefill.get(slot)
        start = prior_ref.id if prior_ref and prior_ref.id in entries else NONE
        key = f"house_{slot}"
        raw = box.given.get(key, start)
        picked = (
            raw if isinstance(raw, str) and (raw == NONE or raw in entries) else start
        )
        note = (
            "Fill all three for a House Ex Miscellanea tradition, or leave all "
            "three blank."
            if slot == "major_flaw"
            else ""
        )
        box.questions.append(
            Question(
                key=key,
                label=_SLOT_LABELS[slot],
                kind="pick",
                now=picked,
                listing=listing,
                opens=_SLOT_LABELS[slot],
                example=_NONE_HOUSE_LABEL,
                note=note,
            )
        )
        or_similar = ""
        if picked != NONE and (vf := entries.get(picked)) is not None:
            same_before = prior_ref if prior_ref and prior_ref.id == vf.id else None
            sub = Asking(_blank_context(catalog), box.given)
            ref = sub.entry(vf, same_before, under=f"{key}:{vf.id}:")
            box.questions.extend(sub.questions)
            asking.ticks.update(sub.ticks)
            if sub.problem:
                box.wrong(sub.problem)
            if slot == "major_virtue":
                start_sim = (
                    prior_gift.or_similar
                    if prior_gift and prior_gift.entry.id == vf.id
                    else ""
                )
                or_similar = box.words(
                    "major_or_similar",
                    "May swap for similar",
                    start_sim,
                    example="e.g. a weather Virtue",
                    note="Leave blank if this Virtue cannot be swapped.",
                )
            elif prior_gift and prior_gift.entry.id == vf.id:
                or_similar = prior_gift.or_similar
            if ref is not None:
                chosen.append(
                    TraditionGiftDraft(slot=slot, entry=ref, or_similar=or_similar)
                )
            else:
                box.wrong(f"Fill in the choice for {unfilled(vf)}.")
    if 0 < len(chosen) < len(HOUSE_SLOT_KEYS):
        box.wrong(
            "Fill all three House entries for a House Ex Miscellanea tradition, "
            "or leave all three blank."
        )
    if len({gift.entry for gift in chosen}) != len(chosen):
        box.wrong("Each House entry must be different.")
    return tuple(chosen) if len(chosen) == len(HOUSE_SLOT_KEYS) else ()


def _tick_from_ref(ref: EntryRef) -> Ticked:
    answers: list[tuple[str, Answer]] = []
    by_blank: dict[str, list[Chosen]] = {}
    for choice in ref.choices:
        by_blank.setdefault(choice.blank, []).append(choice)
    for blank_name, items in by_blank.items():
        if len(items) == 1 and not items[0].detail:
            answers.append((blank_name, items[0].value))
        elif len(items) == 1:
            answers.append((blank_name, items[0].value))
            answers.append((f"{blank_name}:{items[0].value}", items[0].detail))
        else:
            ticks = tuple(
                Ticked(
                    value=c.value,
                    answers=(("kind", c.detail),) if c.detail else (),
                )
                for c in items
            )
            answers.append((blank_name, ticks))
    return Ticked(value=ref.id, answers=tuple(answers))


def _ref_from_tick(vf: VirtueOrFlaw, tick: Ticked, catalog: Catalog) -> EntryRef | None:
    if not vf.asks:
        return EntryRef(id=vf.id)
    sub = Asking(_blank_context(catalog), dict(tick.answers))
    ref = sub.entry(vf)
    if ref is None or sub.problem or sub.unmade:
        return None
    return ref


def _tick_vf(vf: VirtueOrFlaw, catalog: Catalog) -> FormRequest[Ticked]:
    def asks(given: Mapping[str, Answer]) -> Asked:
        sub = Asking(_blank_context(catalog), given)
        sub.entry(vf)
        return sub.asked()

    def build(answers: Mapping[str, Answer]) -> Ticked:
        return Ticked(value=vf.id, answers=tuple(answers.items()))

    def sub_tick(
        given: Mapping[str, Answer],
        key: str,
        value: str,
        others: tuple[Ticked, ...],
    ) -> FormRequest[Ticked]:
        sub = Asking(_blank_context(catalog), given)
        sub.entry(vf)
        return tick_from(sub, key, value, others)

    return FormRequest(
        title=unfilled(vf),
        asks=asks,
        build=build,
        tick=sub_tick,
        confirm="Tick it",
    )


def _ask_ref_list(
    box: Box,
    key: str,
    label: str,
    opens: str,
    note: str,
    prior: tuple[EntryRef, ...],
    catalog: Catalog,
    asking: Asking,
) -> tuple[EntryRef, ...]:
    """Multi-select Virtue/Flaw picker supporting entries with blanks via tick."""
    vfs = sorted(
        (
            entry
            for entry in catalog.entries.values()
            if isinstance(entry, VirtueOrFlaw) and not entry.grants.choices
        ),
        key=lambda entry: (unfilled(entry).casefold(), entry.id),
    )
    by_id = {vf.id: vf for vf in vfs}
    start_ticks = tuple(_tick_from_ref(ref) for ref in prior if ref.id in by_id)
    raw = box.given.get(key, start_ticks)
    ticks = raw if isinstance(raw, tuple) else ()
    resolved: list[tuple[Ticked, EntryRef]] = []
    for tick in ticks:
        if (vf := by_id.get(tick.value)) is not None and (
            ref := _ref_from_tick(vf, tick, catalog)
        ) is not None:
            resolved.append((tick, ref))
    valid_ticks = tuple(tick for tick, _ in resolved)
    refs = tuple(dict.fromkeys(ref for _, ref in resolved))
    again = frozenset(vf.id for vf in vfs if vf.asks)
    asking.ticks[key] = lambda value, _others: _tick_vf(by_id[value], catalog)
    box.questions.append(
        Question(
            key=key,
            label=label,
            kind="several",
            now=valid_ticks,
            listing=SectionView(
                key=key,
                title=label,
                columns=("Name", "Sort"),
                entries=tuple(listed_entry(vf, catalog) for vf in vfs),
            ),
            again=again,
            may_be_empty=True,
            opens=opens,
            example="None",
            ticked=", ".join(catalog.label(ref) for ref in refs),
            note=note,
        )
    )
    unlisted = [ref for ref in prior if ref.id not in by_id]
    if not unlisted:
        return refs
    return tuple(dict.fromkeys((*refs, *unlisted)))


def _ask_optional_sections(box: Box, old: TraditionDraft | None) -> dict[str, str]:
    """Optional descriptive sections revealed one at a time via the
    'Add a section…' dropdown, which disappears once all three are shown."""
    revealed: set[str] = set()
    for key, _, _ in _OPTIONAL_SECTIONS:
        if (
            (old is not None and bool(getattr(old, key)))
            or key in box.given
            or any(box.given.get(f"add_section_{i}") == key for i in (1, 2, 3))
        ):
            revealed.add(key)
    values: dict[str, str] = {}
    for key, label, example in _OPTIONAL_SECTIONS:
        if key in revealed:
            start = getattr(old, key) if old is not None else ""
            values[key] = box.words(key, label, start, example=example)
        else:
            values[key] = ""
    remaining = [(k, lbl) for k, lbl, _ in _OPTIONAL_SECTIONS if k not in revealed]
    if remaining:
        prompt_label = f"({', '.join(lbl for _, lbl in remaining)})"
        choices: dict[str, str] = {
            _SECTION_PROMPT: prompt_label,
            **dict(remaining),
        }
        box.pick(
            f"add_section_{len(revealed) + 1}",
            "Add a section…",
            choices,
            _SECTION_PROMPT,
        )
    return values


def _tradition_asked(
    box: Box,
    was: TraditionDraft | None,
    catalog: Catalog,
    asking: Asking,
    *,
    prefill_name: str = "",
    prefill_house: Mapping[HouseSlotKey, EntryRef] = {},
) -> TraditionDraft:
    name = box.words(
        "name",
        "Name",
        was.name if was else prefill_name,
        example="e.g. Fen-Wardens",
        missing="Give it a name.",
    )
    page, text, summary = box.described(
        was, example="What sets this tradition's magic apart."
    )
    founder = box.words(
        "founder",
        "Founder",
        was.founder if was else "",
        example="e.g. Aldric the Root-Keeper",
    )
    history = box.words(
        "history",
        "History",
        was.history if was else "",
        "long_text",
        example="Origins, notable events, and how the tradition reached the Order.",
    )
    house_gifts = _ask_house_gifts(box, was, catalog, asking, prefill=prefill_house)
    required = _ask_ref_list(
        box,
        "required_entries",
        "Required entries",
        "Choose Required Entries",
        "Paid entries every House Ex Miscellanea member must also take.",
        was.required_entries if was else (),
        catalog,
        asking,
    )
    suggested = _ask_ref_list(
        box,
        "suggested",
        "Suggested entries",
        "Choose Suggested Entries",
        "Optional paid choices offered on joining.",
        was.suggested if was else (),
        catalog,
        asking,
    )
    house_refs = {gift.entry for gift in house_gifts}
    if any(ref in house_refs for ref in required):
        box.wrong("Required entries can't repeat a House entry.")
    extras = _ask_optional_sections(box, was)
    return TraditionDraft(
        name=name,
        page=page,
        text=text,
        summary=summary,
        founder=founder,
        history=history,
        year_founded=extras["year_founded"],
        culture=extras["culture"],
        favored_tribunals=extras["favored_tribunals"],
        house_gifts=house_gifts,
        required_entries=required,
        suggested=suggested,
    )


def _tradition_request[Built](
    title: str,
    catalog: Catalog,
    asks: Callable[[Box, Asking], Built | None],
    said: Callable[[Box], Asked],
) -> FormRequest[Built]:
    def evaluate(given: Mapping[str, Answer]) -> tuple[Box, Asking, Built | None]:
        box = Box(given)
        asking = Asking(_blank_context(catalog), given)
        built = asks(box, asking)
        return box, asking, built

    def asked(given: Mapping[str, Answer]) -> Asked:
        box, _, _ = evaluate(given)
        beside = said(box)
        return replace(beside, questions=tuple(box.questions), problem=box.problem)

    def build(answers: Mapping[str, Answer]) -> Built:
        _, _, built = evaluate(answers)
        if built is None:
            raise ValueError("What to write is still to be picked.")
        return built

    def tick(
        given: Mapping[str, Answer],
        key: str,
        value: str,
        others: tuple[Ticked, ...],
    ) -> FormRequest[Ticked]:
        _, asking, _ = evaluate(given)
        return tick_from(asking, key, value, others)

    return FormRequest(
        title=title,
        asks=asked,
        build=build,
        tick=tick,
        confirm="Save",
    )


def _held_tradition_advice(name: str, names: tuple[str, ...]) -> str:
    if not names:
        return ""
    who = ", ".join(
        each[0].lower() + each[1:] if each.startswith("A character ") else each
        for each in names
    )
    return (
        f"☞ Characters belong to {name} ({who}). Changing House or Required "
        "entries won't change their sheets; In Creation members will show a "
        "✘ until updated."
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class AddTraditionForm:
    """Author a new magical tradition in a Saga source (creating House Rules
    (HR) if the saga has no sources yet)."""

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        if viewer.role != "storyguide":
            return None
        sources = {source.id: source.title for source in saga.saga_sources()}

        def asks(box: Box, asking: Asking) -> SaveHouseRule:
            source_id = next(iter(sources), "")
            if sources:
                source_id = box.pick("source", "Source", sources, source_id)
            draft = _tradition_asked(box, None, catalog, asking)
            return SaveHouseRule(
                actor=actor_for(viewer), source_id=source_id, draft=draft
            )

        says = (
            "This saga has no Saga sources yet, so saving makes one for it: "
            "House Rules (HR), in play."
            if not sources
            else ""
        )
        return _tradition_request(
            "Add a Magical Tradition",
            catalog,
            asks,
            lambda _: Asked(questions=(), says=says),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ConfirmTraditionEdit:
    """Warn of every member before applying House-three or Required entry
    changes across the saga, binding confirmation to the snapshot counter."""

    source_id: str
    entry_id: str
    name: str
    names: tuple[str, ...]
    command: SaveHouseRule

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        if viewer.role != "storyguide":
            return None
        names = self.names
        with saga.snapshot():
            confirm_at = saga.change_counter
            source = own_source(saga.saga_sources(), viewer, self.source_id)
            kept = _kept(source, self.entry_id)
            if source is not None and kept is not None:
                alone = replace(source, entries=(kept,), deleted_ids=())
                live = holders(everyone(saga), alone, catalog)
                if live:
                    names = told_of(live, lambda who: can_read(viewer, who), holder)
        says = (
            f"Characters already belong to {self.name}:\n\n"
            f"{bulleted(names)}\n\n"
            "Their sheets won't be changed. Characters In Creation will show "
            "a ✘ check until their tradition is updated; characters In Play "
            "keep their current Virtues and Flaws."
        )
        return agreeing(
            f"Save changes to {self.name}?",
            says,
            replace(self.command, confirm_at=confirm_at),
            "Save anyway",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class EditTraditionForm:
    """Edit a saga magical tradition. Unreadable traditions refuse immediately;
    changing House-three or Required entries while members exist warns first."""

    source_id: str
    entry_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | FormRequest[Command | ActForm] | None:
        with saga.snapshot():
            sources = saga.saga_sources()
            source = own_source(sources, viewer, self.source_id)
            kept = _kept(source, self.entry_id)
            if source is None or kept is None:
                return None
            alone = replace(source, entries=(kept,), deleted_ids=())
            held = holders(everyone(saga), alone, catalog)
        _, name = titled(kept)
        entry = _read_tradition(kept)
        names = told_of(held, lambda who: can_read(viewer, who), holder)

        def saving(draft: TraditionDraft) -> SaveHouseRule:
            return SaveHouseRule(
                actor=actor_for(viewer),
                source_id=source.id,
                entry_id=kept.id,
                instead_of=kept.entry,
                draft=draft,
            )

        heading = f"Edit {name}"
        if entry is None:
            return agreeing(heading, "", saving(TraditionDraft(name=name)), "Save")
        was = cast("TraditionDraft", draft_of(entry))
        advice = _held_tradition_advice(name, names)
        keeps = unexposed_tradition_parts(entry)

        def asks(box: Box, asking: Asking) -> Command | ActForm:
            draft = _tradition_asked(box, was, catalog, asking)
            if held and draft_rules_changed(was, draft):
                return ConfirmTraditionEdit(
                    source_id=source.id,
                    entry_id=kept.id,
                    name=name,
                    names=names,
                    command=saving(draft),
                )
            return saving(draft)

        def said(_box: Box) -> Asked:
            gives = (
                "This tradition has"
                if kept.delivered is None
                else "Its Content pack gives this tradition"
            )
            passage = Passage(
                lead=f"{gives} more than this box shows: "
                f"{joined(keeps) if keeps else ''}. That stays as it is."
            )
            return Asked(
                questions=(),
                advice=advice,
                passages=(passage,) if keeps else (),
            )

        return _tradition_request(heading, catalog, asks, said)


@dataclass(frozen=True, slots=True, kw_only=True)
class WriteTraditionForm:
    """Quick-to-full handoff opened by 'Write it in full' for a storyguide:
    carries typed Name and any House picks into the full form, creating the
    Saga source entry and joining the character atomically on Save."""

    character_id: str
    name: str = ""
    house_picks: tuple[Pick, ...] = ()
    with_house: JoinHouse | None = None

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        if viewer.role != "storyguide":
            return None
        with saga.snapshot():
            found = subject(saga, viewer, self.character_id, catalog, play_state=None)
            if found is None or not viewer.runs(found.character):
                return None
            all_sources = saga.saga_sources()
        playing = {s.id: s.title for s in all_sources if s.in_play}
        who = called(found.seen)
        prefill_house: dict[HouseSlotKey, EntryRef] = {
            pick.choice: pick.entry
            for pick in self.house_picks
            if pick.choice in HOUSE_SLOT_KEYS
        }
        chosen_state: dict[str, str] = {"name": self.name, "source": ""}

        def asks(box: Box, asking: Asking) -> SaveTraditionAndJoin | None:
            source_id = next(iter(playing), "")
            if playing:
                source_id = box.pick("source", "Source", playing, source_id)
                chosen_state["source"] = playing.get(source_id, "")
            elif all_sources:
                box.wrong("Put a Saga source in play on Books first, then try again.")
            draft = _tradition_asked(
                box,
                None,
                catalog,
                asking,
                prefill_name=self.name,
                prefill_house=prefill_house,
            )
            chosen_state["name"] = draft.name
            if not playing and all_sources:
                return None
            return SaveTraditionAndJoin(
                actor=found.actor,
                read=found.read,
                character_id=found.character.id,
                source_id=source_id,
                draft=draft,
                with_house=self.with_house,
                house_picks=() if draft.house_gifts else self.house_picks,
            )

        def said(_box: Box) -> Asked:
            trad_name = chosen_state["name"] or "this tradition"
            if playing:
                src_title = chosen_state["source"] or next(iter(playing.values()))
                says = f"Saving adds {trad_name} to {src_title} and joins {who} to it."
            elif not all_sources:
                says = (
                    "This saga has no Saga sources yet, so saving makes House "
                    f"Rules (HR), in play, adds {trad_name} to it, and joins "
                    f"{who} to it."
                )
            else:
                says = ""
            return Asked(questions=(), says=says)

        return _tradition_request("Add a Magical Tradition", catalog, asks, said)
