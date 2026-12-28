"""The House rules of a saga's own sources: each as a card and in full, and the
boxes that write, change and delete one.

Pattern: Strategy, as plain functions looked up by an entry's kind: what its
box asks.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Collection, Iterator, Mapping
from dataclasses import dataclass, field, replace
from typing import Final, Literal, cast

from ..catalog import (
    ABILITY_TYPES,
    LONG_TEXT,
    Ability,
    AbilityType,
    Catalog,
    CatalogEntry,
    CatalogError,
    Holding,
    Spell,
    VirtueOrFlaw,
    entries_using,
    entry_of,
    holder,
    holders,
    problem_of,
    titled,
)
from ..commands import (
    AbilityDraft,
    DeleteHouseRule,
    Draft,
    SaveHouseRule,
    SpellDraft,
    draft_of,
)
from ..records import (
    ARTS,
    FORMS,
    SUPERNATURAL_REALMS,
    TECHNIQUES,
    Art,
    Form,
    SagaSource,
    SourceEntry,
    SupernaturalRealm,
    Technique,
)
from ..rules import SIZE_POINTS, count, short_arts
from ..seats import Viewer
from ..store import SagaReads
from .entry_choices import joined, types_of
from .forms import (
    Act,
    Answer,
    AnswerKind,
    Asked,
    Choice,
    FormRequest,
    Question,
    Ticked,
    actor_for,
)
from .sheet import Entry, Fact, Passage, SectionView, Summary, with_text
from .sources import agreeing, everyone, own_source

HOUSE_RULES: Final = "house_rules"
UNREAD: Final = "✘ This version can't read it"

RuleKind = Literal["virtue", "flaw", "ability", "spell"]
#: The kinds of entry that are House rules on their own, in the order they are
#: listed. What else a Content pack brings is only under its source.
KINDS: Final[Mapping[str, RuleKind]] = {
    "Virtue": "virtue",
    "Flaw": "flaw",
    "Ability": "ability",
    "Spell": "spell",
}
#: The Ranges, Durations and Targets of DE pp. 111-114.
RANGES: Final = ("Personal", "Touch", "Eye", "Voice", "Sight", "Arcane Connection")
DURATIONS: Final = (
    "Momentary",
    "Concentration",
    "Diameter",
    "Sun",
    "Ring",
    "Moon",
    "Year",
)
TARGETS: Final = (
    "Individual",
    "Circle",
    "Part",
    "Group",
    "Room",
    "Structure",
    "Boundary",
    "Taste",
    "Touch",
    "Smell",
    "Hearing",
    "Vision",
)
#: The answer that asks for words of its own.
OTHER: Final = "other"


@dataclass(frozen=True, slots=True, kw_only=True)
class HouseRuleView:
    """One House rule in brief. What it is in full is in its entry."""

    entry: Entry
    kind: RuleKind
    #: What it is, under its name.
    line: str
    #: What it is filed under, and the abbreviation of its source.
    filed: str
    #: Its size or its level.
    badge: str
    in_play: bool
    #: Said of one that this version can't read.
    problem: str


@dataclass(frozen=True, slots=True, kw_only=True)
class _Brief:
    """What a card and the Inspector say of one kind of entry."""

    line: str
    subtitle: str
    filed: str = ""
    badge: str = ""
    facts: tuple[Fact, ...] = ()


def house_rules(
    sources: Collection[SagaSource],
    held: Mapping[str, Collection[Holding]],
    catalog: Catalog,
    runs: bool,
) -> tuple[HouseRuleView, ...]:
    """Every House rule of `sources`. `held` is who has something of each, by
    its id, with only those the viewer may know of, and `runs` whether they
    may change any."""
    found = [
        (kind, name.casefold(), _view(source, kept, held[source.id], catalog, runs))
        for source in sources
        for kept in source.entries
        for title, name in (titled(kept),)
        if (kind := [*KINDS].index(title) if title in KINDS else None) is not None
    ]
    found.sort(key=lambda each: each[:2])
    return tuple(view for _, _, view in found)


def listed_rules(rules: Collection[HouseRuleView], runs: bool) -> SectionView:
    return SectionView(
        key=HOUSE_RULES,
        title=f"House Rules ({len(rules)})",
        columns=("Name",),
        entries=tuple(rule.entry for rule in rules),
        empty="No House rules yet.",
        acts=(Act(label="Add", form=AddHouseRuleForm()),) if runs else (),
        entry_acts=("Edit", "Delete") if runs and rules else (),
    )


def _view(
    source: SagaSource,
    kept: SourceEntry,
    held: Collection[Holding],
    catalog: Catalog,
    runs: bool,
) -> HouseRuleView:
    title, name = titled(kept)
    entry, why = _read(kept)
    playing = source.prefix in catalog.packs
    names = [holder((who, having)) for who, having in held if kept in having]
    facts = (
        Fact(label="Source", value=_cited(source, entry)),
        *((Fact(label="Held by", value=", ".join(names)),) if names else ()),
    )
    if entry is None:
        brief = _Brief(line=title, subtitle=title)
        details = Summary(
            title=name, subtitle=title, facts=facts, passages=tuple(_unread(why, runs))
        )
    else:
        brief = _brief(entry)
        details = with_text(
            Summary(
                title=name,
                subtitle=brief.subtitle,
                facts=(*brief.facts, *facts),
                passages=() if playing else (_out_of_play(source, catalog),),
            ),
            entry,
        )
    kind = KINDS[title]
    form = {"source_id": source.id, "entry_id": kept.id}
    edit = Act(label="Edit", form=EditHouseRuleForm(**form))
    delete = Act(label="Delete", form=DeleteHouseRuleForm(**form))
    acts = (edit, delete) if kind in _ASKED else (delete,)
    return HouseRuleView(
        entry=Entry(
            key=kept.id, cells=(name,), details=details, acts=acts if runs else ()
        ),
        kind=kind,
        line=brief.line,
        filed="  ·  ".join(filter(None, (brief.filed, source.abbreviation))),
        badge=brief.badge,
        in_play=playing,
        problem=UNREAD if entry is None else "",
    )


def _cited(source: SagaSource, entry: CatalogEntry | None) -> str:
    """`source`, with the page `entry` gives, if any, and its book if another."""
    if entry is None or entry.citation.page is None:
        return source.title
    if entry.citation.book == source.title:
        return f"{source.title}, p. {entry.citation.page}"
    return f"{source.title} ({entry.citation.printed})"


def _read(
    kept: SourceEntry,
) -> tuple[VirtueOrFlaw | Ability | Spell | None, str]:
    """`kept` as this version reads it, or None and why it can't."""
    try:
        entry: CatalogEntry = entry_of(kept)
    except CatalogError as error:
        return None, str(error)
    return cast("VirtueOrFlaw | Ability | Spell", entry), ""


