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

from conftest import (
    INFO,
    assert_refused_unchanged,
    new_saga,
    write_content_pack,
    writer_on,
)

from armarius.catalog import (
    Catalog,
    load_definitive_edition,
    read_pack,
    saga_catalog,
    source_entries,
)
from armarius.commands import (
    AddSource,
    Applied,
    ChooseHouse,
    Command,
    Desk,
    SwitchSource,
    SwitchTradition,
)
from armarius.port import (
    FormRequest,
    Question,
    SectionView,
    SheetView,
    character_sheet,
)
from armarius.port.forms import Answer, Ticked
from armarius.port.houses import EditHouseForm
from armarius.port.traditions import ChooseTraditionForm
from armarius.records import Character, Grant, TakenEntry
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
    path: Path,
    form: EditHouseForm | ChooseTraditionForm,
    viewer: Viewer = DESKTOP,
    catalog: Catalog = DE,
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


#: One of no House, who may be in none.
JOCOSA = replace(ULFHILD, type="companion", name="Jocosa")


def _choose(path: Path, viewer: Viewer = DESKTOP, catalog: Catalog = DE) -> FormRequest:
    form = ChooseTraditionForm(character_id=ULFHILD.id)
    return _form(path, form, viewer, catalog)


def _sheet(path: Path, viewer: Viewer = DESKTOP, catalog: Catalog = DE) -> SheetView:
    with SagaReader.open(path) as reader:
        sheet = character_sheet(reader, viewer, ULFHILD.id, catalog)
    assert sheet is not None
    return sheet


def _section(sheet: SheetView, key: str) -> SectionView | None:
    return next((each for each in sheet.sections if each.key == key), None)


def test_one_of_no_house_pays_for_what_they_take_of_a_tradition(tmp_path: Path):
    """Only House Ex Miscellanea gives a tradition's Virtues and Flaws free (DE
    p. 46)."""
    path = new_saga(tmp_path, JOCOSA)
    form = _choose(path)
    asked = _asks(form, tradition=BEASTS)
    assert list(asked) == ["Tradition", "Virtues and Flaws"]
    offered = asked["Virtues and Flaws"]
    assert offered.listing is not None
    names = [entry.cells[0] for entry in offered.listing.entries]
    assert names == [
        "Inoffensive to Animals",
        "Summon Animals",
        "Study Requirement",
        "Animal Ken",
        "Incompatible Arts (Muto, Corpus, Perdo, Animal)",
        "Minor Magical Focus (Focus)",
    ]
    focus = form.tick_request(
        {"tradition": BEASTS}, f"{BEASTS}+paid", "vf_minor_magical_focus", ()
    )
    assert focus.asked({}).problem == "Say which focus."
    ticks = (Ticked(value="vf_summon_animals"), Ticked(value="vf_animal_ken"))
    given = _answered(form, tradition=BEASTS, **{f"{BEASTS}+paid": ticks})
    assert form.asked(given).says.splitlines()[:4] == [
        "Outside House Ex Miscellanea a tradition gives nothing free. Any Virtue or "
        "Flaw they take from it is paid for as usual.",
        "They gain the Abilities Summon Animals and Animal Ken.",
        "They gain Summon Animals and Animal Ken, at the normal cost.",
        "4 in Virtues, 0 in Flaws",
    ]
    now = _saved(path, _made(form, given))
    assert (now.house, now.tradition_id) == (None, BEASTS)
    assert _labels(now.virtues_and_flaws) == {"Summon Animals", "Animal Ken"}
    assert not any(held.grant for held in now.virtues_and_flaws)

    # The chapter lists what came with it, and what they hold isn't offered again.
    chapter = _section(_sheet(path), "tradition")
    assert chapter is not None
    assert {each.cells[0] for each in chapter.entries} == {
        "Summon Animals",
        "Animal Ken",
    }
    again = _asks(_choose(path))["Virtues and Flaws"].listing
    assert again and "vf_summon_animals" not in {each.key for each in again.entries}


def test_a_member_of_the_house_changes_tradition_on_their_sheet(tmp_path: Path):
    """It asks what Edit House does, and what the last one gave goes."""
    path = new_saga(tmp_path, IN_EX_MISC)
    form = _choose(path)
    asked = _asks(form, tradition=BEASTS)
    assert list(asked) == ["Tradition", "Minor Magical Focus"]
    key = asked["Minor Magical Focus"].key
    _saved(path, _made(form, _answered(form, tradition=BEASTS, **{key: "wolves"})))
    sheet = _sheet(path)
    chapter, line = _section(sheet, "tradition"), _section(sheet, "tradition_line")
    assert chapter is not None and line is not None
    assert chapter.title == "Beast Masters"
    assert {
        each.cells[0]: [a.label for a in each.acts] for each in chapter.entries
    } == {
        "Summon Animals": ["Edit"],
        "Animal Ken": ["Edit"],
    }
    assert line.entries[0].cells == ("Tradition", "Beast Masters")
    assert line.entries[0].details and line.entries[0].details.abridged

    form = _choose(path)
    says = form.asked(_answered(form, tradition=TEMPESTARIA)).says
    assert "as Beast Masters required them" in says
    now = _saved(path, _made(form, _answered(form, tradition=TEMPESTARIA)))
    assert now.tradition_id == TEMPESTARIA
    assert "Whistle Up The Wind" in _labels(now.virtues_and_flaws)
    assert "Animal Ken" not in _labels(now.virtues_and_flaws)


