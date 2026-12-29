"""The forms for a character's Personality Traits and Reputations: one added,
changed or taken off, and a roll made with one (DE pp. 28-29, p. 386)."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from typing import Final

from ..catalog import Catalog
from ..commands import Applied, Command, Put, RollPersonality, RollReputation
from ..records import MOST_TRAIT, NonBlankText, PersonalityTrait, Reputation
from ..rules import (
    PERSONALITY_CITATION,
    HeldReputation,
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
from .creation import (
    Subject,
    called,
    deleting,
    number,
    run_by,
    saving,
    signed,
    subject,
)
from .description import keyed_reputations, told_apart, type_name
from .entered_dice import (
    DICE_ENTER,
    DiceChoice,
    EnteredDiceForm,
    RollOutcome,
    ask_dice_choice,
)
from .entry_choices import Asking
from .forms import Act, ActForm, ActIntent, Answer, Asked, FormRequest, Told
from .sheet import Entry, SectionView

#: What stands for no bad Reputation, as no content is only a space.
NONE: Final = " "
#: What a Personality or Reputation roll is made against at first.
USUAL_STEP: Final = 6


# --- Personality Traits ---


def _others(
    held: Iterable[PersonalityTrait], one: PersonalityTrait
) -> tuple[PersonalityTrait, ...]:
    """Those kept under another name. A name counts as `held_traits` counts it,
    so what the sheet shows as one Trait is changed or deleted as one."""
    return tuple(each for each in held if each.key != one.key)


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
        names = {trait.key for trait in others}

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
            if name and NonBlankText(name) in names:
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
            return saving(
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
        return deleting(found, gone.name, left, what)


@dataclass(frozen=True, slots=True, kw_only=True)
class TraitRollForm:
    """Whether a Personality Trait of theirs decides what they do."""

    character_id: str
    #: The one to start from, by name; empty for the first.
    trait: str = ""

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest[Command | ActForm] | None:
        found = subject(saga, viewer, self.character_id, catalog, play_state=None)
        table = catalog.table_for("personality_ease_factor")
        if found is None or table is None:
            return None
        held = {trait.name: trait for trait in held_traits(found.context)}
        if not held:
            return None
        named = {name: f"{name} {signed(each.score)}" for name, each in held.items()}

        def answered(
            given: Mapping[str, Answer],
        ) -> tuple[Asking, str, int, DiceChoice]:
            asking = Asking(found.context, given)
            start = self.trait if self.trait in named else next(iter(named))
            trait = asking.pick("trait", "Personality Trait", named, start)
            step = number(given, "ease_factor", USUAL_STEP)
            row = table.lookup(step)
            column = trait.casefold()
            if table.columns.get(column) != "text":
                column = "general"
            note = row.text(column) if row else ""
            asking.number("ease_factor", "Ease Factor", USUAL_STEP, note)
            if row is None:
                asking.wrong(
                    "A Personality roll has an Ease Factor of "
                    f"{_or(str(each.low) for each in table.rows)} "
                    f"({catalog.cite(table.citation)})."
                )
            dice = ask_dice_choice(asking, viewer)
            return asking, trait, step, dice

        def asks(given: Mapping[str, Answer]) -> Asked:
            asking, _, _, _ = answered(given)
            return Asked(questions=tuple(asking.questions), problem=asking.problem)

        def outcome_for(trait_name: str) -> RollOutcome:
            trait = held[trait_name]
            return RollOutcome(
                title=f"{trait.name}: {called(found.seen)}",
                added=f"{trait.name} {signed(trait.score)}",
                held="It holds.",
                failed="It fails.",
                botched="A botch.",
            )

        def build(answers: Mapping[str, Answer]) -> Command | ActForm:
            _, trait, step, dice = answered(answers)
            command = RollPersonality(
                actor=found.actor,
                read=found.read,
                character_id=self.character_id,
                trait=trait,
                ease_factor=step,
            )
            if dice == DICE_ENTER:
                outcome = outcome_for(trait)
                return EnteredDiceForm(
                    title=outcome.title, command=command, outcome=outcome
                )
            return command

        def done(answers: Mapping[str, Answer], applied: Applied) -> Told:
            return outcome_for(str(answers["trait"])).tell(applied)

        return FormRequest[Command | ActForm](
            title=f"Roll: {called(found.seen)}",
            asks=asks,
            build=build,
            confirm="Roll",
            done=done,
        )


def _or(words: Iterable[str]) -> str:
    *others, last = words
    return f"{', '.join(others)} or {last}" if others else last


# --- Reputations ---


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
        found = run_by(saga, viewer, self.character_id, catalog)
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
            return saving(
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
    same_identity = (
        before is not None
        and content
        and (NonBlankText(content), type) == (before.content_key, before.type)
    )
    if (
        replaces
        and content
        and (
            (replaces, replaces_type) == (content, type)
            if same_identity
            else (NonBlankText(replaces), replaces_type)
            == (NonBlankText(content), type)
        )
    ):
        asking.wrong("Give it another name or type than the one it replaces.")
    others = [held for held in context.character.reputations if held != before]
    if content and any(
        (
            (held.content, held.type) == (content, type)
            if same_identity
            else (held.content_key, held.type) == (NonBlankText(content), type)
        )
        for held in others
    ):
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
        found = run_by(saga, viewer, self.character_id, catalog)
        gone = self.reputation
        if found is None or gone not in found.character.reputations:
            return None
        kind = "bad Reputation" if gone.bad else "Reputation"
        what = f"{kind} {gone.content} {signed(reputation_score(gone))}"
        left = with_reputation(found.context, gone, None)
        return deleting(found, gone.content, left, what)


@dataclass(frozen=True, slots=True, kw_only=True)
class ReputationRollForm:
    """Whether someone has heard of them."""

    character_id: str
    #: The key of the one to start from, as `keyed_reputations` has it; empty
    #: for the first.
    reputation: str = ""

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest[Command | ActForm] | None:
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
        ) -> tuple[Asking, HeldReputation | None, int, str, DiceChoice]:
            asking = Asking(found.context, given)
            held = keyed.get(asking.pick("reputation", "Reputation", named, start))
            if held is None:
                return asking, None, 0, "", ask_dice_choice(asking, viewer)
            try:
                table = rollable_type(held)
            except ValueError as error:
                asking.wrong(str(error))
                return asking, held, 0, "", ask_dice_choice(asking, viewer)
            steps = {str(row.low): row.text("distance") for row in table.rows}
            usual = str(USUAL_STEP)
            # Asked of each type apart, as each has its own distances.
            step = asking.pick(
                f"step {held.type}",
                "Where the listener is",
                {low: f"{low}: {distance}" for low, distance in steps.items()},
                usual if usual in steps else next(iter(steps)),
            )
            dice = ask_dice_choice(asking, viewer)
            if not step:
                return asking, held, 0, "", dice
            where = steps[step][:1].lower() + steps[step][1:]
            says = (
                f"{die} {_added(held.line.amount)} against {step} ({where}): equal or "
                f"beat it and they've heard of {held.content}; the more it beats it "
                f"by, the more they know ({catalog.cite(table.citation)})."
            )
            return asking, held, int(step), says, dice

        def asks(given: Mapping[str, Answer]) -> Asked:
            asking, _, _, says, _ = answered(given)
            return Asked(
                questions=tuple(asking.questions), says=says, problem=asking.problem
            )

        def outcome_for(held: HeldReputation) -> RollOutcome:
            return RollOutcome(
                title=f"{held.content}: {called(found.seen)}",
                added=f"{held.content} {signed(held.line.amount)}",
                held=f"They've heard of {held.content}.",
                failed=f"They haven't heard of {held.content}.",
                botched="A botch: they've heard nothing, or something wrong.",
            )

        def build(answers: Mapping[str, Answer]) -> Command | ActForm:
            _, held, step, _, dice = answered(answers)
            assert held is not None  # `asks` found nothing wrong with them
            command = RollReputation(
                actor=found.actor,
                read=found.read,
                character_id=self.character_id,
                content=held.content,
                reputation_type=held.type,
                given_by=held.given_by,
                step=step,
            )
            if dice == DICE_ENTER:
                outcome = outcome_for(held)
                return EnteredDiceForm(
                    title=outcome.title, command=command, outcome=outcome
                )
            return command

        def done(answers: Mapping[str, Answer], applied: Applied) -> Told:
            return outcome_for(keyed[str(answers["reputation"])]).tell(applied)

        return FormRequest[Command | ActForm](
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


def _act(label: str, form: ActForm, name: str, *, intent: ActIntent = "change") -> Act:
    return Act(label=label, form=form, in_full=f"{label} {name}", intent=intent)


def _trait_acts(found: Subject, name: str) -> tuple[Act, ...]:
    """None for one that only a Virtue or Flaw gives."""
    id = found.character.id
    held = {trait.name: trait.kept for trait in held_traits(found.context)}
    trait = held[name]
    if trait is None:
        return ()
    return (
        _act("Edit", TraitForm(character_id=id, trait=trait), name),
        _act(
            "Delete",
            DeleteTraitForm(character_id=id, trait=trait),
            name,
            intent="take_off",
        ),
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
            intent="take_off",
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


def finishing_sections(
    found: Subject, traits: Iterable[Entry], reputations: Iterable[Entry]
) -> tuple[SectionView, SectionView]:
    """Personality Traits and Reputations as two sections on Finishing Touches,
    each with its own table and heading acts. Nothing is rolled there."""
    id, runs = found.character.id, found.standing == "storyguide"
    trait_entries = tuple(
        replace(entry, acts=_trait_acts(found, entry.key)) for entry in traits
    )
    rep_entries = tuple(
        replace(
            entry,
            cells=(entry.cells[0], entry.cells[1]),
            acts=_reputation_acts(found, entry.key),
        )
        for entry in reputations
    )
    add_trait = Act(label="Add a Personality Trait", form=TraitForm(character_id=id))
    add_reputation = Act(label="Add a Reputation", form=ReputationForm(character_id=id))
    traits_section = SectionView(
        key="personality_traits",
        title="Personality Traits",
        columns=("Name", "Score"),
        entries=trait_entries,
        empty="No Personality Traits yet: Add a Personality Trait puts the first here.",
        acts=(add_trait,),
        entry_acts=("Edit", "Delete"),
    )
    reps_section = SectionView(
        key="reputations",
        title="Reputations",
        columns=("Name", "Score"),
        entries=rep_entries,
        empty=(
            "No Reputations yet: Add a Reputation puts the first here."
            if runs
            else "No Reputations yet."
        ),
        acts=(add_reputation,) if runs else (),
        entry_acts=("Edit", "Delete") if runs else (),
    )
    return traits_section, reps_section
