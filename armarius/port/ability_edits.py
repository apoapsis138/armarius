"""Editing and deleting an Ability from its row on a Creation Worksheet step."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator, Mapping
from dataclasses import dataclass

from ..catalog import Ability, Catalog, CreationStage
from ..commands import Command, RenameAbility
from ..records import AbilityXp
from ..rules import RuleContext, ability_held, ability_row, label_of, spends_of
from ..seats import Viewer
from ..store import SagaReads
from .creation import Subject, called, row_spend, subject, text
from .forms import Act, Answer, Asked, FormRequest, Question


@dataclass(frozen=True, slots=True, kw_only=True)
class EditAbilityForm:
    """What fills the blank of an Ability they have, such as its region."""

    character_id: str
    #: The Ability's catalog id, and what fills its blank as it was read.
    ability: str
    detail: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = subject(saga, viewer, self.character_id, catalog)
        if found is None:
            return None
        held = _meant(found, self.ability, self.detail)
        ability = _renamed(found, held) if held else None
        if ability is None:
            return None

        def asks(given: Mapping[str, Answer]) -> Asked:
            question = Question(
                key="detail",
                label=ability.blank.capitalize(),
                kind="text",
                now=self.detail,
            )
            says = "Every step that paid for it shows the new name and keeps its xp."
            blank = not text(given, "detail", self.detail).strip()
            problem = f"Say which {ability.blank}." if blank else ""
            return Asked(questions=(question,), says=says, problem=problem)

        def build(answers: Mapping[str, Answer]) -> Command:
            return RenameAbility(
                actor=found.actor,
                read=found.read,
                character_id=self.character_id,
                target=self.ability,
                detail=self.detail,
                to=text(answers, "detail").strip(),
            )

        ending = f": {{{ability.blank}}}"
        named = f"{ability.name.removesuffix(ending)} ({self.detail})"
        if not ability.name.endswith(ending):
            named = ability.label(self.detail)
        return FormRequest(
            title=f"Edit {named}", asks=asks, build=build, confirm="Save"
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class DeleteAbilityForm:
    """Whether to take back all that one step put in an Ability. What another
    step put in it stays."""

    character_id: str
    #: The step's catalog id, the Ability's, and what fills its blank.
    stage: str
    ability: str
    detail: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = subject(saga, viewer, self.character_id, catalog)
        stage = catalog.budget(self.stage)
        if found is None or stage is None:
            return None
        held = _meant(found, self.ability, self.detail)
        row = ability_row(found.character, self.ability, self.detail)
        paid = found.pays(stage).get(row, 0)
        if held is None or not _deletable(found, held, paid):
            return None
        name = label_of(found.context, "abilities", held.id, held.detail)
        lost = f"{called(found.seen)} loses {stage.label()}'s {paid} xp in it."
        says = f"{lost} {_what_stays(found.context, held, stage, paid)}".strip()
        command = found.spend(stage, (row_spend(held, paid, 0),))
        return FormRequest(
            title=f"Delete {name}?",
            asks=lambda _: Asked(questions=(), says=says),
            build=lambda _: command,
            confirm="Delete",
        )


def ability_acts(
    found: Subject, stage: CreationStage, held: AbilityXp, paid: int
) -> tuple[Act, ...]:
    """What may be done with an Ability on the row of a step that `paid` that
    much for it, by one who may change them."""
    name = label_of(found.context, "abilities", held.id, held.detail)
    ids = {"character_id": found.character.id, "ability": held.id}
    edit = Act(
        label="Edit…",
        form=EditAbilityForm(**ids, detail=held.detail),
        in_full=f"Edit {name}",
    )
    delete = Act(
        label="Delete",
        form=DeleteAbilityForm(**ids, detail=held.detail, stage=stage.id),
        in_full=f"Delete {name}",
        intent="take_off",
    )
    return (
        *((edit,) if _renamed(found, held) else ()),
        *((delete,) if _deletable(found, held, paid) else ()),
    )


def _meant(found: Subject, ability: str, detail: str) -> AbilityXp | None:
    """The Ability of that very name, whether or not anything is left in it;
    None if all they have is one that differs in case."""
    held = ability_held(found.character, ability, detail)
    return held if held.detail == detail else None


def _deletable(found: Subject, held: AbilityXp, paid: int) -> bool:
    """Whether a step that `paid` that much for it can take it back, which it
    can't from one the catalog no longer has."""
    return paid > 0 and isinstance(found.context.catalog.known(held.id), Ability)


def spent_on(context: RuleContext, held: AbilityXp) -> Iterator[tuple[str, str, int]]:
    """Each line of their ledger that paid for the Ability: its budget's id,
    what that is called, and how much."""
    character = context.character
    row = ability_row(character, held.id, held.detail)
    for line in spends_of(character):
        if ability_row(character, line.target, line.detail) == row:
            stage = context.catalog.budget(line.budget)
            label = stage.label() if stage else "Another step"
            yield line.budget, label, line.amount


def _renamed(found: Subject, held: AbilityXp) -> Ability | None:
    """The catalog's entry for an Ability of theirs, if it may be given another
    name: one with a blank, which nothing gave them for free."""
    ability = found.context.catalog.get(held.id)
    if held not in found.character.abilities or held.grants:
        return None
    return ability if isinstance(ability, Ability) and ability.has_blank else None


def _what_stays(
    context: RuleContext, held: AbilityXp, stage: CreationStage, paid: int
) -> str:
    """What is left in the Ability without what the step `paid`, and from
    where, unless a change by hand makes that no longer add up."""
    others = Counter[str]()
    for budget, label, amount in spent_on(context, held):
        if budget != stage.id:
            others[label] += amount
    left = max(held.xp - paid, held.granted_xp)
    said = [f"{label}'s {amount} xp" for label, amount in others.items()]
    if held.granted_xp:
        said.append(f"{held.granted_xp} xp given for free")
    if not left:
        return ""
    if others.total() + held.granted_xp != left:
        said = [f"{left} xp"]
    return f"{' and '.join(said)} {'stays' if len(said) == 1 else 'stay'}."
