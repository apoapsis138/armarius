"""The forms for a character's Personality Traits and Reputations: one added,
changed or taken off, and a roll made with one (DE pp. 28-29, p. 386)."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Final

from ..catalog import Catalog, folded
from ..commands import Applied, Command, Put, RollPersonality, RollReputation
from ..records import MOST_TRAIT, Character, PersonalityTrait, Reputation
from ..rules import (
    PERSONALITY_CITATION,
    HeldReputation,
    Roll,
    RuleContext,
    held_traits,
    mode_thrown,
    replaced_by,
    reputation_at,
    reputation_score,
    reputation_types,
    rollable_type,
    with_reputation,
)
from ..seats import Viewer
from ..store import SagaReads
from .creation import Subject, called, number, signed, subject
from .description import keyed_reputations, told_apart, type_name
from .entry_choices import Asking
from .forms import Act, ActForm, Answer, Asked, FormRequest, Told
from .rolls import dice_line
from .sheet import Entry, Group, SectionView

#: What stands for no bad Reputation, as no content is only a space.
NONE: Final = " "
#: What a Personality or Reputation roll is made against at first.
USUAL_STEP: Final = 6


def _saving(found: Subject, character: Character, did: str) -> Put:
    words = f"{called(found.seen)} {did}."
    return Put(actor=found.actor, read=found.read, record=character, words=words)


def _deleting(found: Subject, name: str, what: str, left: Character) -> FormRequest:
    return FormRequest(
        title=f"Delete {name}?",
        asks=lambda _: Asked(
            questions=(), says=f"{called(found.seen)} loses the {what}."
        ),
        build=lambda _: _saving(found, left, f"lost the {what}"),
        confirm="Delete",
    )


# --- Personality Traits ---


def _others(
    held: Iterable[PersonalityTrait], one: PersonalityTrait
) -> tuple[PersonalityTrait, ...]:
    """Those kept under another name. A name counts as `held_traits` counts it,
    so what the sheet shows as one Trait is changed or deleted as one."""
    return tuple(each for each in held if folded(each.name) != folded(one.name))


@dataclass(frozen=True, slots=True, kw_only=True)
class TraitForm:
    """A Personality Trait of theirs, changed or new."""

    character_id: str
    #: The one to change, as the page had it: another of its name isn't it.
    #: None for a new one.
    trait: PersonalityTrait | None = None

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = subject(saga, viewer, self.character_id, catalog, play_state=None)
        held = found.character.personality_traits if found else ()
        before = self.trait
        if found is None or (before and before not in held):
            return None
        others = _others(held, before) if before else held
        names = {folded(trait.name) for trait in others}

        def answered(given: Mapping[str, Answer]) -> tuple[Asking, str, int]:
            asking = Asking(found.context, given)
            name = asking.words(
                "name",
                "Name",
                before.name if before else "",
                "Say what the Personality Trait is.",
                "e.g. Brave",
            )
            score = asking.number(
                "score",
                "Score",
                before.score if before else 0,
                f"From -{MOST_TRAIT} to +{MOST_TRAIT}; beyond 3 either way needs a "
                f"Major Personality Flaw ({PERSONALITY_CITATION.printed}).",
            )
            if folded(name) in names:
                asking.wrong(f"They have a Personality Trait called {name} already.")
            if abs(score) > MOST_TRAIT:
                asking.wrong(
                    f"A Personality Trait is from -{MOST_TRAIT} to +{MOST_TRAIT}."
                )
            return asking, name, score

        def asks(given: Mapping[str, Answer]) -> Asked:
            asking, _, _ = answered(given)
            return Asked(questions=tuple(asking.questions), problem=asking.problem)

        def build(answers: Mapping[str, Answer]) -> Put:
            _, name, score = answered(answers)
            made = PersonalityTrait(name=name, score=score)
            kept = (
                tuple(
                    made if trait == before else trait
                    for trait in held
                    if trait == before or trait in others
                )
                if before
                else (*held, made)
            )
            return _saving(
                found,
                replace(found.character, personality_traits=kept),
                f"has the Personality Trait {name} {signed(score)}",
            )

        what = "Edit" if before else "Add"
        return FormRequest(
            title=f"{what} a Personality Trait", asks=asks, build=build, confirm="Save"
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class DeleteTraitForm:
    """Whether to take a Personality Trait off."""

    character_id: str
    #: As the page had it: another of its name isn't it.
    trait: PersonalityTrait

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = subject(saga, viewer, self.character_id, catalog, play_state=None)
        held, gone = found.character.personality_traits if found else (), self.trait
        if found is None or gone not in held:
            return None
        what = f"Personality Trait {gone.name} {signed(gone.score)}"
        left = replace(found.character, personality_traits=_others(held, gone))
        return _deleting(found, gone.name, what, left)


@dataclass(frozen=True, slots=True, kw_only=True)
class TraitRollForm:
    """Whether a Personality Trait of theirs decides what they do."""

    character_id: str
    #: The one to start from, by name; empty for the first.
    trait: str = ""

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = subject(saga, viewer, self.character_id, catalog, play_state=None)
        table = catalog.table_for("personality_ease_factor")
        if found is None or table is None:
            return None
        held = {trait.name: trait for trait in held_traits(found.context)}
        if not held:
            return None
        named = {name: f"{name} {signed(each.score)}" for name, each in held.items()}

        def answered(given: Mapping[str, Answer]) -> tuple[Asking, str, int]:
            asking = Asking(found.context, given)
            start = self.trait if self.trait in named else next(iter(named))
            trait = asking.pick("trait", "Personality Trait", named, start)
            step = number(given, "ease_factor", USUAL_STEP)
            row = table.lookup(step)
            column = trait.casefold()
            column = column if column in ("brave", "loyal") else "general"
            note = row.text(column) if row else ""
            asking.number("ease_factor", "Ease Factor", USUAL_STEP, note)
            if row is None:
                asking.wrong(
                    "A Personality roll has an Ease Factor of "
                    f"{_or(str(each.low) for each in table.rows)} "
                    f"({table.citation.printed})."
                )
            return asking, trait, step

        def asks(given: Mapping[str, Answer]) -> Asked:
            asking, _, _ = answered(given)
            return Asked(questions=tuple(asking.questions), problem=asking.problem)

        def build(answers: Mapping[str, Answer]) -> RollPersonality:
            _, trait, step = answered(answers)
            return RollPersonality(
                actor=found.actor,
                read=found.read,
                character_id=self.character_id,
                trait=trait,
                ease_factor=step,
            )

        def done(answers: Mapping[str, Answer], applied: Applied) -> Told:
            trait = held[str(answers["trait"])]
            return _fell(
                found,
                trait.name,
                trait.score,
                applied,
                held="It holds.",
                failed="It fails.",
                botched="A botch.",
            )

        return FormRequest(
            title=f"Roll: {called(found.seen)}",
            asks=asks,
            build=build,
            confirm="Roll",
            done=done,
        )


def _or(words: Iterable[str]) -> str:
    *others, last = words
    return f"{', '.join(others)} or {last}" if others else last


def _fell(
    found: Subject,
    name: str,
    score: int,
    applied: Applied,
    *,
    held: str,
    failed: str,
    botched: str,
) -> Told:
    """How the roll fell, and which of these it means."""
    roll: Roll = applied.rolls[0]
    met = roll.outcome is not None and roll.outcome.met
    means = botched if roll.botched else held if met else failed
    return Told(
        title=f"{name}: {called(found.seen)}",
        words=f"{dice_line(roll, f'{name} {signed(score)}')}.\n\n{means}",
    )


# --- Reputations ---


def _runs(
    saga: SagaReads, viewer: Viewer, character_id: str, catalog: Catalog
) -> Subject | None:
    """Only their storyguide changes a character's Reputations."""
    found = subject(saga, viewer, character_id, catalog, play_state=None)
    return found if found and found.standing == "storyguide" else None


