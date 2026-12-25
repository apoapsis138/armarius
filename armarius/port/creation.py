"""Character creation at the port: what the sheet shows of it, and its forms.
Each form works out from the saga, for one viewer, what there is to pick, and
builds one Command that names what it read, so answers to a character since
changed are refused as stale."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace

from ..catalog import Ability, Catalog, CreationStage
from ..commands import (
    Actor,
    Command,
    Desk,
    RecordsRead,
    RefundCreationXp,
    Seat,
    SpendCreationXp,
)
from ..records import AbilityXp, Character, CreationSpend, LabSeasons
from ..rules import (
    NO_AURA,
    Check,
    RuleContext,
    ability_access,
    ability_held,
    ability_score,
    bought_label,
    check_experience,
    count,
    creation_stages,
    experience_left,
    is_on,
    is_open_to,
    next_ability_score_xp,
    years_given,
)
from ..seats import DESKTOP, Standing, Viewer, as_seen, seen
from ..store import SagaReads
from .forms import Act, Answer, Asked, Choice, FormRequest, Question

#: The experience points a spend starts from.
_USUAL_AMOUNT = 5


@dataclass(frozen=True, slots=True, kw_only=True)
class LedgerLine:
    """One line of a character's creation ledger, in words."""

    bought: str
    source: str
    amount: str
    acts: tuple[Act, ...] = ()


@dataclass(frozen=True, slots=True, kw_only=True)
class CreationView:
    """How the creation of a character still being made stands."""

    steps: tuple[Check, ...]
    ledger: tuple[LedgerLine, ...]
    acts: tuple[Act, ...]


def creation_view(
    context: RuleContext, standing: Standing, version: int
) -> CreationView | None:
    """The creation of the character in `context`, saved at `version`, for
    whoever runs or plays them; None to anyone else, and once they are no
    longer In Creation."""
    character = context.character
    if standing == "anyone" or character.play_state != "In Creation":
        return None
    spend = Act(
        label="Spend Experience", form=SpendCreationForm(character_id=character.id)
    )
    return CreationView(
        steps=check_experience(context),
        ledger=tuple(
            _with_take_back(
                _ledger_line(context, line),
                RefundCreationForm(character_id=character.id, line=at, version=version),
            )
            for at, line in enumerate(character.creation_ledger)
        ),
        acts=(spend,) if _open_stages(context) else (),
    )


def _with_take_back(line: LedgerLine, form: RefundCreationForm) -> LedgerLine:
    in_full = f"Take back {line.bought}, {line.source}"
    return replace(line, acts=(Act(label="Take Back", form=form, in_full=in_full),))


@dataclass(frozen=True, slots=True, kw_only=True)
class _Subject:
    """A character still being made, as one who runs or plays them read them."""

    context: RuleContext
    version: int
    read: RecordsRead
    actor: Actor


def character_read(
    saga: SagaReads, viewer: Viewer, character_id: str, catalog: Catalog
) -> tuple[RuleContext, Standing, int] | None:
    """The character with that id as `viewer` may read them, for the rules,
    with where the viewer stands to them and the version saved; None if there
    is none they may read."""
    with saga.snapshot():
        stored, info = seen(viewer, saga, character_id), saga.info()
        if stored is None or not isinstance(stored.record, Character):
            return None
        standing = viewer.standing(stored.record)
        character = as_seen(
            stored.record,
            standing,
            lambda other: bool(other) and seen(viewer, saga, other) is not None,
        )
    context = RuleContext(
        saga=info, character=character, place=NO_AURA, catalog=catalog
    )
    return context, standing, stored.version


