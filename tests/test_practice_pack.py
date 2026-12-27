"""The practice pack: made-up entries, one for each shape of effect, brought
into a saga as a Saga source with no code of their own."""

from __future__ import annotations

import shutil
from collections.abc import Sequence
from dataclasses import fields, is_dataclass
from pathlib import Path
from typing import cast

import pytest
from conftest import assert_refused_unchanged, new_saga, writer_on
from creation_kit import send

from armarius.catalog import (
    EntryRef,
    load_definitive_edition,
    read_pack,
    source_entries,
)
from armarius.commands import (
    AddSource,
    Applied,
    Desk,
    SingleWriter,
    SpendCreationXp,
    TakeVirtueOrFlaw,
)
from armarius.port import Told, bring_in, character_sheet, character_worksheet
from armarius.records import Character, Chosen
from armarius.rules import NO_AURA, Pick, RuleContext, soak_total
from armarius.seats import DESKTOP
from armarius.store import SagaReader

PACKS = Path(__file__).parent
BO = Character(id="ch", name="Bo", play_state="In Creation", year_of_birth=1195)


def _words(view: object) -> str:
    """Everything a view says."""
    if isinstance(view, str):
        return view + "\n"
    if isinstance(view, (tuple, list)):
        return "".join(_words(each) for each in cast("Sequence[object]", view))
    if not is_dataclass(view) or isinstance(view, type):
        return ""
    return "".join(_words(getattr(view, each.name)) for each in fields(view))


def _take(writer: SingleWriter, path: Path, name: str, *chosen: Chosen) -> None:
    entry = EntryRef(id=f"practice:{name}", choices=chosen)
    done = send(writer, path, TakeVirtueOrFlaw, actor=Desk(), entry=entry)
    assert isinstance(done, Applied), done


def _spend_on_bows(writer: SingleWriter, path: Path) -> str:
    """What the worksheet says once 5 more experience points are in Bows."""
    done = send(
        writer,
        path,
        SpendCreationXp,
        actor=Desk(),
        budget="stage_later_life",
        target="ab_bows",
        amount=5,
    )
    assert isinstance(done, Applied), done
    with SagaReader.open(path) as saga:
        catalog = writer.catalog_for(saga)
        return _words(character_worksheet(saga, DESKTOP, BO.id, catalog))


def _add_the_pack(writer: SingleWriter) -> None:
    pack = read_pack(PACKS / "practice_pack")
    added = AddSource(
        actor=Desk(),
        prefix=pack.info.name,
        abbreviation="PP",
        title="Practice Pack",
        entries=source_entries(pack),
    )
    assert isinstance(writer.submit(added).result(10), Applied)


def test_each_practice_entry_works_on_a_character(tmp_path: Path):
    path = new_saga(tmp_path, BO)
    with writer_on(path) as writer:
        _add_the_pack(writer)
        closed = _spend_on_bows(writer, path)

        _take(writer, path, "turnip_champion")
        strength = Chosen(blank="characteristic", value="strength")
        _take(writer, path, "oddly_gifted", strength)
        _take(writer, path, "turnip_farmer")
        _take(writer, path, "drill_yard_child")
        _take(writer, path, "extra_chores")
        _take(writer, path, "too_old_for_this")
        _take(writer, path, "silent_craft", Chosen(blank="ability", value="ab_swim"))
        lang = Chosen(blank="ability", value="ab_living_language", detail="French")
        assert_refused_unchanged(
            writer,
            path,
            lambda: send(
                writer,
                path,
                TakeVirtueOrFlaw,
                actor=Desk(),
                entry=EntryRef(id="practice:silent_craft", choices=(lang,)),
            ),
            match="Language",
        )
        lineage = send(
            writer,
            path,
            TakeVirtueOrFlaw,
            actor=Desk(),
            entry=EntryRef(id="practice:turnip_lineage"),
            picks=(
                Pick(
                    choice="lineage_gift",
                    entry=EntryRef(id="practice:padded"),
                ),
            ),
        )
        assert isinstance(lineage, Applied)
        pair_one = (
            Chosen(blank="first technique", value="creo"),
            Chosen(blank="first form", value="ignem"),
            Chosen(blank="second technique", value="perdo"),
            Chosen(blank="second form", value="aquam"),
        )
        pair_swapped = (
            Chosen(blank="first technique", value="perdo"),
            Chosen(blank="first form", value="aquam"),
            Chosen(blank="second technique", value="creo"),
            Chosen(blank="second form", value="ignem"),
        )
        pair_same = (
            Chosen(blank="first technique", value="creo"),
            Chosen(blank="first form", value="ignem"),
            Chosen(blank="second technique", value="creo"),
            Chosen(blank="second form", value="ignem"),
        )
        _take(writer, path, "clashing_pairs", *pair_one)
        for bad_pair, match in (
            (pair_swapped, "only once for each"),
            (pair_same, "choices must differ"),
        ):
            assert_refused_unchanged(
                writer,
                path,
                lambda pair=bad_pair: send(
                    writer,
                    path,
                    TakeVirtueOrFlaw,
                    actor=Desk(),
                    entry=EntryRef(id="practice:clashing_pairs", choices=pair),
                ),
                match=match,
            )

        opened = _spend_on_bows(writer, path)
        with SagaReader.open(path) as saga:
            sheet = character_sheet(saga, DESKTOP, BO.id, writer.catalog_for(saga))

    assert sheet is not None
    assert sheet.confidence is not None and sheet.confidence.score == 2
    said = _words(sheet)
    assert "1 (+1 from Oddly Good Strength (Practice))" in said
    assert "Turnip Lore (Practice)" in said
    assert "30 experience points left to spend." in opened
    assert "Not for their type: Too Old for This (Practice)." in opened
    assert "Oddly Good Characteristic: Well Padded (Practice) isn't one." in opened
    needs = "This experience needs a Virtue to be spent on Bows."
    assert needs in closed
    assert needs not in opened


