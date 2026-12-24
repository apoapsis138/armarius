"""The forms of character creation. Each works out from the saga, for one
viewer, what there is to pick, and builds one Command that names what it
read, so answers to a character since changed are refused as stale."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, replace

from ..catalog import Ability, Catalog, CreationStage, folded
from ..commands import Actor, Command, Desk, RecordsRead, Seat, SpendCreationXp
from ..records import AbilityXp, Character
from ..rules import (
    NO_AURA,
    RuleContext,
    ability_score,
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


def spend_creation_xp(
    saga: SagaReads, viewer: Viewer, character_id: str, catalog: Catalog
) -> FormRequest | None:
    """Ask `viewer` what to spend creation experience on. None if they neither
    run nor play such a character, or the character isn't In Creation, or no
    budget open to them buys an Ability."""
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
    context = RuleContext(
        saga=info, character=character, place=NO_AURA, catalog=catalog
    )
    stages = {
        stage.id: stage
        for stage in creation_stages(context)
        if "abilities" in stage.buys and is_open_to(context, stage)
    }
    if character.play_state != "In Creation" or not stages:
        return None
    spending = _Spending(
        context=context,
        stages=stages,
        left={key: experience_left(context, stages[key]).total for key in stages},
        read=RecordsRead({character_id: stored.version}),
        actor=Desk() if viewer == DESKTOP else Seat(viewer.id),
    )
    return FormRequest(
        title="Spend xp", asks=spending.asks, build=spending.build, confirm="Spend"
    )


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
    unit = "xp" if stage.unit == "experience point" else f"{stage.unit}s"
    return f"{stage.label()}: {left} {unit} left"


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
