"""What is so of a character just now, as the sheet shows it: each mark on their
days, each state a Virtue or Flaw lets them be in, and every Condition of their
own, with the one form that changes them all (DE pp. 75, 106, 138, 404, 408).

Pattern: Ports and Adapters. A front-end is told what may be switched, and keeps
for itself which of it to offer away from the form.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, fields, replace
from typing import ClassVar, Final

from ..catalog import (
    DE_BOOK,
    Catalog,
    Citation,
    ReservesOfStrength,
    SickUnlessOnFoot,
    VirtueOrFlaw,
    WeakenedByCircumstances,
)
from ..catalog import Fact as HeldFact
from ..commands import (
    Applied,
    Command,
    EveryCondition,
    FatigueMarks,
    OwnCondition,
    RecordsRead,
    Refused,
    SetConditions,
    SetDeathProphecyMet,
    StopDrawingOnReserves,
)
from ..records import (
    MOST_CONDITION_NAME,
    MOST_CONDITION_NOTE,
    MOST_CONDITIONS,
    Condition,
    SagaDate,
)
from ..rules import (
    Roll,
    RuleContext,
    facts_in_force,
    has_days,
    has_death_prophecy,
    reserves_used_today,
    states_offered,
)
from ..seats import Viewer
from ..store import SagaReads
from .almanac import SmallCalendar, almanac, full_date, typed_date
from .blocks import blocks_of, new_block
from .creation import called, text
from .entered_dice import made_with, tell_of
from .forms import (
    OUT_OF_DATE,
    Act,
    ActForm,
    Answer,
    Asked,
    Block,
    FormRequest,
    Question,
    Ticked,
    Told,
)
from .health_forms import alive, fatigue_words
from .move_forms import NO_SUCH_DAY
from .recovered_roll import offering_confidence
from .roll_forms import RollAsked, roll_request
from .sheet import Entry, Section, SectionView, SeenContext, Summary, with_text
from .subject import Subject, run_by

_TRAVEL, _HELD, _OWN = "Rest and Travel", "Virtues and Flaws", "Your Own"
RESERVES: Final = "reserves"
_STATE: Final = "state "
_REST_CITATION: Final = Citation(book=DE_BOOK, page=404, verified=True)
_TRAVEL_CITATION: Final = Citation(book=DE_BOOK, page=408, verified=True)


@dataclass(frozen=True, slots=True, kw_only=True)
class Toggle:
    """One thing that is so of a character or isn't, and can be switched."""

    #: A name that means the same for anyone, which a front-end may keep.
    id: str
    name: str
    group: str
    on: bool
    #: What it does, in the app's words; empty where `entry` says it.
    does: str = ""
    citation: Citation | None = None
    #: The Virtue or Flaw it comes of.
    entry: VirtueOrFlaw | None = None
    #: Why it can't be switched, in a few words; empty if it can.
    why_not: str = ""

    def details(self) -> Summary:
        if self.entry is None:
            sort = self.group.capitalize()
            return Summary(title=self.name, subtitle=sort, description=self.does)
        sort = ", ".join(each.capitalize() for each in self.entry.all_categories)
        said = Summary(
            title=self.name,
            subtitle=f"{self.entry.size.capitalize()}, {sort} "
            f"{self.entry.kind.capitalize()}",
            description=self.does,
        )
        return said if self.does else with_text(said, self.entry)