def test_practice_entries_change_one_number_in_the_order_of_the_rules(tmp_path: Path):
    """5 and 5 from the entry that is the same as it, and the better of 2 and 3,
    are 13. That is halved to 6, rounding down (DE p. 6), increased by half to 9
    and then by a quarter, rounding up, to 12."""
    path = new_saga(tmp_path, BO)
    with writer_on(path) as writer:
        _add_the_pack(writer)
        for name in (
            "gristly",
            "knobbly",
            "hollow",
            "bear_fat",
            "goose_fat",
            "upholstered",
            "padded",
        ):
            _take(writer, path, name)
        with SagaReader.open(path) as saga:
            stored = saga.get(Character, BO.id)
            assert stored is not None
            made = soak_total(
                RuleContext(
                    saga=saga.info(),
                    character=stored.record,
                    place=NO_AURA,
                    catalog=writer.catalog_for(saga),
                )
            )
    assert made.total == 12
    assert [(line.label, line.amount) for line in made.terms][-3:] == [
        ("Hollow (Practice)", -7),
        ("Knobbly (Practice)", 3),
        ("Gristly (Practice)", 3),
    ]


_GIVES_NOTHING = (
    "Virtue: Sturdy Boots (Practice): entry 'practice_refused:sturdy_boots' "
    "grants.abilities.0 names unknown Ability 'other_pack:lore'."
)


@pytest.mark.parametrize(
    ("mistake", "said"),
    [
        pytest.param(
            ("", ""),
            "practice_pack_refused/virtues.json: entries.0.virtue.modifiers.0.total",
            id="value",
        ),
        pytest.param(
            ('"modifiers"', '"modifer"'),
            "virtues.json: entries.0.virtue.modifer: Unexpected keyword argument",
            id="field",
        ),
        pytest.param(
            (
                '"modifiers": [{"total": "toughness", "amount": 1}]',
                '"grants": {"abilities": [{"id": "other_pack:lore"}]}',
            ),
            _GIVES_NOTHING,
            id="grant",
        ),
        pytest.param(
            (
                '"modifiers": [{"total": "toughness", "amount": 1}]',
                '"grants": {"slots": [{"key": "s", "name": "S", "kind": "virtue", '
                '"size": "major", "category": "hermetic", '
                '"entry": "vf_mythic_blood"}]}',
            ),
            "which has a choice to make.",
            id="slot_with_choices",
        ),
        pytest.param(
            (
                '"modifiers": [{"total": "toughness", "amount": 1}]',
                '"grants": {"slots": [{"key": "s", "name": "S", "kind": "virtue", '
                '"size": "major", "category": "hermetic", '
                '"entry": "vf_minor_magical_focus"}]}',
            ),
            "which doesn't fit that slot.",
            id="slot_wrong_size",
        ),
        pytest.param(
            (
                '"modifiers": [{"total": "toughness", "amount": 1}]',
                '"grants": {"slots": [{"key": "s", "name": "S", "kind": "virtue", '
                '"size": "major", "entry": "vf_minor_magical_focus", "or_minors": 2}]}',
            ),
            "a slot for one entry can't take Minor ones instead",
            id="slot_entry_or_minors",
        ),
        pytest.param(
            (
                '"modifiers": [{"total": "toughness", "amount": 1}]',
                '"blanks": [{"name": "art", "kind": "art", "no_languages": true}]',
            ),
            "only an Ability can be a Language",
            id="no_languages_non_ability",
        ),
        pytest.param(
            (
                '"modifiers": [{"total": "toughness", "amount": 1}]',
                '"blanks": [{"name": "a", "kind": "art"}], "choice_groups": [["a"]]',
            ),
            "needs two or more non-empty groups",
            id="choice_groups_one",
        ),
        pytest.param(
            (
                '"modifiers": [{"total": "toughness", "amount": 1}]',
                '"blanks": [{"name": "a", "kind": "art"}, '
                '{"name": "b", "kind": "art"}], "choice_groups": [["a"], ["a"]]',
            ),
            "each blank belongs to one telling group",
            id="choice_groups_repeated",
        ),
        pytest.param(
            (
                '"modifiers": [{"total": "toughness", "amount": 1}]',
                '"blanks": [{"name": "a", "kind": "technique"}, '
                '{"name": "b", "kind": "form"}], "choice_groups": [["a"], ["b"]]',
            ),
            "each group must ask for the same kinds",
            id="choice_groups_mismatched_kinds",
        ),
    ],
)
def test_a_practice_entry_with_a_mistake_is_refused_saying_where(
    tmp_path: Path, mistake: tuple[str, str], said: str
):
    path = new_saga(tmp_path, BO)
    folder = tmp_path / "practice_pack_refused"
    shutil.copytree(PACKS / "practice_pack_refused", folder)
    entries = folder / "virtues.json"
    entries.write_text(entries.read_text("utf-8").replace(*mistake), "utf-8")
    with SagaReader.open(path) as saga:
        told = bring_in(folder, saga, DESKTOP, load_definitive_edition)
    assert isinstance(told, Told)
    assert told.title == "Pack not added"
    assert said in told.words
