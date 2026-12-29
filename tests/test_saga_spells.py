"""The Spells chapter of Saga Content in the port: in-play catalog and saga
spells, shared spell filter facets, Inspector details, and storyguide acts."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from conftest import new_saga, writer_on
from sources_kit import damage, pack, with_sources

from armarius.catalog import Catalog, load_definitive_edition, saga_catalog
from armarius.commands import Applied, Desk, SaveHouseRule, SwitchSource
from armarius.port import (
    AddHouseRuleForm,
    AddSpellsForm,
    DeleteHouseRuleForm,
    EditHouseRuleForm,
    Fact,
    SectionView,
    character_sheet,
    saga_content_view,
)
from armarius.port.filters import Narrowing, offered
from armarius.records import ArtXp, Character, TakenEntry
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader

CATALOG = load_definitive_edition()
ANA = Viewer("ana", "player")
LONG_TEXT = "Arcane currents gather around the caster. " * 25
AEGIS: dict[str, Any] = {
    "id": "practice:aegis_old_well",
    "kind": "spell",
    "name": "Aegis of the Old Well",
    "technique": "rego",
    "form": "vim",
    "level": 20,
    "range": "Touch",
    "duration": "Year",
    "target": "Boundary",
    "ritual": True,
    "text": LONG_TEXT.strip(),
    "summary": "Wards the covenant's well for a year.",
    "book": "Practice Pack",
    "page": 12,
    "verified": False,
}
OUT_SPELL: dict[str, Any] = {
    "id": "vale:hidden_tide",
    "kind": "spell",
    "name": "Hidden Tide",
    "technique": "rego",
    "form": "aquam",
    "level": 15,
    "range": "Arcane Connection",
    "duration": "Diameter",
    "target": "Structure",
    "ritual": False,
    "text": "Moves distant water.",
    "book": "The Vale",
    "verified": False,
}


def _live_catalog(path: Path) -> Catalog:
    with SagaReader.open(path) as saga:
        return saga_catalog(CATALOG, saga.saga_sources())


def _saga_with_in_and_out_spells(tmp_path: Path) -> tuple[Path, str]:
    magus = Character(
        id="ch-mag",
        name="Flamma",
        type="magus",
        play_state="In Creation",
        known=True,
        arts=(ArtXp(art="creo", xp=15), ArtXp(art="ignem", xp=15)),
        spells=(TakenEntry(id="spell_pilum_of_fire"), TakenEntry(id=AEGIS["id"])),
    )
    path = new_saga(tmp_path, magus)
    pp = pack(tmp_path, AEGIS)
    vale = pack(tmp_path, OUT_SPELL, name="vale")
    with_sources(path, tmp_path, ("PP", "Practice Pack", pp), ("HV", "The Vale", vale))
    with SagaReader.open(path) as saga:
        vale_id = next(s.id for s in saga.saga_sources() if s.prefix == "vale")
    with writer_on(path) as writer:
        off = SwitchSource(actor=Desk(), source_id=vale_id, in_play=False)
        assert isinstance(writer.submit(off).result(10), Applied)
    return path, magus.id


def test_saga_spells_lists_in_play_catalog_and_saga_spells(tmp_path: Path) -> None:
    path, _ = _saga_with_in_and_out_spells(tmp_path)
    catalog = _live_catalog(path)
    with SagaReader.open(path) as saga:
        sg_view = saga_content_view(saga, DESKTOP, catalog)
        player_view = saga_content_view(saga, ANA, catalog)

    spells = sg_view.listed_spells
    assert (spells.key, spells.columns) == (
        "spells",
        ("Spell", "Arts", "Level", "Range/Duration/Target"),
    )
    assert sg_view.header_facts == (
        Fact(label="House Rules", value="2"),
        Fact(label="The Saga's Spells", value="2"),
    )
    by_key = {entry.key: entry for entry in spells.entries}
    assert AEGIS["id"] in by_key and "spell_aura_of_ennobled_presence" in by_key
    assert OUT_SPELL["id"] not in by_key
    assert spells.title == f"Spells ({len(spells.entries)})"
    assert all(not entry.is_beyond for entry in spells.entries)

    aegis = by_key[AEGIS["id"]]
    assert (aegis.cells, aegis.art) == (
        ("Aegis of the Old Well", "ReVi", "20", "Touch/Year/Boundary"),
        "vim",
    )
    assert aegis.details is not None
    assert (aegis.details.title, aegis.details.subtitle, aegis.details.abridged) == (
        "Aegis of the Old Well",
        "Rego Vim 20",
        True,
    )
    assert aegis.details.facts == (
        Fact(label="Range", value="Touch"),
        Fact(label="Duration", value="Year"),
        Fact(label="Target", value="Boundary"),
        Fact(label="Ritual", value="Yes"),
        Fact(label="Source", value="PP"),
    )
    assert (aegis.details.description, aegis.details.full_description) == (
        AEGIS["summary"],
        AEGIS["text"],
    )

    aura = by_key["spell_aura_of_ennobled_presence"]
    assert aura.cells == ("Aura of Ennobled Presence", "MuIm", "10", "Touch/Sun/Ind")
    assert aura.details is not None and not aura.details.abridged
    assert aura.details.subtitle == "Muto Imaginem 10"
    assert "more forceful" in aura.details.description
    assert by_key["spell_agony_of_the_beast"].cells[3] == "Voice/Conc/Ind"
    assert by_key["spell_arc_of_fiery_ribbons"].cells[3] == "Voice/Mom/Group"
    assert by_key["spell_discern_own_illusions"].cells[3] == "Personal/Sun/Vision"

    assert [act.label for act in spells.acts] == ["Add"]
    assert spells.acts[0].form == AddHouseRuleForm(kind="spell")
    assert (spells.entry_acts, aura.acts) == (("Edit", "Delete"), ())
    assert [act.label for act in aegis.acts] == ["Edit", "Delete"]
    assert isinstance(aegis.acts[0].form, EditHouseRuleForm)
    assert isinstance(aegis.acts[1].form, DeleteHouseRuleForm)
    assert (player_view.listed_spells.acts, player_view.listed_spells.entry_acts) == (
        (),
        (),
    )
    assert all(entry.acts == () for entry in player_view.listed_spells.entries)


def test_all_spell_lists_share_facets_without_level(tmp_path: Path) -> None:
    path, magus_id = _saga_with_in_and_out_spells(tmp_path)
    catalog = _live_catalog(path)
    with SagaReader.open(path) as saga:
        sg_view = saga_content_view(saga, DESKTOP, catalog)
        sheet = character_sheet(saga, DESKTOP, magus_id, catalog)
        add_req = AddSpellsForm(
            character_id=magus_id, stage="stage_starting_spells"
        ).request(saga, DESKTOP, catalog)

    spells = sg_view.listed_spells
    facets = offered(spells)
    assert (list(facets), facets["Type"]) == (
        ["Technique", "Form", "Type", "Book"],
        ("Ritual", "Formulaic"),
    )
    assert "Level" not in facets
    de_dir = tmp_path / "de_only"
    de_dir.mkdir()
    with SagaReader.open(new_saga(de_dir)) as de_saga:
        de_only = saga_content_view(de_saga, DESKTOP, CATALOG)
    de_facets = offered(de_only.listed_spells)
    assert (list(de_facets), de_facets["Type"], de_facets["Book"]) == (
        ["Technique", "Form", "Type", "Book"],
        ("Ritual", "Formulaic"),
        ("DE",),
    )
    rituals = [
        e.key
        for e in spells.entries
        if Narrowing(chosen={"Type": "Ritual"}).lets_through(e)
    ]
    assert rituals == [AEGIS["id"]]
    by_desc = [
        e.key
        for e in spells.entries
        if Narrowing(words="supernatural illumination").lets_through(e)
    ]
    assert by_desc == ["spell_aura_of_ennobled_presence"]
    by_full = [
        e.key
        for e in spells.entries
        if Narrowing(words="arcane currents").lets_through(e)
    ]
    assert by_full == [AEGIS["id"]]

    assert spells.numeric_columns == ("Level",)
    with pytest.raises(ValueError, match="numeric column"):
        SectionView(
            key="s",
            title="S",
            columns=("Name",),
            entries=(),
            numeric_columns=("Level",),
        )

    assert sheet is not None and add_req is not None
    known = next(s for s in sheet.sections if s.key == "spells")
    (add_q,) = add_req.asked().questions
    assert add_q.listing is not None
    for entries in (known.entries, add_q.listing.entries):
        assert [f.label for f in entries[0].facets] == [
            "Technique",
            "Form",
            "Type",
            "Book",
        ]


def test_add_spell_form_skips_kind_and_defaults_to_in_play_source(
    tmp_path: Path,
) -> None:
    path = new_saga(tmp_path)
    form = AddHouseRuleForm(kind="spell")
    with SagaReader.open(path) as saga:
        assert form.request(saga, ANA, CATALOG) is None
        req = form.request(saga, DESKTOP, CATALOG)
    assert req is not None and req.title == "Add a Spell"
    keys = [q.key for q in req.asked().questions]
    assert "kind" not in keys and "source" not in keys
    assert {
        "name",
        "technique",
        "form",
        "level",
        "range",
        "duration",
        "target",
        "ritual",
    } <= set(keys)
    cmd = req.command(
        {
            "name": "Wandering Mist",
            "technique": "creo",
            "form": "auram",
            "requisites": (),
            "level": 10,
            "range": "Voice",
            "duration": "Sun",
            "target": "Group",
            "ritual": False,
            "page": "",
            "text": "Raises a pale mist.",
        }
    )
    assert isinstance(cmd, SaveHouseRule)
    with writer_on(path) as writer:
        assert isinstance(writer.submit(cmd).result(10), Applied)
    catalog = _live_catalog(path)
    with SagaReader.open(path) as saga:
        view = saga_content_view(saga, DESKTOP, catalog)
    assert any(e.cells[0] == "Wandering Mist" for e in view.listed_spells.entries)


def _switch(path: Path, source_id: str, *, in_play: bool) -> None:
    with writer_on(path) as writer:
        cmd = SwitchSource(actor=Desk(), source_id=source_id, in_play=in_play)
        assert isinstance(writer.submit(cmd).result(10), Applied)


def test_add_source_default_and_out_of_play_advice(tmp_path: Path) -> None:
    path = new_saga(tmp_path)
    vale = pack(tmp_path / "vale_pack", OUT_SPELL, name="vale")
    pp = pack(tmp_path / "pp_pack", AEGIS)
    with_sources(path, tmp_path, ("HV", "The Vale", vale), ("PP", "Practice Pack", pp))
    with SagaReader.open(path) as saga:
        by_prefix = {s.prefix: s.id for s in saga.saga_sources()}
    _switch(path, by_prefix["vale"], in_play=False)

    spell_form, rule_form = AddHouseRuleForm(kind="spell"), AddHouseRuleForm()
    catalog = _live_catalog(path)
    with SagaReader.open(path) as saga:
        spell_req = spell_form.request(saga, DESKTOP, catalog)
        rule_req = rule_form.request(saga, DESKTOP, catalog)
    assert spell_req is not None and rule_req is not None
    source_q = next(q for q in spell_req.asked().questions if q.key == "source")
    assert source_q.now == by_prefix["practice"] and not spell_req.asked().advice
    disabled_advice = spell_req.asked({"source": by_prefix["vale"]}).advice
    assert "The Vale is disabled" in disabled_advice
    assert "put in play on Books" in disabled_advice
    rule_advice = rule_req.asked({"kind": "spell", "source": by_prefix["vale"]}).advice
    assert "The Vale is disabled" in rule_advice and "appear in pickers" in rule_advice

    _switch(path, by_prefix["practice"], in_play=False)
    catalog = _live_catalog(path)
    with SagaReader.open(path) as saga:
        all_off = spell_form.request(saga, DESKTOP, catalog)
    assert all_off is not None
    all_off_asked = all_off.asked()
    first_q = next(q for q in all_off_asked.questions if q.key == "source")
    assert first_q.now == by_prefix["vale"]
    assert "The Vale is disabled" in all_off_asked.advice

    _switch(path, by_prefix["practice"], in_play=True)
    damage(path, AEGIS["id"], {**AEGIS, "level": 0})
    catalog = _live_catalog(path)
    with SagaReader.open(path) as saga:
        unfit_req = spell_form.request(saga, DESKTOP, catalog)
    assert unfit_req is not None
    unfit_advice = unfit_req.asked({"source": by_prefix["practice"]}).advice
    assert "doesn't pass this version's checks" in unfit_advice
    assert "put in play on Books" not in unfit_advice

    _switch(path, by_prefix["practice"], in_play=False)
    catalog = _live_catalog(path)
    with SagaReader.open(path) as saga:
        both_req = spell_form.request(saga, DESKTOP, catalog)
    assert both_req is not None
    both_advice = both_req.asked({"source": by_prefix["practice"]}).advice
    assert "doesn't pass this version's checks" in both_advice
    assert "fixed and it is put in play on Books" in both_advice