def _unread(why: str, runs: bool) -> Iterator[Passage]:
    yield Passage(
        title=UNREAD,
        lead=", so its source is out of play:",
        lines=tuple(why.split("\n")),
        problem=True,
    )
    if runs:
        yield Passage(lead="Import a mended copy of the pack, or delete it.")


def _out_of_play(source: SagaSource, catalog: Catalog) -> Passage:
    why = (
        "doesn't pass this version's checks"
        if problem_of(source, catalog)
        else "is disabled"
    )
    return Passage(lead=f"Out of play, because {source.title} {why}.")


def _brief(entry: VirtueOrFlaw | Ability | Spell) -> _Brief:
    if isinstance(entry, VirtueOrFlaw):
        return _virtue(entry)
    return _ability(entry) if isinstance(entry, Ability) else _spell(entry)


def _virtue(entry: VirtueOrFlaw) -> _Brief:
    kind, size = entry.kind.capitalize(), entry.size.capitalize()
    points, does = SIZE_POINTS[entry.size], "costs" if kind == "Virtue" else "gives"
    said = f"{does} {count(points, 'point')}" if points else "no points"
    line, often = f"{size} {kind}: {said}", ""
    if entry.most_copies != 1:
        often = ". May be taken more than once."
    asks = joined([blank.name for blank in entry.asks]) if entry.asks else ""
    return _Brief(
        line=line,
        subtitle=f"{kind}  ·  {size}",
        filed=types_of(entry),
        badge=size,
        facts=(
            Fact(label="Category", value=types_of(entry)),
            Fact(label="Points", value=f"{line}{often}"),
            *((Fact(label="Asks for", value=asks),) if asks else ()),
        ),
    )


