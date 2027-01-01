"""How much vis with a Taint that has a warning someone has ever used, which
only their storyguide reads and sets (DE p. 422)."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Final

from ..catalog import Catalog
from ..commands import SetTaintedVisUsed
from ..rules import names_of_taints, pawns_in_words, with_vis_used
from ..seats import Viewer
from ..store import SagaReads
from .entry_choices import Asking
from .forms import Act, Answer, Asked, FormRequest
from .sheet import Entry, Section, SectionView, SeenContext
from .subject import Subject, run_by


def _used(taint: str, catalog: Catalog) -> str:
    return f"{names_of_taints((taint,), catalog)} vis used"


def _counts(context: SeenContext) -> tuple[Entry, ...]:
    return tuple(
        Entry(
            key=used.taint,
            cells=(_used(used.taint, context.catalog), pawns_in_words(used.pawns)),
        )
        for used in context.character.tainted_vis_used
    )


#: A line for each Taint they have used any vis of, and no section without one.
VIS_USED: Final[dict[str, Section]] = {
    "tainted_vis_used": Section(
        title="Vis used",
        columns=("Taint", "Pawns"),
        reads=("tainted_vis_used",),
        entries=_counts,
        given=lambda context: bool(context.character.tainted_vis_used),
    )
}


def with_count_acts(found: Subject, listed: SectionView) -> SectionView:
    who = found.character.id

    def edit(used: Entry) -> Act:
        form = VisUsedForm(character_id=who, taint=used.key)
        return Act(label="Edit", form=form, in_full=f"Edit {used.cells[0]}")

    entries = tuple(replace(each, acts=(edit(each),)) for each in listed.entries)
    return replace(listed, entries=entries)


@dataclass(frozen=True, slots=True, kw_only=True)
class VisUsedForm:
    """How many pawns with one Taint they have used, whatever was counted."""

    character_id: str
    taint: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = run_by(saga, viewer, self.character_id, catalog)
        if found is None:
            return None
        who = found.character
        counted = {used.taint: used.pawns for used in who.tainted_vis_used}
        if self.taint not in counted:
            return None

        def answered(given: Mapping[str, Answer]) -> tuple[Asking, int]:
            asking = Asking(found.context, given)
            pawns = asking.number("pawns", "Pawns", counted[self.taint])
            try:
                with_vis_used(who, self.taint, pawns)
            except ValueError as wrong:
                asking.wrong(str(wrong))
            return asking, pawns

        def asks(given: Mapping[str, Answer]) -> Asked:
            asking, _ = answered(given)
            return Asked(questions=tuple(asking.questions), problem=asking.problem)

        def build(answers: Mapping[str, Answer]) -> SetTaintedVisUsed:
            return SetTaintedVisUsed(
                actor=found.actor,
                read=found.read,
                character_id=self.character_id,
                taint=self.taint,
                pawns=answered(answers)[1],
            )

        title = _used(self.taint, catalog)
        return FormRequest(title=title, asks=asks, build=build, confirm="OK")
