"""The Grand Tribunal (DE p. 22): held every 33 years at Durenmar, for
the whole Order. Three representatives come from each regional Tribunal,
and the Primi of every House attend; the Primus of House Bonisagus is its
Praeco and the Primus of House Guernicus its Presiding Quaesitor. It
alone has authority over the whole Order, and settles disputes between
Tribunals.

A Tribunal record following this package is the Grand Tribunal: it holds
no covenants, and its votes are its delegates', a vote each (as Envoys).
Kept in the package's data: "delegates", each {"id", "name", "sent_by"
(a regional Tribunal's id, or "" for a Primus), "house" (a Primus's
House), "character_id" (optional), "covenant" (typed, for one not of the
saga), "proxies" (the sigils they carry for others)}. In the hall each
regional Tribunal's delegates sit together, and the Primi apart.

Its quorum is any legal Tribunal's (DE p. 22): at least twelve magi from
at least four covenants, and a Quaesitor; here the delegates, a magus of
the saga counted at his covenant, and the Primus of Guernicus (or a
Guernicus magus among them) the Quaesitor. Naming the Primi of Bonisagus
and Guernicus as magi of the saga makes them the Praeco and the Presiding
Quaesitor, as the book has it.
"""

from __future__ import annotations

from typing import Any, TypedDict, cast

from .. import catalog
from ..commands import Command, Confirm, Form, SectionOps
from ..form_spec import DialogField
from ..grids import Grid
from ..markup import escape
from ..models import Meeting, Saga, Tribunal, new_instance_id
from ..neighbour_lists import named_character
from ..sections import DELEGATES_SECTION
from . import (
    Envoy,
    PackageList,
    PackageTab,
    TribunalPackage,
    entries,
    register,
)

KEY = "grand"
SOURCE = "Ars Magica Definitive Edition, The Grand Tribunal, p. 22"
#: Where it is always held, and how often.
PLACE = "Durenmar"
EVERY = 33
#: Representatives each regional Tribunal sends.
REPRESENTATIVES = 3
#: A legal Tribunal's quorum (DE p. 22).
QUORUM_MAGI = 12
QUORUM_COVENANTS = 4
BONISAGUS, GUERNICUS = "house_bonisagus", "house_guernicus"


class Delegate(TypedDict, total=False):
    """One delegate, as the package's data keeps them."""

    id: str
    name: str
    #: A regional Tribunal's id, or "" for a Primus.
    sent_by: str
    #: A Primus's House.
    house: str
    character_id: str
    #: Typed, for one not of the saga.
    covenant: str
    #: The sigils they carry for others.
    proxies: int


class GrandData(TypedDict, total=False):
    """The package's data."""

    delegates: list[Delegate]


def delegates(tribunal: Tribunal) -> list[Delegate]:
    found = cast(list[Delegate], entries(tribunal, KEY, "delegates"))
    for entry in found:
        entry.setdefault("id", new_instance_id())
    return found


def regional(saga: Saga, tribunal: Tribunal) -> list[Tribunal]:
    """The saga's other Tribunals, which send representatives."""
    return [t for t in saga.tribunals if t.id != tribunal.id and t.package != KEY]


def _house_name(house_id: str) -> str:
    found = catalog.load_house_catalog_by_id().get(house_id)
    return found.name if found is not None else house_id


def _sent_by(saga: Saga, entry: Delegate) -> str:
    if sent_by := entry.get("sent_by"):
        sender = saga.tribunal(sent_by)
        return sender.name if sender is not None else "a Tribunal no longer kept"
    house = entry.get("house") or ""
    return f"Primus of House {_house_name(house)}" if house else "a Primus"


#: Where the Primi sit: apart from the regional delegations.
PRIMI = "The Primi"


def envoys(saga: Saga, tribunal: Tribunal, _meeting: Meeting) -> list[Envoy]:
    """Every delegate, a vote each, and one for each sigil they carry;
    a regional Tribunal's sit together, and the Primi apart."""
    return [
        Envoy(
            f"delegate_{d.get('id', '')}",
            d.get("name") or "(unnamed)",
            _sent_by(saga, d),
            _sent_by(saga, d) if d.get("sent_by") else PRIMI,
            d.get("proxies", 0),
        )
        for d in delegates(tribunal)
    ]


