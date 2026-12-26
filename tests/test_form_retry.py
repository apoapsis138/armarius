"""Pure form-retry baseline and answer-diff reconciliation."""

from __future__ import annotations

from collections.abc import Mapping

from conftest import refusal

from armarius.port import (
    OUT_OF_DATE,
    Answer,
    Asked,
    Choice,
    FormBaseline,
    FormRequest,
    Question,
    reconcile,
)

STALE = refusal("stale", "Record version changed.")
NOT_PERMITTED = refusal("not permitted", "You may not change this.")


def _edit_form(
    *,
    hair: str = "brown",
    eyes: str = "blue",
    notes: str = "",
    religion: str = "Christian",
    extra_religion: str = "",
    ask_year: bool = True,
) -> FormRequest[dict[str, Answer]]:
    faiths = [
        Choice(value="Christian", label="Christian"),
        Choice(value="Jewish", label="Jewish"),
    ]
    if extra_religion:
        faiths.append(Choice(value=extra_religion, label=extra_religion))

    def asks(given: Mapping[str, Answer]) -> Asked:
        questions: list[Question] = [
            Question(key="hair", label="Hair", kind="text", now=hair),
            Question(key="eyes", label="Eyes", kind="text", now=eyes),
            Question(key="notes", label="Notes", kind="long_text", now=notes),
            Question(
                key="religion",
                label="Religion",
                kind="pick",
                now=religion,
                choices=tuple(faiths),
            ),
        ]
        if ask_year:
            questions.append(
                Question(key="year", label="Year Born", kind="text", now="1190")
            )
        return Asked(questions=tuple(questions))

    return FormRequest(
        title="Edit Character",
        asks=asks,
        build=dict,
        confirm="Save",
    )


def test_consecutive_stale_refusals_preserve_untouched_fields_and_flag_conflicts() -> (
    None
):
    form0 = _edit_form(hair="brown", eyes="blue")
    baseline = FormBaseline(request=form0).answer("hair", "red")

    # 1st refusal: concurrent edit changed untouched `eyes`, not `hair`.
    form1 = _edit_form(hair="brown", eyes="green")
    first = reconcile(baseline, STALE, form1)
    assert first.kept == frozenset({"hair"})
    assert first.conflicts == ()
    assert first.dropped == ()
    assert "would replace" not in first.words
    assert {q.key: q.now for q in first.baseline.asked().questions}["eyes"] == "green"

    # 2nd refusal: concurrent edit changed `hair` to "grey" and `eyes` to "hazel".
    form2 = _edit_form(hair="grey", eyes="hazel")
    second = reconcile(first.baseline, STALE, form2)
    assert second.kept == frozenset({"hair"})
    assert second.conflicts == ("Hair",)
    assert "now saved for Hair." in second.words
    assert {q.key: q.now for q in second.baseline.asked().questions}["eyes"] == "hazel"


def test_reverted_field_does_not_count_as_touched_and_drops_saved_notes_on_access_loss() -> (
    None
):
    saved_notes = "The dark.\r\nBats.\n"
    form0 = _edit_form(notes=saved_notes)
    baseline = (
        FormBaseline(request=form0)
        .answer("notes", saved_notes + "x")
        .answer("notes", saved_notes)
    )
    assert baseline.touched == {}

    # Concurrent edit to notes is adopted cleanly without conflict.
    form1 = _edit_form(notes="New secret notes.")
    first = reconcile(baseline, STALE, form1)
    assert first.kept == frozenset()
    assert first.conflicts == ()
    assert {q.key: q.now for q in first.baseline.asked().questions}[
        "notes"
    ] == "New secret notes."

    # Only trailing blank-line / CRLF difference is also dropped when access is lost.
    trimmed = FormBaseline(request=form0).answer("notes", "The dark.\nBats.")
    lost = reconcile(trimmed, NOT_PERMITTED, None)
    assert lost.baseline.over is True
    assert lost.kept == frozenset()
    assert lost.baseline.visible_questions(form0.asked().questions) == ()


def test_dropped_questions_and_unoffered_choices_are_reported_not_claimed_kept() -> (
    None
):
    form0 = _edit_form(
        hair="brown",
        religion="Christian",
        extra_religion="Of the old gods",
        ask_year=True,
    )
    baseline = (
        FormBaseline(request=form0)
        .answer("hair", "red")
        .answer("religion", "Of the old gods")
        .answer("year", "1195")
    )
    form1 = _edit_form(
        hair="brown", religion="Jewish", extra_religion="", ask_year=False
    )
    outcome = reconcile(baseline, STALE, form1)
    assert outcome.kept == frozenset({"hair"})
    assert outcome.dropped == ("Religion", "Year Born")
    assert "answer for Religion, Year Born can't be kept." in outcome.words
    assert "The rest of what you answered is still here." in outcome.words
    assert OUT_OF_DATE in outcome.words
