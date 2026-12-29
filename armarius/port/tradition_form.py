"""Progressive-disclosure full magical tradition form: authoring, editing
(warn-then-apply on held members), and quick-to-full handoff from Edit House
or Choose Tradition.

Pattern: Form Builder (`FormRequest` / `asks(given)` progressive disclosure
sharing `Box`, `box_request`, and `confirm_held_edit` with `house_rules.py`) +
Command (`SaveHouseRule`, `SaveTraditionAndJoin`).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Final, cast

from ..catalog import (
    HOUSE_SLOT_KEYS,
    TRADITION_HOUSE_SLOTS,
    Ability,
    Catalog,
    CatalogEntry,
    CatalogError,
    EntryRef,
    GivenAbility,
    House,
    HouseSlotKey,
    MagicalTradition,
    VirtueOrFlaw,
    bulleted,
    entry_of,
    holder,
    holders,
    saga_catalog,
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
from ..records import (
    MAX_CHOICE_LENGTH,
    AbilityKey,
    Character,
    Chosen,
    SagaInfo,
    SagaSource,
    SourceEntry,
)
from ..rules import (
    NO_AURA,
    SLOT_LABELS,
    Pick,
    RuleContext,
    has_tradition_house,
)
from ..seats import Viewer, can_read
from ..store import SagaReads
from .creation import WHICH, called, subject
from .entry_choices import (
    Asking,
    joined,
    listed_ability,
    listed_entry,
    tick_from,
    unfilled,
)
from .forms import (
    ActForm,
    Answer,
    Asked,
    Choice,
    FormRequest,
    Question,
    Ticked,
    actor_for,
)
from .house_rules import Box, box_request, confirm_held_edit, kept_entry
from .sheet import Entry, Passage, SectionView
from .sources import agreeing, everyone, own_source
from .tradition_choices import NONE

_NONE_HOUSE_LABEL: Final = "(none — outside House Ex Miscellanea)"
_SECTION_PROMPT: Final = "_prompt"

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


def _read_tradition(kept: SourceEntry) -> MagicalTradition | None:
    try:
        parsed: CatalogEntry = entry_of(kept)
    except CatalogError:
        return None
    return parsed if isinstance(parsed, MagicalTradition) else None


def _edit_catalog(
    source: SagaSource, sources: tuple[SagaSource, ...], catalog: Catalog
) -> Catalog:
    """Include `source`'s own entries when editing a disabled source so its
    traditions keep seeing the Virtues and Flaws defined alongside them."""
    if source.in_play:
        return catalog
    books = catalog.without({each.prefix for each in sources})
    playing = tuple(
        replace(each, in_play=True) if each.id == source.id else each
        for each in sources
    )
    try:
        return saga_catalog(books, playing)
    except CatalogError:
        return catalog


_LEAVE_FOR_CHARACTER: Final = "(leave for the character)"


def _relax_for_suggested(question: Question) -> Question:
    """Allow a suggested-entry blank question to stay empty so the joining
    character can fill it in later."""
    if question.kind == "several":
        return replace(question, may_be_empty=True)
    if question.kind != "pick":
        return question
    if question.listing is not None:
        entries = question.listing.entries
        if not any(entry.key == NONE for entry in entries):
            entries = (Entry(key=NONE, cells=(_LEAVE_FOR_CHARACTER,)), *entries)
        return replace(
            question,
            now=question.now or NONE,
            listing=replace(question.listing, entries=entries),
        )
    choices = question.choices
    if not any(choice.value == NONE for choice in choices):
        choices = (Choice(value=NONE, label=_LEAVE_FOR_CHARACTER), *choices)
    return replace(question, now=question.now or NONE, choices=choices)


def _ask_vf_blanks(
    vf: VirtueOrFlaw,
    catalog: Catalog,
    given: Mapping[str, Answer],
    *,
    before: EntryRef | None = None,
    under: str = "",
    allow_unfilled: bool = False,
) -> tuple[Asking, EntryRef | None]:
    """Ask all blanks of `vf` (including House blanks `Asking` skips on
    character sheets). With `allow_unfilled=True`, empty blanks stay valid for
    suggested entries (`check_choices(..., every=False)`)."""
    cleaned = {key: value for key, value in given.items() if value != NONE}
    sub = Asking(_blank_context(catalog), cleaned)
    ref, whole = sub.filled(vf, before, under=under)
    houses = sorted(
        (e for e in catalog.entries.values() if isinstance(e, House)),
        key=lambda h: h.label().casefold(),
    )
    for blank in vf.asks:
        if blank.kind != "house" or not vf.was_chosen(blank.if_chosen, ref):
            continue
        house_choices = {
            h.id: h.label() for h in houses if h.id not in blank.leaves_out
        }
        optional = blank.may_be_short or allow_unfilled
        if optional:
            empty_label = _LEAVE_FOR_CHARACTER if allow_unfilled else "(none)"
            house_choices = {NONE: empty_label, **house_choices}
        had = before.choices if before else ()
        was = next((c.value for c in had if c.blank == blank.name), "")
        key = f"{under}{blank.name}"
        start = (
            NONE
            if optional and given.get(key) == NONE
            else (was or (NONE if optional else ""))
        )
        picked = sub.pick(key, blank.name.capitalize(), house_choices, start)
        if picked and picked != NONE:
            ref = replace(
                ref, choices=(*ref.choices, Chosen(blank=blank.name, value=picked))
            )
        else:
            whole = whole and blank.may_be_short
    if not allow_unfilled:
        if not whole or sub.problem:
            return sub, None
        try:
            catalog.check_choices(ref, every=True)
        except (CatalogError, ValueError) as error:
            sub.problem = str(error)
            return sub, None
        return sub, ref
    sub.questions = [_relax_for_suggested(q) for q in sub.questions]
    answered_blanks = {
        b.name for b in vf.asks if cleaned.get(f"{under}{b.name}") not in (None, "", ())
    }
    filled_blanks = {c.blank for c in ref.choices}
    if answered_blanks <= filled_blanks:
        try:
            catalog.check_choices(ref, every=False)
        except (CatalogError, ValueError) as error:
            sub.problem = str(error)
            return sub, None
        sub.problem = ""
        sub.unmade = False
        return sub, ref
    return sub, None


def _slot_listing(
    catalog: Catalog,
    slot: HouseSlotKey,
    prior_ref: EntryRef | None,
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
    by_id = {entry.id: entry for entry in fitting}
    extra: tuple[Entry, ...] = ()
    if prior_ref is not None and prior_ref.id not in by_id:
        extra = (Entry(key=prior_ref.id, cells=(catalog.label(prior_ref),)),)
    entries = (
        Entry(key=NONE, cells=(_NONE_HOUSE_LABEL,)),
        *extra,
        *(listed_entry(entry, catalog) for entry in fitting),
    )
    listing = SectionView(
        key=f"house_{slot}",
        title=SLOT_LABELS[slot],
        columns=("Name", "Sort"),
        entries=entries,
    )
    return listing, by_id


def _ask_house_gifts(
    box: Box,
    old: TraditionDraft | None,
    catalog: Catalog,
    asking: Asking,
    *,
    prefill: Mapping[HouseSlotKey, EntryRef] = {},
) -> tuple[TraditionGiftDraft, ...]:
    """Ask the three optional House Ex Miscellanea pickers, with inline blanks
    and optional 'or similar' on the Major non-Hermetic Virtue."""
    by_slot = {gift.slot: gift for gift in (old.house_gifts if old else ())}
    chosen: list[TraditionGiftDraft] = []
    for slot in HOUSE_SLOT_KEYS:
        prior_gift = by_slot.get(slot)
        prior_ref = prior_gift.entry if prior_gift else prefill.get(slot)
        listing, entries = _slot_listing(catalog, slot, prior_ref)
        known_keys = {e.key for e in listing.entries}
        start = prior_ref.id if prior_ref and prior_ref.id in known_keys else NONE
        key = f"house_{slot}"
        raw = box.given.get(key, start)
        picked = raw if isinstance(raw, str) and raw in known_keys else start
        note = (
            "Fill all three for a House Ex Miscellanea tradition, or leave all "
            "three blank."
            if slot == "major_flaw"
            else ""
        )
        box.questions.append(
            Question(
                key=key,
                label=SLOT_LABELS[slot],
                kind="pick",
                now=picked,
                listing=listing,
                opens=SLOT_LABELS[slot],
                example=_NONE_HOUSE_LABEL,
                note=note,
            )
        )
        if picked == NONE:
            continue
        if (vf := entries.get(picked)) is None:
            if prior_gift is not None and picked == prior_gift.entry.id:
                chosen.append(prior_gift)
            continue
        same_before = prior_ref if prior_ref and prior_ref.id == vf.id else None
        sub, ref = _ask_vf_blanks(
            vf, catalog, box.given, before=same_before, under=f"{key}:{vf.id}:"
        )
        box.questions.extend(sub.questions)
        asking.ticks.update(sub.ticks)
        if sub.problem:
            box.wrong(sub.problem)
        or_similar = ""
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


def _tick_from_ref(vf: VirtueOrFlaw, ref: EntryRef) -> Ticked:
    answers: list[tuple[str, Answer]] = []
    by_blank: dict[str, list[Chosen]] = {}
    for choice in ref.choices:
        by_blank.setdefault(choice.blank, []).append(choice)
    for blank in vf.asks:
        items = by_blank.get(blank.name, [])
        if not items:
            continue
        if blank.several:
            ticks = tuple(
                Ticked(
                    value=c.value,
                    answers=(("kind", c.detail),) if c.detail else (),
                )
                for c in items
            )
            answers.append((blank.name, ticks))
        else:
            one = items[0]
            answers.append((blank.name, one.value))
            if one.detail:
                answers.append((f"{blank.name}:{one.value}", one.detail))
    return Ticked(value=ref.id, answers=tuple(answers))


def _ref_from_tick(
    vf: VirtueOrFlaw,
    tick: Ticked,
    catalog: Catalog,
    *,
    allow_unfilled: bool,
) -> EntryRef | None:
    if not vf.asks:
        return EntryRef(id=vf.id)
    if allow_unfilled and not tick.answers:
        return EntryRef(id=vf.id)
    _, ref = _ask_vf_blanks(
        vf, catalog, dict(tick.answers), allow_unfilled=allow_unfilled
    )
    return ref


def _tick_vf(
    vf: VirtueOrFlaw, catalog: Catalog, *, allow_unfilled: bool
) -> FormRequest[Ticked]:
    def asks(given: Mapping[str, Answer]) -> Asked:
        sub, _ = _ask_vf_blanks(vf, catalog, given, allow_unfilled=allow_unfilled)
        asked = sub.asked()
        if allow_unfilled and not asked.problem:
            return replace(
                asked,
                says=asked.says or "Leave blank to let the joining character choose.",
            )
        return asked

    def build(answers: Mapping[str, Answer]) -> Ticked:
        kept = tuple(
            (key, value)
            for key, value in answers.items()
            if value not in ("", (), NONE)
        )
        return Ticked(value=vf.id, answers=kept)

    def sub_tick(
        given: Mapping[str, Answer],
        key: str,
        value: str,
        others: tuple[Ticked, ...],
    ) -> FormRequest[Ticked]:
        sub, _ = _ask_vf_blanks(vf, catalog, given, allow_unfilled=allow_unfilled)
        return tick_from(sub, key, value, others)

    return FormRequest(
        title=unfilled(vf),
        asks=asks,
        build=build,
        tick=sub_tick,
        confirm="Tick it",
    )


def _merge_preserving_unlisted(
    prior: tuple[EntryRef, ...],
    refs: tuple[EntryRef, ...],
    listed_ids: set[str],
) -> tuple[EntryRef, ...]:
    """Merge edited listed `refs` with unlisted `prior` entries without
    reordering untouched entries."""
    prior_listed = tuple(ref for ref in prior if ref.id in listed_ids)
    if refs == prior_listed:
        return prior
    kept_set = set(refs)
    merged: list[EntryRef] = []
    for ref in prior:
        if ref.id not in listed_ids or ref in kept_set:
            merged.append(ref)
    for ref in refs:
        if ref not in merged:
            merged.append(ref)
    return tuple(dict.fromkeys(merged))


def _ask_ref_list(
    box: Box,
    key: str,
    label: str,
    opens: str,
    note: str,
    prior: tuple[EntryRef, ...],
    catalog: Catalog,
    asking: Asking,
    *,
    allow_unfilled: bool,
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
    start_ticks = tuple(
        _tick_from_ref(by_id[ref.id], ref) for ref in prior if ref.id in by_id
    )
    raw = box.given.get(key, start_ticks)
    ticks = raw if isinstance(raw, tuple) else ()
    resolved: list[tuple[Ticked, EntryRef]] = []
    for tick in ticks:
        if (vf := by_id.get(tick.value)) is not None and (
            ref := _ref_from_tick(vf, tick, catalog, allow_unfilled=allow_unfilled)
        ) is not None:
            resolved.append((tick, ref))
    valid_ticks = tuple(tick for tick, _ in resolved)
    refs = tuple(dict.fromkeys(ref for _, ref in resolved))
    again = frozenset(vf.id for vf in vfs if vf.asks)
    asking.ticks[key] = lambda value, _others: _tick_vf(
        by_id[value], catalog, allow_unfilled=allow_unfilled
    )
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
    return _merge_preserving_unlisted(prior, refs, set(by_id))


def _ability_detail(tick: Ticked) -> str:
    raw = dict(tick.answers).get("detail", "")
    return raw.strip() if isinstance(raw, str) else ""


def _tick_from_ability(ref: GivenAbility) -> Ticked:
    return Ticked(
        value=ref.id,
        answers=(("detail", ref.detail),) if ref.detail else (),
    )


def _ability_from_tick(ability: Ability, tick: Ticked) -> GivenAbility | None:
    detail = _ability_detail(tick)
    if ability.has_blank:
        if not detail or len(detail) > MAX_CHOICE_LENGTH:
            return None
        return GivenAbility(id=ability.id, detail=detail)
    return None if detail else GivenAbility(id=ability.id)


def _tick_ability(
    ability: Ability | None, others: tuple[Ticked, ...]
) -> FormRequest[Ticked]:
    """What ticking an Ability asks first: nothing for a plain Ability, or a
    trimmed, unique detail for one with a `{blank}`."""
    if ability is None:
        return FormRequest(
            title="Required Ability",
            asks=lambda _: Asked(
                questions=(), problem="That Ability isn't in the catalog."
            ),
            build=lambda _: Ticked(value=""),
        )
    if not ability.has_blank:
        return FormRequest(
            title=ability.unfilled(),
            asks=lambda _: Asked(questions=()),
            build=lambda _: Ticked(value=ability.id),
            confirm="Tick it",
        )
    ticked = {
        AbilityKey(each.value, _ability_detail(each))
        for each in others
        if each.value == ability.id
    }

    def asks(given: Mapping[str, Answer]) -> Asked:
        raw = given.get("detail", "")
        detail = raw.strip() if isinstance(raw, str) else ""
        problem = ""
        if not detail:
            problem = f"Say which {ability.blank}."
        elif len(detail) > MAX_CHOICE_LENGTH:
            problem = "What is chosen is too long."
        elif AbilityKey(ability.id, detail) in ticked:
            problem = f"{ability.label(detail)} is ticked already."
        which = Question(
            key="detail", label="Which one", kind="text", now="", example=WHICH
        )
        return Asked(questions=(which,), says=problem, problem=problem)

    def build(answers: Mapping[str, Answer]) -> Ticked:
        raw = answers.get("detail", "")
        detail = raw.strip() if isinstance(raw, str) else ""
        return Ticked(value=ability.id, answers=(("detail", detail),))

    return FormRequest(
        title=ability.unfilled(),
        asks=asks,
        build=build,
        confirm="Tick it",
    )


def _ask_required_abilities(
    box: Box,
    prior: tuple[GivenAbility, ...],
    catalog: Catalog,
    asking: Asking,
) -> tuple[GivenAbility, ...]:
    """Multi-select Ability picker supporting blanked Abilities via tick and
    keeping unlisted prior Abilities visible so they survive or can be removed."""
    abilities = sorted(
        (entry for entry in catalog.entries.values() if isinstance(entry, Ability)),
        key=lambda entry: (entry.unfilled().casefold(), entry.id),
    )
    by_id = {ab.id: ab for ab in abilities}
    unlisted: dict[str, tuple[GivenAbility, ...]] = {}
    for ref in prior:
        if ref.id not in by_id:
            unlisted[ref.id] = (*unlisted.get(ref.id, ()), ref)
    start_ticks = tuple(_tick_from_ability(ref) for ref in prior)
    raw = box.given.get("required_abilities", start_ticks)
    ticks = raw if isinstance(raw, tuple) else ()
    seen_keys: set[AbilityKey] = set()
    resolved: list[tuple[Ticked, GivenAbility]] = []
    for tick in ticks:
        if (ab := by_id.get(tick.value)) is not None:
            ref = _ability_from_tick(ab, tick)
        elif tick.value in unlisted:
            key = AbilityKey(tick.value, _ability_detail(tick))
            ref = next((r for r in unlisted[tick.value] if r.ability_key == key), None)
        else:
            ref = None
        if ref is None or ref.ability_key in seen_keys:
            continue
        seen_keys.add(ref.ability_key)
        resolved.append((tick, ref))
    valid_ticks = tuple(tick for tick, _ in resolved)
    refs = tuple(ref for _, ref in resolved)
    extra = tuple(
        Entry(key=ab_id, cells=(", ".join(catalog.label(r) for r in items),))
        for ab_id, items in unlisted.items()
    )
    asking.ticks["required_abilities"] = lambda value, others: _tick_ability(
        by_id.get(value), others
    )
    box.questions.append(
        Question(
            key="required_abilities",
            label="Required Abilities",
            kind="several",
            now=valid_ticks,
            listing=SectionView(
                key="required_abilities",
                title="Required Abilities",
                columns=("Name", "Type"),
                entries=(*extra, *(listed_ability(ab, catalog) for ab in abilities)),
            ),
            again=frozenset(ab.id for ab in abilities if ab.has_blank),
            may_be_empty=True,
            opens="Choose Required Abilities",
            example="None",
            ticked=", ".join(catalog.label(ref) for ref in refs),
            note="Abilities every member must also have.",
        )
    )
    return refs


def _ask_optional_sections(box: Box, old: TraditionDraft | None) -> dict[str, str]:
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
        allow_unfilled=False,
    )
    required_abilities = _ask_required_abilities(
        box, was.required_abilities if was else (), catalog, asking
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
        allow_unfilled=True,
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
        required_abilities=required_abilities,
        suggested=suggested,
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


def _unlisted_suggested(entry: MagicalTradition, catalog: Catalog) -> bool:
    for ref in entry.suggested:
        found = catalog.get(ref.id)
        if isinstance(found, VirtueOrFlaw) and found.grants.choices:
            return True
    return False


def _carried_house_picks(
    draft: TraditionDraft,
    quick_picks: tuple[Pick, ...],
    catalog: Catalog,
    box: Box,
) -> tuple[Pick, ...]:
    """Carry matching quick-form `Pick` realms/grants into `SaveTraditionAndJoin`,
    and ask a realm when a newly picked House entry requires one."""
    if not draft.house_gifts:
        return quick_picks
    by_slot = {
        pick.choice: pick for pick in quick_picks if pick.choice in HOUSE_SLOT_KEYS
    }
    carried: list[Pick] = []
    for gift in draft.house_gifts:
        prior = by_slot.get(gift.slot)
        if prior is not None and prior.entry == gift.entry:
            if prior.realm is not None or prior.gives:
                carried.append(prior)
            continue
        vf = catalog.get(gift.entry.id)
        if isinstance(vf, VirtueOrFlaw) and vf.asks_its_realm(gift.entry):
            sub = Asking(_blank_context(catalog), box.given)
            realm = sub.realm(
                vf,
                gift.entry,
                None,
                f"house_{gift.slot}:{vf.id}",
                named=unfilled(vf),
            )
            gives = sub.outright(
                vf, gift.entry, realm, None, f"house_{gift.slot}:{vf.id}"
            )
            box.questions.extend(sub.questions)
            if realm is not None or gives:
                carried.append(
                    Pick(choice=gift.slot, entry=gift.entry, realm=realm, gives=gives)
                )
    return tuple(carried)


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

        def evaluate(box: Box) -> tuple[Asking, SaveHouseRule]:
            asking = Asking(_blank_context(catalog), box.given)
            source_id = next(iter(sources), "")
            if sources:
                source_id = box.pick("source", "Source", sources, source_id)
            draft = _tradition_asked(box, None, catalog, asking)
            return asking, SaveHouseRule(
                actor=actor_for(viewer), source_id=source_id, draft=draft
            )

        def tick(
            given: Mapping[str, Answer],
            key: str,
            value: str,
            others: tuple[Ticked, ...],
        ) -> FormRequest[Ticked]:
            asking, _ = evaluate(Box(given))
            return tick_from(asking, key, value, others)

        says = (
            "This saga has no Saga sources yet, so saving makes one for it: "
            "House Rules (HR), in play."
            if not sources
            else ""
        )
        return box_request(
            "Add a Magical Tradition",
            lambda box: evaluate(box)[1],
            lambda _: Asked(questions=(), says=says),
            tick=tick,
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
        return confirm_held_edit(
            saga,
            viewer,
            catalog,
            source_id=self.source_id,
            entry_id=self.entry_id,
            name=self.name,
            fallback_names=self.names,
            command=self.command,
            body=lambda names: (
                f"Characters already belong to {self.name}:\n\n"
                f"{bulleted(names)}\n\n"
                "Their sheets won't be changed. Characters In Creation will show "
                "a ✘ check until their tradition is updated; characters In Play "
                "keep their current Virtues and Flaws."
            ),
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
            kept = kept_entry(source, self.entry_id)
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
        form_catalog = _edit_catalog(source, sources, catalog)
        was = cast("TraditionDraft", draft_of(entry))
        advice = _held_tradition_advice(name, names)
        keeps = list(unexposed_tradition_parts(entry))
        if _unlisted_suggested(entry, form_catalog):
            keeps.append("suggested entries with choices of their own")
        has_other_similar = any(
            g.or_similar for g in entry.house_gifts if g.slot != "major_virtue"
        )

        def evaluate(box: Box) -> tuple[Asking, Command | ActForm]:
            asking = Asking(_blank_context(form_catalog), box.given)
            draft = _tradition_asked(box, was, form_catalog, asking)
            if held and draft_rules_changed(was, draft):
                return asking, ConfirmTraditionEdit(
                    source_id=source.id,
                    entry_id=kept.id,
                    name=name,
                    names=names,
                    command=saving(draft),
                )
            return asking, saving(draft)

        def tick(
            given: Mapping[str, Answer],
            key: str,
            value: str,
            others: tuple[Ticked, ...],
        ) -> FormRequest[Ticked]:
            asking, _ = evaluate(Box(given))
            return tick_from(asking, key, value, others)

        def said(_box: Box) -> Asked:
            gives = (
                "This tradition has"
                if kept.delivered is None
                else "Its Content pack gives this tradition"
            )
            ending = (
                "That stays as it is while its entry stays."
                if has_other_similar
                else "That stays as it is."
            )
            passage = Passage(
                lead=f"{gives} more than this box shows: "
                f"{joined(keeps) if keeps else ''}. {ending}"
            )
            return Asked(
                questions=(),
                advice=advice,
                passages=(passage,) if keeps else (),
            )

        return box_request(heading, lambda box: evaluate(box)[1], said, tick=tick)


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

        joining_house = (
            catalog.get(self.with_house.origin or self.with_house.house)
            if self.with_house is not None
            else None
        )
        takes_house_gifts = (
            isinstance(joining_house, House) and joining_house.has_traditions
            if self.with_house is not None
            else found.character.play_state == "In Creation"
            and has_tradition_house(found.context)
        )

        def evaluate(box: Box) -> tuple[Asking, SaveTraditionAndJoin | None]:
            asking = Asking(_blank_context(catalog), box.given)
            source_id = next(iter(playing), "")
            if playing:
                source_id = box.pick("source", "Source", playing, source_id)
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
            carried = (
                _carried_house_picks(draft, self.house_picks, catalog, box)
                if takes_house_gifts
                else ()
            )
            if not playing and all_sources:
                return asking, None
            return asking, SaveTraditionAndJoin(
                actor=found.actor,
                read=found.read,
                character_id=found.character.id,
                source_id=source_id,
                draft=draft,
                with_house=self.with_house,
                house_picks=carried,
            )

        def tick(
            given: Mapping[str, Answer],
            key: str,
            value: str,
            others: tuple[Ticked, ...],
        ) -> FormRequest[Ticked]:
            asking, _ = evaluate(Box(given))
            return tick_from(asking, key, value, others)

        def said(box: Box) -> Asked:
            raw_name = box.given.get("name", self.name)
            trad_name = (
                raw_name.strip()
                if isinstance(raw_name, str) and raw_name.strip()
                else "this tradition"
            )
            if playing:
                raw_src = box.given.get("source", next(iter(playing)))
                src_id = (
                    raw_src
                    if isinstance(raw_src, str) and raw_src in playing
                    else next(iter(playing))
                )
                says = f"Saving adds {trad_name} to {playing[src_id]} and joins {who} to it."
            elif not all_sources:
                says = (
                    "This saga has no Saga sources yet, so saving makes House "
                    f"Rules (HR), in play, adds {trad_name} to it, and joins "
                    f"{who} to it."
                )
            else:
                says = ""
            return Asked(questions=(), says=says)

        return box_request(
            "Add a Magical Tradition",
            lambda box: evaluate(box)[1],
            said,
            tick=tick,
        )