@dataclass(frozen=True, slots=True, kw_only=True)
class ReputationForm:
    """A Reputation of theirs that no Virtue or Flaw gives, changed or new."""

    character_id: str
    #: The one to change, as the page had it: another of its name isn't it.
    #: None for a new one.
    reputation: Reputation | None = None

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = _runs(saga, viewer, self.character_id, catalog)
        before = self.reputation
        if found is None or (before and before not in found.character.reputations):
            return None

        def asks(given: Mapping[str, Answer]) -> Asked:
            asking, _ = _reputation(found.context, before, given)
            return Asked(questions=tuple(asking.questions), problem=asking.problem)

        def build(answers: Mapping[str, Answer]) -> Put:
            _, made = _reputation(found.context, before, answers)
            assert made is not None  # `asks` found nothing wrong with them
            kind = "bad Reputation" if made.bad else "Reputation"
            return _saving(
                found,
                with_reputation(found.context, before, made),
                f"has the {kind} {made.content} {signed(reputation_score(made))}",
            )

        return FormRequest(
            title=f"{'Edit' if before else 'Add'} a Reputation",
            asks=asks,
            build=build,
            confirm="Save",
        )


def _reputation(
    context: RuleContext, before: Reputation | None, given: Mapping[str, Answer]
) -> tuple[Asking, Reputation | None]:
    """What is asked of a Reputation, and the one the answers make; None while
    something is wrong with them."""
    asking = Asking(context, given)
    types = {
        table.id: type_name(table, table.id)
        for table in reputation_types(context.catalog)
    }
    if before is not None:
        types.setdefault(before.type, before.type)
    first = next(iter(types), "")
    bought = reputation_score(before) if before else 1
    content = asking.words(
        "content",
        "Name",
        before.content if before else "",
        "Say what they are known for.",
        "e.g. Skilled Enchanter",
    )
    score = asking.number("score", "Score", bought)
    type = asking.pick("type", "Type", types, before.type if before else first)
    reach = asking.words(
        "reach",
        "Reaches",
        before.reach if before else "",
        example="e.g. the Rhine Tribunal",
    )
    bad = asking.yes("bad", "Bad Reputation?", now=before.bad if before else False)
    replaces, replaces_type = _replaced(asking, before)
    if (replaces, replaces_type) == (content, type):
        asking.wrong("Give it another name or type than the one it replaces.")
    others = [held for held in context.character.reputations if held != before]
    if any((held.content, held.type) == (content, type) for held in others):
        asking.wrong(f"They have the {types[type]} Reputation {content} already.")
    as_it_was = before is not None and score == bought
    if score < 1 and not as_it_was:
        asking.wrong("A Reputation's score starts at 1.")
    if asking.problem or asking.unmade:
        return asking, None
    made = (
        replace(before, content=content, type=type, bad=bad)
        if before is not None and as_it_was
        else reputation_at(score, content=content, type=type, bad=bad)
    )
    return asking, replace(
        made, reach=reach, replaces=replaces, replaces_type=replaces_type
    )


