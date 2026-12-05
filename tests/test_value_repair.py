"""A value outside its field's set (a `Literal`) is repaired on a file's
load, not refused: reset to the field's default, or its set's first value,
and the reset reported. Data from another computer (`strict`) and a saga
about to be saved are still refused (shapes.py, docs/adr)."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from typing import Literal

import pytest
from support import everything_saga

from ars_magica_manager import packs, record_update, shapes, storage, transfer
from ars_magica_manager.models import (
    GROWN_INTO_A_THREAT,
    STORY_EVENT,
    CovenantDiaryEntry,
    Saga,
)
from ars_magica_manager.remote import identity, serve

Colour = Literal["red", "green", "blue"]


@dataclass
class _Badge:
    name: str
    colour: Colour = "green"


@dataclass
class _Banner:
    id: str
    name: str
    colour: Colour
    shade: Colour | None = None
    stripes: list[Colour] = field(default_factory=list)
    by_side: dict[str, Colour] = field(default_factory=dict)
    badges: list[_Badge] = field(default_factory=list)
    lengths: list[int] = field(default_factory=list)
    tint: int | Colour = "blue"


def _banner(**changes: object) -> _Banner:
    banner = _Banner("b", "Banner of the Hart", "red")
    for name, value in changes.items():
        setattr(banner, name, value)
    return banner


def test_a_sound_record_has_nothing_to_repair():
    assert shapes.check_built(_banner(), strict=False) == []


def test_a_word_outside_its_set_is_reset_to_the_fields_default():
    banner = _banner(badges=[_Badge("Hart", "purple")])  # type: ignore[arg-type]
    resets = shapes.check_built(banner, strict=False)
    assert banner.badges[0].colour == "green"
    # Named by the records below the one checked (a saga's character, not
    # the saga), or the one checked when the field is its own.
    assert resets == [shapes.Reset("Hart", "colour", "purple", "green")]


def test_a_required_field_is_reset_to_its_sets_first_value():
    banner = _banner(colour="mauve")
    resets = shapes.check_built(banner, strict=False)
    assert banner.colour == "red"
    assert resets == [shapes.Reset("Banner of the Hart", "colour", "mauve", "red")]


def test_a_field_that_may_be_unset_is_reset_to_its_default():
    banner = _banner(shade="teal")
    shapes.check_built(banner, strict=False)
    assert banner.shade is None


def test_a_word_in_a_list_or_a_dict_is_reset_to_its_sets_first_value():
    banner = _banner(stripes=["blue", "gold"], by_side={"left": "red", "right": "x"})
    resets = shapes.check_built(banner, strict=False)
    assert banner.stripes == ["blue", "red"]
    assert banner.by_side == {"left": "red", "right": "red"}
    assert [(r.field, r.old, r.new) for r in resets] == [
        ("stripes[1]", "gold", "red"),
        ("by_side[right]", "x", "red"),
    ]


def test_a_word_in_a_union_is_reset_whichever_arm_its_set_is():
    banner = _banner(tint="mauve")
    resets = shapes.check_built(banner, strict=False)
    assert banner.tint == "blue"
    assert [(r.field, r.old, r.new) for r in resets] == [("tint", "mauve", "blue")]


def test_a_word_reset_to_nothing_reads_as_cleared():
    reset = shapes.Reset("Cara", "mark", "Comet", "")
    assert str(reset) == 'Cara: mark "Comet" was cleared.'


def test_strict_refuses_a_word_outside_its_set_and_changes_nothing():
    banner = _banner(colour="mauve")
    with pytest.raises(ValueError, match=r"^colour: not one of 'red'"):
        shapes.check_built(banner)
    assert banner.colour == "mauve"


def test_a_value_of_the_wrong_kind_is_still_refused():
    banner = _banner(lengths=["long"])  # type: ignore[list-item]
    with pytest.raises(ValueError, match=r"lengths\[0\]: expected int"):
        shapes.check_built(banner, strict=False)
    with pytest.raises(ValueError, match="colour: not one of"):
        shapes.check_built(_banner(colour=3), strict=False)


def test_a_reset_reads_as_a_line_for_the_storyguide():
    reset = shapes.Reset("Cara", "type", "Magus", "magus")
    assert str(reset) == 'Cara: type "Magus" was reset to "magus".'


# -- a saga opened --------------------------------------------------------------


def _data() -> dict:
    return json.loads(json.dumps(asdict(everything_saga())))


def test_a_saga_file_with_an_unknown_word_opens_with_it_reset():
    data = _data()
    first = data["characters"][0]
    first["type"] = "Archmage"
    saga, resets = storage.opened_from_data(data)
    assert saga.characters[0].type == "magus"
    assert resets == [shapes.Reset(first["name"], "type", "Archmage", "magus")]


def test_an_old_word_the_app_still_knows_is_moved_on_not_reset():
    saga = everything_saga()
    saga.covenants[0].diary.append(
        CovenantDiaryEntry(
            1219, "Autumn", "Howling", category=STORY_EVENT, status="Open", id="grown"
        )
    )
    data = storage.checked(saga)
    (line,) = [d for d in data["covenants"][0]["diary"] if d.get("id") == "grown"]
    line["status"] = GROWN_INTO_A_THREAT
    opened, resets = storage.opened_from_data(data)
    assert resets == []
    (entry,) = [e for e in opened.covenants[0].diary if e.id == "grown"]
    assert entry.status == "Open"


def test_a_summa_or_tractatus_of_the_old_words_is_moved_on_not_reset():
    """Packs once shipped books typed "Summa" and "Ability Tractatus": the
    subject says which summa, and a tractatus is one type."""
    data = _data()
    data["books"] += [
        {"id": "s1", "name": "Flames", "type": "Summa", "art": "Ignem"},
        {"id": "s2", "name": "Ship's Log", "type": "Summa", "ability": "Sailing"},
        {"id": "t1", "name": "Stars", "type": "Ability Tractatus", "ability": "Music"},
        {"id": "t2", "name": "Fire", "type": "Art Tractatus", "art": "Ignem"},
    ]
    saga, resets = storage.opened_from_data(data)
    assert resets == []
    books = {b.id: b for b in saga.books}
    assert (books["s1"].type, books["s2"].type) == ("Art Summa", "Ability Summa")
    assert [(books[i].type, books[i].subject_kind) for i in ("t1", "t2")] == [
        ("Tractatus", "Ability"),
        ("Tractatus", "Art"),
    ]


def test_a_book_of_a_type_the_app_doesnt_know_becomes_other():
    data = _data()
    data["books"].append({"id": "x1", "name": "Codex", "type": "Grimoire"})
    saga, resets = storage.opened_from_data(data)
    (book,) = [b for b in saga.books if b.id == "x1"]
    assert book.type == "Other"
    assert [(r.old, r.new) for r in resets] == [("Grimoire", "Other")]


def test_an_income_of_a_kind_the_app_doesnt_know_is_reset_not_refused():
    data = _data()
    covenant = data["covenants"][0]
    covenant["economics"]["income_sources"] = [
        {"id": "i1", "name": "Salt Mine", "type": "Huge"}
    ]
    saga, resets = storage.opened_from_data(data)
    assert saga.covenants[0].economics.income_sources[0].type == "Typical"
    assert [str(r) for r in resets] == [
        f'{covenant["name"]}, Salt Mine: type "Huge" was reset to "Typical".'
    ]


def test_over_the_network_an_unknown_word_is_refused():
    data = _data()
    data["characters"][0]["type"] = "Archmage"
    with pytest.raises(ValueError, match=r"\.type: not one of"):
        storage.saga_from_data(data, strict=True)


def _saved_with_a_stray_word() -> tuple[str, str]:
    """A saga file whose first character's type is one the app doesn't
    know: its id, and that character's name."""
    saga = everything_saga()
    storage.save_saga(saga)
    path = storage.saga_path(saga.id)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["characters"][0]["type"] = "Archmage"
    path.write_text(json.dumps(data), encoding="utf-8")
    return saga.id, data["characters"][0]["name"]


