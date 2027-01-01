"""Who is asking about whom: a character as one viewer read them, which the
port's forms and views start from."""

from __future__ import annotations

from dataclasses import dataclass

from ..catalog import Catalog, CreationStage
from ..commands import Actor, RecordsRead, SetCreationXp, XpSpend
from ..records import AbilityKey, Character, PlayState
from ..rules import NO_AURA, RuleContext, spends_from
from ..seats import SeenCharacter, Standing, Viewer, as_seen, seen, with_parens_told
from ..store import SagaReads
from .forms import actor_for
from .sheet import SeenContext


@dataclass(frozen=True, slots=True, kw_only=True)
class Subject:
    """A character as one who runs or plays them read them."""

    viewed: SeenContext
    read: RecordsRead
    actor: Actor

    @property
    def seen(self) -> SeenCharacter:
        return self.viewed.seen

    @property
    def standing(self) -> Standing:
        return self.viewed.standing

    @property
    def context(self) -> RuleContext:
        return self.viewed.rules

    @property
    def character(self) -> Character:
        return self.viewed.character

    def pays(
        self,
        stage: CreationStage,
        *,
        age: int | None = None,
        by_year: bool = False,
    ) -> dict[AbilityKey, int]:
        """What the budget pays for in each of their Abilities."""
        paid: dict[AbilityKey, int] = {}
        for line in spends_from(self.context, stage.id):
            if line.buys == "abilities" and (not by_year or line.age == age):
                key = line.ability_key
                paid[key] = paid.get(key, 0) + line.amount
        return paid

    def spend(
        self,
        stage: CreationStage,
        spends: tuple[XpSpend, ...],
        *,
        age: int | None = None,
        all_years: bool = False,
    ) -> SetCreationXp:
        return SetCreationXp(
            actor=self.actor,
            read=self.read,
            character_id=self.character.id,
            budget=stage.id,
            spends=spends,
            age=age,
            all_years=all_years,
        )


def character_read(
    saga: SagaReads,
    viewer: Viewer,
    character_id: str,
    catalog: Catalog,
    *,
    for_players: bool = False,
) -> tuple[SeenContext, int] | None:
    """The character with that id as `viewer` may read them, for the port and
    rules, with the version saved; None if there is none they may read. One
    `for_players` holds only what `Viewer.for_players` reads of them, even if the
    players don't know of them."""
    reader = viewer.for_players() if for_players else viewer
    with saga.snapshot():
        stored, info = seen(viewer, saga, character_id), saga.info()
        if stored is None or not isinstance(stored.record, Character):
            return None
        record = stored.record
        if record.parens_id:
            parens = saga.get(Character, record.parens_id).record
            record = with_parens_told(record, parens, reader)
        standing = reader.standing(record)
        seen_character = as_seen(
            record,
            standing,
            lambda other: bool(other) and seen(reader, saga, other) is not None,
        )
    viewed = SeenContext(saga=info, seen=seen_character, aura=NO_AURA, catalog=catalog)
    return viewed, stored.version


def subject(
    saga: SagaReads,
    viewer: Viewer,
    character_id: str,
    catalog: Catalog,
    play_state: PlayState | None,
) -> Subject | None:
    """None if `viewer` neither runs nor plays such a character, or the
    character is in another state than `play_state`, unless that is None."""
    found = character_read(saga, viewer, character_id, catalog)
    if found is None:
        return None
    viewed, version = found
    if viewed.standing == "anyone" or play_state not in (
        None,
        viewed.character.play_state,
    ):
        return None
    return Subject(
        viewed=viewed,
        read=RecordsRead({character_id: version}),
        actor=actor_for(viewer),
    )


def run_by(
    saga: SagaReads, viewer: Viewer, character_id: str, catalog: Catalog
) -> Subject | None:
    """The character, for what only their storyguide changes; None if `viewer`
    isn't that."""
    found = subject(saga, viewer, character_id, catalog, play_state=None)
    return found if found and found.standing == "storyguide" else None