def _replaced(asking: Asking, before: Reputation | None) -> tuple[str, str]:
    """Ask which bad Reputation it is meant to replace, if there is one: its
    content and type, both empty for none."""
    others = {
        f"{held.type} {held.content}": held
        for held, saved in keyed_reputations(asking.context).values()
        if held.bad and (before is None or saved != before)
    }
    if not others:
        return "", ""
    named = {key: told_apart(held, others.values()) for key, held in others.items()}
    now = replaced_by(asking.context, before) if before else None
    picked = asking.pick(
        "replaces",
        "Replaces",
        {NONE: "(no bad Reputation)", **named},
        f"{now.type} {now.content}" if now else NONE,
        "A new Reputation started by a spectacular deed can replace a bad one: "
        "deeds that support it count toward it (DE p. 386).",
    )
    found = others.get(picked)
    return (found.content, found.type) if found else ("", "")


@dataclass(frozen=True, slots=True, kw_only=True)
class DeleteReputationForm:
    """Whether to take off a Reputation that no Virtue or Flaw gives."""

    character_id: str
    #: As the page had it: another of its name isn't it.
    reputation: Reputation

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = _runs(saga, viewer, self.character_id, catalog)
        gone = self.reputation
        if found is None or gone not in found.character.reputations:
            return None
        kind = "bad Reputation" if gone.bad else "Reputation"
        what = f"{kind} {gone.content} {signed(reputation_score(gone))}"
        left = with_reputation(found.context, gone, None)
        return _deleting(found, gone.content, what, left)


