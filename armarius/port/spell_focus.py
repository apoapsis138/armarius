"""Whether a character's spells are within their Magical Focus, wherever that is
said or asked: the words for the Focus, the mark on a total that counts it, and
the form that changes it for one spell.

Pattern: Presentation Model. The rules count the Focus and the page draws it.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace

from ..catalog import Catalog, Spell
from ..commands import Put
from ..records import TakenEntry
from ..rules import RuleContext, casting_score, held_focus
from ..seats import Viewer
from ..store import SagaReads
from .creation import saving
from .forms import Act, Answer, Asked, FormRequest, Question
from .subject import Subject, subject

#: What a total that counts the Focus ends in.
MARK = "†"
#: What the answer is called, on a form and in what it answers.
WITHIN = "within_focus"


@dataclass(frozen=True, slots=True, kw_only=True)
class SpellFocus:
    """The Magical Focus that counts for a character, in words."""

    #: "Magical Focus", with what it covers as they named it.
    name: str
    #: Where it is printed.
    page: str

    @property
    def heading(self) -> str:
        return f"Within {self.name}"

    @property
    def beneath(self) -> str:
        """What the mark means, under a list with one on it."""
        return (
            f"{MARK} Within {self.name}. Its lowest applicable Art, a requisite "
            f"included, counts again ({self.page})."
        )


def spell_focus(context: RuleContext) -> SpellFocus | None:
    """None if they have none, or the saga leaves the rule out."""
    if (held := held_focus(context)) is None:
        return None
    entry, taken = held
    within = ", ".join(each.value for each in taken.choices) or taken.detail
    return SpellFocus(
        name=f"Magical Focus: {within}" if within else "Magical Focus",
        page=context.catalog.cite(entry.citation),
    )


def counted(total: int, *, within: bool) -> str:
    """A total, marked if the Focus is counted in it."""
    return f"{total} {MARK}" if within else str(total)


def edit_spell_act(found: Subject, held: TakenEntry, label: str) -> tuple[Act, ...]:
    """What changes a spell they know; none for one with nothing to change."""
    catalog = found.context.catalog
    if (
        found.standing == "anyone"
        or not isinstance(catalog.get(held.id), Spell)
        or spell_focus(found.context) is None
    ):
        return ()
    form = EditSpellForm(character_id=found.character.id, spell=held)
    return (Act(label=label, form=form, in_full=f"Edit {catalog.label(held)}"),)


@dataclass(frozen=True, slots=True, kw_only=True)
class EditSpellForm:
    """Whether a spell they know is within their Magical Focus."""

    character_id: str
    #: All the page had of it, so one changed since isn't changed unseen.
    spell: TakenEntry

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = subject(saga, viewer, self.character_id, catalog, play_state=None)
        held, spell = self.spell, catalog.get(self.spell.id)
        if (
            found is None
            or held not in found.character.spells
            or not isinstance(spell, Spell)
            or (focus := spell_focus(found.context)) is None
        ):
            return None
        who, name = found.character, catalog.label(held)
        inside, outside = (
            casting_score(found.context, spell, within_focus=within).total
            for within in (True, False)
        )

        def ticked(given: Mapping[str, Answer]) -> bool:
            return given.get(WITHIN, held.within_focus) is True

        def asks(given: Mapping[str, Answer]) -> Asked:
            within = Question(
                key=WITHIN,
                label="Within my Focus",
                kind="yes_no",
                now=ticked(given),
                note=f"{focus.name}. The lowest applicable Art counts again "
                f"({focus.page}).",
            )
            return Asked(
                questions=(within,),
                says=f"Casting Score {inside} within my Focus, {outside} outside it.",
            )

        def build(answers: Mapping[str, Answer]) -> Put:
            made, at = (
                replace(held, within_focus=ticked(answers)),
                who.spells.index(held),
            )
            spells = (*who.spells[:at], made, *who.spells[at + 1 :])
            where = "within" if made.within_focus else "outside"
            did = f"has {name} {where} their Magical Focus"
            return saving(found, replace(who, spells=spells), did)

        return FormRequest(title=f"Edit {name}", asks=asks, build=build, confirm="Save")
