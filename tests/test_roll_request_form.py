"""The Roll request form and its outcome note (forms/roll_request.py),
filled and applied as a front-end would: the request lands in the
Session's Chronicle, and so does what came of it."""

from __future__ import annotations

from typing import Any

from chronicle_support import begun

from ars_magica_manager import chronicle, commands, form_spec
from ars_magica_manager.forms import roll_request
from ars_magica_manager.models import Saga, Session
from ars_magica_manager.viewing import HOST


def _answer(form: commands.Form, typed: dict[str, Any]) -> dict[str, Any]:
    """`form`'s values with `typed` entered, as a front-end reads them."""
    fields = form.fields()
    raw = {f.key: f.value for f in fields} | typed
    return form_spec.result(fields, lambda f: raw[f.key])


def _requests(book: chronicle.Chronicle) -> list[chronicle.Entry]:
    return [e for e in book.entries if e.kind == chronicle.REQUEST]


def test_a_roll_request_is_asked_of_the_characters_ticked() -> None:
    saga, session, book = begun()
    form = roll_request.request_form(saga, session, HOST, book)
    values = _answer(
        form,
        {
            roll_request.TICK + "aelfric": True,
            "characteristic": "Perception",
            "ability": "Awareness",
            "ease_factor": "9",
            "hide_ease": True,
            "for_what": "  Spot the ambush ",
            "visibility": chronicle.PUBLIC,
        },
    )
    assert form.validate is not None and form.validate(values) is None
    assert form.apply(values) == []
    [request] = _requests(book)
    body = request.body
    assert [c["id"] for c in body["characters"]] == ["aelfric"]
    assert (body["characteristic"], body["ability"]) == ("Perception", "Awareness")
    # A hidden Ease Factor is kept from the request the players read.
    assert body["ease_factor"] is None
    assert (body["for"], body["visibility"]) == ("Spot the ambush", chronicle.PUBLIC)


def test_a_roll_request_with_no_one_ticked_is_refused() -> None:
    saga, session, book = begun()
    form = roll_request.request_form(saga, session, HOST, book)
    values = _answer(form, {roll_request.TICK + "aelfric": False})
    assert form.validate is not None
    assert form.validate(values) == "Choose who rolls."
    # Applied anyway (a stale form), it says why and writes nothing.
    assert form.apply(values) == ["Choose who rolls."]
    assert _requests(book) == []


def test_only_the_storyguide_makes_a_roll_request() -> None:
    saga, session, book = begun()
    form = roll_request.request_form(saga, session, "ana", book)
    values = _answer(form, {roll_request.TICK + "aelfric": True})
    assert form.validate is not None
    assert (
        form.validate(values) == "Only the Session's storyguide makes a Roll request."
    )


def _asked(saga: Saga, session: Session, book: chronicle.Chronicle) -> int:
    call = chronicle.RollCall(characters=("aelfric",), characteristic="Perception")
    return chronicle.request_rolls(book, saga, session, call, by=HOST).number


def test_the_outcome_of_a_request_is_noted_in_the_chronicle() -> None:
    saga, session, book = begun()
    number = _asked(saga, session, book)
    form = roll_request.outcome_form(book, saga, session, number, HOST)
    assert form.title == f"Outcome of Request {number}"
    assert form.apply(_answer(form, {"text": "They spot the archers."})) == []
    [outcome] = [e for e in book.entries if e.kind == chronicle.OUTCOME]
    assert outcome.body == {"request": number, "text": "They spot the archers."}


def test_an_outcome_noted_by_another_says_why_and_writes_nothing() -> None:
    saga, session, book = begun()
    number = _asked(saga, session, book)
    form = roll_request.outcome_form(book, saga, session, number, "ana")
    assert form.apply(_answer(form, {"text": "Nothing."})) == [
        "Only the Session's storyguide notes an outcome."
    ]
    assert not [e for e in book.entries if e.kind == chronicle.OUTCOME]
