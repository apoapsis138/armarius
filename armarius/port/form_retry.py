"""Shared form-retry baseline and reconciliation for stale or refused forms.

Pattern: Memento / Diff. `FormBaseline` is a frozen snapshot of an open
`FormRequest`, every form the box has held, the answers the person genuinely
changed (each paired with the forms it has stood in), and untouched defaults
revealed locally. `reconcile` is a pure function that merges touched answers
onto a freshly re-fetched form (or locks the form when none remains), dropping
unasked or unpermitted answers, flagging conflicts against every baseline an
answer has stood in, and clearing untouched or reverted saved text when access
is lost.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from itertools import chain
from typing import Any, Final

from ..commands import Command, NeedsConfirmation, Refused
from .forms import Answer, Asked, FormRequest

#: What is said of a change to something changed since it was asked about.
OUT_OF_DATE: Final = "This has changed since it was opened, so nothing was saved."


def _still_answered(
    form: FormRequest[Any], given: Mapping[str, Answer]
) -> dict[str, Answer]:
    """Those of the answers `given` to questions `form` still asks, as far as
    each can still be given there."""
    return {
        each.key: each.now
        for each in form.asked(given).questions
        if each.key in given and not each.unmade
    }


def _starts_from(
    form: FormRequest[Any], given: Mapping[str, Answer], key: str
) -> Answer | None:
    """What the question under `key` starts from beside the other answers
    `given`; None if it isn't asked."""
    others = {name: answer for name, answer in given.items() if name != key}
    asked = form.asked(others).questions
    return next((each.now for each in asked if each.key == key), None)


def _same_saved_text(answer: Answer, baseline: Answer) -> bool:
    """Whether two answers are equal, or two strings that differ only in line
    endings or trailing whitespace."""
    if answer == baseline:
        return True
    if isinstance(answer, str) and isinstance(baseline, str):
        return (
            answer.replace("\r\n", "\n").rstrip()
            == baseline.replace("\r\n", "\n").rstrip()
        )
    return False


def _is_altered(
    form: FormRequest[Any],
    given: Mapping[str, Answer],
    key: str,
    *,
    loose_text: bool = False,
) -> bool:
    """Whether `given[key]` differs from what `form` started `key` from."""
    start = _starts_from(form, given, key)
    if start is None:
        return True
    answer = given[key]
    if loose_text:
        return not _same_saved_text(answer, start)
    return answer != start


