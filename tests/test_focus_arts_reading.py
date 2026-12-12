"""A Magical Focus's "The Arts it spans" is read strictly: full names or
two-letter abbreviations in any case, joined by spaces, commas,
semicolons, slashes, "+", "&", "and" or "or"; any other word is unknown and names the closest Art, and a list with
one counts as no Arts recorded (DE p. 94; the Arts are the app's own
record)."""

from __future__ import annotations

import json
from collections.abc import Iterator

from sagas import _sample_saga_with_covenant

from ars_magica_manager import DATA_DIR, markdown_sheet
from ars_magica_manager import print_layout as pl
from ars_magica_manager.commands import Form
from ars_magica_manager.forms import virtue
from ars_magica_manager.markup import plain
from ars_magica_manager.models import Character, Saga, VirtueFlawInstance
from ars_magica_manager.rules import magical_focus
from ars_magica_manager.sheets import character as cs


def _magus(arts: str, vf_id: str = "vf_major_magical_focus") -> Character:
    magus = Character("m", "Felicia", "magus")
    magus.virtues_flaws = [VirtueFlawInstance(vf_id, params={"arts": arts})]
    return magus


def _shipped_focus_arts(node: object, where: str) -> Iterator[tuple[str, str]]:
    """Every Magical Focus's Arts text under `node`, with its file."""
    if isinstance(node, dict):
        params = node.get("params")
        if (
            "magical_focus" in str(node.get("vf_id", ""))
            and isinstance(params, dict)
            and "arts" in params
        ):
            yield where, params["arts"]
        for value in node.values():
            yield from _shipped_focus_arts(value, where)
    elif isinstance(node, list):
        for value in node:
            yield from _shipped_focus_arts(value, where)


def test_every_shipped_focus_s_arts_read_with_no_unknown_word():
    shipped = [
        found
        for path in sorted(DATA_DIR.rglob("*.json"))
        for found in _shipped_focus_arts(
            json.loads(path.read_text(encoding="utf-8")), path.name
        )
    ]
    assert len(shipped) > 50
    wrong = [
        (where, arts)
        for where, arts in shipped
        if magical_focus.read_arts(arts).unknown
    ]
    assert wrong == []


def test_names_and_abbreviations_read_in_any_case():
    reading = magical_focus.read_arts("muto, An")
    assert reading.arts == {"Muto", "Animal"}
    assert reading.unknown == ()


def test_and_or_and_ampersand_join_arts():
    assert magical_focus.read_arts(
        "Rego Imaginem and Rego Mentem; Corpus & Vim or Cr."
    ).arts == {"Rego", "Imaginem", "Mentem", "Corpus", "Vim", "Creo"}


def test_a_slash_or_plus_joins_arts_too():
    assert magical_focus.read_arts("Rego/Mentem + Vim").arts == {
        "Rego",
        "Mentem",
        "Vim",
    }


def test_a_focus_of_techniques_alone_spans_every_form():
    magus = _magus("Creo, Rego")
    assert magical_focus.in_focus(magus, "Rego", "Herbam")
    assert not magical_focus.in_focus(magus, "Muto", "Herbam")


def test_mythic_blood_records_no_arts():
    magus = _magus("Auram", vf_id="vf_mythic_blood")
    assert magical_focus.focus_arts(magus) == frozenset()
    assert [c.problem for c in cs.virtue_flaw_cards(magus, "Virtue", None)] == [""]


def test_a_word_near_two_arts_names_the_nearer():
    assert magical_focus.read_arts("Mentm").unknown == (("Mentm", "Mentem"),)


def test_an_unknown_word_names_the_closest_art():
    reading = magical_focus.read_arts("Auram, Animl")
    assert reading.arts == {"Auram"}
    assert reading.unknown == (("Animl", "Animal"),)


def test_a_focus_with_an_unknown_word_counts_as_no_arts_recorded():
    """A half-read list ("Auram" of "Auram, Animl") would narrow the focus
    the player meant, so the whole list counts as blank until fixed."""
    magus = _magus("Auram, Animl")
    assert magical_focus.focus_arts(magus) == frozenset()
    assert not magical_focus.in_focus(magus, "Muto", "Auram")
    assert magical_focus.in_focus(_magus("Auram, Animal"), "Muto", "Auram")


MARK = (
    "✘ Animl isn't an Art: did you mean Animal? Its Arts count as none "
    "recorded until it's fixed."
)


def _card(magus: Character) -> cs.VirtueFlawCard:
    [card] = [
        c
        for c in cs.virtue_flaw_cards(magus, "Virtue", None)
        if "Magical Focus" in c.name
    ]
    return card


def test_the_sheet_marks_a_focus_with_an_unknown_word():
    assert _card(_magus("Auram, animl")).problem == MARK
    assert _card(_magus("Auram, Animal")).problem == ""
    assert _card(_magus("")).problem == ""


def test_print_and_markdown_carry_the_mark():
    saga = _sample_saga_with_covenant()
    magus = saga.characters[0]
    magus.virtues_flaws.append(
        VirtueFlawInstance("vf_major_magical_focus", params={"arts": "Auram, Animl"})
    )
    assert MARK in markdown_sheet.render(pl.full_record(saga, magus))


def _focus_form() -> tuple[Saga, Form]:
    saga = _sample_saga_with_covenant()
    magus = saga.characters[0]
    magus.virtues_flaws.append(
        VirtueFlawInstance("vf_major_magical_focus", params={"focus": "weather"})
    )
    form = virtue.edit_virtue_flaw(saga, magus, len(magus.virtues_flaws) - 1)
    assert isinstance(form, Form) and form.validate is not None
    return saga, form


def test_the_virtue_form_refuses_an_unknown_art_naming_the_closest():
    _, form = _focus_form()
    assert form.validate is not None
    values = {"focus": "weather", "arts": "Auram, Animl"}
    assert form.validate(values) == "Animl isn't an Art: did you mean Animal?"


def test_the_refusal_keeps_a_word_typed_in_brackets():
    _, form = _focus_form()
    assert form.validate is not None
    refusal = form.validate({"focus": "weather", "arts": "Auram [weather]"})
    assert refusal is not None
    assert plain(refusal).startswith("[weather] isn't an Art: did you mean ")


def test_the_virtue_form_saves_good_or_blank_arts():
    saga, form = _focus_form()
    assert form.validate is not None
    assert form.validate({"focus": "weather", "arts": "Muto, An"}) is None
    assert form.validate({"focus": "weather", "arts": ""}) is None
    form.apply({"focus": "weather", "arts": "Muto, An"})
    assert magical_focus.focus_arts(saga.characters[0]) == {"Muto", "Animal"}
