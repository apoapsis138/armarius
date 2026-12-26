"""The forms for what a character has learned: an Ability added, changed or
deleted, and a spell they know deleted."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace

from ..catalog import BOOK_CODES, Ability, Catalog
from ..commands import Put
from ..records import AbilityXp, Character, TakenEntry
from ..rules import (
    Breakdown,
    RuleContext,
    ability_held,
    ability_row,
    ability_score,
    ability_score_total,
    next_ability_score_xp,
    spends_of,
)
from ..seats import Viewer
from ..store import SagaReads
from .creation import Subject, called, subject, text
from .entry_choices import Asking
from .forms import Act, ActForm, Answer, Asked, FormRequest, Question
from .sheet import Entry, Fact, SectionView, Summary

LEARNED = "Abilities"


def changed(checked: Breakdown) -> Breakdown | None:
    """A score as it is in use, if anything changes it."""
    return checked if len(checked.lines) > 1 else None


def score_cell(score: int, made: Breakdown | None) -> str:
    """A score, and in brackets the one in use where that is another."""
    used = made.total if made else score
    return str(score) if used == score else f"{score} ({used})"


def ability_in_use(
    context: RuleContext, ability: Ability, held: AbilityXp
) -> Breakdown | None:
    """The Ability's score with what changes it; None if nothing does, or it
    can't be used with the experience they have."""
    if held.detail and not ability.has_blank:
        return None
    untrained = not ability.needs_experience and ability.type != "supernatural"
    if not (held.xp or untrained):
        return None
    return changed(ability_score_total(context, ability, detail=held.detail))


def _blank_name(ability: Ability) -> str:
    return ability.label(f"({ability.blank.title()})")


def _learns(found: Subject) -> bool:
    """Whether the viewer may do more by hand than say a Specialty: while a
    character is being made, a player spends on the rest."""
    in_play = found.character.play_state == "In Play"
    return found.standing == "storyguide" or in_play


def _saving(found: Subject, then: Character, did: str) -> Put:
    words = f"{called(then)} {did}."
    return Put(actor=found.actor, read=found.read, record=then, words=words)


def _deleting(found: Subject, name: str, then: Character, what: str) -> FormRequest:
    return FormRequest(
        title="Are you sure?",
        asks=lambda _: Asked(questions=(), says=f"Delete {name}?"),
        build=lambda _: _saving(found, then, f"lost the {what} {name}"),
        confirm="Delete",
    )


def _learner(
    saga: SagaReads, viewer: Viewer, character_id: str, catalog: Catalog
) -> Subject | None:
    found = subject(saga, viewer, character_id, catalog, play_state=None)
    return found if found and _learns(found) else None


@dataclass(frozen=True, slots=True, kw_only=True)
class AddAbilityForm:
    """Which Ability to add, before how much is known of it."""

    character_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest[ActForm] | None:
        found = _learner(saga, viewer, self.character_id, catalog)
        if found is None:
            return None
        held = {ability.id for ability in found.character.abilities}
        offered = {
            each.id: each
            for each in catalog.entries.values()
            if isinstance(each, Ability) and (each.has_blank or each.id not in held)
        }
        listed = SectionView(
            key=LEARNED,
            title=LEARNED,
            columns=("Name", "Category"),
            entries=tuple(
                sorted(
                    map(_listed, offered.values()),
                    key=lambda entry: entry.cells[0].lower(),
                )
            ),
        )
        which = Question(
            key="ability", label="Ability", kind="pick", now="", listing=listed
        )

        def build(answers: Mapping[str, Answer]) -> ActForm:
            ability = offered[text(answers, "ability")]
            if ability.has_blank:
                return WhichAbilityForm(
                    character_id=self.character_id, ability_id=ability.id
                )
            return AbilityForm(
                character_id=self.character_id, ability_id=ability.id, new=True
            )

        return FormRequest(
            title="Add an Ability",
            asks=lambda _: Asked(questions=(which,)),
            build=build,
            confirm="Choose",
        )


