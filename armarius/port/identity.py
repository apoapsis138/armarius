"""Who a character is and how each Characteristic stands, as the top of their
sheet changes them."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace
from typing import Final

from ..catalog import Catalog
from ..commands import BuyCharacteristics, Command, Put, RecordsRead
from ..records import (
    CHARACTERISTICS,
    MOST_CHARACTERISTIC,
    UNNAMED,
    Character,
    Characteristic,
    CharacterType,
    Covenant,
)
from ..rules import has_apprenticeship, is_abandoned_apprentice
from ..seats import Viewer, readable, seen
from ..store import SagaReads
from .biography import AgeForm, ApprenticeshipAgeForm, may_write
from .creation import (
    EditCharacteristicsForm,
    called,
    covenants_by_name,
    points_of,
    signed,
)
from .entry_choices import Asking
from .forms import Act, Answer, Asked, FormRequest
from .houses import concept_acts
from .sheet import Fact
from .subject import Subject, subject
from .tradition_choices import NONE
from .type_change import begins_with, removed_by

#: The types one may still change between once In Play, by what each is called.
_COMPANIONS: Final[Mapping[CharacterType, str]] = {
    "companion": "Companion",
    "Mythic Companion": "Mythic Companion",
}
#: Every type, in the order offered.
TYPE_NAMES: Final[Mapping[CharacterType, str]] = {
    "magus": "Magus",
    **_COMPANIONS,
    "grog": "Grog",
}
_WHILE_CREATING: Final = (
    "Changing the type can remove steps from the worksheet. Anything you "
    "entered on those steps will be deleted."
)


@dataclass(frozen=True, slots=True, kw_only=True)
class CharacterInfoForm:
    """Their name, what type of character they are and which covenant they
    belong to."""

    character_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        with saga.snapshot():
            found = subject(saga, viewer, self.character_id, catalog, play_state=None)
            if found is None:
                return None
            covenants = readable(saga, Covenant, viewer)
            versions = {
                each.id: stored.version
                for each in covenants
                if (stored := seen(viewer, saga, each.id))
            }
        who, types = found.character, _types(found)
        homes = {NONE: "(unassigned)"} | {
            each.record.id: each.record.name or UNNAMED
            for each in covenants_by_name(covenants, viewer, versions)
        }

        def answered(given: Mapping[str, Answer]) -> tuple[Asking, Character]:
            asking, kind = Asking(found.context, given), who.type
            name = asking.words("name", "Name", who.name, "Name: give them one.")
            if types:
                note = _WHILE_CREATING if who.play_state == "In Creation" else ""
                named = {str(each): label for each, label in types.items()}
                picked = asking.pick("type", "Type", named, who.type, note)
                kind = next((each for each in types if each == picked), who.type)
            home = asking.pick("covenant", "Covenant", homes, who.covenant_id or NONE)
            return asking, replace(
                who, name=name, type=kind, covenant_id=None if home == NONE else home
            )

        def asks(given: Mapping[str, Answer]) -> Asked:
            asking, made = answered(given)
            says = advice = ""
            if who.play_state == "In Creation" and made.type != who.type:
                says = begins_with(catalog, made.type, TYPE_NAMES[made.type])
                was = TYPE_NAMES[who.type]
                advice = removed_by(found.context, made.type, was)
            return Asked(
                questions=tuple(asking.questions),
                says=says,
                problem=asking.problem,
                advice=advice,
            )

        def build(answers: Mapping[str, Answer]) -> Put:
            made = answered(answers)[1]
            links = {who.covenant_id, made.covenant_id} & versions.keys()
            read = {id: versions[id] for id in links if id is not None}
            return Put(
                actor=found.actor,
                read=RecordsRead({**found.read.versions, **read}),
                record=made,
                words=f"{made.name}'s Character Info changed.",
            )

        return FormRequest(
            title="Edit Character Info", asks=asks, build=build, confirm="Save"
        )


def _types(found: Subject) -> Mapping[CharacterType, str]:
    """The types whoever asks may make them; none if their type is settled."""
    who = found.character
    if not may_write(found, "type"):
        return {}
    if who.play_state == "In Creation":
        return TYPE_NAMES
    return _COMPANIONS if who.type in _COMPANIONS else {}


@dataclass(frozen=True, slots=True, kw_only=True)
class SetScoreForm:
    """Whether to have a Characteristic at the score typed for it. In Creation
    it is bought at once. In Play only a storyguide may, and is asked first, as
    they are fixed for most (DE p. 27)."""

    character_id: str
    #: The character's version as the page with the card was drawn.
    version: int
    name: Characteristic
    score: int

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = subject(saga, viewer, self.character_id, catalog, play_state=None)
        if found is None or not _may_score(found):
            return None
        who, caption = found.character, self.name.capitalize()
        was: int = getattr(who, self.name)
        if was == self.score:
            return None
        if who.play_state == "In Creation":
            bought = BuyCharacteristics(
                actor=found.actor,
                read=RecordsRead({who.id: self.version}),
                character_id=who.id,
                scores={self.name: self.score},
            )
            return _asking_only("Edit Characteristics", "", bought, "Save")
        change = f"{caption} from {signed(was)} to {signed(self.score)}"
        changed = Put(
            actor=found.actor,
            read=RecordsRead({**found.read.versions, who.id: self.version}),
            record=replace(who, **{self.name: self.score}),
            words=f"{called(found.seen)}'s {caption} went from {signed(was)} "
            f"to {signed(self.score)}.",
        )
        return _asking_only(f"Change {caption}", f"Change {change}?", changed, "Change")


def _asking_only(title: str, says: str, command: Command, confirm: str) -> FormRequest:
    """A form that asks no more than whether to make the change."""
    return FormRequest(
        title=title,
        asks=lambda _: Asked(questions=(), says=says),
        build=lambda _: command,
        confirm=confirm,
    )


def _may_score(found: Subject) -> bool:
    if found.character.play_state == "In Creation":
        return found.standing != "anyone"
    return found.standing == "storyguide"


@dataclass(frozen=True, slots=True, kw_only=True)
class ScoreEdits:
    """How a Characteristic's score is changed where it is shown, as pure
    serializable view data."""

    character_id: str
    version: int
    #: The furthest a score may be from 0.
    most: int
    #: Creation point previews keyed by `(characteristic, score)`; empty In Play.
    previews: tuple[tuple[tuple[Characteristic, int], tuple[Fact, ...]], ...] = ()

    def act(self, name: Characteristic, score: int) -> Act:
        form = SetScoreForm(
            character_id=self.character_id,
            version=self.version,
            name=name,
            score=score,
        )
        return Act(label="Edit", form=form)

    def points(self, name: Characteristic, score: int) -> tuple[Fact, ...]:
        return dict(self.previews).get((name, score), ())


def score_edits(found: Subject) -> ScoreEdits | None:
    """How each Characteristic is changed where it is shown; None for whoever
    may not."""
    if not _may_score(found):
        return None
    who = found.character
    creating, version = who.play_state == "In Creation", found.read.versions[who.id]
    previews: tuple[tuple[tuple[Characteristic, int], tuple[Fact, ...]], ...] = (
        tuple(
            ((name, score), points_of(found.context, {name: score}))
            for name in CHARACTERISTICS
            for score in range(-MOST_CHARACTERISTIC, MOST_CHARACTERISTIC + 1)
        )
        if creating
        else ()
    )
    return ScoreEdits(
        character_id=who.id,
        version=version,
        most=MOST_CHARACTERISTIC,
        previews=previews,
    )


def header_acts(found: Subject) -> Iterator[Act]:
    """What the top of their sheet changes, for whoever may."""
    if found.standing == "anyone":
        return
    who = found.character
    info = CharacterInfoForm(character_id=who.id)
    yield Act(label="Edit", form=info, in_full="Edit Character Info")
    if who.play_state == "In Creation":
        scores = EditCharacteristicsForm(character_id=who.id)
        yield Act(label="Characteristics", form=scores, in_full="Edit Characteristics")


def concept_step_acts(found: Subject) -> Iterator[Act]:
    """What the Concept step of their creation changes."""
    who = found.character.id
    yield Act(label="Edit type", form=CharacterInfoForm(character_id=who))
    yield Act(label="Edit Age", form=AgeForm(character_id=who))
    if has_apprenticeship(found.context) and not is_abandoned_apprentice(found.context):
        form = ApprenticeshipAgeForm(character_id=who)
        yield Act(label="Edit Age of Apprenticeship", form=form)
    yield from concept_acts(found)
