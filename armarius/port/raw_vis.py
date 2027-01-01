"""The raw vis someone has, as their sheet and the Creation Worksheet list it,
and the forms that add, change, delete, give and consume it (DE pp. 212, 422).
What only a storyguide may know of a lot is read from what the viewer sees of
the character, so nothing here tells anyone else of it."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from functools import partial
from typing import ClassVar, Final, cast

from ..catalog import Catalog, Taint
from ..commands import (
    AddRawVis,
    Command,
    ConsumeVisPawn,
    DeleteRawVis,
    EditRawVis,
    GiveRawVis,
    RecordsRead,
    Refused,
    TaintMark,
)
from ..records import ARTS, UNNAMED, Art, Character, VisLot, one_line
from ..rules import (
    check_raw_vis,
    forms_hungered_for,
    has_days,
    has_warning,
    names_of_taints,
    pawns_in_words,
    vis_in_order,
    vis_words,
)
from ..seats import Viewer
from ..store import SagaReads
from .creation import called
from .entry_choices import Asking
from .forms import (
    OUT_OF_DATE,
    Act,
    ActForm,
    Answer,
    Asked,
    Choice,
    FormRequest,
    Question,
)
from .personal_gear import GIVE, in_name_order, others_known
from .sheet import Entry, Fact, SectionView, SeenContext, Summary
from .subject import Subject, subject

VIS_COLUMNS: Final = ("Art", "Pawns", "What it's in", "Taint")
VIS_FIGURES: Final = ("Pawns",)
NO_VIS: Final = "No raw vis yet."
CONSUME: Final = "Consume a Pawn"
#: What a storyguide's list says after a Taint the players don't know of.
_UNKNOWN: Final = "(unknown)"
#: What vis with no Taint is picked by, which no catalog id can be.
_UNTAINTED: Final = "-"


# --- What is listed ---


def _named(lot: VisLot) -> str:
    return f"{lot.art.capitalize()} vis"


def raw_vis(context: SeenContext) -> tuple[Entry, ...]:
    return tuple(_entry(lot, context.catalog) for lot in context.character.raw_vis)


def _entry(lot: VisLot, catalog: Catalog) -> Entry:
    """Its row. A Taint that isn't known to the players reaches here only for
    whoever runs the character."""
    hidden = lot.taint is not None and not lot.taint_known
    apart = _UNKNOWN if hidden else ""
    taint = " ".join(filter(None, (names_of_taints((lot.taint,), catalog), apart)))
    cells = (lot.art.capitalize(), str(lot.pawns), lot.words, taint)
    return Entry(
        key=lot.id,
        cells=cells,
        ends_apart=apart,
        details=Summary(
            title=_named(lot),
            facts=tuple(
                Fact(label=label, value=value)
                for label, value in zip(VIS_COLUMNS, cells, strict=True)
                if value
            ),
        ),
    )


def _advice(found: Subject) -> tuple[str, ...]:
    """What their Virtues and Flaws say of the vis they hold, each in a line."""
    cite = found.context.catalog.cite
    return tuple(
        f"{check.mark} {check.step}: {check.words[:1].lower()}"
        f"{_cited(check.words[1:], cite(check.citation))}"
        for check in check_raw_vis(found.context)
        if check.citation
    )


def _cited(words: str, page: str) -> str:
    return f"{words.removesuffix('.')} ({page})."


def _edible(found: Subject) -> tuple[VisLot, ...]:
    """The lots they may consume a pawn of, in the order to offer them in."""
    if not has_days(found.character):
        return ()
    forms = forms_hungered_for(found.context)
    held = (lot for lot in found.character.raw_vis if lot.art in forms)
    return vis_in_order(held, found.context.catalog)


def with_raw_vis(found: Subject, listed: SectionView) -> SectionView:
    """Their raw vis with what is to be said of it, and what may be done with
    it, for whoever runs or plays them."""
    if found.standing == "anyone":
        return listed
    who = found.character
    forms = forms_hungered_for(found.context) if has_days(who) else ()
    eaten = {lot.id for lot in _edible(found)}
    gives = who.play_state != "In Creation"
    version = found.read.versions[who.id]
    consumes = ConsumeVisForm(character_id=who.id, version=version)

    def more(lot_id: str) -> tuple[Act, ...]:
        gift = GiveRawVisForm(character_id=who.id, lot_id=lot_id, version=version)
        give = Act(label=GIVE, form=gift)
        eat = Act(label=CONSUME, form=replace(consumes, lot_id=lot_id))
        return (*((give,) if gives else ()), *((eat,) if lot_id in eaten else ()))

    acting = _with_acts(found, listed, more)
    named = " or ".join(form.capitalize() for form in forms)
    consume = Act(
        label=CONSUME,
        form=consumes,
        why_not="" if eaten else f"They have no {named} vis.",
    )
    return replace(
        acting,
        entry_acts=(*acting.entry_acts, *((GIVE,) if gives else ())),
        then=(consume,) if forms else (),
        advice=_advice(found),
    )


def _with_acts(
    found: Subject,
    listed: SectionView,
    more: Callable[[str], tuple[Act, ...]] = lambda _: (),
) -> SectionView:
    """What may be done anywhere their vis is listed, with `more` for a lot."""
    who = found.character.id

    def acts(lot_id: str) -> tuple[Act, ...]:
        its = {"character_id": who, "lot_id": lot_id}
        return (
            Act(label="Edit", form=EditRawVisForm(**its)),
            Act(label="Delete", form=DeleteRawVisForm(**its), intent="take_off"),
            *more(lot_id),
        )

    form, full = AddRawVisForm(character_id=who), "Add Raw Vis"
    return replace(
        listed,
        entries=tuple(replace(each, acts=acts(each.key)) for each in listed.entries),
        acts=(Act(label="Add", form=form, in_full=full, in_menu=full),),
        entry_acts=("Edit", "Delete"),
    )


def starting_vis(found: Subject) -> SectionView:
    """What vis someone In Creation starts with."""
    listed = SectionView(
        key="raw_vis",
        title="Raw Vis",
        columns=VIS_COLUMNS,
        numeric_columns=VIS_FIGURES,
        entries=raw_vis(found.viewed),
        empty=NO_VIS,
    )
    if found.standing == "anyone":
        return listed
    return replace(_with_acts(found, listed), advice=_advice(found))


# --- The forms ---


def _found(
    saga: SagaReads, viewer: Viewer, character_id: str, catalog: Catalog, lot_id: str
) -> tuple[Subject, VisLot] | None:
    """The character and one lot they have; None if `viewer` may not change it
    or it is gone."""
    found = subject(saga, viewer, character_id, catalog, play_state=None)
    if found is None:
        return None
    held = found.character.raw_vis
    return next(((found, lot) for lot in held if lot.id == lot_id), None)


def _taint(asking: Asking, was: VisLot | None) -> TaintMark:
    """Ask what taints it, and whether that is unknown to the players: so to
    start with, whenever another Taint is chosen."""
    catalog, old = asking.context.catalog, was.taint if was else None
    named = {e.id: e.name for e in catalog.entries.values() if isinstance(e, Taint)}
    if old:  # which may be of a source out of play
        named[old] = names_of_taints((old,), catalog)
    offered = {_UNTAINTED: "None", **in_name_order(named)}
    picked = asking.pick("taint", "Taint", offered, old or _UNTAINTED)
    taint = None if picked in ("", _UNTAINTED) else picked
    unknown = asking.yes(
        # Each Taint's own, so that no answer given of one is kept for another.
        f"unknown {picked}",
        "Unknown",
        now=taint is not None and not (was and taint == old and was.taint_known),
        fixed="" if taint else "There is no Taint to know of.",
    )
    return TaintMark(taint=taint, known=taint is not None and not unknown)


def _asked(asking: Asking, found: Subject, was: VisLot | None) -> VisLot | None:
    """Ask for a lot, starting from how it `was`; None while the answers make
    none."""
    arts = {art: art.capitalize() for art in ARTS}
    now = was.art if was else ""
    art = asking.pick("art", "Art", arts, now, unmade="(choose one)")
    pawns = asking.number("pawns", "Pawns", was.pawns if was else 1)
    words = asking.words(
        "words",
        "What it's in",
        was.words if was else "",
        example="e.g. three golden acorns",
    )
    mark = TaintMark(taint=None, known=False)
    if found.standing == "storyguide":
        mark = _taint(asking, was)
    if asking.problem or asking.unmade:
        return None
    try:
        return VisLot(
            id=was.id if was else "new",
            art=cast("Art", art),
            pawns=pawns,
            words=one_line(words),
            taint=mark.taint,
            taint_known=mark.known,
        )
    except ValueError as wrong:
        asking.wrong(str(wrong))
        return None


def _form(
    found: Subject,
    was: VisLot | None,
    *,
    title: str,
    confirm: str,
    saves: Callable[..., Command],
) -> FormRequest:
    """A form for a lot, which `saves` it: `AddRawVis`, or `EditRawVis` of one.
    Only a storyguide's says anything of its Taint."""

    def asks(given: Mapping[str, Answer]) -> Asked:
        asking = Asking(found.context, given)
        _asked(asking, found, was)
        return Asked(questions=tuple(asking.questions), problem=asking.problem)

    def build(answers: Mapping[str, Answer]) -> Command:
        asking = Asking(found.context, answers)
        if (lot := _asked(asking, found, was)) is None:
            raise ValueError(asking.problem or "Say which Art it is of.")
        runs = found.standing == "storyguide"
        return saves(
            actor=found.actor,
            read=found.read,
            character_id=found.character.id,
            art=lot.art,
            pawns=lot.pawns,
            words=lot.words,
            mark=TaintMark(taint=lot.taint, known=lot.taint_known) if runs else None,
        )

    return FormRequest(title=title, asks=asks, build=build, confirm=confirm)