@dataclass(frozen=True, slots=True, kw_only=True)
class Touched[Built = Command]:
    """One answer the person genuinely changed, paired with every form it has
    stood in since it was first given."""

    key: str
    answer: Answer
    forms: tuple[FormRequest[Built], ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class FormBaseline[Built = Command]:
    """Frozen baseline and touched-answer state of an open `FormRequest`."""

    request: FormRequest[Built]
    #: True after a refusal left no form to agree to.
    over: bool = False
    #: Every form this open box has held, oldest first.
    seen: tuple[FormRequest[Built], ...] = ()
    #: Answers the person genuinely changed, each paired with its form history.
    entries: tuple[Touched[Built], ...] = ()
    #: Untouched or reverted values kept in `given` for local validation and
    #: deliberate whitespace trims, but discarded on `reconcile`.
    _revealed: tuple[tuple[str, Answer], ...] = ()

    def __post_init__(self) -> None:
        if not self.seen:
            object.__setattr__(self, "seen", (self.request,))

    @property
    def touched(self) -> dict[str, Answer]:
        """Answers the person genuinely changed, by question key."""
        return {entry.key: entry.answer for entry in self.entries}

    @property
    def baselines(self) -> dict[str, tuple[FormRequest[Built], ...]]:
        """Every form each touched key has stood in since it was first given."""
        return {entry.key: entry.forms for entry in self.entries}

    @property
    def given(self) -> dict[str, Answer]:
        """All answers passed to `request.asked(...)`, including defaults or
        reverted values held locally."""
        return {**dict(self._revealed), **self.touched}

    def asked(self) -> Asked:
        """What the current form asks given the answers so far. Once `over`,
        only fields the person genuinely altered stay in `questions` (so they
        can copy their edit while untouched or reverted saved fields are
        dropped) and `says`, `problem` and `advice` are blanked."""
        asked = self.request.asked(self.given)
        if not self.over:
            return asked
        kept = {entry.key for entry in self.entries}
        return replace(
            asked,
            questions=tuple(q for q in asked.questions if q.key in kept),
            says="",
            problem="",
            advice="",
        )

    def answer(self, key: str, value: Answer) -> FormBaseline[Built]:
        """Record one answer from the person. Reverting a field back to what
        the current form started from (including line-ending or trailing
        whitespace-only differences) removes it from `touched` while keeping
        the exact value in `given` for local validation and submission."""
        entries = {entry.key: entry for entry in self.entries}
        revealed = dict(self._revealed)
        context = {**revealed, **{k: e.answer for k, e in entries.items()}}
        start = _starts_from(self.request, context, key)
        if start is not None and _same_saved_text(value, start):
            entries.pop(key, None)
            revealed[key] = value
        else:
            revealed.pop(key, None)
            prior = entries.get(key)
            forms = prior.forms if prior is not None else (self.request,)
            entries[key] = Touched(key=key, answer=value, forms=forms)
        return FormBaseline(
            request=self.request,
            over=self.over,
            seen=self.seen,
            entries=tuple(entries.values()),
            _revealed=tuple(revealed.items()),
        )

    def answer_many(self, answers: Mapping[str, Answer]) -> FormBaseline[Built]:
        """Record several answers in order."""
        current = self
        for key, value in answers.items():
            current = current.answer(key, value)
        return current

    def reveal(self, answers: Mapping[str, Answer]) -> FormBaseline[Built]:
        """Reveal untouched defaults after a local validation problem so the
        form names what is wrong, without marking them as touched."""
        touched = self.touched
        revealed = dict(self._revealed)
        for key, value in answers.items():
            if key not in touched:
                revealed[key] = value
        return FormBaseline(
            request=self.request,
            over=self.over,
            seen=self.seen,
            entries=self.entries,
            _revealed=tuple(revealed.items()),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class Reconciled[Built = Command]:
    """The result of reconciling a `FormBaseline` after a refusal."""

    baseline: FormBaseline[Built]
    #: The refusal message to show.
    words: str
    #: Keys of touched answers kept on the re-fetched form (or still shown
    #: after access loss).
    kept: frozenset[str]
    #: Labels of touched answers dropped because they are no longer asked or
    #: no longer offered.
    dropped: tuple[str, ...]
    #: Labels of touched answers kept only in part (for example, ticks).
    partial: tuple[str, ...]
    #: Labels of kept answers that would replace what was saved meanwhile.
    conflicts: tuple[str, ...]


def reconcile[Built = Command](
    baseline: FormBaseline[Built],
    result: Refused | NeedsConfirmation,
    newer: FormRequest[Built] | None,
) -> Reconciled[Built]:
    """Reconcile `baseline`'s active touched answers against a freshly
    re-fetched form `newer`, or lock the form when `newer` is None."""
    stale = isinstance(result, Refused) and result.reason == "stale"
    currently_asked = {q.key for q in baseline.request.asked(baseline.given).questions}
    active_entries = tuple(
        entry for entry in baseline.entries if entry.key in currently_asked
    )
    touched = {entry.key: entry.answer for entry in active_entries}
    baselines = {entry.key: entry.forms for entry in active_entries}

    if newer is None:
        surviving = tuple(
            entry
            for entry in active_entries
            if all(
                _is_altered(form, touched, entry.key, loose_text=True)
                for form in baseline.seen
            )
        )
        words = (
            f"{OUT_OF_DATE} There is nothing left here to change."
            if stale
            else result.words
        )
        return Reconciled(
            baseline=FormBaseline(
                request=baseline.request,
                over=True,
                seen=baseline.seen,
                entries=surviving,
            ),
            words=words,
            kept=frozenset(entry.key for entry in surviving),
            dropped=(),
            partial=(),
            conflicts=(),
        )

    kept_map = _still_answered(newer, touched)
    labels = {
        each.key: each.label
        for form in (*chain.from_iterable(baselines.values()), newer)
        for each in form.asked(touched).questions
    }
    dropped = tuple(
        labels[key] for key in touched if key in labels and key not in kept_map
    )
    partial = tuple(
        labels[key]
        for key in kept_map
        if key in labels and kept_map[key] != touched[key]
    )
    conflicts = tuple(
        labels[key]
        for key in kept_map
        if key in labels
        and _is_altered(newer, kept_map, key)
        and any(
            (was := _starts_from(form, touched, key)) is not None
            and was != _starts_from(newer, kept_map, key)
            for form in baselines[key]
        )
    )
    words = (
        _stale_words(newer, kept_map, dropped, partial, conflicts)
        if stale
        else result.words
    )
    next_entries = tuple(
        Touched(key=key, answer=kept_map[key], forms=(*baselines[key], newer))
        for key in kept_map
    )
    return Reconciled(
        baseline=FormBaseline(
            request=newer,
            over=False,
            seen=(*baseline.seen, newer),
            entries=next_entries,
        ),
        words=words,
        kept=frozenset(kept_map),
        dropped=dropped,
        partial=partial,
        conflicts=conflicts,
    )


def _stale_words(
    newer: FormRequest[Any],
    kept: Mapping[str, Answer],
    dropped: tuple[str, ...],
    partial: tuple[str, ...],
    conflicts: tuple[str, ...],
) -> str:
    said = [OUT_OF_DATE]
    if dropped:
        said.append(f"Your answer for {', '.join(dropped)} can't be kept.")
    if partial:
        said.append(f"Part of your answer for {', '.join(partial)} can't be kept.")
    if kept:
        rest = "The rest of what" if dropped or partial else "What"
        said.append(f"{rest} you answered is still here.")
    if conflicts:
        said.append(f"It would replace what is now saved for {', '.join(conflicts)}.")
    asked = newer.asked(kept)
    if (kept or not dropped) and not asked.problem:
        confirm = asked.confirm or newer.confirm
        said.append(f"Press {confirm} again if it is still right.")
    return " ".join(said)
