"""Filling in Early Childhood from one of the book's sample childhoods (DE p.
48)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

from ..catalog import (
    Ability,
    Catalog,
    ChildhoodAbility,
    CreationStage,
    SampleChildhood,
    with_answers,
)
from ..commands import Command
from ..records import AbilityKey
from ..rules import (
    ABILITY_STEP,
    ability_access,
    ability_held,
    ability_row,
    xp_for_score,
)
from ..seats import Viewer
from ..store import SagaReads
from .creation import Subject, goes_into_one, row_spend, subject, text
from .description import Fact
from .forms import ActForm, Answer, Asked, FormRequest, Question
from .sheet import Entry, SectionView, Summary


@dataclass(frozen=True, slots=True, kw_only=True)
class SampleChildhoodForm:
    """Which sample childhood takes the place of all the experience they have
    from that stage."""

    character_id: str
    stage: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest[Command | ActForm] | None:
        found = subject(saga, viewer, self.character_id, catalog)
        stage = catalog.get(self.stage)
        if found is None or not isinstance(stage, CreationStage):
            return None
        samples = {
            each.id: each
            for each in catalog.entries.values()
            if isinstance(each, SampleChildhood) and each.stage == stage.id
        }
        listed = SectionView(
            key="childhood",
            title="Childhood",
            columns=("Childhood",),
            entries=tuple(_listed(catalog, each) for each in samples.values()),
        )
        which = Question(
            key="childhood", label="Childhood", kind="pick", now="", listing=listed
        )

        def asks(given: Mapping[str, Answer]) -> Asked:
            picked = samples.get(text(given, "childhood"))
            problem = ""
            if picked and not picked.asks:
                problem = _problem(found, stage, picked, {})
            return Asked(questions=(which,), says=problem, problem=problem)

        def build(answers: Mapping[str, Answer]) -> Command | ActForm:
            picked = samples[text(answers, "childhood")]
            if picked.asks:
                return ChildhoodAnswersForm(
                    character_id=self.character_id, childhood=picked.id
                )
            return _replaced(found, stage, picked, {})

        return FormRequest(
            title="Use a sample childhood (replaces the childhood xp)",
            asks=asks,
            build=build,
            confirm="Choose",
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class ChildhoodAnswersForm:
    """Which area or language a sample childhood taught them."""

    character_id: str
    childhood: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = subject(saga, viewer, self.character_id, catalog)
        sample = catalog.get(self.childhood)
        if found is None or not isinstance(sample, SampleChildhood):
            return None
        stage = catalog.get(sample.stage)
        if not isinstance(stage, CreationStage):
            return None

        def said(given: Mapping[str, Answer]) -> dict[str, str]:
            return {ask.key: text(given, ask.key).strip() for ask in sample.asks}

        def asks(given: Mapping[str, Answer]) -> Asked:
            answers = said(given)
            questions = tuple(
                Question(
                    key=ask.key,
                    label=ask.label,
                    kind="text",
                    now=text(given, ask.key),
                    example=ask.example,
                )
                for ask in sample.asks
            )
            problem = next(
                (
                    f"Say which {a.label.lower()}."
                    for a in sample.asks
                    if not answers[a.key]
                ),
                "",
            ) or _problem(found, stage, sample, answers)
            return Asked(questions=questions, says=problem, problem=problem)

        return FormRequest(
            title=sample.name,
            asks=asks,
            build=lambda answers: _replaced(found, stage, sample, said(answers)),
            confirm="Use",
        )


def _taught(
    catalog: Catalog, sample: SampleChildhood, answers: Mapping[str, str]
) -> list[tuple[Ability, str, int]]:
    """Each Ability it taught, which one it is, and its experience."""

    def ability(each: ChildhoodAbility) -> Ability:
        found = catalog.get(each.id)
        if not isinstance(found, Ability):
            raise ValueError(f"The catalog lacks an Ability {sample.name} has.")
        return found

    return [
        (
            ability(each),
            with_answers(each.detail, answers),
            xp_for_score(each.score, ABILITY_STEP),
        )
        for each in sample.abilities
    ]


def _listed(catalog: Catalog, sample: SampleChildhood) -> Entry:
    blanks = {ask.key: f"({ask.label.lower()})" for ask in sample.asks}
    taught = [
        (ability.label(detail), xp)
        for ability, detail, xp in _taught(catalog, sample, blanks)
    ]
    adds = ", ".join(f"{name} {xp}" for name, xp in taught)
    return Entry(
        key=sample.id,
        cells=(f"{sample.name}: {adds}",),
        details=Summary(
            title=sample.name,
            facts=tuple(Fact(label=name, value=f"{xp} xp") for name, xp in taught),
        ),
    )


def _problem(
    found: Subject,
    stage: CreationStage,
    sample: SampleChildhood,
    answers: Mapping[str, str],
) -> str:
    """Why they can't have had that childhood; empty if they can."""
    catalog, before = found.context.catalog, set[AbilityKey]()
    native = [
        (each, {AbilityKey(*row) for row in found.pays(each)})
        for each in catalog.creation_stages
        if goes_into_one(catalog, each)
    ]
    for ability, detail, _ in _taught(catalog, sample, answers):
        access = ability_access(found.context, ability, stage, detail)
        if not access.allowed:
            return access.words
        # One Ability may have rows of its own for two spellings.
        which = AbilityKey(ability.id, detail)
        if which in before:
            return f"{ability.label(detail)} is there twice."
        if other := next((each for each, paid in native if which in paid), None):
            return f"{detail} is their {other.label()}."
        before.add(which)
    return ""


def _replaced(
    found: Subject,
    stage: CreationStage,
    sample: SampleChildhood,
    answers: Mapping[str, str],
) -> Command:
    """The stage's experience as that childhood has it, and none besides."""
    character, paid = found.character, found.pays(stage)
    spends = {
        row: row_spend(ability_held(character, *row), xp, 0) for row, xp in paid.items()
    }
    for ability, detail, xp in _taught(found.context.catalog, sample, answers):
        row = ability_row(character, ability.id, detail)
        held = ability_held(character, ability.id, detail)
        spends[row] = row_spend(held, paid.get(row, 0), xp)
    return found.spend(stage, tuple(spends.values()))
