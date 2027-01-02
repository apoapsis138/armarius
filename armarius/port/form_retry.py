"""Shared form-retry baseline and reconciliation for stale or refused forms.

Pattern: Memento / Diff. `FormBaseline` is a frozen snapshot of an open
`FormRequest`, every form the box has held, the answers the person genuinely
changed (each paired with the forms it has stood in), and untouched or reverted
values held locally. `reconcile` is a pure function that merges touched answers
onto a freshly re-fetched form (or locks the form when none remains), dropping
unasked or unpermitted answers, flagging conflicts against every baseline an
answer has stood in, and clearing untouched or reverted saved text when access
is lost.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from itertools import chain

from ..commands import Command, NeedsConfirmation, Refused
from .forms import OUT_OF_DATE, Answer, Asked, FormRequest


def _still_answered[Built](
    form: FormRequest[Built], given: Mapping[str, Answer]
) -> dict[str, Answer]:
    """Those of the answers `given` to questions `form` still asks, iterated
    to a fixed point so dropping an invalid parent also drops its dependents. A pick
    is kept whole or not at all: one that `form` makes for them isn't their answer."""
    kept = dict(given)
    while True:
        next_kept = {
            each.key: each.now
            for each in form.asked(kept).questions
            if each.key in kept
            and not each.unmade
            and (each.kind != "pick" or each.now == kept[each.key])
        }
        if next_kept == kept:
            return kept
        kept = next_kept


