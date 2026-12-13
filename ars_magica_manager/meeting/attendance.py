"""Roll call and proxies step."""

from __future__ import annotations

from typing import Any

from .. import tribunal_packages, tribunals, world
from ..form_spec import DialogField, pairs
from ..markup import escape
from ..models import Meeting, Saga, Tribunal
from .base import (
    ALLOWED,
    RULINGS,
    Step,
    _attendance,
    _join,
    absent,
    carried,
    in_person,
    named_present,
    player_magi,
    present_text,
    quorum,
    ruling,
    saved_as_it_stands,
    shows,
)


class Attendance(Step):
    """The roll call: each covenant's magi ticked present (or the whole
    covenant at once), how many of a sketch covenant's unnamed magi came,
    and the proxies each carries with the Presiding Quaesitor's ruling on
    them."""

    def fields(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        found: list[DialogField] = []
        credential = tribunal_packages.of(tribunal).credential
        for covenant in tribunals.covenants_of(saga, tribunal):
            cid = covenant.id
            name = covenant.name
            magi = world.covenant_magi(saga, covenant)
            here = named_present(saga, meeting, covenant)
            if credential:
                lacks = tribunal_packages.lacks_credential(saga, tribunal, covenant)
                found.append(
                    DialogField(
                        f"shows_{cid}",
                        f"{name}: shows its {credential}",
                        "check",
                        shows(saga, tribunal, meeting, covenant),
                        hint=f"{lacks}."
                        if lacks
                        else "Without it, its magi and "
                        "the proxies it carries have no vote.",
                    )
                )
            whole = len(here) == len(magi) and in_person(
                saga, meeting, covenant
            ) == world.votes(saga, covenant)
            if magi:
                found.append(
                    DialogField(
                        f"all_{cid}",
                        f"{name}: all present",
                        "check",
                        whole,
                        hint="Untick to tick its magi one by one.",
                    )
                )
            for magus in magi:
                role = ""
                if magus.id == tribunal.praeco_id:
                    role = " (Praeco: votes only to break a tie)"
                elif magus.id == tribunal.quaesitor_id:
                    role = " (Presiding Quaesitor: no vote)"
                found.append(
                    DialogField(
                        f"present_{cid}_{magus.id}",
                        f"{escape(magus.name)}{role}",
                        "check",
                        magus in here,
                        show_if=lambda v, cid=cid: not v.get(f"all_{cid}"),
                    )
                )
            if covenant.unnamed_magi:
                kept = _attendance(meeting, covenant)
                unnamed = (
                    kept.get("unnamed", 0)
                    if "present" in kept
                    else covenant.unnamed_magi
                )
                found.append(
                    DialogField(
                        f"unnamed_{cid}",
                        f"{name}: unnamed magi present",
                        "int",
                        unnamed,
                        hint=f"Of its {covenant.unnamed_magi} magi not named.",
                        show_if=lambda v, cid=cid, named=bool(magi): (
                            not named or not v.get(f"all_{cid}")
                        ),
                    )
                )
            found += [
                DialogField(
                    f"proxies_{cid}",
                    f"{name}: proxies",
                    "int",
                    carried(tribunal, meeting, covenant),
                    hint="The sigils it carries for magi not in the hall.",
                ),
                DialogField(
                    f"ruling_{cid}",
                    f"{name}: Quaesitor",
                    "select",
                    ruling(meeting, covenant),
                    options=pairs(RULINGS),
                    required=True,
                    hint="Whether the Presiding Quaesitor allows its proxies.",
                    show_if=lambda v, cid=cid: (v.get(f"proxies_{cid}") or 0) > 0,
                ),
            ]
        if not found:
            found.append(
                DialogField(
                    "none", "", "info", "No covenant belongs to this Tribunal yet."
                )
            )
        return found

    def validate(self, meeting: Meeting, values: dict[str, Any]):
        if any(
            (v or 0) < 0
            for k, v in values.items()
            if k.startswith(("unnamed_", "proxies_"))
        ):
            return "Magi present and proxies can't be fewer than none."
        return None

    def unattended_values(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        # Held unattended, no player magus is in the hall: their sigils
        # come only by proxy (HoH: TL p. 48).
        fields = self.fields(saga, tribunal, meeting)
        stands = {f.key: f.value for f in fields}
        changes: dict[str, Any] = {}
        for covenant in tribunals.covenants_of(saga, tribunal):
            cid = covenant.id
            absent = {m.id for m in player_magi(saga, covenant)}
            if not absent:
                continue
            # "All present" unticked: the rest of its magi keep the
            # attendance the form gave them.
            everyone = bool(stands.get(f"all_{cid}"))
            changes[f"all_{cid}"] = False
            for magus in world.covenant_magi(saga, covenant):
                key = f"present_{cid}_{magus.id}"
                here = everyone or bool(stands.get(key))
                changes[key] = here and magus.id not in absent
        return saved_as_it_stands(fields, changes)

    def apply(
        self, saga: Saga, tribunal: Tribunal, meeting: Meeting, values: dict[str, Any]
    ):
        attendance = meeting.setdefault("attendance", {})
        for covenant in tribunals.covenants_of(saga, tribunal):
            cid = covenant.id
            proxies = values.get(f"proxies_{cid}") or 0
            everyone = bool(values.get(f"all_{cid}"))
            magi = world.covenant_magi(saga, covenant)
            here = [
                m.id for m in magi if everyone or values.get(f"present_{cid}_{m.id}")
            ]
            unnamed = (
                covenant.unnamed_magi
                if everyone or f"unnamed_{cid}" not in values
                else min(values[f"unnamed_{cid}"] or 0, covenant.unnamed_magi)
            )
            attendance[cid] = {
                "present": here,
                "unnamed": unnamed,
                "absent": world.votes(saga, covenant) - len(here) - unnamed,
                "proxies": proxies,
                "ruling": values.get(f"ruling_{cid}") or ALLOWED,
            }
            if f"shows_{cid}" in values:
                attendance[cid]["shows"] = bool(values[f"shows_{cid}"])
            if proxies:
                tribunal.proxies[cid] = proxies
            else:
                tribunal.proxies.pop(cid, None)

    def text(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        return _join(
            f"[$label]Present:[/] {escape(present_text(saga, tribunal, meeting))}",
            f"[$label]Quorum:[/] {escape(quorum(saga, tribunal, meeting))}",
        )

    def save_label(self):
        return "Call the roll"

    def guide(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        return (
            "The votes in the hall: one for each magus present and each "
            "proxy the Presiding Quaesitor allows. The Praeco and the "
            "Presiding Quaesitor don't vote (the Praeco breaks a tie). The "
            "quorum: twelve magi in person from four covenants, and a "
            "Quaesitor.",
            "Who you tick present can speak at the hearings and votes; "
            "proxies add votes but never a voice. The proxies are kept on "
            "the roster for the next meeting.",
        )

    def minutes(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        lines = []
        credential = tribunal_packages.of(tribunal).credential
        for covenant in tribunals.covenants_of(saga, tribunal):
            if not shows(saga, tribunal, meeting, covenant):
                lines.append(
                    f"{covenant.name} did not show its {credential}, and was "
                    "not represented."
                )
                continue
            gone = absent(saga, meeting, covenant)
            if gone:
                missing = [
                    m.name
                    for m in world.covenant_magi(saga, covenant)
                    if m not in named_present(saga, meeting, covenant)
                ]
                who = f" ({', '.join(missing)})" if missing else ""
                lines.append(f"{covenant.name}: {gone} absent{who}.")
            proxies = carried(tribunal, meeting, covenant)
            if proxies:
                ruled = (
                    "allowed"
                    if ruling(meeting, covenant) == ALLOWED
                    else "set aside by the Presiding Quaesitor"
                )
                lines.append(
                    f"{covenant.name} carried {proxies} "
                    f"prox{'y' if proxies == 1 else 'ies'}, {ruled}."
                )
        return (
            " ".join(lines) or "Every magus answered the roll.",
            present_text(saga, tribunal, meeting),
        )