@dataclass(frozen=True, slots=True, kw_only=True)
class AddRawVisForm:
    """Adds a lot, whose Taint only a storyguide is asked about."""

    character_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        found = subject(saga, viewer, self.character_id, catalog, play_state=None)
        if found is None:
            return None
        return _form(found, None, title="Add Raw Vis", confirm="Add", saves=AddRawVis)


@dataclass(frozen=True, slots=True, kw_only=True)
class EditRawVisForm:
    """Changes a lot. A player's answers leave any Taint as it is, and say
    nothing of one they don't know of."""

    character_id: str
    lot_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        got = _found(saga, viewer, self.character_id, catalog, self.lot_id)
        if got is None:
            return None
        found, was = got
        saves = partial(EditRawVis, lot_id=was.id)
        title = f"Edit {_named(was)}"
        return _form(found, was, title=title, confirm="Save", saves=saves)


@dataclass(frozen=True, slots=True, kw_only=True)
class DeleteRawVisForm:
    """Whether to delete a lot of theirs, all its pawns at once."""

    character_id: str
    lot_id: str

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        got = _found(saga, viewer, self.character_id, catalog, self.lot_id)
        if got is None:
            return None
        found, gone = got
        command = DeleteRawVis(
            actor=found.actor,
            read=found.read,
            character_id=found.character.id,
            lot_id=gone.id,
        )
        return FormRequest(
            title="Are you sure?",
            asks=lambda _: Asked(questions=(), says=f"Delete {vis_words(gone)}?"),
            build=lambda _: command,
            confirm="Delete",
        )


