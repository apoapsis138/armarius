"""The forms of character creation. Each works out from the saga, for one
viewer, what there is to pick, and builds one Command that names what it
read, so answers to a character since changed are refused as stale."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import replace

from ..catalog import Ability, Catalog, CreationStage, folded
from ..commands import Actor, Command, RecordsRead, SpendCreationXp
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
from ..seats import Viewer, as_seen, seen
from ..store import SagaReads
from .forms import Answer, Asked, Choice, FormRequest, Question

#: The experience points a spend starts from.
_USUAL_AMOUNT = 5


def spend_creation_xp(
    saga: SagaReads,
    viewer: Viewer,
    character_id: str,
    catalog: Catalog,
    actor: Actor,
) -> FormRequest | None:
    """Ask what to spend creation experience on. None if `viewer` may read no
    such character, or they aren't In Creation, or no budget open to them buys
    an Ability."""
    with saga.snapshot():
        stored, info = seen(viewer, saga, character_id), saga.info()
        if stored is None or not isinstance(stored.record, Character):
            return None
        character = as_seen(
            stored.record,
            viewer.standing(stored.record),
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
    left = {each: experience_left(context, stages[each]).total for each in stages}
    budgets = tuple(
        Choice(value=each, label=_budget_label(stages[each], left[each]))
        for each in stages
    )
    start = next((each for each in stages if left[each] > 0), next(iter(stages)))
    read = RecordsRead({character_id: stored.version})

    def asks(given: Mapping[str, Answer]) -> Asked:
        budget = Question(
            key="budget", label="From", kind="pick", now=start, choices=budgets
        )
        chosen = _text(given, "budget")
        stage = stages.get(chosen, stages[start])
        questions = [budget]
        if stage.follows and not is_on(info, "lump_sum_years"):
            years, _ = years_given(context, stage)
            first = years[0] if years else stage.after_age + 1
            questions.append(
                Question(key="age", label="Age in That Year", kind="number", now=first)
            )
        buyable = sorted(
            (
                entry
                for entry in catalog.entries.values()
                if isinstance(entry, Ability) and may_buy(context, stage, entry)
            ),
            key=lambda entry: entry.name,
        )
        ability = next(
            (each for each in buyable if each.id == _text(given, "ability")), None
        )
        questions.append(
            Question(
                key="ability",
                label="Ability",
                kind="pick",
                now=ability.id if ability else "",
                choices=tuple(
                    Choice(value=each.id, label=_listed_as(each)) for each in buyable
                ),
            )
        )
        detail = _text(given, "detail").strip() if ability else ""
        if ability and ability.has_blank:
            questions.append(
                Question(
                    key="detail",
                    label="Which one",
                    kind="text",
                    now="",
                    example="e.g. the region, language or craft",
                )
            )
        amount = given.get("amount", _USUAL_AMOUNT)
        if type(amount) is not int:
            amount = _USUAL_AMOUNT
        questions.append(
            Question(key="amount", label="Pool xp", kind="number", now=amount)
        )
        if ability is None:
            words = "Choose an Ability."
            return Asked(questions=tuple(questions), says=words, problem=words)
        held = _held(character, ability, detail)
        questions.append(
            Question(
                key="specialty",
                label="Specialty",
                kind="text",
                now=held.specialty,
                example="(optional) e.g. Swords",
            )
        )
        problem = ""
        if ability.has_blank and not detail:
            problem = f"Say which {_blank(ability)}."
        elif amount < 1:
            problem = "xp must be at least 1."
        return Asked(
            questions=tuple(questions),
            says=problem or _gain(ability, held, amount),
            problem=problem,
        )

    def build(answers: Mapping[str, Answer]) -> Command:
        age, amount = answers.get("age"), answers["amount"]
        assert isinstance(amount, int)
        assert age is None or isinstance(age, int)
        return SpendCreationXp(
            actor=actor,
            read=read,
            character_id=character_id,
            budget=_text(answers, "budget"),
            target=_text(answers, "ability"),
            detail=_text(answers, "detail").strip(),
            amount=amount,
            age=age,
            specialty=_text(answers, "specialty").strip(),
        )

    return FormRequest(title="Spend xp", asks=asks, build=build, confirm="Spend")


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