def _covenant(saga: Saga, entry: Delegate) -> str:
    """The delegate's covenant: his of the saga, or as typed ("" unknown)."""
    character = saga.character(entry.get("character_id") or "")
    if character is not None and character.covenant_id:
        found = saga.covenant(character.covenant_id)
        if found is not None:
            return found.name
    return str(entry.get("covenant") or "").strip()


def _quaesitor(saga: Saga, entry: Delegate) -> bool:
    if not entry.get("sent_by") and entry.get("house") == GUERNICUS:
        return True
    character = saga.character(entry.get("character_id") or "")
    return character is not None and character.hermetic.house == GUERNICUS


def quorum(saga: Saga, tribunal: Tribunal, _meeting: Meeting) -> str:
    """Twelve magi from four covenants and a Quaesitor (DE p. 22)."""
    found = delegates(tribunal)
    covenants = {c.casefold() for d in found if (c := _covenant(saga, d))}
    quaesitor = any(_quaesitor(saga, d) for d in found)
    unknown = sum(1 for d in found if not _covenant(saga, d))
    words = (
        f"{len(found)} delegate{'' if len(found) == 1 else 's'} from "
        f"{len(covenants)} covenant{'' if len(covenants) == 1 else 's'}"
        + (f" ({unknown} not named)" if unknown else "")
        + (", and a Quaesitor" if quaesitor else ", and no Quaesitor")
    )
    lacking = []
    if len(found) < QUORUM_MAGI:
        lacking.append(f"{QUORUM_MAGI} magi")
    if len(covenants) < QUORUM_COVENANTS:
        lacking.append(f"{QUORUM_COVENANTS} covenants")
    if not quaesitor:
        lacking.append("a Quaesitor")
    if lacking:
        return f"{words}: not quorate (it needs {', '.join(lacking)})"
    return f"{words}: quorate"


def officers(tribunal: Tribunal) -> None:
    """The Primus of Bonisagus is the Praeco, the Primus of Guernicus the
    Presiding Quaesitor (DE p. 22), when named as magi of the saga."""
    for entry in delegates(tribunal):
        character = entry.get("character_id")
        if entry.get("sent_by") or not character:
            continue
        if entry.get("house") == BONISAGUS:
            tribunal.praeco_id = character
        elif entry.get("house") == GUERNICUS:
            tribunal.quaesitor_id = character


def delegates_title(_saga: Saga, tribunal: Tribunal) -> str:
    return f"Delegates ({len(delegates(tribunal))})"


def delegates_grid(saga: Saga, tribunal: Tribunal) -> Grid:
    rows = [
        [d.get("name") or "(unnamed)", _sent_by(saga, d)] for d in delegates(tribunal)
    ]
    return Grid(
        ["Delegate", "Sent by"],
        rows,
        list(range(len(rows))),
        f"No delegates yet: {REPRESENTATIVES} representatives from each regional "
        "Tribunal, and the Primi of every House (DE p. 22).",
        caps=[30, 0],
    )


