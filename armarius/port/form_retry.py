"""Shared form-retry baseline and reconciliation for stale or refused forms.

Pattern: Memento / Diff. `FormBaseline` is a frozen snapshot of an open
`FormRequest`, the answers the person genuinely changed, and the sequence of
forms each answer has stood in since it was given. `reconcile` is a pure
function that merges those touched answers onto a freshly re-fetched form
(or locks the form when none remains), dropping unasked or unpermitted
answers, flagging conflicts against every baseline an answer has stood in,
and clearing untouched or reverted saved text when access is lost.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import chain
from typing import Any

from ..commands import Command, NeedsConfirmation, Refused
from .forms import OUT_OF_DATE, Answer, Asked, FormRequest, Question, still_answered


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
class FormBaseline[Built = Command]:
    """Frozen baseline and touched-answer state of an open `FormRequest`."""

    request: FormRequest[Built]
    #: True after a refusal left no form to agree to.
    over: bool = False
    #: Answers the person genuinely changed, in insertion order.
    _touched: tuple[tuple[str, Answer], ...] = ()
    #: For each touched key, every form that answer has stood in since it was
    #: first given (oldest first, ending with the current `request`).
    _baselines: tuple[tuple[str, tuple[FormRequest[Built], ...]], ...] = ()
    #: Untouched defaults revealed after a local validation problem so the form
    #: displays its problem without counting them as touched on retry.
    _revealed: tuple[tuple[str, Answer], ...] = ()

    @property
    def touched(self) -> dict[str, Answer]:
        """Answers the person genuinely changed, by question key."""
        return dict(self._touched)

    @property
    def baselines(self) -> dict[str, tuple[FormRequest[Built], ...]]:
        """Every form each touched key has stood in since it was first given."""
        return dict(self._baselines)

    @property
    def given(self) -> dict[str, Answer]:
        """All answers passed to `request.asked(...)`, including defaults
        revealed after a local validation problem."""
        return {**dict(self._revealed), **dict(self._touched)}

    def asked(self) -> Asked:
        """What the current form asks given the answers so far."""
        return self.request.asked(self.given)

    def visible_questions(self, questions: Sequence[Question]) -> tuple[Question, ...]:
        """The questions that may be shown. Once `over`, only fields the person
        genuinely altered stay on show so they can copy what they wrote without
        retaining saved text they may no longer read."""
        if not self.over:
            return tuple(questions)
        kept = {key for key, _ in self._touched}
        return tuple(question for question in questions if question.key in kept)

    def answer(self, key: str, value: Answer) -> FormBaseline[Built]:
        """Record one answer from the person. Reverting a field back to what
        the current form started from removes it from `touched`."""
        touched = dict(self._touched)
        baselines = dict(self._baselines)
        revealed = dict(self._revealed)
        revealed.pop(key, None)
        context = {**revealed, **touched}
        start = _starts_from(self.request, context, key)
        if start is not None and value == start:
            touched.pop(key, None)
            baselines.pop(key, None)
        else:
            touched[key] = value
            baselines.setdefault(key, (self.request,))
        return FormBaseline(
            request=self.request,
            over=self.over,
            _touched=tuple(touched.items()),
            _baselines=tuple(baselines.items()),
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
        touched = dict(self._touched)
        revealed = dict(self._revealed)
        for key, value in answers.items():
            if key not in touched:
                revealed[key] = value
        return FormBaseline(
            request=self.request,
            over=self.over,
            _touched=self._touched,
            _baselines=self._baselines,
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
    """Reconcile `baseline`'s touched answers against a freshly re-fetched form
    `newer`, or lock the form when `newer` is None."""
    stale = isinstance(result, Refused) and result.reason == "stale"
    touched = baseline.touched
    baselines = baseline.baselines

    if newer is None:
        surviving = {
            key: touched[key]
            for key, forms in baselines.items()
            if key in touched
            and all(_is_altered(form, touched, key, loose_text=True) for form in forms)
        }
        next_baselines = tuple((key, baselines[key]) for key in surviving)
        words = (
            f"{OUT_OF_DATE} There is nothing left here to change."
            if stale
            else result.words
        )
        return Reconciled(
            baseline=FormBaseline(
                request=baseline.request,
                over=True,
                _touched=tuple(surviving.items()),
                _baselines=next_baselines,
            ),
            words=words,
            kept=frozenset(surviving),
            dropped=(),
            partial=(),
            conflicts=(),
        )

    kept_map = still_answered(newer, touched)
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
    next_baselines = tuple((key, (*baselines[key], newer)) for key in kept_map)
    return Reconciled(
        baseline=FormBaseline(
            request=newer,
            over=False,
            _touched=tuple(kept_map.items()),
            _baselines=next_baselines,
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