def _starts_from[Built](
    form: FormRequest[Built], given: Mapping[str, Answer], key: str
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


def _is_altered[Built](
    form: FormRequest[Built],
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
    #: Values the person explicitly typed that currently match the form's
    #: starting value (kept in `given` for local validation and trims).
    _reverted: tuple[tuple[str, Answer], ...] = ()
    #: Untouched defaults filled in by `reveal()` after a local validation
    #: problem; never promoted to `entries` and discarded on `reconcile`.
    _revealed: tuple[tuple[str, Answer], ...] = ()
    #: Keys allowed to stay visible once `over`; None while the form is open.
    _visible: frozenset[str] | None = None

    def __post_init__(self) -> None:
        if not self.seen:
            object.__setattr__(self, "seen", (self.request,))

    @property
    def touched(self) -> dict[str, Answer]:
        """Answers the person genuinely changed, by question key."""
        return {entry.key: entry.answer for entry in self.entries}

    @property
    def given(self) -> dict[str, Answer]:
        """All answers passed to `request.asked(...)`, including revealed
        defaults and reverted values held locally."""
        return {**dict(self._revealed), **dict(self._reverted), **self.touched}

    def asked(self) -> Asked:
        """What the current form asks given the answers so far. Once `over`,
        only fields in `_visible` stay in `questions` (so the person can copy
        their edit while untouched or reverted saved fields are dropped) and
        nothing else said with them is kept."""
        asked = self.request.asked(self.given)
        if not self.over:
            return asked
        allowed: frozenset[str] = (
            self._visible if self._visible is not None else frozenset()
        )
        return Asked(
            questions=tuple(q for q in asked.questions if q.key in allowed),
            confirm=asked.confirm,
            aside=asked.aside,
            aside_returns=asked.aside_returns,
        )

    def answer(self, key: str, value: Answer) -> FormBaseline[Built]:
        """Record one answer from the person. Reverting a field back to what
        the current form started from (including line-ending or trailing
        whitespace-only differences) moves it out of `entries` into `_reverted`
        while keeping the exact value in `given`."""
        entries = {entry.key: entry for entry in self.entries}
        reverted = dict(self._reverted)
        revealed = dict(self._revealed)
        revealed.pop(key, None)
        if self.over:
            prior = entries.get(key)
            forms = prior.forms if prior is not None else (self.request,)
            entries[key] = Touched(key=key, answer=value, forms=forms)
            reverted.pop(key, None)
            return replace(
                self,
                entries=tuple(entries.values()),
                _reverted=tuple(reverted.items()),
                _revealed=tuple(revealed.items()),
            )
        context = {**revealed, **reverted, **{k: e.answer for k, e in entries.items()}}
        start = _starts_from(self.request, context, key)
        if start is not None and _same_saved_text(value, start):
            entries.pop(key, None)
            reverted[key] = value
        else:
            reverted.pop(key, None)
            prior = entries.get(key)
            forms = prior.forms if prior is not None else (self.request,)
            entries[key] = Touched(key=key, answer=value, forms=forms)
        # Re-check user-typed values (both directions) and drop stale revealed
        # defaults if `key` moved another question's starting value.
        next_context = {
            **revealed,
            **reverted,
            **{k: e.answer for k, e in entries.items()},
        }
        for other_key, other_value in list(reverted.items()):
            if other_key == key:
                continue
            other_start = _starts_from(self.request, next_context, other_key)
            if other_start is not None and not _same_saved_text(
                other_value, other_start
            ):
                reverted.pop(other_key)
                entries[other_key] = Touched(
                    key=other_key, answer=other_value, forms=(self.request,)
                )
        for other_key, entry in list(entries.items()):
            if other_key == key:
                continue
            other_start = _starts_from(self.request, next_context, other_key)
            if other_start is not None and _same_saved_text(entry.answer, other_start):
                entries.pop(other_key)
                reverted[other_key] = entry.answer
        for other_key, other_value in list(revealed.items()):
            other_start = _starts_from(self.request, next_context, other_key)
            if other_start is not None and not _same_saved_text(
                other_value, other_start
            ):
                revealed.pop(other_key)
        return replace(
            self,
            entries=tuple(entries.values()),
            _reverted=tuple(reverted.items()),
            _revealed=tuple(revealed.items()),
        )

    def answer_many(self, answers: Mapping[str, Answer]) -> FormBaseline[Built]:
        """Apply dependent answers sequentially so earlier answers shape later
        defaults."""
        current = self
        for key, value in answers.items():
            current = current.answer(key, value)
        return current

    def reveal(self, answers: Mapping[str, Answer]) -> FormBaseline[Built]:
        """Reveal untouched defaults after a local validation problem so the
        form names what is wrong, without marking them as touched."""
        typed = set(self.touched) | {key for key, _ in self._reverted}
        revealed = dict(self._revealed)
        for key, value in answers.items():
            if key not in typed:
                revealed[key] = value
        return replace(self, _revealed=tuple(revealed.items()))


@dataclass(frozen=True, slots=True, kw_only=True)
class Reconciled[Built = Command]:
    """The result of reconciling a `FormBaseline` after a refusal."""

    baseline: FormBaseline[Built]
    #: The refusal message to show.
    words: str
    #: Keys of touched answers kept on the re-fetched form (or still shown
    #: after access loss).
    kept: frozenset[str]
    #: Labels of touched answers dropped because they are no longer asked,
    #: no longer offered, or cleared on access loss.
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
    current_asked = baseline.request.asked(baseline.given).questions
    currently_asked = {q.key for q in current_asked}
    active_entries = tuple(
        entry for entry in baseline.entries if entry.key in currently_asked
    )
    touched = {entry.key: entry.answer for entry in active_entries}
    baselines = {entry.key: entry.forms for entry in active_entries}

    if newer is None:
        surviving = frozenset(
            entry.key
            for entry in active_entries
            if all(
                _is_altered(form, touched, entry.key, loose_text=True)
                for form in baseline.seen
            )
        )
        locked = FormBaseline(
            request=baseline.request,
            over=True,
            seen=baseline.seen,
            entries=active_entries,
            _visible=surviving,
        )
        shown = frozenset(q.key for q in locked.asked().questions)
        labels = {q.key: q.named for q in current_asked}
        dropped = tuple(
            labels[entry.key]
            for entry in active_entries
            if entry.key in labels and entry.key not in shown
        )
        words = (
            f"{OUT_OF_DATE} There is nothing left here to change."
            if stale
            else result.words
        )
        return Reconciled(
            baseline=locked,
            words=words,
            kept=shown,
            dropped=dropped,
            partial=(),
            conflicts=(),
        )

    kept_map = _still_answered(newer, touched)
    labels = {
        each.key: each.named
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


def _listed(labels: tuple[str, ...]) -> str:
    """The labels in a row, kept apart where one has a comma of its own."""
    return ("; " if any("," in each for each in labels) else ", ").join(labels)


def _stale_words[Built](
    newer: FormRequest[Built],
    kept: Mapping[str, Answer],
    dropped: tuple[str, ...],
    partial: tuple[str, ...],
    conflicts: tuple[str, ...],
) -> str:
    said = [OUT_OF_DATE]
    if dropped:
        said.append(f"Your answer for {_listed(dropped)} can't be kept.")
    if partial:
        said.append(f"Part of your answer for {_listed(partial)} can't be kept.")
    if kept:
        rest = "The rest of what" if dropped or partial else "What"
        said.append(f"{rest} you answered is still here.")
    if conflicts:
        said.append(f"It would replace what is now saved for {_listed(conflicts)}.")
    asked = newer.asked(kept)
    if (kept or not dropped) and not (asked.problem or asked.to_settle):
        confirm = asked.confirm or newer.confirm
        said.append(f"Press {confirm} again if it is still right.")
    return " ".join(said)
