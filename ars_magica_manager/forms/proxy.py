"""A magus's Tribunal section and its Edit: who holds their voting sigil
by proxy, their direction for each case on their residential Tribunal's
docket (HoH: TL p. 48), and, for the storyguide, their standing leaning
toward its covenants (sigil_casting.py casts the seat from them).

The holder and directions are asked of the host by the one rule
(tribunal_proxies.why_not_direct): here on the host's own window, or
through the Remote seat while a game is joined, as an Aegis invitation
is. A standing leaning is the storyguide's alone, kept on the host.

Pattern: a FieldsDialog builder (`_fields`) for a `commands.Form`.
"""

from __future__ import annotations

from typing import Any

from .. import at_table, tribunal_proxies, tribunals, viewing
from ..blocs import AGAINST, FOR
from ..commands import (
    Choice,
    Choose,
    Command,
    Confirm,
    Form,
    PickerKind,
    Refuse,
    notes,
)
from ..form_spec import DialogField
from ..markup import aligned, escape
from ..models import CASE_OPEN, Case, Character, Covenant, Saga, TribunalDiaryEntry
from ..rules import sigils
from ..sections import PROXY_SECTION
from ..tribunal_proxies import DIRECTION_WORDS, GILD, Call, DisownCall, ProxyCall

TITLE = "Edit Tribunal"
#: The Diary's Disown button, which a choice of magi drops from.
DISOWN_ANCHOR = "tribunal_disown"
HOLDER = "holder"
#: A case's direction field is this and the case's id; a covenant's
#: standing leaning field, LEAN and the covenant's id.
CASE = "case:"
LEAN = "lean:"
#: A standing leaning's choices: none, for the covenant, against it.
LEANINGS = [
    ("No standing view", ""),
    ("Stands with it", FOR),
    ("Stands against it", AGAINST),
]


def shown(character: Character) -> bool:
    """Whether the sheet has a Tribunal section: a magus's."""
    return character.type == "magus"


def docket(saga: Saga, magus: Character) -> list[Case]:
    """The cases on the magus's residential Tribunal's docket, which their
    directions name."""
    tribunal = tribunal_proxies.residence(saga, magus)
    if tribunal is None:
        return []
    return [c for c in tribunal.cases if c.status == CASE_OPEN]


def _parties(saga: Saga, magus: Character) -> list[Covenant]:
    """The covenants a standing leaning may name: their Tribunal's, but
    their own."""
    tribunal = tribunal_proxies.residence(saga, magus)
    if tribunal is None:
        return []
    return [
        c for c in tribunals.covenants_of(saga, tribunal) if c.id != magus.covenant_id
    ]


def _storyguide_here() -> bool:
    """Whether the host's own storyguide sits here: the one who keeps a
    standing leaning."""
    return at_table.seat() is None and viewing.current().is_storyguide


def text(saga: Saga, magus: Character) -> str:
    """The section's words (markup): whose hand casts the sigil, each
    direction, and each standing leaning."""
    voting = sigils.sigil_text(saga, magus)
    lines = [escape(voting or "They cast their own voting sigil.")]
    holder = saga.character(magus.hermetic.sigil_holder or None)
    cases = {c.id: c for c in docket(saga, magus)}
    if holder is not None and cases:
        rows = [
            (
                escape(case.title),
                escape(
                    DIRECTION_WORDS.get(
                        magus.hermetic.proxy_directions.get(case.id, ""), ""
                    )
                ),
            )
            for case in cases.values()
        ]
        lines.append(aligned(rows))
    for covenant_id, feeling in magus.hermetic.standing_leanings.items():
        covenant = saga.covenant(covenant_id or None)
        if covenant is None or feeling not in (FOR, AGAINST):
            continue
        how = "with" if feeling == FOR else "against"
        lines.append(f"Stands {how} {escape(covenant.name)} whenever it is a party.")
    return "\n".join(lines)


