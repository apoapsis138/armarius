"""An Adventure's "Experience in" list, on Plan Season, a chapter's
aftermath and a grog's Story Experience: any number of subjects, each with
its share of the Source Quality, at most 5 to one (DE p. 376)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from .commands import Form, picked
from .form_spec import DialogField, ListEditor
from .markup import plain
from .models import XpAllocation
from .rules import activities as season_rules

#: The list's key among the form's values.
ADVENTURE_SUBJECTS = "adventure_subjects"

#: One entry of the list: a subject ("ability:Latin") and its experience.
Entry = tuple[str, int]


def _labels(
    options: list[tuple[str, str]], spell_names: dict[str, str]
) -> Callable[[str], str]:
    """A subject's name: its option's, or the rules' for one not offered."""
    offered = {subject: plain(label) for label, subject in options}
    return lambda subject: (
        offered.get(subject) or season_rules.subject_label(subject, spell_names)
    )


def entry_form(
    options: list[tuple[str, str]],
    label: Callable[[str], str],
    entry: Entry | None,
    values: dict[str, Any],
) -> Form:
    """Adding or changing one subject's experience; a subject the list
    names already (other than the one changed) is refused."""
    subject, points = entry if entry is not None else (None, 1)
    most = season_rules.ADVENTURE_PER_SUBJECT
    listed = {s for s, _ in values.get(ADVENTURE_SUBJECTS) or []} - {subject}

    def fields() -> list[DialogField]:
        return [
            DialogField(
                "subject",
                "Experience in",
                "select",
                subject,
                options=options,
                required=True,
            ),
            DialogField("points", "Experience", "int", points, hint=f"1 to {most}."),
        ]

    def problem(values: dict[str, Any]) -> str | None:
        chosen = values.get("subject") or ""
        if chosen in listed:
            return f"{label(chosen)} is listed already."
        given = values.get("points") or 0
        if not 1 <= given <= most:
            return f"A subject gets 1 to {most} of an Adventure's experience."
        return None

    return Form(
        "Experience in",
        fields,
        picked(lambda values: (values["subject"], values["points"])),
        validate=problem,
        save_label="Add" if entry is None else "Save",
    )


def subjects_field(
    options: list[tuple[str, str]],
    spell_names: dict[str, str],
    allocations: list[XpAllocation],
    show_if: Callable[[dict[str, Any]], bool] | None = None,
    hint: str = f"Up to {season_rules.ADVENTURE_PER_SUBJECT} to each subject, "
    f"{season_rules.ADVENTURE_MIN} to {season_rules.ADVENTURE_MAX} in all "
    "(DE pp. 376-377).",
) -> DialogField:
    """The list: the Adventure's subjects and their experience."""
    label = _labels(options, spell_names)

    def row(entry: Entry) -> str:
        subject, points = entry
        return f"{label(subject)}: {points}"

    return DialogField(
        ADVENTURE_SUBJECTS,
        "Experience in",
        "picker",
        [(a.subject, a.points) for a in allocations],
        display=lambda chosen: "; ".join(row(e) for e in chosen) or "(none yet)",
        items=ListEditor(
            row,
            lambda e: entry_form(options, label, e, {}),
            "Experience in",
            entry_given_values=lambda e, values: entry_form(options, label, e, values),
        ),
        show_if=show_if,
        hint=hint,
    )


def entries_of(value: Any) -> list[Entry]:
    """The list's entries, each subject once with its points added."""
    found: dict[str, int] = {}
    for subject, points in value or []:
        if subject and points > 0:
            found[subject] = found.get(subject, 0) + points
    return list(found.items())


def allocations_of(value: Any) -> list[XpAllocation]:
    """The list's entries as the plan's allocations."""
    return [XpAllocation(subject, points) for subject, points in value or []]
