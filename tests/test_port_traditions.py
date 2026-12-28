"""Choosing a magical tradition at the port: what Edit House asks of a magus of
House Ex Miscellanea, and the Command its answers make.

Books cited:
- The House's three free picks, and what each tradition gives and requires: Ars
  Magica Fifth Edition: Definitive Edition, pp. 46 and 243-246
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path

from conftest import INFO, assert_refused_unchanged, new_saga, writer_on

from armarius.catalog import Catalog, load_definitive_edition
from armarius.commands import (
    Applied,
    ChooseHouse,
    Command,
    Desk,
    SwitchTradition,
)
from armarius.port import FormRequest, Question
from armarius.port.forms import ActForm, Answer
from armarius.port.houses import EditHouseForm
from armarius.records import Character, TakenEntry
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader

DE = load_definitive_edition()
EX_MISC, BEASTS = "house_ex_miscellanea", "tradition_beast_masters"
TEMPESTARIA = "tradition_tempestaria"

#: Twenty-five in 1220, and of no House yet.
ULFHILD = Character(
    id="ch-ulfhild",
    name="Ulfhild",
    owner="ana",
    type="magus",
    known=True,
    play_state="In Creation",
    year_of_birth=1195,
)
IN_EX_MISC = replace(ULFHILD, house=EX_MISC)


def _form(
    path: Path, form: ActForm, viewer: Viewer = DESKTOP, catalog: Catalog = DE
) -> FormRequest:
    with SagaReader.open(path) as reader:
        made = form.request(reader, viewer, catalog)
    assert isinstance(made, FormRequest)
    return made


def _edit_house(path: Path, catalog: Catalog = DE) -> FormRequest:
    return _form(path, EditHouseForm(character_id=ULFHILD.id), catalog=catalog)


def _answered(form: FormRequest, **given: Answer) -> dict[str, Answer]:
    """`given` with every other question as it starts."""
    return {q.key: q.now for q in form.asked(given).questions}


def _asks(form: FormRequest, **given: Answer) -> dict[str, Question]:
    return {q.label: q for q in form.asked(given).questions}


def _made(form: FormRequest, given: Mapping[str, Answer]) -> Command:
    command = form.command(given)
    assert isinstance(command, Command)
    return command


def _saved(path: Path, command: Command, catalog: Catalog = DE) -> Character:
    with writer_on(path, catalog=catalog) as writer:
        assert isinstance(writer.submit(command).result(5), Applied)
    return _held(path)


def _held(path: Path) -> Character:
    with SagaReader.open(path) as reader:
        return reader.get(Character, ULFHILD.id).record


def _labels(taken: tuple[TakenEntry, ...]) -> set[str]:
    return {DE.label(each) for each in taken}


def test_beast_masters_fill_the_houses_picks_and_ask_which_animals(tmp_path: Path):
    """What the book gives and requires comes by itself; only the group of
    animals their Focus is in is theirs to say (DE pp. 243-244)."""
    path = new_saga(tmp_path, ULFHILD)
    form = _edit_house(path)
    asked = _asks(form, house=EX_MISC, tradition=BEASTS)
    assert list(asked) == ["House", "Tradition", "Minor Magical Focus"]
    focus = asked["Minor Magical Focus"]
    assert focus.note == "A specific group of animals."
    unsaid = form.asked({"house": EX_MISC, "tradition": BEASTS})
    assert unsaid.problem == "Say which focus."

    given = _answered(form, house=EX_MISC, tradition=BEASTS, **{focus.key: "wolves"})
    says = form.asked(given).says.splitlines()
    assert says[:3] == [
        "They gain Inoffensive to Animals, Summon Animals and Study Requirement, "
        "free from the House, and the Abilities Summon Animals and Animal Ken.",
        "They gain Animal Ken, Incompatible Arts (Muto, Corpus, Perdo, Animal) and "
        "Minor Magical Focus (wolves), which Beast Masters must have, at the "
        "normal cost.",
        "2 in Virtues, 1 in Flaws",
    ]

    now = _saved(path, _made(form, given))
    assert (now.house, now.tradition_id) == (EX_MISC, BEASTS)
    free = tuple(t for t in now.virtues_and_flaws if t.grant and t.grant.by_house)
    paid = tuple(t for t in now.virtues_and_flaws if t.grant and t.grant.by_tradition)
    assert _labels(free) == {
        "Inoffensive to Animals",
        "Summon Animals",
        "Study Requirement",
    }
    assert _labels(paid) == {
        "Animal Ken",
        "Incompatible Arts (Muto, Corpus, Perdo, Animal)",
        "Minor Magical Focus (wolves)",
    }

    # Opened again, it starts from what they have, and leaving says what goes.
    again = _edit_house(path)
    start = _asks(again)
    assert start["Tradition"].now == BEASTS
    assert start["Minor Magical Focus"].now == "wolves"
    leaving = again.asked({"tradition": "(none)"})
    open_again = {q.label: q.now for q in leaving.questions}
    assert open_again["Minor Hermetic Virtue"] == "vf_inoffensive_to_beings"
    assert open_again["Major non-Hermetic Virtue"] == "vf_summon_animals"
    assert open_again["Major Hermetic Flaw"] == "vf_study_requirement"
    assert (
        "Animal Ken, Incompatible Arts (Muto, Corpus, Perdo, Animal) and Minor "
        "Magical Focus (wolves) go, as Beast Masters required them, and so does "
        "the Ability Animal Ken." in leaving.says
    )
    left = _made(again, _answered(again, tradition="(none)"))
    assert isinstance(left, ChooseHouse) and left.clear_tradition
    now = _saved(path, left)
    assert now.tradition_id is None and _labels(now.virtues_and_flaws) == _labels(free)


def test_tempestaria_may_have_another_weather_virtue(tmp_path: Path):
    """Whistle Up The Wind may give way to a similar Virtue, for the troupe to
    judge (DE p. 245)."""
    path = new_saga(tmp_path, ULFHILD)
    form = _edit_house(path)
    asked = _asks(form, house=EX_MISC, tradition=TEMPESTARIA)
    assert list(asked) == ["House", "Tradition", "Major non-Hermetic Virtue"]
    swap = asked["Major non-Hermetic Virtue"]
    assert swap.now == "vf_whistle_up_the_wind" and swap.listing is not None
    assert "a weather Virtue (DE p. 245)" in swap.note
    listed = [entry.key for entry in swap.listing.entries]
    assert listed[0] == "vf_whistle_up_the_wind" and "vf_summon_animals" in listed
    # Only a Major Supernatural Virtue is similar.
    assert not {"vf_animal_ken", "vf_the_gift", "vf_subtle_magic"} & set(listed)

    given = _answered(
        form,
        house=EX_MISC,
        tradition=TEMPESTARIA,
        **{swap.key: "vf_summon_animals"},
    )
    now = _saved(path, _made(form, given))
    held = _labels(now.virtues_and_flaws)
    assert "Summon Animals" in held and "Whistle Up The Wind" not in held

    # It starts from the one they swapped in, and another tradition doesn't.
    again = _edit_house(path)
    assert _asks(again)["Major non-Hermetic Virtue"].now == "vf_summon_animals"
    assert list(_asks(again, tradition=BEASTS))[2:] == ["Minor Magical Focus"]


def test_a_tradition_of_their_own_takes_a_name_and_three_picks(tmp_path: Path):
    """A name typed is theirs alone, even one that is in the list."""
    path = new_saga(tmp_path, IN_EX_MISC)
    form = _edit_house(path)
    asked = _asks(form, tradition="(own)")
    assert list(asked) == [
        "House",
        "Tradition",
        "Name",
        "Minor Hermetic Virtue",
        "Major non-Hermetic Virtue",
        "Major Hermetic Flaw",
    ]
    picks = {
        asked["Minor Hermetic Virtue"].key: "vf_subtle_magic",
        asked["Major non-Hermetic Virtue"].key: "vf_whistle_up_the_wind",
        asked["Major Hermetic Flaw"].key: "vf_study_requirement",
    }
    unnamed = form.asked({"tradition": "(own)", **picks})
    assert unnamed.problem == "Name the tradition."
    given = _answered(
        form, tradition="(own)", tradition_name=" Beast Masters ", **picks
    )
    now = _saved(path, _made(form, given))
    assert (now.tradition_id, now.tradition_name) == (None, "Beast Masters")
    assert len(now.virtues_and_flaws) == 3
    again = _asks(_edit_house(path))
    assert again["Tradition"].now == "(own)" and again["Name"].now == "Beast Masters"


def test_a_tradition_switched_off_while_the_form_is_open_is_refused(tmp_path: Path):
    path = new_saga(tmp_path, ULFHILD)
    form = _edit_house(path)
    command = _made(form, _answered(form, house=EX_MISC, tradition=TEMPESTARIA))
    with writer_on(path, catalog=DE) as writer:
        off = SwitchTradition(actor=Desk(), tradition_id=TEMPESTARIA, offered=False)
        assert isinstance(writer.submit(off).result(5), Applied)
        assert_refused_unchanged(writer, path, command, match="isn't offered")
    listing = _asks(_edit_house(path), house=EX_MISC)["Tradition"].listing
    assert listing and TEMPESTARIA not in {entry.key for entry in listing.entries}

    # One they are already of stays theirs to keep.
    inside = tmp_path / "inside"
    inside.mkdir()
    path = new_saga(
        inside,
        replace(IN_EX_MISC, tradition_id=TEMPESTARIA),
        info=replace(INFO, unoffered_traditions=(TEMPESTARIA,)),
    )
    assert _asks(_edit_house(path))["Tradition"].now == TEMPESTARIA
