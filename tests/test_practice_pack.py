"""The practice pack: made-up entries, one for each shape of effect, brought
into a saga as a Saga source with no code of their own."""

from __future__ import annotations

import shutil
from collections.abc import Sequence
from dataclasses import fields, is_dataclass, replace
from pathlib import Path
from typing import cast

import pytest
from conftest import (
    MAY_CAST,
    Falls,
    assert_refused_unchanged,
    new_saga,
    writer_on,
)
from creation_kit import send, take_one
from sources_kit import played

from armarius.calendarium import kinds_of_day
from armarius.catalog import (
    EntryRef,
    load_definitive_edition,
    pack_file_text,
    read_pack,
    read_pack_file,
    source_entries,
)
from armarius.commands import (
    AddSource,
    Applied,
    CastSpell,
    ChooseHouse,
    Desk,
    RecordsRead,
    RemoveSource,
    SingleWriter,
    SpendCreationXp,
    SwitchSource,
    TakeStartingSpell,
)
from armarius.port import Told, bring_in, character_sheet, character_worksheet
from armarius.records import (
    Activity,
    ArtXp,
    Character,
    Chosen,
    PlanSubject,
    SagaDate,
    TakenEntry,
)
from armarius.rules import NO_AURA, Pick, RuleContext, season_gains, soak_total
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
    done = send(writer, path, take_one, actor=Desk(), entry=entry)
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


def _add_the_pack(writer: SingleWriter, folder: Path = PACKS / "practice_pack") -> None:
    pack = read_pack(folder)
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
                take_one,
                actor=Desk(),
                entry=EntryRef(id="practice:silent_craft", choices=(lang,)),
            ),
            match="Language",
        )
        lineage = send(
            writer,
            path,
            take_one,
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
                    take_one,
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
                    aura=NO_AURA,
                    catalog=writer.catalog_for(saga),
                )
            )
    assert made.total == 12
    assert [(line.label, line.amount) for line in made.terms][-3:] == [
        ("Hollow (Practice)", -7),
        ("Knobbly (Practice)", 3),
        ("Gristly (Practice)", 3),
    ]


def test_a_practice_entry_changes_what_a_season_gives(tmp_path: Path):
    """Exposure's 2 and 3 more are 5, and half as much again in a language is 8,
    rounding up. Split, the 5 is shared out, and not raised in each."""
    held = (TakenEntry(id="practice:hedge_scholar"),)
    path = new_saga(tmp_path, Character(id="marcus", name="Marcus"))
    gained: list[int] = []
    subjects = (
        PlanSubject(ability_id="ab_awareness"),
        PlanSubject(ability_id="ab_living_language", detail="French"),
    )
    with writer_on(path) as writer:
        _add_the_pack(writer)
        with SagaReader.open(path) as saga:
            context = RuleContext(
                saga=saga.info(),
                character=Character(id="bo", name="Bo", virtues_and_flaws=held),
                aura=NO_AURA,
                catalog=writer.catalog_for(saga),
            )
    for named in (subjects[:1], subjects[1:], subjects):
        watching = Activity(name="exposure", subjects=named)
        gained += [gain.xp for gain in season_gains(context, watching)]
    assert gained == [5, 8, 3, 3]


def test_a_magus_takes_and_casts_the_practice_spell(tmp_path: Path):
    """The lower of Muto 3 and its requisite, Rego 1 (DE p. 312), and Herbam 2."""
    arts = (
        ArtXp(art="muto", xp=6),
        ArtXp(art="rego", xp=1),
        ArtXp(art="herbam", xp=3),
    )
    magus = replace(BO, type="magus", arts=arts, virtues_and_flaws=MAY_CAST)
    path = new_saga(tmp_path, magus)
    spell = "practice:hasty_turnip"
    with writer_on(path, dice=Falls(5)) as writer:
        _add_the_pack(writer)
        budget = "stage_starting_spells"
        taken = send(
            writer, path, TakeStartingSpell, actor=Desk(), spell=spell, budget=budget
        )
        assert isinstance(taken, Applied), taken
        cast_at = send(
            writer,
            path,
            CastSpell,
            actor=Desk(),
            spell_id=spell,
            place=NO_AURA,
            mode="simple",
            within_focus=False,
        )
    assert isinstance(cast_at, Applied), cast_at
    lines = cast_at.rolls[0].breakdown.lines
    assert [(line.label, line.amount) for line in lines if line.amount] == [
        ("Rego (requisite)", 1),
        ("Herbam", 2),
    ]


