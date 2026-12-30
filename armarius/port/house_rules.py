"""The House rules of a saga's own sources: each as a card and in full, and the
boxes that write, change and delete one.

Pattern: Strategy, as plain functions looked up by an entry's kind: what its
box asks.
"""

from __future__ import annotations

from collections.abc import Callable, Collection, Iterator, Mapping
from dataclasses import dataclass, field, replace
from typing import Final, Literal, cast, get_args

from ..catalog import (
    ABILITY_TYPES,
    LONG_TEXT,
    Ability,
    AbilityType,
    Armor,
    Catalog,
    CatalogEntry,
    CatalogError,
    Holding,
    MagicalTradition,
    Spell,
    VirtueKind,
    VirtueOrFlaw,
    Weapon,
    bulleted,
    entries_using,
    entry_fields,
    entry_of,
    holder,
    holders,
    is_house_rule,
    problem_of,
    titled,
    told_of,
)
from ..commands import (
    AbilityDraft,
    Command,
    DeleteHouseRule,
    Draft,
    MoveHouseRules,
    MovingEntry,
    SaveHouseRule,
    SeenEntry,
    SpellDraft,
    VirtueFlawDraft,
    draft_of,
    draft_rules_changed,
    unexposed_virtue_parts,
)
from ..records import (
    ARTS,
    FORMS,
    SUPERNATURAL_REALMS,
    TECHNIQUES,
    Art,
    Character,
    Form,
    SagaSource,
    SourceEntry,
    SupernaturalRealm,
    Technique,
)
from ..rules import SIZE_POINTS, count, short_arts
from ..seats import Viewer, can_read, readable
from ..store import SagaReads
from .description import tradition_summary
from .entry_choices import by_name, joined, types_of
from .forms import (
    Act,
    ActForm,
    Answer,
    AnswerKind,
    Asked,
    Choice,
    FormRequest,
    Question,
    Ticked,
    actor_for,
)
from .gear_form import (
    armor_asked,
    armor_facts,
    weapon_asked,
    weapon_facts,
    weapon_line,
)
from .sheet import Entry, Fact, Passage, SectionView, Summary, with_text
from .sources import agreeing, everyone, own_source, why_not_played
from .virtue_form import listed, virtue_asked, virtue_tick

HOUSE_RULES: Final = "house_rules"
UNREAD: Final = "✘ This version can't read it"

