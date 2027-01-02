"""Pure form-retry baseline and answer-diff reconciliation."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace

from conftest import refusal

from armarius.port import (
    OUT_OF_DATE,
    Answer,
    Asked,
    Choice,
    Entry,
    Fact,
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
        return Asked(questions=tuple(questions), about=says, says=says)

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

    def tick(
        _given: Mapping[str, Answer], _qkey: str, key: str, _ticks: tuple[Ticked, ...]
    ) -> FormRequest[Ticked]:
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
                ),
            )
        )

    return FormRequest(
        title="Add Virtues", asks=asks, build=dict, tick=tick, confirm="Add"
    )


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


def _cascading_pick_form(
    offered: tuple[str, ...],
) -> FormRequest[dict[str, Answer]]:
    choices = tuple(Choice(value=each, label=each) for each in offered)

    def asks(given: Mapping[str, Answer]) -> Asked:
        questions: list[Question] = [
            Question(key="parent", label="Parent", kind="pick", now="", choices=choices)
        ]
        if given.get("parent") == "special":
            questions.append(
                Question(key="detail", label="Detail", kind="text", now="")
            )
        return Asked(questions=tuple(questions))

    return FormRequest(title="Cascading", asks=asks, build=dict, confirm="Save")


def _dependent_default_form() -> FormRequest[dict[str, Answer]]:
    choices = (Choice(value="a", label="A"), Choice(value="b", label="B"))

    def asks(given: Mapping[str, Answer]) -> Asked:
        kind = str(given.get("kind", "a"))
        default_xp = 5 if kind == "a" else 9
        return Asked(
            questions=(
                Question(
                    key="kind", label="Kind", kind="pick", now="a", choices=choices
                ),
                Question(key="xp", label="XP", kind="number", now=default_xp),
            )
        )

    return FormRequest(title="Dependent Default", asks=asks, build=dict, confirm="Save")


def test_consecutive_stale_refusals_preserve_untouched_fields_and_flag_conflicts() -> (
    None
):
    form0 = _edit_form(hair="brown", eyes="blue")
    baseline = FormBaseline(request=form0).answer("hair", "red")

    form1 = _edit_form(hair="grey", eyes="green")
    first = reconcile(baseline, STALE, form1)
    assert first.kept == frozenset({"hair"})
    assert first.conflicts == ("Hair",)
    assert first.dropped == ()
    assert "now saved for Hair." in first.words
    assert {q.key: q.now for q in first.baseline.asked().questions}["eyes"] == "green"

    # Hair stays "grey" from refusal 1 while only Eyes moves: comparing against
    # the original baseline ("brown") must still flag Hair as a conflict.
    form2 = _edit_form(hair="grey", eyes="hazel")
    second = reconcile(first.baseline, STALE, form2)
    assert second.kept == frozenset({"hair"})
    assert second.conflicts == ("Hair",)
    assert "now saved for Hair." in second.words
    assert {q.key: q.now for q in second.baseline.asked().questions}["eyes"] == "hazel"


def test_field_touched_after_first_refusal_and_oscillation_are_flagged() -> None:
    form0 = _edit_form(hair="red", eyes="blue")
    baseline = FormBaseline(request=form0).answer("eyes", "green")
    form1 = _edit_form(hair="grey", eyes="blue")
    first = reconcile(baseline, STALE, form1)

    edited = first.baseline.answer("hair", "white")
    form2 = _edit_form(hair="red", eyes="blue")
    second = reconcile(edited, STALE, form2)
    assert second.conflicts == ("Hair",)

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

    saga_form = new_saga_form()
    cleared = FormBaseline(request=saga_form).answer("name", "x").answer("name", "")
    assert cleared.touched == {}
    assert "Name" in cleared.asked().problem

    # A reverted value whose default moves becomes touched, and returns to
    # untouched when the default moves back.
    moved = (
        FormBaseline(request=_dependent_default_form())
        .answer("xp", 6)
        .answer("xp", 5)
        .answer("kind", "b")
    )
    assert moved.touched == {"kind": "b", "xp": 5}
    retried = reconcile(moved, STALE, _dependent_default_form())
    assert retried.kept == frozenset({"kind", "xp"})
    assert {q.key: q.now for q in retried.baseline.asked().questions}["xp"] == 5

    moved_back = moved.answer("kind", "a")
    assert moved_back.touched == {}

    # A default filled in by `reveal()` is never promoted to touched when
    # another answer moves its default.
    revealed_moved = (
        FormBaseline(request=_dependent_default_form())
        .reveal({"kind": "a", "xp": 5})
        .answer("kind", "b")
    )
    assert revealed_moved.touched == {"kind": "b"}
    assert {q.key: q.now for q in revealed_moved.asked().questions}["xp"] == 9


def test_access_loss_drops_saved_notes_across_reverts_and_keeps_locked_edits_editable() -> (
    None
):
    form0 = _edit_form(notes="secret", says="Notes: secret")
    baseline = FormBaseline(request=form0).answer("notes", "mine")
    form1 = _edit_form(notes="newer", says="Notes: newer")
    first = reconcile(baseline, STALE, form1)
    reverted_to_old = first.baseline.answer("notes", "newer").answer("notes", "secret")
    lost = reconcile(reverted_to_old, NOT_PERMITTED, None)
    assert lost.baseline.over is True
    assert lost.kept == frozenset()
    assert lost.dropped == ("Notes",)
    asked = lost.baseline.asked()
    assert asked.questions == ()
    assert (asked.about, asked.says, asked.problem, asked.advice) == ("",) * 4

    altered = FormBaseline(request=form0).answer("notes", "my new draft")
    lost_altered = reconcile(altered, NOT_PERMITTED, None)
    asked_altered = lost_altered.baseline.asked()
    assert [q.key for q in asked_altered.questions] == ["notes"]
    assert (asked_altered.says, asked_altered.problem, asked_altered.advice) == (
        "",
        "",
        "",
    )
    # Cutting or clearing a locked field keeps the widget alive.
    cleared_locked = lost_altered.baseline.answer("notes", "secret")
    assert [q.key for q in cleared_locked.asked().questions] == ["notes"]

    # Dependent edit stays visible on access loss even if its parent matched an earlier form.
    cond0 = _conditional_form(has=True, year="1190")
    cond1 = _conditional_form(has=False, year="1190")
    step1 = reconcile(FormBaseline(request=cond0), STALE, cond1)
    edited_dep = step1.baseline.answer("has", True).answer("year", "1195")
    lost_dep = reconcile(edited_dep, NOT_PERMITTED, None)
    assert lost_dep.kept == frozenset({"year"})
    assert lost_dep.dropped == ("Has",)
    assert [q.key for q in lost_dep.baseline.asked().questions] == ["year"]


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
    # It is no more kept by a form that picks again for them.
    assert reconcile(baseline, STALE, replace(form1, repicks=True)).dropped == (
        "Religion",
        "Year Born",
    )

    form2 = _edit_form(
        hair="brown", religion="Jewish", extra_religion="", ask_year=True
    )
    again = reconcile(outcome.baseline, STALE, form2)
    assert again.kept == frozenset({"hair"})
    assert {q.key: q.now for q in again.baseline.asked().questions}["year"] == "1190"

    # Dropping an invalid parent pick also drops its dependent answer.
    cascade0 = _cascading_pick_form(("plain", "special"))
    cascade_edited = (
        FormBaseline(request=cascade0)
        .answer("parent", "special")
        .answer("detail", "secret detail")
    )
    cascade1 = _cascading_pick_form(("plain",))
    cascade_out = reconcile(cascade_edited, STALE, cascade1)
    assert cascade_out.kept == frozenset()
    assert cascade_out.dropped == ("Parent", "Detail")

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

    opened = FormBaseline(request=form0).answer("has", True).answer("year", "1195")
    same_year = reconcile(opened, STALE, _conditional_form(has=False, year="1190"))
    assert same_year.kept == frozenset({"has", "year"})
    assert same_year.conflicts == ()


def test_non_stale_refusal_locks_confirming_box_and_keeps_valid_dependent_answer() -> (
    None
):
    confirm_only = FormRequest[dict[str, Answer]](
        title="Split Secret",
        asks=lambda _: Asked(
            questions=(),
            says="Secret excerpt.",
            tables=(SectionView(key="a", title="A", columns=(), entries=()),),
            facts=(Fact(label="Secret", value="Excerpt"),),
        ),
        build=dict,
        confirm="Split",
    )
    locked = reconcile(FormBaseline(request=confirm_only), NOT_PERMITTED, None)
    assert locked.baseline.over is True
    assert locked.words == NOT_PERMITTED.words
    assert locked.baseline.asked() == Asked(questions=())

    cond0 = _conditional_form(has=False, year="1190")
    filled = FormBaseline(request=cond0).answer("has", True).answer("year", "1195")
    cond1 = _conditional_form(has=False, year="1190")
    retried = reconcile(filled, STALE, cond1)
    assert retried.kept == frozenset({"has", "year"})
    assert retried.baseline.touched == {"has": True, "year": "1195"}


def test_what_is_to_be_settled_first_isnt_offered_to_be_pressed_again():
    listing = SectionView(
        key="wait", title="Still to Plan", columns=("Name",), entries=()
    )
    first = _edit_form()
    waits = FormRequest(
        title="Advance Season",
        asks=lambda _: Asked(questions=(), to_settle=listing),
        build=dict,
        confirm="Advance",
    )
    assert reconcile(FormBaseline(request=first), STALE, waits).words == OUT_OF_DATE
