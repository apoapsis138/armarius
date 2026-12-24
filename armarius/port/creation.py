"""Character creation at the port: what the sheet shows of it, and its forms.
Each form works out from the saga, for one viewer, what there is to pick, and
builds one Command that names what it read, so answers to a character since
changed are refused as stale."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, replace

from ..catalog import Ability, Catalog, CreationStage, folded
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
    ability_score,
    bought_label,
    check_experience,
    creation_stages,
    experience_left,
    is_on,
    is_open_to,
    may_buy,
    next_ability_score_xp,
    years_given,
)
from ..seats import DESKTOP, Viewer, as_seen, seen
from ..store import SagaReads
from .forms import Answer, Asked, Choice, FormRequest, Question

#: The experience points a spend starts from.
_USUAL_AMOUNT = 5


@dataclass(frozen=True, slots=True, kw_only=True)
class LedgerLine:
    """One line of a character's creation ledger, in words."""

    bought: str
    #: The step it was paid from.
    source: str
    amount: str


@dataclass(frozen=True, slots=True, kw_only=True)
class CreationView:
    """How the creation of a character still being made stands."""

    #: The saved version its ledger lines are counted in.
    version: int
    steps: tuple[Check, ...]
    ledger: tuple[LedgerLine, ...]
    #: Whether a budget takes experience on an Ability.
    spends: bool


def creation_view(context: RuleContext, version: int) -> CreationView | None:
    """The creation of the character in `context`, who holds only what the
    viewer may read; None once they are no longer In Creation."""
    if context.character.play_state != "In Creation":
        return None
    return CreationView(
        version=version,
        steps=check_experience(context),
        ledger=tuple(
            _ledger_line(context, line) for line in context.character.creation_ledger
        ),
        spends=bool(_open_stages(context)),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class _Subject:
    """A character still being made, as one who runs or plays them read them."""

    context: RuleContext
    version: int
    read: RecordsRead
    actor: Actor


def _subject(
    saga: SagaReads, viewer: Viewer, character_id: str, catalog: Catalog
) -> _Subject | None:
    """None if `viewer` neither runs nor plays such a character, or the
    character isn't In Creation."""
    with saga.snapshot():
        stored, info = seen(viewer, saga, character_id), saga.info()
        if stored is None or not isinstance(stored.record, Character):
            return None
        standing = viewer.standing(stored.record)
        if standing == "anyone":
            return None
        character = as_seen(
            stored.record,
            standing,
            lambda other: bool(other) and seen(viewer, saga, other) is not None,
        )
    if character.play_state != "In Creation":
        return None
    return _Subject(
        context=RuleContext(
            saga=info, character=character, place=NO_AURA, catalog=catalog
        ),
        version=stored.version,
        read=RecordsRead({character_id: stored.version}),
        actor=Desk() if viewer == DESKTOP else Seat(viewer.id),
    )


def spend_creation_xp(
    saga: SagaReads, viewer: Viewer, character_id: str, catalog: Catalog
) -> FormRequest | None:
    """Ask `viewer` what to spend creation experience on. None if they neither
    run nor play such a character, or the character isn't In Creation, or no
    budget open to them buys an Ability."""
    subject = _subject(saga, viewer, character_id, catalog)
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


def refund_creation_xp(
    saga: SagaReads,
    viewer: Viewer,
    character_id: str,
    line: int,
    version: int,
    catalog: Catalog,
) -> FormRequest | None:
    """Ask `viewer` whether to take back that line of a character's creation
    ledger, counted from 0 in the `version` they were shown. None if they may
    not, or the character has changed since."""
    subject = _subject(saga, viewer, character_id, catalog)
    if subject is None or subject.version != version:
        return None
    ledger = subject.context.character.creation_ledger
    if not 0 <= line < len(ledger):
        return None
    spend = ledger[line]
    if isinstance(spend, LabSeasons):
        words = f"Take back the lab seasons at age {spend.age}?"
    else:
        said = _ledger_line(subject.context, spend)
        words = f"Take back the {said.amount} spent on {said.bought}?"
    command = RefundCreationXp(
        actor=subject.actor,
        read=subject.read,
        character_id=character_id,
        line=line,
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
    if isinstance(line, LabSeasons):
        seasons = "season" if line.seasons == 1 else "seasons"
        return LedgerLine(
            bought=f"Lab seasons at age {line.age}",
            source=source,
            amount=f"{line.seasons} {seasons}",
        )
    unit = _units(stage.unit) if found else "points"
    return LedgerLine(
        bought=bought_label(context, line),
        source=source,
        amount=f"{line.amount} {unit}",
    )


def _units(unit: str) -> str:
    return "xp" if unit == "experience point" else f"{unit}s"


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
        held = _held(self.context.character, ability, detail)
        specialty = Question(
            key=_about("specialty", ability.id),
            label="Specialty",
            kind="text",
            now=held.specialty,
            example="(optional) e.g. Swords",
        )
        problem = ""
        if ability.has_blank and not detail:
            problem = f"Say which {_blank(ability)}."
        elif amount < 1:
            problem = "xp must be at least 1."
        return Asked(
            questions=(*questions, pool, specialty),
            says=problem or _gain(ability, held, amount),
            problem=problem,
        )

    def build(self, answers: Mapping[str, Answer]) -> Command:
        ability = _text(answers, "ability")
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
            detail=_text(answers, _about("detail", ability)).strip(),
            amount=amount,
            age=age,
            specialty=_text(answers, _about("specialty", ability)).strip(),
        )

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
                if isinstance(entry, Ability) and may_buy(self.context, stage, entry)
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
            Choice(value=each.id, label=_listed_as(each)) for each in buyable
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
    return f"{stage.label()}: {left} {_units(stage.unit)} left"


def _blank(ability: Ability) -> str:
    """What the blank in an Ability's name asks for."""
    found = re.search(r"\{(.*?)\}", ability.name)
    return found.group(1) if found else "one"


def _listed_as(ability: Ability) -> str:
    return ability.name.replace("{", "(").replace("}", ")")


def _held(character: Character, ability: Ability, detail: str) -> AbilityXp:
    """What the character has in it, an Ability they lack included."""
    key = (ability.id, folded(detail))
    return next(
        (a for a in character.abilities if (a.id, folded(a.detail)) == key),
        AbilityXp(id=ability.id, detail=detail, xp=0),
    )


def _gain(ability: Ability, held: AbilityXp, amount: int) -> str:
    after = replace(held, xp=held.xp + amount)
    score, needed = ability_score(after), next_ability_score_xp(after)
    return (
        f"{ability.label(held.detail)}: gains {amount} xp\n"
        f"Score {score} · Score {score + 1} at {needed} xp "
        f"({needed - after.xp} more pool xp)"
    )