RuleKind = Literal["virtue", "flaw", "ability", "spell", "weapon", "armor"]
#: An entry of one of those kinds.
_Read = VirtueOrFlaw | Ability | Spell | Weapon | Armor
GearKind = Literal["weapon", "armor"]
#: A kind whose box is opened for it alone.
FixedKind = Literal["spell"] | GearKind
#: The kinds of entry that are House rules on their own, in the order they are
#: listed. What else a Content pack brings is only under its source.
KINDS: Final[Mapping[str, RuleKind]] = {
    "Virtue": "virtue",
    "Flaw": "flaw",
    "Ability": "ability",
    "Spell": "spell",
    "Weapon": "weapon",
    "Armor": "armor",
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


def is_listed(kept: SourceEntry) -> bool:
    """Whether the saga's screens list `kept` as something that can be moved.
    Weapons and armor have forms but no place on a screen."""
    kind = KINDS.get(titled(kept)[0])
    return is_house_rule(kept) and kind not in get_args(GearKind)


def listed_rules(
    rules: Collection[HouseRuleView], runs: bool, *, may_move: bool = False
) -> SectionView:
    return SectionView(
        key=HOUSE_RULES,
        title=f"House Rules ({len(rules)})",
        columns=("Name",),
        entries=tuple(rule.entry for rule in rules),
        empty="No House rules yet.",
        acts=(Act(label="Add", form=AddHouseRuleForm()),) if runs else (),
        entry_acts=("Edit", "Delete") if runs and rules else (),
        then=(Act(label="Move to Source", form=MoveHouseRulesForm()),)
        if may_move
        else (),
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
        Fact(label="Source", value=_cited(source, entry, catalog)),
        *((Fact(label="Held by", value=", ".join(names)),) if names else ()),
    )
    out = why_not_played(source, catalog)
    if entry is None:
        brief = _Brief(line=title, subtitle=title)
        details = Summary(
            title=name, subtitle=title, facts=facts, passages=tuple(_unread(why, runs))
        )
    else:
        brief = _brief(entry, catalog)
        details = with_text(
            Summary(
                title=name,
                subtitle=brief.subtitle,
                facts=(*brief.facts, *facts),
                passages=() if playing else (Passage(lead=out),),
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


def _cited(source: SagaSource, entry: CatalogEntry | None, catalog: Catalog) -> str:
    """`source`, with the page `entry` gives, if any, and its book if another."""
    if entry is None or entry.citation.page is None:
        return source.title
    if entry.citation.book == source.title:
        return f"{source.title}, p. {entry.citation.page}"
    return f"{source.title} ({catalog.cite_book(entry.citation)})"


def _read(
    kept: SourceEntry,
) -> tuple[_Read | None, str]:
    """`kept` as this version reads it, or None and why it can't. An entry of
    any other kind is None with nothing said."""
    try:
        entry: CatalogEntry = entry_of(kept)
    except CatalogError as error:
        return None, str(error)
    return (entry, "") if isinstance(entry, _Read) else (None, "")


def _unread(why: str, runs: bool) -> Iterator[Passage]:
    yield Passage(
        title=UNREAD,
        lead=", so its source is out of play:",
        lines=tuple(why.split("\n")),
        problem=True,
    )
    if runs:
        yield Passage(lead="Import a mended copy of the pack, or delete it.")


def _brief(entry: _Read, catalog: Catalog) -> _Brief:
    if isinstance(entry, VirtueOrFlaw):
        return _virtue(entry)
    if isinstance(entry, Weapon):
        line = weapon_line(entry)
        return _Brief(line=line, subtitle=line, facts=weapon_facts(entry, catalog))
    if isinstance(entry, Armor):
        return _Brief(line="Armor", subtitle="Armor", facts=armor_facts(entry))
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


def spell_parameter_facts(spell: Spell) -> tuple[Fact, ...]:
    """Range, Duration, Target, optional Requisites and Ritual facts for a spell."""
    facts = [
        Fact(label="Range", value=spell.range),
        Fact(label="Duration", value=spell.duration),
        Fact(label="Target", value=spell.target),
    ]
    if spell.requisites:
        reqs = ", ".join(art.capitalize() for art in spell.requisites)
        facts.append(Fact(label="Requisites", value=reqs))
    if spell.ritual:
        facts.append(Fact(label="Ritual", value="Yes"))
    return tuple(facts)


def _spell(entry: Spell) -> _Brief:
    arts = short_arts(entry.technique, entry.form, entry.requisites)
    cast_as = "Ritual" if entry.ritual else "Spell"
    level = f"Level {entry.level}"
    return _Brief(
        line=f"{arts} {cast_as}  ·  {entry.range}, {entry.duration}, {entry.target}",
        subtitle=f"{arts}  ·  {level}",
        badge=level,
        facts=spell_parameter_facts(entry),
    )


def _named(key: str) -> str:
    return key.replace("_", " ").title()


@dataclass(slots=True)
class Box:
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

    def pick[K: str](
        self,
        key: str,
        label: str,
        names: Mapping[K, str],
        start: str = "",
        *,
        note: str = "",
    ) -> str:
        """The key of `names` picked, or nothing until one is."""
        answer = self.given.get(key, start)
        choices = tuple(Choice(value=k, label=name) for k, name in names.items())
        valid = {k for k in names}
        now = answer if isinstance(answer, str) and answer in valid else ""
        self.questions.append(
            Question(
                key=key,
                label=label,
                kind="pick",
                now=now,
                choices=choices,
                note=note,
            )
        )
        return now

    def number(self, key: str, label: str, start: int, *, note: str = "") -> int:
        answer = self.given.get(key, start)
        now = answer if type(answer) is int else start
        self.questions.append(
            Question(key=key, label=label, kind="number", now=now, note=note)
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

    def described(
        self, was: Draft | None, *, example: str = ""
    ) -> tuple[int | None, str, str]:
        """Its page, its text, and the summary of a long one."""
        start = str(was.page) if was and was.page else ""
        beside = "Only if it is printed somewhere."
        said = self.words("page", "Page", start, "short_text", beside=beside)
        page = int(said) if said.isascii() and said.isdigit() else None
        if said and not page:
            self.wrong("Page is a whole number, or nothing.")
        text = self.words(
            "text", "Description", was.text if was else "", "long_text", example=example
        )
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


def _ability_asked(box: Box, was: Draft | None) -> AbilityDraft:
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
        specialties=listed(specialties, old.specialties if old else ()),
        is_language=language,
        realm=realm,
        page=page,
        text=text,
        summary=summary,
        virtue=virtue,
    )


#: The types of Ability a House rule may be of.
_WRITTEN: Final = ("general", "academic", "arcane", "martial", "supernatural")


def _spell_asked(box: Box, was: Draft | None) -> SpellDraft:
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


def _virtue_asker(
    kind: Literal["virtue", "flaw"],
) -> Callable[[Box, Draft | None, Catalog, bool, str, VirtueOrFlaw | None], Draft]:
    def ask(
        box: Box,
        was: Draft | None,
        catalog: Catalog,
        adding: bool,
        editing_id: str,
        entry: VirtueOrFlaw | None,
    ) -> VirtueFlawDraft:
        return virtue_asked(
            box,
            was,
            catalog,
            adding=adding,
            kind=kind,
            editing_id=editing_id,
            entry=entry,
        )

    return ask


#: What asks for each kind of House rule that a box writes, in `KINDS` order.
_ASKED: Final[
    Mapping[
        RuleKind,
        Callable[[Box, Draft | None, Catalog, bool, str, VirtueOrFlaw | None], Draft],
    ]
] = {
    "virtue": _virtue_asker("virtue"),
    "flaw": _virtue_asker("flaw"),
    "ability": lambda box, was, _cat, _add, _eid, _entry: _ability_asked(box, was),
    "spell": lambda box, was, _cat, _add, _eid, _entry: _spell_asked(box, was),
    "weapon": lambda box, was, cat, _add, _eid, _entry: weapon_asked(box, was, cat),
    "armor": lambda box, was, _cat, _add, _eid, _entry: armor_asked(box, was),
}
#: What the Kind picker offers. Weapons and armor have forms but no place on a
#: screen.
_OFFERED: Final = tuple(kind for kind in _ASKED if kind not in get_args(GearKind))
#: What each box for one kind is called, and where what it adds appears.
_ALONE: Final[Mapping[FixedKind, tuple[str, str]]] = {
    "spell": ("Add a Spell", "Spells"),
    "weapon": ("Add a Weapon", "pickers"),
    "armor": ("Add Armor", "pickers"),
}


def _ticking(value: str) -> FormRequest[Ticked]:
    return FormRequest(
        title=value.capitalize(),
        asks=lambda _: Asked(questions=()),
        build=lambda _: Ticked(value=value),
    )


def box_request[Built](
    title: str,
    asks: Callable[[Box], Built | None],
    said: Callable[[Box], Asked],
    tick: Callable[
        [Mapping[str, Answer], str, str, tuple[Ticked, ...]], FormRequest[Ticked]
    ]
    | None = None,
) -> FormRequest[Built]:
    """A box that asks what `asks` does and makes the Command or next form it
    gives, saying what `said` has beside the questions."""

    def asked(given: Mapping[str, Answer]) -> Asked:
        box = Box(given)
        asks(box)
        beside = said(box)
        return replace(beside, questions=tuple(box.questions), problem=box.problem)

    def build(answers: Mapping[str, Answer]) -> Built:
        built = asks(Box(answers))
        if built is None:
            raise ValueError("What to write is still to be picked.")
        return built

    return FormRequest(
        title=title,
        asks=asked,
        build=build,
        tick=tick or (lambda _given, _key, value, _others: _ticking(value)),
        confirm="Save",
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class AddHouseRuleForm:
    """What a new House rule says, and which source it goes in. With a `kind`,
    the Kind picker is skipped."""

    kind: FixedKind | None = None

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        if viewer.role != "storyguide":
            return None
        own = saga.saga_sources()
        sources = {source.id: source.title for source in own}
        default_source = next(
            (source.id for source in own if source.prefix in catalog.packs),
            next(iter(sources), ""),
        )

        def asks(box: Box) -> SaveHouseRule | None:
            if self.kind is None:
                picked = box.pick("kind", "Kind", {k: k.capitalize() for k in _OFFERED})
                if not picked:
                    return None
                chosen = cast("RuleKind", picked)
            else:
                chosen = self.kind
            source_id = default_source
            if sources:
                source_id = box.pick("source", "Source", sources, source_id)
            draft = _ASKED[chosen](box, None, catalog, True, "", None)
            return SaveHouseRule(
                actor=actor_for(viewer), source_id=source_id, draft=draft
            )

        def tick(
            given: Mapping[str, Answer],
            key: str,
            value: str,
            _others: tuple[Ticked, ...],
        ) -> FormRequest[Ticked]:
            chosen = self.kind or given.get("kind")
            if chosen in get_args(VirtueKind):
                return virtue_tick(given, key, value, catalog)
            return _ticking(value)

        heading, where = (
            _ALONE[self.kind] if self.kind else ("Add a House Rule", "pickers")
        )
        says = (
            "This saga has no Saga sources yet, so saving makes one for it: House "
            "Rules (HR), in play."
        )
        by_id = {source.id: source for source in own}

        def said(box: Box) -> Asked:
            if not sources:
                return Asked(questions=(), says=says)
            chosen_id = str(box.given.get("source", default_source))
            target = by_id.get(chosen_id)
            if target is not None and target.prefix not in catalog.packs:
                if problem_of(target, catalog):
                    tail = (
                        "until that is fixed and it is put in play on Books."
                        if not target.in_play
                        else "until that is fixed on Books."
                    )
                    advice = (
                        f"☞ {why_not_played(target, catalog)} "
                        f"This won't appear in {where} {tail}"
                    )
                elif target.in_play:
                    advice = (
                        f"☞ {why_not_played(target, catalog)} "
                        f"This won't appear in {where} until that is fixed on Books."
                    )
                else:
                    advice = (
                        f"☞ {target.title} is disabled, so this won't appear in "
                        f"{where} until it is put in play on Books."
                    )
                return Asked(questions=(), advice=advice)
            return Asked(questions=())

        return box_request(heading, asks, said, tick=tick)


def _propagation(*, is_virtue: bool) -> str:
    grants = " (new grants apply when taken again)" if is_virtue else ""
    return (
        f"Saving applies updated rules across the saga{grants} without "
        "rewriting their sheets. If their choices no longer fit, characters "
        "In Creation will show a ✘ until updated; characters In Play keep "
        "what they have."
    )


def confirm_held_edit(
    saga: SagaReads,
    viewer: Viewer,
    catalog: Catalog,
    *,
    source_id: str,
    entry_id: str,
    name: str,
    fallback_names: tuple[str, ...],
    command: SaveHouseRule,
    body: Callable[[tuple[str, ...]], str],
) -> FormRequest | None:
    """Refresh held-member disclosure under a snapshot, stamp `confirm_at`, and
    build the 'Save anyway' confirmation request."""
    if viewer.role != "storyguide":
        return None
    names = fallback_names
    with saga.snapshot():
        confirm_at = saga.change_counter
        source = own_source(saga.saga_sources(), viewer, source_id)
        kept = kept_entry(source, entry_id)
        if source is not None and kept is not None:
            alone = replace(source, entries=(kept,), deleted_ids=())
            live = holders(everyone(saga), alone, catalog)
            if live:
                names = told_of(live, lambda who: can_read(viewer, who), holder)
    return agreeing(
        f"Save changes to {name}?",
        body(names),
        replace(command, confirm_at=confirm_at),
        "Save anyway",
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class ConfirmHouseRuleEdit:
    """Warn of every character holding a House rule before applying a rule
    change across the saga."""

    source_id: str
    entry_id: str
    name: str
    is_virtue: bool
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
                f"Characters already have {self.name}:\n\n"
                f"{bulleted(names)}\n\n"
                f"{_propagation(is_virtue=self.is_virtue)}"
            ),
        )


def _held_advice(name: str, names: tuple[str, ...], *, is_virtue: bool) -> str:
    if not names:
        return ""
    who = ", ".join(
        each[0].lower() + each[1:] if each.startswith("A character ") else each
        for each in names
    )
    return f"☞ Characters have {name} ({who}). {_propagation(is_virtue=is_virtue)}"


@dataclass(frozen=True, slots=True, kw_only=True)
class EditHouseRuleForm:
    """What the House rule is to say. One this version can't read is refused at
    once, before anything is typed."""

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
        kind, name = titled(kept)
        ask = _ASKED.get(KINDS.get(kind, "virtue"))
        if ask is None:
            return None
        entry, _ = _read(kept)
        names = told_of(held, lambda who: can_read(viewer, who), holder)

        def saving(draft: Draft) -> SaveHouseRule:
            return SaveHouseRule(
                actor=actor_for(viewer),
                source_id=source.id,
                entry_id=kept.id,
                instead_of=kept.entry,
                draft=draft,
            )

        called = _called(catalog, kept, name)
        heading = f"Edit {called}"
        if entry is None:
            as_it_is = AbilityDraft(name=name, type="general", needs_experience=False)
            return agreeing(heading, "", saving(as_it_is), "Save")
        was = draft_of(entry)
        is_virtue = isinstance(entry, VirtueOrFlaw)
        advice = _held_advice(called, names, is_virtue=is_virtue)

        def asks(box: Box) -> Command | ActForm:
            vf_entry = entry if isinstance(entry, VirtueOrFlaw) else None
            draft = ask(box, was, catalog, False, kept.id, vf_entry)
            if held and draft_rules_changed(was, draft):
                return ConfirmHouseRuleEdit(
                    source_id=source.id,
                    entry_id=kept.id,
                    name=called,
                    is_virtue=is_virtue,
                    names=names,
                    command=saving(draft),
                )
            return saving(draft)

        def said(box: Box) -> Asked:
            keeps: list[str] = []
            if isinstance(entry, Ability):
                keeps = [*_unasked(entry, box)]
            elif isinstance(entry, VirtueOrFlaw):
                keeps = [*unexposed_virtue_parts(entry)]
            gives = (
                f"This {kind} has"
                if kept.delivered is None
                else f"Its Content pack gives this {kind}"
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

        def tick(
            given: Mapping[str, Answer],
            key: str,
            value: str,
            _others: tuple[Ticked, ...],
        ) -> FormRequest[Ticked]:
            if isinstance(was, VirtueFlawDraft):
                return virtue_tick(given, key, value, catalog, was)
            return _ticking(value)

        return box_request(heading, asks, said, tick=tick)


def _unasked(ability: Ability, box: Box) -> Iterator[str]:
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
            kept = kept_entry(source, self.entry_id)
            if source is None or kept is None:
                return None
            alone = replace(source, entries=(kept,), deleted_ids=())
            in_use = holders(everyone(saga), alone, catalog) or entries_using(
                kept.id, sources, catalog
            )
        name = _called(catalog, kept, titled(kept)[1])
        is_tradition = entry_fields(kept.entry).get("kind") == "magical_tradition"
        title, says = f"Delete {name}", ""
        if not in_use:
            nobody = (
                "No character belongs to it."
                if is_tradition
                else "No character has it."
            )
            title, says = f"{title}?", f"{name} leaves this saga. {nobody}"
        command = DeleteHouseRule(
            actor=actor_for(viewer),
            source_id=source.id,
            entry_id=kept.id,
            instead_of=SeenEntry.of(kept),
        )
        return agreeing(title, says, command, "Delete")


def _called(catalog: Catalog, kept: SourceEntry, name: str) -> str:
    """`name`, with the tier of a Virtue or Flaw that needs it said."""
    entry, _ = _read(kept)
    if not isinstance(entry, VirtueOrFlaw):
        return name
    return catalog.with_tier(entry, name)


def kept_entry(source: SagaSource | None, entry_id: str) -> SourceEntry | None:
    entries = source.entries if source else ()
    return next((each for each in entries if each.id == entry_id), None)


@dataclass(frozen=True, slots=True, kw_only=True)
class MoveHouseRulesForm:
    """Move unheld, unreferenced House rules into another Saga source in one
    batch: choose the destination, then tick entries from a searchable list."""

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        if viewer.role != "storyguide":
            return None
        with saga.snapshot():
            sources = saga.saga_sources()
            if len(sources) < 2:
                return None
            seen = readable(saga, Character, viewer)
        held = {source.id: holders(seen, source, catalog) for source in sources}
        rows = _movable_rows(sources, held, catalog)
        if not rows:
            return None
        by_source = {source.id: source for source in sources}
        by_entry = {kept.id: (source, kept, name) for source, kept, _, name, _ in rows}
        dest_choices = tuple(
            Choice(value=s.id, label=f"{s.title} ({s.abbreviation})") for s in sources
        )
        default_dest = next(
            (s.id for s in sources if any(src.id != s.id for src, *_ in rows)),
            sources[0].id,
        )

        def asks(given: Mapping[str, Answer]) -> Asked:
            raw_dest = given.get("dest", default_dest)
            dest_id = (
                raw_dest
                if isinstance(raw_dest, str) and raw_dest in by_source
                else default_dest
            )
            dest = by_source[dest_id]
            dest_q = Question(
                key="dest",
                label="Move to",
                kind="pick",
                now=dest_id,
                choices=dest_choices,
            )
            eligible = [row for row in rows if row[0].id != dest_id]
            if not eligible:
                return Asked(
                    questions=(dest_q,),
                    problem=f"Every House rule is already in {dest.title}.",
                )
            eligible_ids = {kept.id for _, kept, *_ in eligible}
            raw_ticks = given.get("entries", ())
            ticks = (
                tuple(t for t in raw_ticks if t.value in eligible_ids)
                if isinstance(raw_ticks, tuple)
                else ()
            )
            listing = SectionView(
                key="House rules",
                title="House Rules",
                columns=("Name", "Kind", "Source"),
                entries=tuple(
                    Entry(
                        key=kept.id,
                        cells=(name, title, src.abbreviation),
                        details=details,
                    )
                    for src, kept, title, name, details in eligible
                ),
            )
            ticked_names = ", ".join(by_entry[t.value][2] for t in ticks)
            entries_q = Question(
                key="entries",
                label="House rules",
                kind="several",
                now=ticks,
                listing=listing,
                opens="Choose House Rules",
                example="Choose House rules…",
                ticked=ticked_names,
            )
            says = (
                f"Moved rules belong to {dest.title}. Those from a Content pack "
                "stay deleted from that pack when it updates."
            )
            problem = (
                "✘ Choose at least one House rule to move."
                if "entries" in given and not ticks
                else ""
            )
            return Asked(questions=(dest_q, entries_q), says=says, problem=problem)

        def build(answers: Mapping[str, Answer]) -> Command:
            dest = by_source[str(answers["dest"])]
            raw = answers["entries"]
            ticks = raw if isinstance(raw, tuple) else ()
            moving = tuple(
                MovingEntry(
                    from_source_id=by_entry[t.value][0].id,
                    entry_id=t.value,
                    instead_of=SeenEntry.of(by_entry[t.value][1]),
                )
                for t in ticks
            )
            return MoveHouseRules(
                actor=actor_for(viewer),
                to_source_id=dest.id,
                instead_of_dest=(dest.title, dest.in_play),
                moving=moving,
            )

        return FormRequest(
            title="Move to Source",
            asks=asks,
            build=build,
            tick=lambda _g, _k, value, _o: _ticking(value),
            confirm="Move",
        )


def _movable_rows(
    sources: Collection[SagaSource],
    held: Mapping[str, Collection[Holding]],
    catalog: Catalog,
) -> list[tuple[SagaSource, SourceEntry, str, str, Summary | None]]:
    """Movable House rules and saga traditions across `sources`, in chapter
    sort order, paired with their disclosure-safe Inspector summary."""
    rows: list[
        tuple[int, str, int, SagaSource, SourceEntry, str, str, Summary | None]
    ] = []
    for source in sources:
        for kept in source.entries:
            if not is_listed(kept):
                continue
            title, name = titled(kept)
            if title in KINDS:
                view = _view(source, kept, held[source.id], catalog, runs=False)
                order, details = [*KINDS].index(title), view.entry.details
            else:
                order = len(KINDS)
                try:
                    parsed = entry_of(kept)
                except CatalogError:
                    details = Summary(title=name, subtitle=title)
                else:
                    details = (
                        tradition_summary(parsed, catalog, in_full=True)
                        if isinstance(parsed, MagicalTradition)
                        else Summary(title=name, subtitle=title)
                    )
            entry, _ = _read(kept)
            tier = by_name(entry)[1] if isinstance(entry, VirtueOrFlaw) else 0
            called = _called(catalog, kept, name)
            place = order, name.casefold(), tier
            rows.append((*place, source, kept, title, called, details))
    rows.sort(key=lambda each: each[:3])
    return [
        (src, kept, title, name, details)
        for *_, src, kept, title, name, details in rows
    ]