def test_a_ritual_from_a_pack_is_known_but_not_cast_as_a_formulaic_spell(
    tmp_path: Path,
):
    """A Ritual adds two Abilities, spends vis and always rolls a stress die
    (DE p. 213)."""
    folder = tmp_path / "practice_pack"
    shutil.copytree(PACKS / "practice_pack", folder)
    entries = folder / "spells.json"
    text = entries.read_text("utf-8").replace("Hasty Turnip", "Hasty {thing}")
    entries.write_text(text.replace('"ritual": false', '"ritual": true'), "utf-8")
    spell = "practice:hasty_turnip"
    magus = replace(
        BO,
        type="magus",
        virtues_and_flaws=MAY_CAST,
        spells=(TakenEntry(id=spell, detail="Turnip"),),
    )
    path = new_saga(tmp_path, magus)
    dice = Falls(5)
    with writer_on(path, dice=dice) as writer:
        _add_the_pack(writer, folder)
        for mode in ("simple", "stress"):
            refused = assert_refused_unchanged(
                writer,
                path,
                CastSpell(
                    actor=Desk(),
                    read=RecordsRead({magus.id: 1}),
                    character_id=magus.id,
                    spell_id=spell,
                    place=NO_AURA,
                    mode=mode,
                    within_focus=False,
                ),
                reason="invalid",
            )
            assert refused.words == (
                "The Hasty Turnip (Practice) is a Ritual, not a Formulaic spell "
                "(DE p. 213)."
            )
    assert dice.left == [5]


_GIVES_NOTHING = (
    "Virtue: Sturdy Boots (Practice): entry 'practice_refused:sturdy_boots' "
    "grants.abilities.0 names unknown Ability 'other_pack:lore'."
)