def _fields(saga: Saga, magus: Character, keeps_leanings: bool) -> list[DialogField]:
    h = magus.hermetic
    others = [
        (c.name, c.id)
        for c in sorted(saga.characters, key=lambda c: c.name)
        if c.type == "magus"
        and c.id != magus.id
        and not c.wounds.dead
        and viewing.reads(c)
    ]
    found = [
        DialogField(
            HOLDER,
            "Sigil held by",
            "select",
            h.sigil_holder,
            options=others,
            allow_blank=True,
            placeholder="(they cast it)",
            hint="A magus who attends casts it in their place at their residential "
            "Tribunal; their seat in the Hall sits with that magus (HoH: TL p. 48).",
        )
    ]
    tribunal = tribunal_proxies.residence(saga, magus)
    words = [
        (words, how)
        for how, words in DIRECTION_WORDS.items()
        if how != GILD or tribunal_proxies.package_has_gilds(tribunal)
    ]
    for index, case in enumerate(docket(saga, magus)):
        found.append(
            DialogField(
                f"{CASE}{case.id}",
                case.title,
                "select",
                h.proxy_directions.get(case.id, ""),
                options=words,
                show_if=lambda values: bool(values.get(HOLDER)),
                hint=(
                    "For or Against binds the holder: to cast it otherwise is a "
                    "high crime. Holder's choice leaves it to them, a free proxy, "
                    "whose vote may be disowned afterwards (HoH: TL p. 48)."
                    if index == 0
                    else ""
                ),
            )
        )
    if keeps_leanings:
        for index, covenant in enumerate(_parties(saga, magus)):
            found.append(
                DialogField(
                    f"{LEAN}{covenant.id}",
                    covenant.name,
                    "select",
                    h.standing_leanings.get(covenant.id, ""),
                    options=LEANINGS,
                    hint=(
                        "A standing view of a covenant: whenever it is a party, "
                        "the magus votes with or against it, whatever their bloc "
                        "asks."
                        if index == 0
                        else ""
                    ),
                )
            )
    return found


def ask(saga: Saga, call: Call) -> str | None:
    """Make `call` (a proxy, or disowning a free proxy's vote): asked of
    the host through the Remote seat while a game is joined, else on the
    host's own window (as the Player who sits there, or by the storyguide
    here). Why not, or None."""
    table = at_table.seat()
    viewer = viewing.current()
    if table is not None:
        return table.proxy(call)
    if viewer.player is not None:
        return tribunal_proxies.at_window(saga, viewer.player, call)
    if why := tribunal_proxies.why_not(saga, viewer, call):
        return why
    tribunal_proxies.carry_out(saga, call)
    return None


def disown(saga: Saga, entry: TribunalDiaryEntry) -> Command:
    """Disown the vote a free proxy cast at `entry` (HoH: TL p. 48): for
    the one magus the viewer may act as, or a menu of them."""
    title = "Disown the vote"
    magi = tribunal_proxies.disownable(saga, viewing.current(), entry)
    if not magi:
        return Refuse(title, "No free proxy's vote here is yours to disown.")

    def apply(magus_id: str) -> list[str]:
        if why := ask(saga, DisownCall(magus_id, entry.id)):
            return notes(escape(why))
        return []

    if len(magi) == 1:
        only = magi[0]
        return Confirm(
            f"Disown the vote cast with {only.name}'s sigil? It takes the "
            "legal responsibility from them, and insults its holder.",
            lambda: apply(only.id),
            yes_label="Disown",
            title=title,
        )
    return Choose(
        title,
        lambda: [Choice(m.name, m.id) for m in magi],
        apply,
        kind=PickerKind.MENU,
        anchor=DISOWN_ANCHOR,
    )


def form(saga: Saga, magus: Character) -> Form:
    """Edit Tribunal: who holds the sigil and the directions for each case,
    and (the storyguide's) the standing leanings."""
    keeps_leanings = _storyguide_here()

    def apply(values: dict[str, Any]) -> list[str]:
        holder = str(values.get(HOLDER) or "")
        directions = tuple(
            (case.id, how)
            for case in docket(saga, magus)
            if holder and (how := str(values.get(f"{CASE}{case.id}") or ""))
        )
        if why := ask(saga, ProxyCall(magus.id, holder, directions)):
            return notes(escape(why))
        if keeps_leanings:
            magus.hermetic.standing_leanings = {
                covenant.id: feeling
                for covenant in _parties(saga, magus)
                if (feeling := str(values.get(f"{LEAN}{covenant.id}") or ""))
                in (FOR, AGAINST)
            }
        return []

    return Form(
        TITLE,
        lambda: _fields(saga, magus, keeps_leanings),
        apply,
        help_id=PROXY_SECTION,
    )