def _subject(
    saga: SagaReads, viewer: Viewer, character_id: str, catalog: Catalog
) -> _Subject | None:
    """None if `viewer` neither runs nor plays such a character, or the
    character isn't In Creation."""
    found = character_read(saga, viewer, character_id, catalog)
    if found is None:
        return None
    context, standing, version = found
    if standing == "anyone" or context.character.play_state != "In Creation":
        return None
    return _Subject(
        context=context,
        version=version,
        read=RecordsRead({character_id: version}),
        actor=Desk() if viewer == DESKTOP else Seat(viewer.id),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class SpendCreationForm:
    """What to spend a character's creation experience on."""

    character_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        """None if `viewer` neither runs nor plays such a character, or the
        character isn't In Creation, or no budget open to them buys an
        Ability."""
        subject = _subject(saga, viewer, self.character_id, catalog)
        stages = {} if subject is None else _open_stages(subject.context)
        if subject is None or not stages:
            return None
        context = subject.context
        spending = _Spending(
            context=context,
            stages=stages,
            left={key: experience_left(context, stages[key]).total for key in stages},
            read=subject.read,
            actor=subject.actor,
        )
        return FormRequest(
            title="Spend xp", asks=spending.asks, build=spending.build, confirm="Spend"
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class RefundCreationForm:
    """Whether to take back a line of a character's creation ledger."""

    character_id: str
    #: Counted from 0 in the ledger as it was at `version`.
    line: int
    version: int

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        """None if `viewer` may not take it back, or the character has changed
        since `version`."""
        subject = _subject(saga, viewer, self.character_id, catalog)
        if subject is None or subject.version != self.version:
            return None
        ledger = subject.context.character.creation_ledger
        if not 0 <= self.line < len(ledger):
            return None
        spend = ledger[self.line]
        if isinstance(spend, LabSeasons):
            words = f"Take back the lab seasons at age {spend.age}?"
        else:
            said = _ledger_line(subject.context, spend)
            year = "" if spend.age is None else f" at age {spend.age}"
            words = f"Take back the {said.amount} spent on {said.bought}{year}?"
        command = RefundCreationXp(
            actor=subject.actor,
            read=subject.read,
            character_id=self.character_id,
            line=self.line,
        )
        return FormRequest(
            title="Are you sure?",
            asks=lambda _: Asked(questions=(), says=words),
            build=lambda _: command,
            confirm="Take back",
        )


def _open_stages(context: RuleContext) -> dict[str, CreationStage]:
    """The budgets open to the character that buy an Ability, by id."""
    return {
        stage.id: stage
        for stage in creation_stages(context)
        if "abilities" in stage.buys and is_open_to(context, stage)
    }


def _ledger_line(context: RuleContext, line: CreationSpend | LabSeasons) -> LedgerLine:
    stage = context.catalog.get(line.budget)
    found = isinstance(stage, CreationStage)
    source = stage.label() if found else "A step the catalog doesn't have"
    if isinstance(line, CreationSpend) and line.age is not None:
        source = f"{source}, age {line.age}"
    if isinstance(line, LabSeasons):
        return LedgerLine(
            bought=f"Lab seasons at age {line.age}",
            source=source,
            amount=count(line.seasons, "season"),
        )
    return LedgerLine(
        bought=bought_label(context, line),
        source=source,
        amount=_amount(line.amount, stage.unit if found else "point"),
    )


def _amount(number: int, unit: str) -> str:
    return f"{number} xp" if unit == "experience point" else count(number, unit)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Spending:
    """What is asked about spending one character's experience, as they were
    read."""

    context: RuleContext
    #: The budgets open to them that buy an Ability, and what each has left.
    stages: Mapping[str, CreationStage]
    left: Mapping[str, int]
    read: RecordsRead
    actor: Actor

    def asks(self, given: Mapping[str, Answer]) -> Asked:
        budget = self._budget()
        stage = self.stages.get(_text(given, "budget"), self.stages[str(budget.now)])
        buyable = self._buyable(stage)
        ability = next(
            (each for each in buyable if each.id == _text(given, "ability")), None
        )
        amount = given.get("amount", _USUAL_AMOUNT)
        if type(amount) is not int:
            amount = _USUAL_AMOUNT
        questions = [budget, *self._year(stage), _which_ability(buyable, ability)]
        pool = Question(key="amount", label="Pool xp", kind="number", now=amount)
        if ability is None:
            words = "Choose an Ability."
            return Asked(questions=(*questions, pool), says=words, problem=words)
        detail = ""
        if ability.has_blank:
            key = _about("detail", ability.id)
            detail = _text(given, key).strip()
            questions.append(_which_one(key))
        held = ability_held(self.context.character, ability.id, detail)
        specialty = Question(
            key=self._specialty_key(ability.id, detail),
            label="Specialty",
            kind="text",
            now=held.specialty or _text(given, _about("specialty", f"{ability.id}/")),
            example="(optional) e.g. Swords",
        )
        problem = ""
        if ability.has_blank and not detail:
            problem = f"Say which {ability.blank}."
        elif amount < 1:
            problem = "xp must be at least 1."
        return Asked(
            questions=(*questions, pool, specialty),
            says=problem or _gain(ability, held, amount),
            problem=problem,
        )

    def build(self, answers: Mapping[str, Answer]) -> Command:
        ability = _text(answers, "ability")
        detail = _text(answers, _about("detail", ability)).strip()
        budget = _text(answers, "budget")
        age, amount = answers.get(_about("age", budget)), answers["amount"]
        assert isinstance(amount, int)
        assert age is None or isinstance(age, int)
        return SpendCreationXp(
            actor=self.actor,
            read=self.read,
            character_id=self.context.character.id,
            budget=budget,
            target=ability,
            detail=detail,
            amount=amount,
            age=age,
            specialty=_text(answers, self._specialty_key(ability, detail)).strip(),
        )

    def _specialty_key(self, ability: str, detail: str) -> str:
        """Each kind of the Ability the character has is asked about apart, so
        a specialty never passes from one to another. Kinds they don't have yet
        share one, so it stays while the kind is being typed; a kind with no
        specialty saved starts from that one."""
        character = self.context.character
        held = ability_held(character, ability, detail)
        kind = held.detail if held in character.abilities else ""
        # Catalog ids never hold '/', so ability and kind cannot collide.
        return _about("specialty", f"{ability}/{kind}")

    def _budget(self) -> Question:
        """Which budget pays, starting from one with points left."""
        start = next(
            (key for key in self.stages if self.left[key] > 0), next(iter(self.stages))
        )
        choices = tuple(
            Choice(value=key, label=_budget_label(stage, self.left[key]))
            for key, stage in self.stages.items()
        )
        return Question(
            key="budget", label="From", kind="pick", now=start, choices=choices
        )

    def _year(self, stage: CreationStage) -> tuple[Question, ...]:
        """Which year pays, for a budget that gives each year's apart."""
        if not stage.follows or is_on(self.context.saga, "lump_sum_years"):
            return ()
        years, _ = years_given(self.context, stage)
        first = years[0] if years else stage.after_age + 1
        key = _about("age", stage.id)
        return (Question(key=key, label="Age in That Year", kind="number", now=first),)

    def _buyable(self, stage: CreationStage) -> list[Ability]:
        return sorted(
            (
                entry
                for entry in self.context.catalog.entries.values()
                if isinstance(entry, Ability)
                and ability_access(self.context, entry, stage).allowed
            ),
            key=lambda entry: entry.name,
        )


def _which_ability(buyable: list[Ability], chosen: Ability | None) -> Question:
    return Question(
        key="ability",
        label="Ability",
        kind="pick",
        now=chosen.id if chosen else "",
        choices=tuple(
            Choice(value=each.id, label=each.label(f"({each.blank})"))
            for each in buyable
        ),
    )


def _which_one(key: str) -> Question:
    return Question(
        key=key,
        label="Which one",
        kind="text",
        now="",
        example="e.g. the region, language or craft",
    )


def _about(question: str, one_id: str) -> str:
    """The key of a question asked about one Ability or budget, so that an
    answer to it is never taken for another's."""
    return f"{question}:{one_id}"


def _text(given: Mapping[str, Answer], key: str) -> str:
    answer = given.get(key, "")
    return answer if isinstance(answer, str) else ""


def _budget_label(stage: CreationStage, left: int) -> str:
    return f"{stage.label()}: {_amount(left, stage.unit)} left"


def _gain(ability: Ability, held: AbilityXp, amount: int) -> str:
    after = replace(held, xp=held.xp + amount)
    score, needed = ability_score(after), next_ability_score_xp(after)
    return (
        f"{ability.label(held.detail)}: gains {amount} xp\n"
        f"Score {score} · Score {score + 1} at {needed} xp "
        f"({needed - after.xp} more pool xp)"
    )