def _has_of(who: Character, art: Art) -> str:
    """How much vis of that Art someone has, which whoever reads them may
    know."""
    held = sum(lot.pawns for lot in who.raw_vis if lot.art == art)
    what = f"{pawns_in_words(held)} of" if held else "no"
    return f"{who.name or UNNAMED} has {what} {art.capitalize()} vis."


@dataclass(frozen=True, slots=True, kw_only=True)
class GiveRawVisForm:
    """Whom to give a lot of theirs to, of everyone the viewer knows of, and how
    many of its pawns."""

    character_id: str
    lot_id: str
    #: The character as the page read them: nothing is given but what was shown.
    version: int
    title: ClassVar[str] = "Give Raw Vis"

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | None:
        made = self.prepare(saga, viewer, catalog)
        return None if isinstance(made, Refused) else made

    def prepare(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest | Refused:
        with saga.snapshot():
            got = _found(saga, viewer, self.character_id, catalog, self.lot_id)
            others = others_known(saga, viewer, self.character_id)
        if got is None or got[0].character.play_state == "In Creation":
            return Refused("stale", OUT_OF_DATE)
        found, lot = got
        if found.read.versions[self.character_id] != self.version:
            return Refused("stale", OUT_OF_DATE)
        named = {id: each.record.name or UNNAMED for id, each in others.items()}

        def answered(given: Mapping[str, Answer]) -> tuple[Asking, str, int]:
            asking = Asking(found.context, given)
            to = asking.pick("to", "To", in_name_order(named))
            if to:
                note = _has_of(others[to].record, lot.art)
                asking.questions[-1] = replace(asking.questions[-1], note=note)
            if not named:
                asking.wrong("There is nobody to give it to.")
            here = f"{called(found.seen)} has {pawns_in_words(lot.pawns)} here."
            pawns = asking.number("pawns", "Pawns", 1, here)
            if not 1 <= pawns <= lot.pawns:
                asking.wrong(f"Give from 1 to {lot.pawns}.")
            return asking, to, pawns

        def asks(given: Mapping[str, Answer]) -> Asked:
            asking, _, _ = answered(given)
            questions = tuple(asking.questions)
            return Asked(questions=questions, intro=lot.words, problem=asking.problem)

        def build(answers: Mapping[str, Answer]) -> GiveRawVis:
            _, to, pawns = answered(answers)
            return GiveRawVis(
                actor=found.actor,
                read=RecordsRead({**found.read.versions, to: others[to].version}),
                character_id=self.character_id,
                lot_id=self.lot_id,
                pawns=pawns,
                receiver_id=to,
            )

        title = f"Give {_named(lot)}"
        return FormRequest(title=title, asks=asks, build=build, confirm="Give")


def _warning(lot: VisLot, catalog: Catalog) -> str:
    """What the book says before vis with its Taint is used; empty for nothing.
    A Taint the players don't know of gives none to anyone, its storyguide
    included, as it is used like any other vis."""
    entry = catalog.known(lot.taint or "")
    if not lot.taint_known or not isinstance(entry, Taint):
        return ""
    if not has_warning(lot.taint, catalog):
        return ""
    warning = _cited(entry.warning, catalog.cite(entry.citation))
    return f"This vis is {entry.name}.\n\n{warning}"


@dataclass(frozen=True, slots=True, kw_only=True)
class ConsumeVisForm:
    """Which lot someone with a hunger for vis consumes a pawn of (DE p. 133).
    With one lot to take it from, it is done at once, unless a warning is to be
    agreed to."""

    character_id: str
    #: The character as the page or form before it read them: a pawn is never
    #: taken of anything but what was shown.
    version: int
    #: The lot chosen; empty for none in particular.
    lot_id: str = ""
    title: ClassVar[str] = CONSUME

    def request(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest[Command | ActForm] | None:
        made = self.prepare(saga, viewer, catalog)
        return None if isinstance(made, Refused) else made

    def prepare(
        self, saga: SagaReads, viewer: Viewer, catalog: Catalog
    ) -> FormRequest[Command | ActForm] | Refused:
        found = subject(saga, viewer, self.character_id, catalog, play_state=None)
        if found is None or found.read.versions[self.character_id] != self.version:
            return Refused("stale", OUT_OF_DATE)
        lots = {lot.id: lot for lot in _edible(found) if self.lot_id in ("", lot.id)}
        if not lots:
            return Refused("stale", OUT_OF_DATE)
        if len(lots) > 1:
            return self._which(found, lots)
        [lot] = lots.values()
        says = _warning(lot, catalog)
        return FormRequest(
            title="Consume this pawn?" if says else CONSUME,
            asks=lambda _: Asked(questions=(), says=says),
            build=lambda _: self._eats(found, lot.id),
            confirm="Consume",
        )

    def _which(
        self, found: Subject, lots: Mapping[str, VisLot]
    ) -> FormRequest[Command | ActForm]:
        first, *others = lots.values()
        alike = all(lot.art == first.art for lot in others)

        def named(lot: VisLot) -> str:
            of = "" if alike else f" of {_named(lot)}"
            held = f"{pawns_in_words(lot.pawns)}{of}"
            known = (lot.taint,) if lot.taint_known else ()
            taint = names_of_taints(known, found.context.catalog)
            return ", ".join(filter(None, (held, lot.words, taint)))

        question = Question(
            key="from",
            label="From",
            kind="pick",
            now=first.id,
            choices=tuple(Choice(value=id, label=named(l)) for id, l in lots.items()),
        )

        def build(answers: Mapping[str, Answer]) -> Command | ActForm:
            lot = lots[str(answers["from"])]
            if _warning(lot, found.context.catalog):
                return replace(self, lot_id=lot.id)
            return self._eats(found, lot.id)

        return FormRequest(
            title=f"{CONSUME} of {_named(first) if alike else 'raw vis'}",
            asks=lambda _: Asked(questions=(question,)),
            build=build,
            confirm="Consume",
        )

    def _eats(self, found: Subject, lot_id: str) -> ConsumeVisPawn:
        return ConsumeVisPawn(
            actor=found.actor,
            read=found.read,
            character_id=self.character_id,
            lot_id=lot_id,
        )
