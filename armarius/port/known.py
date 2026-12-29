"""Whether the players know of a character no one plays, and the form their
storyguide reveals or hides them with.

Pattern: Command, as every form here is: it asks, and builds one `Put`.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace

from ..catalog import Catalog
from ..commands import Put
from ..seats import Viewer
from ..store import SagaReads
from .creation import Subject, called, run_by
from .forms import Act, Answer, Asked, FormRequest


@dataclass(frozen=True, slots=True, kw_only=True)
class KnownSeal:
    """Whether the players know of a record, before its storyguide."""

    known: bool
    #: Hides it from them if they know of it, and reveals it if they don't.
    act: Act


@dataclass(frozen=True, slots=True, kw_only=True)
class RevealForm:
    """Whether to let the players know of someone, or to hide them again."""

    character_id: str
    reveal: bool

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = run_by(saga, viewer, self.character_id, catalog)
        if found is None or found.character.owner:
            return None
        if found.character.known == self.reveal:
            return None
        name = called(found.seen)
        if self.reveal:
            title, confirm = "Reveal to the Players", "Reveal"
            says = (
                f"Reveal {name} to the players? They will see it in lists, and its "
                "name on the pages that name it."
            )
            told = f"The players now know of {name}."
        else:
            title, confirm = "Hide from the Players", "Hide"
            says = (
                f"Hide {name} from the players? It is left out of everything they "
                "read until you reveal it."
            )
            told = f"{name} is hidden from the players."

        def build(_: Mapping[str, Answer]) -> Put:
            return Put(
                actor=found.actor,
                read=found.read,
                record=replace(found.character, known=self.reveal),
                words=told,
            )

        return FormRequest(
            title=title,
            asks=lambda _: Asked(questions=(), says=says),
            build=build,
            confirm=confirm,
        )


def known_seal(found: Subject) -> KnownSeal | None:
    """Theirs, for their storyguide; None for anyone else, and for someone a
    Player or the troupe plays, whom the players always know of."""
    who = found.character
    if found.standing != "storyguide" or who.owner:
        return None
    form = RevealForm(character_id=who.id, reveal=not who.known)
    label = "Hide from the Players" if who.known else "Reveal to the Players"
    return KnownSeal(known=who.known, act=Act(label=label, form=form))
