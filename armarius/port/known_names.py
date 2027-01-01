"""Who knows a hidden character by name, as their storyguide reads it, and the box
that has one of them forget it."""

from __future__ import annotations

from dataclasses import dataclass

from ..catalog import Catalog
from ..commands import ForgetName, player_called
from ..records import Character
from ..seats import TABLE, Viewer, can_read, readable
from ..store import SagaReads
from .creation import called
from .forms import Act, Asked, FormRequest
from .sheet import Entry, SectionView, SeenContext
from .subject import run_by

NOBODY = "—"


@dataclass(frozen=True, slots=True, kw_only=True)
class ForgetNameForm:
    """Whether to have a Player no longer know a character by name."""

    character_id: str
    #: As `ForgetName` has it.
    player_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        with saga.snapshot():
            found = run_by(saga, viewer, self.character_id, catalog)
            known_to = {each.player_id for each in saga.disclosures(self.character_id)}
            if found is None or can_read(TABLE, found.character):
                return None
            if self.player_id not in known_to:
                return None
            whose = player_called(saga, self.player_id)
        says = (
            f"{whose} will no longer know {called(found.seen)} by name. "
            "This is for memory magic."
        )
        return FormRequest(
            title="Forget a Name",
            asks=lambda _: Asked(questions=(), says=says),
            build=lambda _: ForgetName(
                actor=found.actor,
                read=found.read,
                character_id=self.character_id,
                player_id=self.player_id,
            ),
            confirm="Forget",
        )


def known_by_name_to(
    saga: SagaReads, viewer: Viewer, viewed: SeenContext
) -> tuple[SectionView, ...]:
    """The Players who know the character by name while the rest is hidden from
    them, for the character's storyguide alone; empty for none."""
    who = viewed.character
    if viewed.standing != "storyguide" or can_read(TABLE, who):
        return ()
    plays: dict[str, list[str]] = {}
    with saga.snapshot():
        told = [each.player_id for each in saga.disclosures(who.id)]
        called_by = {each: player_called(saga, each) for each in told}
        for each in readable(saga, Character, viewer) if told else ():
            plays.setdefault(each.owner, []).append(each.name)
    if not told:
        return ()

    def row(player_id: str) -> Entry:
        name = called_by[player_id]
        form = ForgetNameForm(character_id=who.id, player_id=player_id)
        forget = Act(label="Forget", form=form, in_full=f"Forget: {name}")
        played = ", ".join(sorted(filter(None, plays.get(player_id, ()))))
        return Entry(key=player_id, cells=(name, played or NOBODY), acts=(forget,))

    return (
        SectionView(
            key="known_by_name",
            title="Known by Name",
            columns=("Player", "Plays"),
            entries=tuple(sorted((row(each) for each in told), key=lambda x: x.cells)),
        ),
    )