def test_opening_a_saga_file_notes_each_reset_and_the_next_save_keeps_it():
    saga_id, name = _saved_with_a_stray_word()
    saga = storage.load_saga(saga_id)
    note = storage.reset_note(saga_id)
    assert note is not None
    assert f'{name}: type "Archmage" was reset to "magus".' in note.splitlines()
    storage.save_saga(saga)
    assert storage.load_saga(saga_id).characters[0].type == "magus"
    assert storage.reset_note(saga_id) is None


def test_reading_the_file_again_after_another_copy_saved_keeps_its_resets():
    saga = everything_saga()
    storage.save_saga(saga)
    saga_id, name = saga.id, saga.characters[0].name
    saga = storage.load_saga(saga_id)
    assert storage.resets_on_open(saga_id) == []
    # Another copy, of a newer version, saves a word this copy doesn't know.
    path = storage.saga_path(saga_id)
    data = json.loads(path.read_text(encoding="utf-8"))
    data["characters"][0]["type"] = "Archmage"
    path.write_text(json.dumps(data), encoding="utf-8")
    assert storage.reload_into(saga) is not None
    assert saga.characters[0].type == "magus"
    assert [str(r) for r in storage.resets_on_open(saga_id)] == [
        f'{name}: type "Archmage" was reset to "magus".'
    ]