@pytest.mark.parametrize(
    ("file", "mistake", "said"),
    [
        pytest.param(
            "practice_pack_refused/virtues.json",
            ("", ""),
            "practice_pack_refused/virtues.json: entries.0.virtue.modifiers.0.total",
            id="value",
        ),
        pytest.param(
            "practice_pack_refused/virtues.json",
            ('"modifiers"', '"modifer"'),
            "virtues.json: entries.0.virtue.modifer: Unexpected keyword argument",
            id="field",
        ),
        pytest.param(
            "practice_pack/spells.json",
            ('"Voice"', '" "'),
            "spells.json: entries.0.spell.range: Value error, range must not be empty.",
            id="spell",
        ),
        pytest.param(
            "practice_pack_refused/virtues.json",
            (
                '"modifiers": [{"total": "toughness", "amount": 1}]',
                '"grants": {"abilities": [{"id": "other_pack:lore"}]}',
            ),
            _GIVES_NOTHING,
            id="grant",
        ),
        pytest.param(
            "practice_pack_refused/virtues.json",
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
            "practice_pack_refused/virtues.json",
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
            "practice_pack_refused/virtues.json",
            (
                '"modifiers": [{"total": "toughness", "amount": 1}]',
                '"grants": {"slots": [{"key": "s", "name": "S", "kind": "virtue", '
                '"size": "major", "entry": "vf_minor_magical_focus", "or_minors": 2}]}',
            ),
            "a slot for one entry can't take Minor ones instead",
            id="slot_entry_or_minors",
        ),
        pytest.param(
            "practice_pack_refused/virtues.json",
            (
                '"modifiers": [{"total": "toughness", "amount": 1}]',
                '"blanks": [{"name": "art", "kind": "art", "no_languages": true}]',
            ),
            "only an Ability can be a Language",
            id="no_languages_non_ability",
        ),
        pytest.param(
            "practice_pack_refused/virtues.json",
            (
                '"modifiers": [{"total": "toughness", "amount": 1}]',
                '"blanks": [{"name": "a", "kind": "art"}], "choice_groups": [["a"]]',
            ),
            "needs two or more non-empty groups",
            id="choice_groups_one",
        ),
        pytest.param(
            "practice_pack_refused/virtues.json",
            (
                '"modifiers": [{"total": "toughness", "amount": 1}]',
                '"blanks": [{"name": "a", "kind": "art"}, '
                '{"name": "b", "kind": "art"}], "choice_groups": [["a"], ["a"]]',
            ),
            "each blank belongs to one telling group",
            id="choice_groups_repeated",
        ),
        pytest.param(
            "practice_pack_refused/virtues.json",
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
    tmp_path: Path, file: str, mistake: tuple[str, str], said: str
):
    path = new_saga(tmp_path, BO)
    entries = tmp_path / file
    folder = entries.parent
    shutil.copytree(PACKS / folder.name, folder)
    entries.write_text(entries.read_text("utf-8").replace(*mistake), "utf-8")
    with SagaReader.open(path) as saga:
        told = bring_in(folder, saga, DESKTOP, load_definitive_edition)
    assert isinstance(told, Told)
    assert told.title == "Pack not imported"
    assert said in told.words


def test_practice_pack_magical_tradition_loads_and_joins(tmp_path: Path) -> None:
    """`practice:turnip_herbalists` loads as a Saga source and applies House
    gifts, paid required entry, and optional suggested entry."""
    magus = replace(BO, type="magus")
    path = new_saga(tmp_path, magus)
    with writer_on(path, catalog=load_definitive_edition()) as writer:
        _add_the_pack(writer)
        with SagaReader.open(path) as saga:
            v = saga.get(Character, magus.id).version
        joined = writer.submit(
            ChooseHouse(
                actor=Desk(),
                read=RecordsRead({magus.id: v}),
                character_id=magus.id,
                house="house_ex_miscellanea",
                tradition_id="practice:turnip_herbalists",
                suggested=(
                    Pick(choice="", entry=EntryRef(id="practice:turnip_champion")),
                ),
            )
        ).result(10)
        assert isinstance(joined, Applied), joined
        with SagaReader.open(path) as saga:
            char = saga.get(Character, magus.id).record
        assert char.tradition_id == "practice:turnip_herbalists"
        by_trad = [
            t.id for t in char.virtues_and_flaws if t.grant and t.grant.by_tradition
        ]
        assert by_trad == ["practice:turnip_farmer"]
        assert any(
            t.id == "practice:turnip_champion" and t.grant is None
            for t in char.virtues_and_flaws
        )


def test_the_practice_day_is_holy_only_while_its_source_is_in_play(tmp_path: Path):
    """As it is again once brought back from a file of that source."""
    path = new_saga(tmp_path)
    feast = SagaDate(year=1220, month=11, day=3)
    with writer_on(path) as writer:

        def kinds() -> frozenset[str]:
            return kinds_of_day(feast, played(writer, path).events)

        def done(command: AddSource | RemoveSource | SwitchSource) -> None:
            assert isinstance(writer.submit(command).result(10), Applied)

        assert kinds() == set()
        _add_the_pack(writer)
        assert kinds() == {"holy_day"}
        with SagaReader.open(path) as saga:
            (source,) = saga.saga_sources()
        done(SwitchSource(actor=Desk(), source_id=source.id, in_play=False))
        assert kinds() == set()
        file = tmp_path / "Practice.json"
        file.write_text(pack_file_text(source), encoding="utf-8")
        done(RemoveSource(actor=Desk(), source_id=source.id))
        read = read_pack_file(file)
        done(
            AddSource(
                actor=Desk(),
                prefix=read.pack.info.name,
                abbreviation=read.abbreviation,
                title=read.title,
                entries=source_entries(read.pack),
                lasting_id=read.id,
            )
        )
        assert kinds() == {"holy_day"}