def _ability(entry: Ability) -> _Brief:
    line = f"{_named(entry.type)} Ability"
    realm = entry.own_realm.capitalize() if entry.own_realm else ""
    without = "Can't be used" if entry.needs_experience else "Can be used"
    asks = ", ".join(entry.specialties)
    return _Brief(
        line=line,
        subtitle=line,
        filed=realm,
        facts=(
            *((Fact(label="Realm", value=realm),) if realm else ()),
            Fact(label="Without experience", value=without),
            Fact(label="Suggested specialties", value=asks),
        ),
    )


def _spell(entry: Spell) -> _Brief:
    arts = short_arts(entry.technique, entry.form, entry.requisites)
    cast_as = "Ritual" if entry.ritual else "Spell"
    level = f"Level {entry.level}"
    return _Brief(
        line=f"{arts} {cast_as}  ·  {entry.range}, {entry.duration}, {entry.target}",
        subtitle=f"{arts}  ·  {level}",
        badge=level,
        facts=(
            Fact(label="Range", value=entry.range),
            Fact(label="Duration", value=entry.duration),
            Fact(label="Target", value=entry.target),
            *((Fact(label="Ritual", value="Yes"),) if entry.ritual else ()),
        ),
    )


def _named(key: str) -> str:
    return key.replace("_", " ").title()


@dataclass(slots=True)
class _Box:
    """The questions a box asks, given its answers so far.

    Pattern: Builder. Each method asks one thing and gives its answer.
    """

    given: Mapping[str, Answer]
    questions: list[Question] = field(default_factory=list[Question])
    #: The first thing wrong with the answers; empty while nothing is.
    problem: str = ""

    def words(
        self,
        key: str,
        label: str,
        start: str,
        kind: AnswerKind = "text",
        *,
        example: str = "",
        note: str = "",
        beside: str = "",
        missing: str = "",
    ) -> str:
        """What is typed. `missing` is what is wrong with nothing."""
        answer = self.given.get(key, start)
        said = answer if isinstance(answer, str) else start
        self.questions.append(
            Question(
                key=key,
                label=label,
                kind=kind,
                now=said,
                example=example,
                note=note,
                beside=beside,
            )
        )
        if key in self.given and missing and not said.strip():
            self.wrong(missing)
        return said.strip()

    def yes(self, key: str, label: str, start: bool, note: str = "") -> bool:
        now = self.given.get(key, start) is True
        self.questions.append(
            Question(key=key, label=label, kind="yes_no", now=now, note=note)
        )
        return now

    def pick(
        self, key: str, label: str, names: Mapping[str, str], start: str = ""
    ) -> str:
        """The key of `names` picked, or nothing until one is."""
        answer = self.given.get(key, start)
        now = answer if isinstance(answer, str) and answer in names else ""
        choices = tuple(Choice(value=k, label=name) for k, name in names.items())
        self.questions.append(
            Question(key=key, label=label, kind="pick", now=now, choices=choices)
        )
        return now

    def level(self, start: int) -> int:
        answer = self.given.get("level", start)
        now = answer if type(answer) is int else start
        self.questions.append(
            Question(key="level", label="Level", kind="number", now=now)
        )
        if now < 1:
            self.wrong("Level is 1 or more.")
        return now

    def requisites(
        self, start: tuple[Art, ...], own: Collection[str]
    ) -> tuple[Art, ...]:
        """The Arts ticked, none of them one of the spell's `own`. Those of
        `start` keep their order."""
        answer = self.given.get("requisites", tuple(Ticked(value=a) for a in start))
        ticks = answer if isinstance(answer, tuple) else ()
        left: list[Art] = [art for art in ARTS if art not in own]
        ticks = tuple(tick for tick in ticks if tick.value in left)
        chosen = {tick.value for tick in ticks}
        arts: tuple[Art, ...] = tuple(
            art for art in dict.fromkeys((*start, *left)) if art in chosen
        )
        rows = tuple(
            Entry(
                key=art,
                cells=(art.capitalize(), "Technique" if art in TECHNIQUES else "Form"),
            )
            for art in left
        )
        self.questions.append(
            Question(
                key="requisites",
                label="Requisites",
                kind="several",
                now=ticks,
                listing=SectionView(
                    key="requisites",
                    title="Requisites",
                    columns=("Name", "Sort"),
                    entries=rows,
                ),
                may_be_empty=True,
                opens="Choose Requisites",
                example="None",
                ticked=", ".join(map(str.capitalize, arts)),
            )
        )
        return arts

    def one_of(self, key: str, label: str, usual: tuple[str, ...], start: str) -> str:
        """One of the `usual`, or words of the spell's own."""
        names = {**{each: each for each in usual}, OTHER: "Other…"}
        own = "" if start in usual else start
        picked = self.pick(key, label, names, OTHER if own else start)
        if picked != OTHER:
            return picked
        return self.words(
            f"{key}_words",
            f"Which {label}",
            own,
            example="As the spell says it",
            missing=f"Say which {label}.",
        )

    def described(self, was: Draft | None) -> tuple[int | None, str, str]:
        """Its page, its text, and the summary of a long one."""
        start = str(was.page) if was and was.page else ""
        beside = "Only if it is printed somewhere."
        said = self.words("page", "Page", start, "short_text", beside=beside)
        page = int(said) if said.isascii() and said.isdigit() else None
        if said and not page:
            self.wrong("Page is a whole number, or nothing.")
        text = self.words("text", "Description", was.text if was else "", "long_text")
        if len(text) <= LONG_TEXT:
            return page, text, ""
        summary = self.words(
            "summary",
            "Summary",
            was.summary if was else "",
            "long_text",
            note=f"The description is {len(text)} characters. Past {LONG_TEXT}, "
            "this shows first, with the whole text under More.",
            missing="Write a Summary.",
        )
        if len(summary) > LONG_TEXT:
            self.wrong(
                f"The Summary is {len(summary)} characters. Keep it to {LONG_TEXT}."
            )
        return page, text, summary

    def wrong(self, why: str) -> None:
        self.problem = self.problem or f"✘ {why}"