def toggles(context: RuleContext) -> tuple[Toggle, ...]:
    """All that may be switched of them, in the order it is shown. What they are
    in already is there even if nothing they hold lets them be any longer."""
    who = context.character

    def holding(shape: type[HeldFact]) -> VirtueOrFlaw | None:
        return next((entry for entry, *_ in facts_in_force(context, shape)), None)

    def of_entry(key: str, name: str, on: bool, entry: VirtueOrFlaw | None) -> Toggle:
        cited = entry.citation if entry else None
        return Toggle(
            id=key, name=name, group=_HELD, on=on, citation=cited, entry=entry
        )

    found = [
        Toggle(
            id="not_resting",
            name="Not Resting",
            group=_TRAVEL,
            on=who.not_resting,
            does="A night gives back no Long-Term Fatigue level.",
            citation=_REST_CITATION,
        ),
        Toggle(
            id="travelling_hard",
            name="Travelling Hard",
            group=_TRAVEL,
            on=who.travelling_hard,
            does="Costs one Long-Term Fatigue level each day.",
            citation=_TRAVEL_CITATION,
        ),
    ]
    sick = holding(SickUnlessOnFoot)
    if sick or who.travelling_on_foot:
        on_foot = of_entry(
            "travelling_on_foot", "On Foot", who.travelling_on_foot, sick
        )
        found.append(replace(on_foot, group=_TRAVEL))
    weak = holding(WeakenedByCircumstances)
    if weak or who.baneful_circumstances:
        found.append(
            of_entry(
                "baneful_circumstances",
                "Baneful Circumstances",
                who.baneful_circumstances,
                weak,
            )
        )
    offered = states_offered(context)
    found += (
        of_entry(f"{_STATE}{state}", entry.name, state in who.states, entry)
        for state, entry in offered.items()
    )
    found += (
        of_entry(f"{_STATE}{state}", state.replace("_", " ").title(), True, None)
        for state in who.states
        if state not in offered
    )
    strong = holding(ReservesOfStrength)
    if strong or who.reserves_on:
        drawing = of_entry(RESERVES, "Reserves of Strength", who.reserves_on, strong)
        does = (
            "+3 to Strength on every roll that adds it, until it is switched off. "
            "Then two Fatigue rolls. Once a day."
        )
        found.append(replace(drawing, does=does, why_not=_why_no_reserves(context)))
    return tuple(found)


def _why_no_reserves(context: RuleContext) -> str:
    who = context.character
    if who.reserves_on:
        return ""
    return "Used today" if reserves_used_today(who, context.saga.date) else ""


def _switched(asked: EveryCondition, key: str, *, on: bool) -> EveryCondition:
    """`asked` with the toggle of that id so, or not."""
    if key == RESERVES:
        return replace(asked, reserves_on=on)
    if state := key.removeprefix(_STATE) if key.startswith(_STATE) else "":
        others = tuple(each for each in asked.states if each != state)
        return replace(asked, states=(*others, state) if on else others)
    marks = {
        each.name: on if each.name == key else getattr(asked.marks, each.name)
        for each in fields(FatigueMarks)
    }
    return replace(asked, marks=FatigueMarks(**marks))


# --- What the sheet says ---


def until(last_day: SagaDate | None) -> str:
    return f"until {full_date(last_day)}" if last_day else "no end"


def _opening(words: str) -> str:
    return words[0].upper() + words[1:]


def _conditions(context: SeenContext) -> tuple[Entry, ...]:
    """All that is so of them now."""
    return (
        *(
            Entry(
                key=each.id,
                cells=(each.name,),
                citation=each.citation,
                details=each.details(),
            )
            for each in toggles(context.rules)
            if each.on
        ),
        *(
            Entry(
                key=f"own {held.id}",
                cells=(held.name,),
                details=Summary(
                    title=held.name,
                    subtitle=_opening(until(held.last_day)),
                    description=held.note,
                ),
            )
            for held in context.character.conditions
        ),
    )


def _toggles(context: SeenContext) -> tuple[Entry, ...]:
    return tuple(
        Entry(
            key=each.id,
            cells=(each.name, "On" if each.on else "Off"),
            score=int(each.on),
            citation=each.citation,
            details=each.details(),
        )
        for each in toggles(context.rules)
    )


def _with_form(found: Subject, listed: SectionView) -> SectionView:
    """The form that changes them, and for their storyguide whether their death
    may come."""
    who = found.character
    if found.standing == "anyone":
        return listed
    acts = [Act(label="Edit Conditions", form=EditConditionsForm(character_id=who.id))]
    if found.standing == "storyguide" and (
        who.death_prophecy_met or has_death_prophecy(found.context)
    ):
        met = not who.death_prophecy_met
        acts.append(
            Act(
                label=f"Death Prophecy {'Met' if met else 'Not Met'}",
                form=DeathProphecyForm(character_id=who.id, met=met),
            )
        )
    return replace(listed, acts=tuple(acts))


def _with_switches(found: Subject, listed: SectionView) -> SectionView:
    if found.standing == "anyone":
        return listed
    who = found.character
    by_id = {each.id: each for each in toggles(found.context)}

    def acting(entry: Entry) -> Entry:
        toggle = by_id[entry.key]
        form = FlipConditionForm(
            character_id=who.id,
            version=found.read.versions[who.id],
            toggle=toggle.id,
            on=not toggle.on,
        )
        act = Act(
            label="Off" if toggle.on else "On",
            form=form,
            in_full=f"Switch {toggle.name} {'off' if toggle.on else 'on'}",
            why_not=toggle.why_not,
        )
        return replace(entry, acts=(act,))

    return replace(listed, entries=tuple(acting(each) for each in listed.entries))