def test_who_may_choose_a_tradition(tmp_path: Path):
    """Whoever plays them In Creation, and only the storyguide In Play, when it
    is the tradition alone that changes."""
    path = new_saga(tmp_path, JOCOSA)
    ana, ben = Viewer("ana", "player"), Viewer("ben", "player")
    form = ChooseTraditionForm(character_id=JOCOSA.id)

    def may(viewer: Viewer) -> bool:
        sheet = _sheet(path, viewer)
        line = _section(sheet, "tradition_line")
        assert line is not None
        with SagaReader.open(path) as reader:
            asked = form.request(reader, viewer, DE) is not None
        assert asked == bool(line.acts)
        return asked

    assert may(DESKTOP) and may(ana) and not may(ben)
    held = replace(
        IN_EX_MISC,
        play_state="In Play",
        tradition_id=BEASTS,
        virtues_and_flaws=(TakenEntry(id="vf_animal_ken"),),
    )
    inside = tmp_path / "play"
    inside.mkdir()
    path = new_saga(inside, held)
    assert may(DESKTOP) and not may(ana)
    request = _choose(path)
    assert list(_asks(request, tradition="(none)")) == ["Tradition"]
    given = {"tradition": "(none)"}
    assert request.asked(given).says == (
        "In Play this changes only their tradition. Their Virtues and Flaws stay as "
        "they are."
    )
    now = _saved(path, _made(request, given))
    assert now.tradition_id is None
    assert _labels(now.virtues_and_flaws) == {"Animal Ken"}
    assert _section(_sheet(path), "tradition") is None


def test_a_sources_tradition_suggests_and_then_goes_out_of_play(tmp_path: Path):
    """Two may share a name, and what one suggests is offered beside the three
    picks it leaves to them. Out of play, theirs is kept until they change it."""
    path = new_saga(tmp_path, IN_EX_MISC)
    fen = {
        "id": "fen:beasts",
        "kind": "magical_tradition",
        "name": "Beast Masters",
        "text": "They keep the fen.",
        "suggested": [{"id": "vf_animal_ken"}],
        "founder": "Ulf",
        "book": "Fen Lore",
        "page": 1,
        "verified": True,
    }
    entries = source_entries(
        read_pack(write_content_pack(tmp_path / "fen", {"t.json": [fen]}, name="fen"))
    )
    with writer_on(path, catalog=DE) as writer:
        added = AddSource(
            actor=Desk(),
            prefix="fen",
            abbreviation="FL",
            title="Fen Lore",
            entries=entries,
        )
        assert isinstance(writer.submit(added).result(5), Applied)
    with SagaReader.open(path) as reader:
        (source,) = reader.saga_sources()
        catalog = saga_catalog(DE, (source,))
    form = _choose(path, catalog=catalog)
    asked = _asks(form, tradition="fen:beasts")
    assert list(asked) == [
        "Tradition",
        "Minor Hermetic Virtue",
        "Major non-Hermetic Virtue",
        "Major Hermetic Flaw",
        "Suggested",
    ]
    listing = asked["Tradition"].listing
    assert listing is not None
    alike = {e.key for e in listing.entries if e.cells[0] == "Beast Masters"}
    assert alike == {BEASTS, "fen:beasts"}
    given = _answered(
        form,
        tradition="fen:beasts",
        **{
            "fen:beasts+suggested": (Ticked(value="vf_animal_ken"),),
            asked["Minor Hermetic Virtue"].key: "vf_subtle_magic",
            asked["Major non-Hermetic Virtue"].key: "vf_whistle_up_the_wind",
            asked["Major Hermetic Flaw"].key: "vf_study_requirement",
        },
    )
    assert "They gain Animal Ken, at the normal cost." in form.asked(given).says
    now = _saved(path, _made(form, given), catalog)
    assert now.tradition_id == "fen:beasts" and len(now.virtues_and_flaws) == 4

    off = SwitchSource(actor=Desk(), source_id=source.id, in_play=False)
    with writer_on(path, catalog=DE) as writer:
        assert isinstance(writer.submit(off).result(5), Applied)
    with SagaReader.open(path) as reader:
        catalog = saga_catalog(DE, reader.saga_sources())
    sheet = _sheet(path, catalog=catalog)
    line, chapter = _section(sheet, "tradition_line"), _section(sheet, "tradition")
    assert line is not None and chapter is not None
    assert line.entries[0].cells[1] == "Beast Masters  ·  Out of play"
    assert chapter.title == "Beast Masters"
    form = _choose(path, catalog=catalog)
    assert _asks(form)["Tradition"].now == "fen:beasts"
    assert form.asked({}).problem == (
        "Choose an available tradition, or (none) to leave it."
    )
    # Changing something else of their House leaves it be.
    house = _edit_house(path, catalog)
    kept = _saved(path, _made(house, _answered(house)), catalog)
    assert kept.tradition_id == "fen:beasts"
    left = _saved(path, _made(form, _answered(form, tradition="(none)")), catalog)
    assert left.tradition_id is None


def test_a_chapter_of_their_own_lists_what_the_house_gives(tmp_path: Path):
    """There is nothing in the catalog to say of it."""
    given = Grant(
        by=EX_MISC, by_house=True, choice="major_virtue", reason="House", book="DE"
    )
    whistle = TakenEntry(id="vf_whistle_up_the_wind", grant=given)
    who = replace(
        IN_EX_MISC, tradition_name="Fen-Wardens", virtues_and_flaws=(whistle,)
    )
    sheet = _sheet(new_saga(tmp_path, who))
    chapter, line = _section(sheet, "tradition"), _section(sheet, "tradition_line")
    assert chapter is not None and chapter.title == "Fen-Wardens"
    assert line is not None and line.entries[0].details is None