def _ability_asked(box: _Box, was: Draft | None) -> AbilityDraft:
    old = was if isinstance(was, AbilityDraft) else None
    name = box.words(
        "name",
        "Name",
        old.name if old else "",
        example="e.g. Fen Lore",
        note="For one with a choice in it, put the choice in braces, as in "
        "Fen Lore: {fen}.",
        missing="Give it a name.",
    )
    first: AbilityType = old.type if old else "general"
    # Spell Mastery is one Ability for each spell, which nobody writes.
    types = {t: _named(t) for t in ABILITY_TYPES if t in (first, *_WRITTEN)}
    picked = box.pick("type", "Type", types, first)
    kind = cast("AbilityType", picked or first)
    needs = box.yes(
        "needs_experience",
        "Needs experience",
        old.needs_experience if old else kind in ("academic", "arcane", "supernatural"),
        "Ticked, a character with no experience in it can't use it at all.",
    )
    specialties = box.words(
        "specialties",
        "Suggested specialties",
        ", ".join(old.specialties) if old else "",
        example="e.g. reeds, causeways",
        note="With a comma between each.",
    )
    language: bool | None = None
    realm: SupernaturalRealm | None = None
    virtue: Literal["major", "minor"] | None = None
    if kind == "general":
        language = box.yes(
            "is_language",
            "Language",
            bool(old and old.is_language),
            "Its score is how well a language is known.",
        )
    elif kind == "supernatural":
        realms = {each: each.capitalize() for each in SUPERNATURAL_REALMS}
        at = box.pick("realm", "Realm", realms, (old and old.realm) or "magic")
        realm = next((each for each in SUPERNATURAL_REALMS if each == at), None)
        if old is None and box.yes(
            "with_virtue",
            "Also add its Supernatural Virtue",
            True,
            "Characters take the Ability through this Virtue. It has the same name "
            "and realm.",
        ):
            sizes = {"major": "Major", "minor": "Minor"}
            size = box.pick("virtue_size", "The Virtue's size", sizes, "major")
            virtue = "minor" if size == "minor" else "major"
    page, text, summary = box.described(was)
    return AbilityDraft(
        name=name,
        type=kind,
        needs_experience=needs,
        specialties=_listed(specialties, old.specialties if old else ()),
        is_language=language,
        realm=realm,
        page=page,
        text=text,
        summary=summary,
        virtue=virtue,
    )