def delegate_fields(
    saga: Saga, tribunal: Tribunal, entry: Delegate | None
) -> list[DialogField]:
    e = entry or {}
    tribunals = [(escape(t.name), t.id) for t in regional(saga, tribunal)]
    houses = [(escape(h.name), h.id) for h in catalog.load_house_catalog()]
    people = [(escape(c.name), c.id) for c in saga.characters if c.type == "magus"]
    return [
        DialogField("name", "Name", "text", e.get("name", ""), required=True),
        DialogField(
            "sent_by",
            "Representing",
            "select",
            e.get("sent_by") or None,
            options=tribunals,
            allow_blank=True,
            placeholder="(none: a Primus)",
            hint=f"{REPRESENTATIVES} representatives from each regional Tribunal.",
        ),
        DialogField(
            "house",
            "Primus of House",
            "select",
            e.get("house") or None,
            options=houses,
            allow_blank=True,
            placeholder="(choose)",
            show_if=lambda v: not v.get("sent_by"),
            hint="Bonisagus's Primus is the Praeco, Guernicus's the Presiding "
            "Quaesitor: named as a magus of the saga, they're made so (DE p. 22).",
        ),
        DialogField(
            "character_id",
            "A magus of the saga",
            "select",
            e.get("character_id") or None,
            options=people,
            allow_blank=True,
            placeholder="(none)",
        ),
        DialogField(
            "covenant",
            "Of the covenant",
            "text",
            e.get("covenant", ""),
            hint="For one not of the saga: the quorum counts covenants (DE p. 22).",
            show_if=lambda v: not v.get("character_id"),
        ),
        DialogField(
            "proxies",
            "Sigils carried",
            "int",
            e.get("proxies", 0),
            hint="Other magi's sigils they carry by proxy, each a vote of its own.",
        ),
    ]


def _problem(
    tribunal: Tribunal, entry: Delegate | None, values: dict[str, Any]
) -> str | None:
    sender = values.get("sent_by")
    if sender:
        already = [
            d
            for d in delegates(tribunal)
            if d.get("sent_by") == sender and d is not entry
        ]
        if len(already) >= REPRESENTATIVES:
            return f"That Tribunal sends {REPRESENTATIVES} representatives already."
    elif not values.get("house"):
        return "Choose the Tribunal represented, or the House whose Primus this is."
    return None


def delegate_ops(saga: Saga, tribunal: Tribunal) -> SectionOps:
    def form(entry: Delegate | None) -> Form:
        def apply(values: dict[str, Any]) -> None:
            target: Delegate = entry if entry is not None else {"id": new_instance_id()}
            sender = values.get("sent_by") or ""
            target.update(
                {
                    "name": values.get("name") or "",
                    "sent_by": sender,
                    "house": "" if sender else values.get("house") or "",
                    "character_id": values.get("character_id") or "",
                    "covenant": ""
                    if values.get("character_id")
                    else (values.get("covenant") or ""),
                    "proxies": max(0, int(values.get("proxies") or 0)),
                }
            )
            if entry is None:
                delegates(tribunal).append(target)
            officers(tribunal)

        return Form(
            "Add a Delegate" if entry is None else "Edit a Delegate",
            lambda: delegate_fields(saga, tribunal, entry),
            apply,
            validate=lambda values: _problem(tribunal, entry, values),
            save_label="Add" if entry is None else "Save",
            help_id=DELEGATES_SECTION,
        )

    def remove(index: int) -> Command:
        entry = delegates(tribunal)[index]

        def apply() -> None:
            delegates(tribunal).remove(entry)

        return Confirm(f"Delete {escape(entry.get('name') or 'the delegate')}?", apply)

    return SectionOps(
        add=lambda: form(None),
        edit=lambda index: form(delegates(tribunal)[index]),
        remove=remove,
        rows=lambda: [d.get("name") or "(unnamed)" for d in delegates(tribunal)],
    )


GRAND = TribunalPackage(
    KEY,
    "The Grand Tribunal",
    customs="Delegates of the whole Order",
    tabs=(
        PackageTab(
            "Delegates",
            "tab-trib-delegates",
            (
                PackageList(
                    DELEGATES_SECTION,
                    delegates_title,
                    delegates_grid,
                    delegate_ops,
                    # A delegate not of the saga names no one to open.
                    opens=lambda saga, tribunal, row: named_character(
                        saga, delegates(tribunal), row, "character_id"
                    ),
                ),
            ),
        ),
    ),
    envoys=envoys,
    quorum=quorum,
    about="The Order's Grand Tribunal, every 33 years at Durenmar: three "
    "representatives from each regional Tribunal and the Primi of every "
    "House vote, a vote each; the Primus of Bonisagus presides as Praeco and "
    "the Primus of Guernicus as Presiding Quaesitor (DE p. 22). It holds no "
    "covenants of its own.",
    data_type=GrandData,
)

register(GRAND)