# --- Changing them ---


def _saved(
    found: Subject, version: int, conditions: EveryCondition
) -> Command | StopReservesForm:
    """What leaves every Condition of theirs so: the rolls their Reserves cost
    first, where those end."""
    who = found.character
    if who.reserves_on and not conditions.reserves_on:
        return StopReservesForm(
            character_id=who.id, version=version, conditions=conditions
        )
    return SetConditions(
        actor=found.actor,
        read=RecordsRead({who.id: version}),
        character_id=who.id,
        conditions=conditions,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class FlipConditionForm:
    """One of them switched, which is done at once."""

    character_id: str
    #: The character as the page that offers it read them.
    version: int
    toggle: str
    on: bool

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest[Command | ActForm] | None:
        with saga.snapshot():
            found = alive(saga, viewer, self.character_id, catalog)
            if found is None:
                return None
            now = EveryCondition.of(found.character)
            made = _saved(found, self.version, _switched(now, self.toggle, on=self.on))
            if isinstance(made, StopReservesForm):
                return made.request(saga, viewer, catalog)
        return FormRequest[Command | ActForm](
            title="Conditions",
            asks=lambda _: Asked(questions=()),
            build=lambda _: made,
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class EditConditionsForm:
    character_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest[Command | ActForm] | None:
        with saga.snapshot():
            found = alive(saga, viewer, self.character_id, catalog)
            if found is None:
                return None
            calendar = almanac(saga, viewer, catalog).calendar()
        who, offered = found.character, toggles(found.context)

        def asks(given: Mapping[str, Answer]) -> Asked:
            own, problem = _own_asked(given.get("own"), who.conditions, calendar)
            switches = (
                Question(
                    key=each.id,
                    label="Now",
                    kind="yes_no",
                    now=each.on,
                    of=each.name,
                    group=each.group,
                    quick=each.id,
                    fixed=each.why_not,
                )
                for each in sorted(offered, key=lambda each: each.group != _TRAVEL)
            )
            return Asked(questions=(*switches, own), problem=problem)

        def build(answers: Mapping[str, Answer]) -> Command | ActForm:
            wanted = EveryCondition.of(who)
            for each in offered:
                wanted = _switched(wanted, each.id, on=answers[each.id] is True)
            own = blocks_of(answers["own"], MOST_CONDITIONS) or []
            kept = tuple(_own_of(each, who.conditions) for each in own)
            version = found.read.versions[who.id]
            return _saved(found, version, replace(wanted, own=kept))

        return FormRequest[Command | ActForm](
            title=f"Conditions: {called(found.seen)}",
            asks=asks,
            build=build,
            confirm="Save",
        )


def _own_asked(
    given: Answer | None, held: tuple[Condition, ...], calendar: SmallCalendar
) -> tuple[Question, str]:
    """Each Condition of their own, asked a line at a time, with the first thing
    wrong with any. The first blocks stand for the ones `held`, by number."""
    said = blocks_of(given, MOST_CONDITIONS)
    if said is None:
        said = [_as_answered(at, each) for at, each in enumerate(held, 1)]
    asked = [_one_asked(each, calendar) for each in said]
    blocks = tuple(block for block, _ in asked)
    question = Question(
        key="own",
        label=_OWN,
        kind="blocks",
        now=tuple(each.answer for each in blocks),
        blocks=blocks,
        opens="Add a Condition",
        adds="Add",
        new=new_block(blocks, after=len(held))
        if len(blocks) < MOST_CONDITIONS
        else None,
    )
    return question, next((wrong for _, wrong in asked if wrong), "")


def _as_answered(at: int, held: Condition) -> Ticked:
    return Ticked(
        value=str(at),
        answers=(
            ("name", held.name),
            ("note", held.note),
            ("last_day", full_date(held.last_day) if held.last_day else ""),
        ),
    )


def _one_asked(said: Ticked, calendar: SmallCalendar) -> tuple[Block, str]:
    answers = dict(said.answers)
    name, note, day = (text(answers, key) for key in ("name", "note", "last_day"))
    last = typed_date(day)
    wrong = ""
    if not name.strip():
        wrong = "Name the Condition."
    elif len(" ".join(name.split())) > MOST_CONDITION_NAME:
        wrong = "A Condition's name is too long."
    elif len(note.strip()) > MOST_CONDITION_NOTE:
        wrong = "A Condition's note is too long."
    elif day.strip() and last is None:
        wrong = NO_SUCH_DAY
    block = Block(
        value=said.value,
        name=" ".join(name.split()) or "New Condition",
        note=until(last),
        questions=(
            Question(key="name", label="Condition", kind="text", now=name),
            Question(key="note", label="Note", kind="text", now=note),
            Question(
                key="last_day",
                label="Last Day",
                kind="date",
                now=day,
                note="Empty for no end.",
                calendar=calendar,
            ),
        ),
    )
    return block, wrong


def _own_of(said: Ticked, held: tuple[Condition, ...]) -> OwnCondition:
    answers, at = dict(said.answers), int(said.value)
    return OwnCondition(
        id=held[at - 1].id if 1 <= at <= len(held) else None,
        name=text(answers, "name"),
        note=text(answers, "note"),
        last_day=typed_date(text(answers, "last_day")),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class StopReservesForm:
    """The two Fatigue rolls that Reserves of Strength cost once they end (DE p.
    106)."""

    character_id: str
    #: The character as the page or form before it read them.
    version: int
    #: What else changes of their Conditions with it.
    conditions: EveryCondition | None = None
    title: ClassVar[str] = "Reserves of Strength"

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest[Command | ActForm] | None:
        made = self.prepare(saga, viewer, catalog)
        return None if isinstance(made, Refused) else made

    def prepare(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest[Command | ActForm] | Refused:
        found = alive(saga, viewer, self.character_id, catalog)
        if (
            found is None
            or not found.character.reserves_on
            or found.read.versions[self.character_id] != self.version
        ):
            return Refused("stale", OUT_OF_DATE)
        name = called(found.seen)
        title = f"Reserves of Strength: {name}"
        command = StopDrawingOnReserves(
            actor=found.actor,
            read=RecordsRead({self.character_id: self.version}),
            character_id=self.character_id,
            conditions=self.conditions,
        )
        return roll_request(
            found,
            viewer,
            RollAsked(
                title=title,
                says=f"The feat is over. {name} makes two Fatigue rolls, and can't "
                "draw on it again today.",
                outcome=_TwoRolls(title=title, means=_lost(found.context, title)),
                makes=lambda _: command,
                then=offering_confidence(self.character_id),
            ),
        )


def _lost(context: RuleContext, title: str) -> Callable[[Roll], str]:
    _, outcome = fatigue_words(context, title)
    return outcome.means


@dataclass(frozen=True, slots=True, kw_only=True)
class _TwoRolls:
    """Each of them with what it was made with, as the first may make the second
    the harder."""

    title: str
    means: Callable[[Roll], str]

    def tell(self, applied: Applied) -> Told:
        return tell_of(applied, self.title, made_with("Fatigue Total"), self.means)


@dataclass(frozen=True, slots=True, kw_only=True)
class DeathProphecyForm:
    """Whether the condition put on their death has been met (DE p. 75)."""

    character_id: str
    met: bool

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = run_by(saga, viewer, self.character_id, catalog)
        if found is None:
            return None
        command = SetDeathProphecyMet(
            actor=found.actor,
            read=found.read,
            character_id=self.character_id,
            met=self.met,
        )
        return FormRequest(
            title="Death Prophecy",
            asks=lambda _: Asked(questions=()),
            build=lambda _: command,
        )


_READS: Final = (
    "play_state",
    "dead_on",
    "conditions",
    "not_resting",
    "travelling_hard",
    "travelling_on_foot",
    "baneful_circumstances",
    "reserves_on",
    "reserves_used_on",
    "virtues_and_flaws",
    "states",
)


def _alive_in_play(context: SeenContext) -> bool:
    return has_days(context.character)


CONDITIONS: Final[Mapping[str, Section]] = {
    "conditions": Section(
        title="Conditions",
        columns=("Condition",),
        reads=_READS,
        entries=_conditions,
        given=_alive_in_play,
    ),
    "toggles": Section(
        title="Quick Toggles",
        columns=("Condition", "Now"),
        reads=_READS,
        entries=_toggles,
        given=_alive_in_play,
    ),
}
CONDITIONS_ADDED: Final[Mapping[str, Callable[[Subject, SectionView], SectionView]]] = {
    "conditions": _with_form,
    "toggles": _with_switches,
}