def _listed(said: str, before: Collection[str]) -> tuple[str, ...]:
    """What `said` lists with a comma between each. One of `before` that has a
    comma of its own stays whole."""
    whole = sorted((each for each in before if "," in each), key=len, reverse=True)
    ways = [*(rf"{re.escape(each)}(?=\s*(?:,|$))" for each in whole), "[^,]+"]
    found = re.findall(rf"(?:^|,)\s*({'|'.join(ways)})", said)
    return tuple(filter(None, map(str.strip, found)))


#: The types of Ability a House rule may be of.
_WRITTEN: Final = ("general", "academic", "arcane", "martial", "supernatural")


def _spell_asked(box: _Box, was: Draft | None) -> SpellDraft:
    old = was if isinstance(was, SpellDraft) else None
    name = box.words(
        "name",
        "Name",
        old.name if old else "",
        example="e.g. The Wandering Mist",
        missing="Give it a name.",
    )
    arts = {art: art.capitalize() for art in ARTS}
    technique = box.pick(
        "technique",
        "Technique",
        {art: arts[art] for art in TECHNIQUES},
        old.technique if old else "",
    )
    form = box.pick(
        "form", "Form", {art: arts[art] for art in FORMS}, old.form if old else ""
    )
    requisites = box.requisites(old.requisites if old else (), (technique, form))
    level = box.level(old.level if old else 5)
    reach = box.one_of("range", "Range", RANGES, old.range if old else "Voice")
    lasts = box.one_of(
        "duration", "Duration", DURATIONS, old.duration if old else "Momentary"
    )
    target = box.one_of(
        "target", "Target", TARGETS, old.target if old else "Individual"
    )
    ritual = box.yes("ritual", "Ritual", bool(old and old.ritual))
    page, text, summary = box.described(was)
    return SpellDraft(
        name=name,
        technique=cast("Technique", technique),
        form=cast("Form", form),
        requisites=requisites,
        level=level,
        range=reach,
        duration=lasts,
        target=target,
        ritual=ritual,
        page=page,
        text=text,
        summary=summary,
    )


#: What asks for each kind of House rule that a box writes.
_ASKED: Final[Mapping[RuleKind, Callable[[_Box, Draft | None], Draft]]] = {
    "ability": _ability_asked,
    "spell": _spell_asked,
}


def _ticking(value: str) -> FormRequest[Ticked]:
    return FormRequest(
        title=value.capitalize(),
        asks=lambda _: Asked(questions=()),
        build=lambda _: Ticked(value=value),
    )


