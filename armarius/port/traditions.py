"""A character's magical tradition on their sheet: choosing one, for a member
of any House or none, and the chapter with the Abilities it brings (DE pp. 46
and 243-246).
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace
from typing import Final

from ..catalog import Catalog, House, MagicalTradition, VirtueOrFlaw
from ..commands import ChooseTradition
from ..rules import (
    belongs_to_tradition,
    choose_tradition,
    created_house,
    entries_of_tradition,
    has_tradition_house,
)
from ..seats import Viewer
from ..store import SagaReads
from .creation import Subject, how_they_stand, subject
from .description import tradition_fact
from .entry_choices import Asking, tick_from
from .forms import Act, Answer, Asked, FormRequest
from .houses import (
    asked_with,
    asking_of_a_house,
    given_for,
    told,
    told_of_paid,
    with_ids,
)
from .learned import row_key, with_ability_acts
from .sheet import Entry, SectionView, SeenContext
from .tradition_choices import (
    NONE,
    TraditionAnswers,
    ask_of_a_house,
    ask_paid,
    ask_which,
    listed_tradition,
)

_NOTHING_FREE: Final = (
    "Outside House Ex Miscellanea a tradition gives nothing free. Any Virtue or "
    "Flaw they take from it is paid for as usual."
)
_IN_PLAY: Final = (
    "In Play this changes only their tradition. Their Virtues and Flaws stay as "
    "they are."
)


def _may_choose(found: Subject) -> bool:
    """Whoever runs or plays a character In Creation, and only their storyguide
    once they are In Play."""
    making = found.character.play_state == "In Creation"
    return found.standing == "storyguide" or (making and found.standing != "anyone")


@dataclass(frozen=True, slots=True, kw_only=True)
class ChooseTraditionForm:
    character_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = subject(saga, viewer, self.character_id, catalog, play_state=None)
        if found is None or not _may_choose(found):
            return None
        context = with_ids(found.context)
        character = context.character
        making = character.play_state == "In Creation"
        giver = catalog.get(created_house(context) or character.house or "")
        member = has_tradition_house(context)
        before = given_for(character, lambda grant: grant.by_house)

        def asked_of(asking: Asking) -> TraditionAnswers:
            if making and member and isinstance(giver, House):
                return ask_of_a_house(asking, context, giver, before(giver.id))
            which = ask_which(asking, context)
            if not making or which.tradition is None:
                return which
            offered = entries_of_tradition(which.tradition)
            key = f"{which.tradition.id}+paid"
            paid = ask_paid(
                asking, context, offered, label="Virtues and Flaws", key=key
            )
            return replace(which, paid=paid)

        def answered(
            given: Mapping[str, Answer],
        ) -> tuple[Asking, ChooseTradition]:
            asking = (
                asking_of_a_house(context, given) if member else Asking(context, given)
            )
            theirs = asked_of(asking)
            if not (theirs.tradition or theirs.name or asking.unmade or theirs.none):
                asking.wrong(f"Choose an available tradition, or {NONE} to leave it.")
            return asking, ChooseTradition(
                actor=found.actor,
                read=found.read,
                character_id=character.id,
                tradition_id=theirs.tradition.id if theirs.tradition else None,
                tradition_name=theirs.name,
                picks=theirs.required,
                house_picks=theirs.house_picks,
                suggested=theirs.paid,
            )

        def asks(given: Mapping[str, Answer]) -> Asked:
            asking, chosen = answered(given)

            def says() -> Iterator[str]:
                after = choose_tradition(
                    context,
                    listed_tradition(catalog, chosen.tradition_id),
                    tradition_name=chosen.tradition_name,
                    picks=chosen.picks,
                    house_picks=chosen.house_picks,
                    suggested=chosen.suggested,
                )
                if not making:
                    yield _IN_PLAY
                    return
                if not member and belongs_to_tradition(after):
                    yield _NOTHING_FREE
                yield from told(context, after)
                yield from told_of_paid(context, after)
                yield how_they_stand(replace(context, character=after))

            return asked_with(asking, says)

        return FormRequest(
            title="Choose Tradition",
            asks=asks,
            build=lambda answers: answered(answers)[1],
            tick=lambda given, key, value, others: tick_from(
                answered(given)[0], key, value, others
            ),
            confirm="Save",
        )


def with_choose_act(found: Subject, listed: SectionView) -> SectionView:
    if not _may_choose(found):
        return listed
    form = ChooseTraditionForm(character_id=found.character.id)
    return replace(listed, acts=(Act(label="Choose tradition", form=form),))


def belongs(context: SeenContext) -> bool:
    return belongs_to_tradition(context.character)


def abilities_of_tradition(
    context: SeenContext, listed: tuple[Entry, ...]
) -> tuple[Entry, ...]:
    """Those of the Abilities `listed` on their sheet that their tradition
    brings: with a Virtue or Flaw it names, with what the House gives them for
    it, or by requiring one."""
    character, catalog = context.character, context.catalog
    found = catalog.known(character.tradition_id or "")
    member = has_tradition_house(context.rules)
    named: set[str] = set()
    brought: set[str] = set()
    if isinstance(found, MagicalTradition):
        named = {ref.id for ref in entries_of_tradition(found)}
        brought = {held.id for held in found.required.abilities}
    for held in character.virtues_and_flaws:
        by_house = member and held.grant and held.grant.by_house
        entry = catalog.get(held.id)
        if (by_house or held.id in named) and isinstance(entry, VirtueOrFlaw):
            brought |= {given.id for given in entry.grants.abilities}
    keys = {row_key(held) for held in character.abilities if held.id in brought}
    return tuple(entry for entry in listed if entry.key in keys)


def as_chapter(found: Subject, listed: SectionView) -> SectionView:
    """The chapter goes by the tradition's name, and each of its Abilities is
    changed there as it is among the rest."""
    named = with_ability_acts(found, listed)
    known = found.context.catalog.known(found.character.tradition_id or "")
    title = (
        known.label()
        if isinstance(known, MagicalTradition)
        else tradition_fact(found.viewed).value
    )
    return replace(named, title=title, acts=())
