"""Pure form-retry baseline and answer-diff reconciliation."""

from __future__ import annotations

from collections.abc import Mapping

from conftest import refusal

from armarius.port import (
    OUT_OF_DATE,
    Answer,
    Asked,
    Choice,
    Entry,
    FormBaseline,
    FormRequest,
    Question,
    SectionView,
    Ticked,
    new_saga_form,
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
    says: str = "",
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
        return Asked(questions=tuple(questions), says=says)

    return FormRequest(
        title="Edit Character",
        asks=asks,
        build=dict,
        confirm="Save",
    )


def _tick_form(offered: tuple[str, ...]) -> FormRequest[dict[str, Answer]]:
    listing = SectionView(
        key="virtues",
        title="Virtues",
        columns=("Virtue",),
        entries=tuple(Entry(key=key, cells=(key,)) for key in offered),
    )

    def tick(key: str, _ticks: tuple[Ticked, ...]) -> FormRequest[Ticked]:
        return FormRequest(
            title=key,
            asks=lambda _: Asked(questions=()),
            build=lambda _: Ticked(value=key),
        )

    def asks(given: Mapping[str, Answer]) -> Asked:
        raw = given.get("picked", ())
        kept = (
            tuple(t for t in raw if t.value in offered)
            if isinstance(raw, tuple)
            else ()
        )
        return Asked(
            questions=(
                Question(
                    key="picked",
                    label="Virtues",
                    kind="several",
                    now=kept,
                    listing=listing,
                    tick=tick,
                ),
            )
        )

    return FormRequest(title="Add Virtues", asks=asks, build=dict, confirm="Add")


def _conditional_form(
    *, has: bool = False, year: str = "1190"
) -> FormRequest[dict[str, Answer]]:
    def asks(given: Mapping[str, Answer]) -> Asked:
        now_has = bool(given.get("has", has))
        questions: list[Question] = [
            Question(key="has", label="Has", kind="yes_no", now=has)
        ]
        if now_has:
            questions.append(Question(key="year", label="Year", kind="text", now=year))
        return Asked(questions=tuple(questions))

    return FormRequest(title="Conditional", asks=asks, build=dict, confirm="Save")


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


def test_field_touched_after_first_refusal_and_oscillation_are_flagged() -> None:
    # Touching Hair after 1st refusal compares against form1 ("grey"), not form0 ("red").
    form0 = _edit_form(hair="red", eyes="blue")
    baseline = FormBaseline(request=form0).answer("eyes", "green")
    form1 = _edit_form(hair="grey", eyes="blue")
    first = reconcile(baseline, STALE, form1)

    edited = first.baseline.answer("hair", "white")
    # Concurrent edit puts Hair back to form0's "red": still conflicts with form1 ("grey").
    form2 = _edit_form(hair="red", eyes="blue")
    second = reconcile(edited, STALE, form2)
    assert second.conflicts == ("Hair",)

    # Oscillation: saved as user typed ("white"), then put back ("grey").
    form3 = _edit_form(hair="white", eyes="blue")
    third = reconcile(second.baseline, STALE, form3)
    assert third.conflicts == ()
    form4 = _edit_form(hair="grey", eyes="blue")
    fourth = reconcile(third.baseline, STALE, form4)
    assert fourth.conflicts == ("Hair",)


def test_local_validation_reveal_does_not_taint_untouched_fields_on_retry() -> None:
    form0 = _edit_form(hair="brown", eyes="blue")
    defaults = {q.key: q.now for q in form0.asked().questions}
    revealed = FormBaseline(request=form0).reveal(defaults).answer("hair", "red")
    assert revealed.touched == {"hair": "red"}

    form1 = _edit_form(hair="brown", eyes="hazel")
    outcome = reconcile(revealed, STALE, form1)
    assert outcome.kept == frozenset({"hair"})
    assert outcome.conflicts == ()
    assert {q.key: q.now for q in outcome.baseline.asked().questions}["eyes"] == "hazel"


def test_reverted_field_and_whitespace_revert_do_not_count_as_touched() -> None:
    saved_notes = "The dark.\r\nBats.\n"
    form0 = _edit_form(notes=saved_notes)
    baseline = (
        FormBaseline(request=form0)
        .answer("notes", saved_notes + "x")
        .answer("notes", saved_notes)
    )
    assert baseline.touched == {}

    # Line-ending / trailing-whitespace-only edit is not touched on retry,
    # while still keeping the exact trimmed string in `given` for a direct save.
    trimmed = FormBaseline(request=form0).answer("notes", "The dark.\nBats.")
    assert trimmed.touched == {}
    assert trimmed.given["notes"] == "The dark.\nBats."
    form1 = _edit_form(notes="New secret notes.")
    first = reconcile(trimmed, STALE, form1)
    assert first.kept == frozenset()
    assert first.conflicts == ()
    assert {q.key: q.now for q in first.baseline.asked().questions}[
        "notes"
    ] == "New secret notes."

    # Clearing a blank required field keeps its local validation problem.
    saga_form = new_saga_form()
    cleared = FormBaseline(request=saga_form).answer("name", "x").answer("name", "")
    assert cleared.touched == {}
    assert "Name" in cleared.asked().problem


def test_access_loss_drops_saved_notes_across_reverts_and_redacts_asked() -> None:
    form0 = _edit_form(notes="secret", says="Notes: secret")
    baseline = FormBaseline(request=form0).answer("notes", "mine")
    form1 = _edit_form(notes="newer", says="Notes: newer")
    first = reconcile(baseline, STALE, form1)
    # Revert to form1's saved value, then re-enter form0's saved value.
    reverted_to_old = first.baseline.answer("notes", "newer").answer("notes", "secret")
    lost = reconcile(reverted_to_old, NOT_PERMITTED, None)
    assert lost.baseline.over is True
    assert lost.kept == frozenset()
    asked = lost.baseline.asked()
    assert asked.questions == ()
    assert (asked.says, asked.problem, asked.advice) == ("", "", "")

    # Truly altered notes stay visible so the user can copy them, while
    # untouched fields and `says` are still redacted.
    altered = FormBaseline(request=form0).answer("notes", "my new draft")
    lost_altered = reconcile(altered, NOT_PERMITTED, None)
    asked_altered = lost_altered.baseline.asked()
    assert [q.key for q in asked_altered.questions] == ["notes"]
    assert (asked_altered.says, asked_altered.problem, asked_altered.advice) == (
        "",
        "",
        "",
    )


def test_dropped_unoffered_and_partial_answers_are_reported_and_do_not_return() -> None:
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

    # A dropped answer cannot silently return on a subsequent refusal.
    form2 = _edit_form(
        hair="brown", religion="Jewish", extra_religion="", ask_year=True
    )
    again = reconcile(outcome.baseline, STALE, form2)
    assert again.kept == frozenset({"hair"})
    assert {q.key: q.now for q in again.baseline.asked().questions}["year"] == "1190"

    # Partially kept ticks are reported as partial, not kept in full.
    ticks0 = _tick_form(("vf_tough", "vf_large"))
    ticked = FormBaseline(request=ticks0).answer(
        "picked", (Ticked(value="vf_tough"), Ticked(value="vf_large"))
    )
    ticks1 = _tick_form(("vf_tough",))
    partial = reconcile(ticked, STALE, ticks1)
    assert partial.partial == ("Virtues",)
    assert "Part of your answer for Virtues can't be kept." in partial.words
    assert "The rest of what you answered is still here." in partial.words


def test_hidden_dependent_answer_does_not_return_and_new_question_does_not_conflict() -> (
    None
):
    # Toggle Has on, fill Year, then toggle Has back off so Year is no longer asked.
    form0 = _conditional_form(has=False, year="1190")
    hidden = (
        FormBaseline(request=form0)
        .answer("has", True)
        .answer("year", "1195")
        .answer("has", False)
    )
    form1 = _conditional_form(has=True, year="1200")
    outcome = reconcile(hidden, STALE, form1)
    assert outcome.kept == frozenset()
    assert {q.key: q.now for q in outcome.baseline.asked().questions}["year"] == "1200"

    # A question not asked when the box opened is not accused of replacing saved data.
    opened = FormBaseline(request=form0).answer("has", True).answer("year", "1195")
    same_year = reconcile(opened, STALE, _conditional_form(has=False, year="1190"))
    assert same_year.kept == frozenset({"has", "year"})
    assert same_year.conflicts == ()


def test_non_stale_refusal_locks_when_no_form_remains_and_keeps_valid_dependent_answer() -> (
    None
):
    form0 = _edit_form(hair="brown")
    locked = reconcile(FormBaseline(request=form0), NOT_PERMITTED, None)
    assert locked.baseline.over is True
    assert locked.words == NOT_PERMITTED.words
    assert locked.baseline.asked().questions == ()

    # Dependent answer survives a stale refusal when its parent stays valid.
    cond0 = _conditional_form(has=False, year="1190")
    filled = FormBaseline(request=cond0).answer("has", True).answer("year", "1195")
    cond1 = _conditional_form(has=False, year="1190")
    retried = reconcile(filled, STALE, cond1)
    assert retried.kept == frozenset({"has", "year"})
    assert retried.baseline.touched == {"has": True, "year": "1195"}