def _box_request(
    title: str,
    asks: Callable[[_Box], SaveHouseRule | None],
    said: Callable[[_Box], Asked],
) -> FormRequest:
    """A box that asks what `asks` does and makes the Command it gives, saying
    what `said` has beside the questions."""

    def asked(given: Mapping[str, Answer]) -> Asked:
        box = _Box(given)
        asks(box)
        beside = said(box)
        return replace(beside, questions=tuple(box.questions), problem=box.problem)

    def build(answers: Mapping[str, Answer]) -> SaveHouseRule:
        command = asks(_Box(answers))
        if command is None:
            raise ValueError("What to write is still to be picked.")
        return command

    return FormRequest(
        title=title,
        asks=asked,
        build=build,
        tick=lambda _given, _key, value, _others: _ticking(value),
        confirm="Save",
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class AddHouseRuleForm:
    """What a new House rule says, and which source it goes in."""

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        if viewer.role != "storyguide":
            return None
        sources = {source.id: source.title for source in saga.saga_sources()}

        def asks(box: _Box) -> SaveHouseRule | None:
            picked = box.pick("kind", "Kind", {k: k.capitalize() for k in _ASKED})
            if not picked:
                return None
            source_id = next(iter(sources), "")
            if sources:
                source_id = box.pick("source", "Source", sources, source_id)
            draft = _ASKED[cast("RuleKind", picked)](box, None)
            return SaveHouseRule(
                actor=actor_for(viewer), source_id=source_id, draft=draft
            )

        says = (
            "This saga has no Saga sources yet, so saving makes one for it: House "
            "Rules (HR), in play."
        )
        said = Asked(questions=(), says="" if sources else says)
        return _box_request("Add a House Rule", asks, lambda _: said)


@dataclass(frozen=True, slots=True, kw_only=True)
class EditHouseRuleForm:
    """What the House rule is to say. One this version can't read is refused at
    once, before anything is typed."""

    source_id: str
    entry_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        source = own_source(saga.saga_sources(), viewer, self.source_id)
        kept = _kept(source, self.entry_id)
        if source is None or kept is None:
            return None
        kind, name = titled(kept)
        ask = _ASKED.get(KINDS.get(kind, "virtue"))
        if ask is None:
            return None
        entry, _ = _read(kept)

        def saving(draft: Draft) -> SaveHouseRule:
            return SaveHouseRule(
                actor=actor_for(viewer),
                source_id=source.id,
                entry_id=kept.id,
                instead_of=kept.entry,
                draft=draft,
            )

        heading = f"Edit {name}"
        if not isinstance(entry, Ability | Spell):
            as_it_is = AbilityDraft(name=name, type="general", needs_experience=False)
            return agreeing(heading, "", saving(as_it_is), "Save")
        was = draft_of(entry)

        def said(box: _Box) -> Asked:
            keeps = [*_unasked(entry, box)] if isinstance(entry, Ability) else []
            gives = "Its Content pack gives this Ability"
            if kept.delivered is None:
                gives = "This Ability has"
            passage = Passage(
                lead=f"{gives} more than this box shows: "
                f"{joined(keeps) if keeps else ''}. That stays as it is."
            )
            return Asked(questions=(), passages=(passage,) if keeps else ())

        return _box_request(heading, lambda box: saving(ask(box, was)), said)


def _unasked(ability: Ability, box: _Box) -> Iterator[str]:
    """What `ability` says that `box` doesn't ask."""
    kind = next(each.now for each in box.questions if each.key == "type")
    if ability.takes_specialization is not None:
        yield "whether it takes a specialty"
    if ability.house:
        yield "which House learns it"
    if ability.is_language and kind != "general":
        yield "that it is a language"
    if ability.never_rolled:
        yield "that it is never rolled"
    if ability.protects_from_the_gift:
        yield "that it protects from The Gift"
    if ability.may_penetrate and kind == "supernatural":
        yield "that it may have to penetrate Magic Resistance"
    if ability.opened_by_penetrating:
        yield "that a power which penetrates opens it"
    if ability.not_applied:
        yield "what of its text is left to you"


@dataclass(frozen=True, slots=True, kw_only=True)
class DeleteHouseRuleForm:
    """Whether to delete the House rule. One in use is refused."""

    source_id: str
    entry_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        with saga.snapshot():
            sources = saga.saga_sources()
            source = own_source(sources, viewer, self.source_id)
            kept = _kept(source, self.entry_id)
            if source is None or kept is None:
                return None
            alone = replace(source, entries=(kept,), deleted_ids=())
            in_use = holders(everyone(saga), alone, catalog) or entries_using(
                kept.id, sources, catalog
            )
        _, name = titled(kept)
        title, says = f"Delete {name}", ""
        if not in_use:
            title, says = f"{title}?", f"{name} leaves this saga. No character has it."
        command = DeleteHouseRule(
            actor=actor_for(viewer),
            source_id=source.id,
            entry_id=kept.id,
            instead_of=kept.entry,
        )
        return agreeing(title, says, command, "Delete")


def _kept(source: SagaSource | None, entry_id: str) -> SourceEntry | None:
    entries = source.entries if source else ()
    return next((each for each in entries if each.id == entry_id), None)