def test_a_headless_host_logs_each_reset(capsys: pytest.CaptureFixture[str]):
    saga_id, name = _saved_with_a_stray_word()
    serve.build(saga_id, store=identity.MemoryStore())
    logged = capsys.readouterr().err.splitlines()
    assert f'{name}: type "Archmage" was reset to "magus".' in logged


def test_a_saga_about_to_be_saved_with_a_bad_word_is_refused_not_repaired():
    saga = everything_saga()
    saga.characters[0].type = "Archmage"  # type: ignore[assignment]
    with pytest.raises(ValueError, match="not one of"):
        storage.checked(saga)
    assert saga.characters[0].type == "Archmage"


# -- a file brought in -----------------------------------------------------------


def test_importing_a_record_lists_the_words_it_reset():
    saga = everything_saga()
    character = saga.characters[0]
    data = json.loads(json.dumps(transfer.export_data(saga, character)))
    data["saga"]["characters"][0]["type"] = "Archmage"
    target = Saga(id="t", name="Target")
    plan = transfer.plan_import(target, data)
    line = f'{character.name}: type "Archmage" was reset to "magus".'
    assert plan.reset == [line]
    assert f"  {line}" in transfer.preview(plan).splitlines()
    transfer.apply(target, plan)
    assert target.characters[0].type == "magus"


def test_updating_a_record_from_a_file_lists_the_words_it_reset():
    saga = everything_saga()
    character = saga.characters[0]
    data = json.loads(json.dumps(transfer.export_data(saga, character)))
    data["saga"]["characters"][0]["type"] = "Archmage"
    plan = record_update.plan_update(saga, character, data)
    line = f'{character.name}: type "Archmage" was reset to "magus".'
    assert f"  {line}" in record_update.preview(plan, "x.amm.json").splitlines()


def test_starting_from_a_pack_lists_the_words_it_reset():
    saga = everything_saga()
    character = saga.characters[0]
    data = packs.pack_data(saga, "Strays", [], [], [], characters_besides=[character])
    data = json.loads(json.dumps(data))
    data["saga"]["characters"][0]["type"] = "Archmage"
    path = packs.write(storage.exports_dir() / "strays.amm.json", data)
    target = Saga(id="t", name="Target")
    found = packs.start_from(target, path)
    line = f'{character.name}: type "Archmage" was reset to "magus".'
    assert any(line in note for note in found)
    assert target.characters[0].type == "magus"


def test_turning_an_overlay_on_lists_the_words_it_reset():
    saga = Saga(id="dst", name="Target")
    packs.start_from(saga, packs.SHIPPED_DIR / "provence.amm.json")
    overlay = transfer.read(packs.SHIPPED_DIR / "through_the_aegis.amm.json")
    section = next(s for s in overlay["overlay"] if "Proven" in s["tribunal"])
    covenant = section["pack"]["saga"]["covenants"][0]
    covenant["economics"]["income_sources"] = [
        {"id": "i1", "name": "Salt Mine", "type": "Huge"}
    ]
    character = saga.characters[0]
    section["changes"].append(
        {
            "list": "characters",
            "name": character.name,
            "kind": "",
            "field": "type",
            "was": character.type,
            "value": "Archmage",
        }
    )
    found = "\n".join(packs.apply_overlay(saga, overlay))
    assert f'{covenant["name"]}, Salt Mine: type "Huge" was reset' in found
    assert f'{character.name}: type "Archmage" was reset to "magus".' in found
    assert next(c for c in saga.characters if c.name == character.name).type == "magus"