def _listed(ability: Ability) -> Entry:
    """What the long list of Abilities to add shows of one."""
    name, book = _blank_name(ability), ability.citation.book
    category = ability.type.replace("_", " ").title()
    needs = (Fact(label="Needs", value=ability.blank),) if ability.has_blank else ()
    return Entry(
        key=ability.id,
        cells=(name, category),
        facets=(
            Fact(label="Category", value=category),
            Fact(label="Book", value=BOOK_CODES.get(book, book)),
        ),
        citation=ability.citation,
        details=Summary(
            title=name,
            facts=(Fact(label="Category", value=category), *needs),
            description=ability.summary or ability.text,
        ),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class WhichAbilityForm:
    """What fills the blank in the name of an Ability to add."""

    character_id: str
    ability_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest[ActForm] | None:
        found = _learner(saga, viewer, self.character_id, catalog)
        ability = catalog.get(self.ability_id)
        if found is None or not isinstance(ability, Ability):
            return None
        who = found.character

        def answered(given: Mapping[str, Answer]) -> tuple[Asking, str]:
            asking = Asking(found.context, given)
            detail = asking.words(
                "detail",
                ability.blank.title(),
                "",
                f"Say which {ability.blank}.",
                "e.g. Creo",
            )
            held = ability_held(who, ability.id, detail)
            if held in who.abilities:
                asking.wrong(f"They have {ability.label(held.detail)} already.")
            return asking, detail

        def asks(given: Mapping[str, Answer]) -> Asked:
            asking, _ = answered(given)
            return Asked(questions=tuple(asking.questions), problem=asking.problem)

        def build(answers: Mapping[str, Answer]) -> ActForm:
            return AbilityForm(
                character_id=self.character_id,
                ability_id=ability.id,
                detail=answered(answers)[1],
                new=True,
            )

        return FormRequest(
            title=_blank_name(ability), asks=asks, build=build, confirm="Confirm"
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class AbilityForm:
    """How much a character knows of an Ability, and their Specialty in it."""

    character_id: str
    ability_id: str
    detail: str = ""
    #: Whether they may have none of it yet.
    new: bool = False

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = subject(saga, viewer, self.character_id, catalog, play_state=None)
        before = _held(found, self.ability_id, self.detail) if found else None
        if found is None or (before is None and not (self.new and _learns(found))):
            return None
        start = before or AbilityXp(id=self.ability_id, detail=self.detail, xp=0)
        name = catalog.label(start)

        def answered(given: Mapping[str, Answer]) -> tuple[Asking, AbilityXp]:
            asking = Asking(found.context, given)
            xp = asking.number("xp", "XP", start.xp) if _learns(found) else start.xp
            specialty = asking.words(
                "specialty", "Specialty", start.specialty, example="e.g. Swords"
            )
            if xp < 0:
                asking.wrong("XP can't be negative.")
            elif xp < start.granted_xp:
                asking.wrong(f"{start.granted_xp} xp of it was given free.")
            least = max(xp, start.granted_xp)
            return asking, replace(start, xp=least, specialty=specialty)

        def asks(given: Mapping[str, Answer]) -> Asked:
            asking, made = answered(given)
            return Asked(
                questions=tuple(asking.questions),
                says=f"{name}: {_score_line(found, made)}",
                advice=_from_the_worksheet(found, start, name),
                problem=asking.problem,
            )

        def build(answers: Mapping[str, Answer]) -> Put:
            _, made = answered(answers)
            return _saving(found, _knowing(found, made), f"has {name} at {made.xp} xp")

        return FormRequest(
            title=name,
            asks=asks,
            build=build,
            confirm="Save" if before else "Confirm",
        )


def _held(found: Subject, ability_id: str, detail: str) -> AbilityXp | None:
    row = ability_id, detail
    held = found.character.abilities
    return next((each for each in held if (each.id, each.detail) == row), None)


def _knowing(found: Subject, made: AbilityXp) -> Character:
    """The character with `made` in place of the Ability it is."""
    who, before = found.character, _held(found, made.id, made.detail)
    kept = tuple(made if each == before else each for each in who.abilities)
    return replace(who, abilities=kept if before else (*kept, made))


def _score_line(found: Subject, made: AbilityXp) -> str:
    """The score its experience buys, and what the next one takes."""
    then = replace(found.context, character=_knowing(found, made))
    ability, score = then.catalog.get(made.id), ability_score(made)
    used = ability_in_use(then, ability, made) if isinstance(ability, Ability) else None
    next_xp = next_ability_score_xp(made)
    return f"Score {score_cell(score, used)} · Score {score + 1} at {next_xp} xp"


def _from_the_worksheet(found: Subject, held: AbilityXp, name: str) -> str:
    who = found.character
    if who.play_state != "In Creation":
        return ""
    row = ability_row(who, held.id, held.detail)
    spent = sum(
        line.amount
        for line in spends_of(who)
        if line.buys == "abilities"
        and ability_row(who, line.target, line.detail) == row
    )
    if not spent:
        return ""
    return (
        f"From the Creation Worksheet: {name} {spent} xp ({spent} spent). "
        "Take worksheet xp back on the worksheet, not here."
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class DeleteAbilityForm:
    character_id: str
    ability_id: str
    detail: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = _learner(saga, viewer, self.character_id, catalog)
        gone = _held(found, self.ability_id, self.detail) if found else None
        if found is None or gone is None or gone.grants:
            return None
        who = found.character
        then = replace(who, abilities=tuple(a for a in who.abilities if a != gone))
        return _deleting(found, catalog.label(gone), then, "Ability")


@dataclass(frozen=True, slots=True, kw_only=True)
class DeleteSpellForm:
    character_id: str
    #: As the page had it: it may be known twice over.
    spell: TakenEntry

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found, gone = _learner(saga, viewer, self.character_id, catalog), self.spell
        if found is None or gone not in found.character.spells or gone.grant:
            return None
        who = found.character
        at = who.spells.index(gone)
        then = replace(who, spells=who.spells[:at] + who.spells[at + 1 :])
        return _deleting(found, catalog.label(gone), then, "spell")


def with_ability_acts(found: Subject, listed: SectionView) -> SectionView:
    if found.standing == "anyone":
        return listed
    who, learns = found.character, _learns(found)

    def acts(held: AbilityXp) -> Iterator[Act]:
        edit = AbilityForm(character_id=who.id, ability_id=held.id, detail=held.detail)
        yield Act(label="Edit", form=edit)
        if learns and not held.grants:
            gone = DeleteAbilityForm(
                character_id=who.id, ability_id=held.id, detail=held.detail
            )
            yield Act(label="Delete", form=gone)

    # The page lists them by type, and each goes by its id and detail.
    of = {f"{a.id} {a.detail}".rstrip(): tuple(acts(a)) for a in who.abilities}
    add = Act(
        label="Add", form=AddAbilityForm(character_id=who.id), in_full="Add an Ability"
    )
    return replace(
        listed,
        entries=tuple(replace(entry, acts=of[entry.key]) for entry in listed.entries),
        acts=(add,) if learns else (),
        entry_acts=("Edit", "Delete") if learns else ("Edit",),
    )


def with_spell_acts(found: Subject, listed: SectionView) -> SectionView:
    if found.standing == "anyone" or not _learns(found):
        return listed
    id = found.character.id
    entries = tuple(
        replace(
            entry,
            acts=()
            if spell.grant
            else (
                Act(label="Delete", form=DeleteSpellForm(character_id=id, spell=spell)),
            ),
        )
        for entry, spell in zip(listed.entries, found.character.spells, strict=True)
    )
    return replace(listed, entries=entries, entry_acts=("Delete",))