@dataclass(frozen=True, slots=True, kw_only=True)
class ReputationRollForm:
    """Whether someone has heard of them."""

    character_id: str
    #: The key of the one to start from, as `keyed_reputations` has it; empty
    #: for the first.
    reputation: str = ""

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = subject(saga, viewer, self.character_id, catalog, play_state=None)
        if found is None:
            return None
        keyed = {
            key: held for key, (held, _) in keyed_reputations(found.context).items()
        }
        if not keyed:
            return None
        start = self.reputation if self.reputation in keyed else next(iter(keyed))
        named = {key: _to_roll(held) for key, held in keyed.items()}
        die = f"{mode_thrown(found.context.saga, 'stress').capitalize()} die"

        def answered(
            given: Mapping[str, Answer],
        ) -> tuple[Asking, HeldReputation | None, int, str]:
            asking = Asking(found.context, given)
            held = keyed.get(asking.pick("reputation", "Reputation", named, start))
            if held is None:
                return asking, None, 0, ""
            try:
                table = rollable_type(held)
            except ValueError as error:
                asking.wrong(str(error))
                return asking, held, 0, ""
            steps = {str(row.low): row.text("distance") for row in table.rows}
            usual = str(USUAL_STEP)
            # Asked of each type apart, as each has its own distances.
            step = asking.pick(
                f"step {held.type}",
                "Where the listener is",
                {low: f"{low}: {distance}" for low, distance in steps.items()},
                usual if usual in steps else next(iter(steps)),
            )
            if not step:
                return asking, held, 0, ""
            where = steps[step][:1].lower() + steps[step][1:]
            says = (
                f"{die} {_added(held.line.amount)} against {step} ({where}): equal or "
                f"beat it and they've heard of {held.content}; the more it beats it "
                f"by, the more they know ({table.citation.printed})."
            )
            return asking, held, int(step), says

        def asks(given: Mapping[str, Answer]) -> Asked:
            asking, _, _, says = answered(given)
            return Asked(
                questions=tuple(asking.questions), says=says, problem=asking.problem
            )

        def build(answers: Mapping[str, Answer]) -> Command:
            _, held, step, _ = answered(answers)
            assert held is not None  # `asks` found nothing wrong with them
            return RollReputation(
                actor=found.actor,
                read=found.read,
                character_id=self.character_id,
                content=held.content,
                reputation_type=held.type,
                given_by=held.given_by,
                step=step,
            )

        def done(answers: Mapping[str, Answer], applied: Applied) -> Told:
            held = keyed[str(answers["reputation"])]
            return _fell(
                found,
                held.content,
                held.line.amount,
                applied,
                held=f"They've heard of {held.content}.",
                failed=f"They haven't heard of {held.content}.",
                botched="A botch: they've heard nothing, or something wrong.",
            )

        return FormRequest(
            title=f"Reputation Roll: {called(found.seen)}",
            asks=asks,
            build=build,
            confirm="Roll",
            done=done,
        )


def _to_roll(held: HeldReputation) -> str:
    said = (
        signed(held.line.amount),
        type_name(held.table, held.type),
        *(("bad",) if held.bad else ()),
    )
    return f"{held.content} ({', '.join(said)})"


def _added(amount: int) -> str:
    return f"{'-' if amount < 0 else '+'} {abs(amount)}"


# --- What a page's viewer may do with them ---


def _act(label: str, form: ActForm, name: str) -> Act:
    return Act(label=label, form=form, in_full=f"{label} {name}")


def _trait_acts(found: Subject, name: str) -> tuple[Act, ...]:
    """None for one that only a Virtue or Flaw gives."""
    id = found.character.id
    held = {trait.name: trait.kept for trait in held_traits(found.context)}
    trait = held[name]
    if trait is None:
        return ()
    return (
        _act("Edit", TraitForm(character_id=id, trait=trait), name),
        _act("Delete", DeleteTraitForm(character_id=id, trait=trait), name),
    )


def _reputation_acts(found: Subject, key: str) -> tuple[Act, ...]:
    """None for one a Virtue or Flaw gives, or for anyone but their
    storyguide."""
    _, held = keyed_reputations(found.context)[key]
    if held is None or found.standing != "storyguide":
        return ()
    id = found.character.id
    return (
        _act("Edit", ReputationForm(character_id=id, reputation=held), held.content),
        _act(
            "Delete",
            DeleteReputationForm(character_id=id, reputation=held),
            held.content,
        ),
    )


def with_trait_acts(found: Subject, listed: SectionView) -> SectionView:
    """Their Personality Traits, with what whoever runs or plays them may do."""
    if found.standing == "anyone":
        return listed
    id = found.character.id
    rolls = Act(
        label="Roll",
        form=TraitRollForm(character_id=id),
        in_full="Roll a Personality Trait",
    )
    entries = tuple(
        replace(
            entry,
            acts=(
                *_trait_acts(found, entry.key),
                replace(rolls, form=TraitRollForm(character_id=id, trait=entry.key)),
            ),
        )
        for entry in listed.entries
    )
    add = Act(
        label="Add",
        form=TraitForm(character_id=id),
        in_full="Add a Personality Trait",
    )
    return replace(
        listed,
        entries=entries,
        acts=(add,),
        entry_acts=("Edit", "Delete"),
        then=(rolls,) if entries else (),
    )


def with_reputation_acts(found: Subject, listed: SectionView) -> SectionView:
    """Their Reputations, with a roll for whoever runs or plays them, and the
    changes only their storyguide makes."""
    if found.standing == "anyone":
        return listed
    id, runs = found.character.id, found.standing == "storyguide"
    rolls = Act(
        label="Roll",
        form=ReputationRollForm(character_id=id),
        in_full="Reputation Roll",
    )

    def rolled(key: str) -> Act:
        form = ReputationRollForm(character_id=id, reputation=key)
        return replace(rolls, form=form)

    entries = tuple(
        replace(entry, acts=(*_reputation_acts(found, entry.key), rolled(entry.key)))
        for entry in listed.entries
    )
    add = Act(
        label="Add",
        form=ReputationForm(character_id=id),
        in_full="Add a Reputation",
    )
    return replace(
        listed,
        entries=entries,
        acts=(add,) if runs else (),
        entry_acts=("Edit", "Delete") if runs else (),
        then=(rolls,) if entries else (),
    )


def finishing_list(
    found: Subject, traits: Iterable[Entry], reputations: Iterable[Entry]
) -> SectionView:
    """Both in one list, as Finishing Touches has them. Nothing is rolled
    there."""
    id, runs = found.character.id, found.standing == "storyguide"
    groups = {"Personality Traits": tuple(traits), "Reputations": tuple(reputations)}

    def line(group: str, entry: Entry) -> Entry:
        trait = group == "Personality Traits"
        acts = _trait_acts if trait else _reputation_acts
        return replace(
            entry,
            key=f"{group} {entry.key}",
            cells=(f"{entry.cells[0]}: {entry.cells[1]}",),
            group=group,
            acts=acts(found, entry.key),
        )

    add_trait = Act(label="Add a Personality Trait", form=TraitForm(character_id=id))
    add_reputation = Act(label="Add a Reputation", form=ReputationForm(character_id=id))
    hint = "Add a Personality Trait"
    if runs:
        hint += " or Add a Reputation"
    return SectionView(
        key="finishing",
        title="Personality Traits and Reputations",
        columns=("Name",),
        entries=tuple(
            line(group, entry) for group, held in groups.items() for entry in held
        ),
        groups=tuple(
            Group(key=name, title=name) for name, held in groups.items() if held
        ),
        empty=f"No Personality Traits or Reputations yet: {hint} puts the first here.",
        acts=(add_trait,),
        entry_acts=("Edit", "Delete"),
        then=(add_reputation,) if runs else (),
    )
