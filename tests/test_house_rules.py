"""House rules written, changed and deleted one at a time."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import fields, is_dataclass, replace
from pathlib import Path
from typing import Any, cast, get_args

import pytest
from conftest import INFO, assert_refused_unchanged, writer_on
from sources_kit import (
    FEN_LORE,
    MARSH_BORN,
    NIGHT_LORE,
    PACK_TRADITION,
    answer,
    bring_in,
    damage,
    holding,
    pack,
    played,
)

from armarius import port
from armarius.catalog import (
    LONG_TEXT,
    Ability,
    MagicalTradition,
    Spell,
    VirtueOrFlaw,
    read_pack,
    source_entries,
)
from armarius.commands import (
    ABILITY_FIELDS,
    ARMOR_FIELDS,
    SPELL_FIELDS,
    TRADITION_FIELDS,
    VIRTUE_FIELDS,
    WEAPON_FIELDS,
    AbilityDraft,
    Applied,
    ArmorDraft,
    BlankDraft,
    CreationXpDraft,
    DeleteHouseRule,
    Desk,
    Draft,
    GivenAbilityDraft,
    GivenReputationDraft,
    ModifierDraft,
    ReplaceSource,
    SaveHouseRule,
    Seat,
    SeenEntry,
    SingleWriter,
    SourceSnapshot,
    SpellDraft,
    SwitchSource,
    TraditionDraft,
    VirtueFlawDraft,
    WeaponDraft,
    draft_of,
)
from armarius.port import Act
from armarius.records import (
    AbilityXp,
    Character,
    Chosen,
    SagaInfo,
    SagaSource,
    SourceEntry,
    TakenEntry,
)
from armarius.rules import (
    NO_AURA,
    RuleContext,
    characteristic_total,
    check_experience,
    check_virtues_and_flaws_fit,
)
from armarius.seats import DESKTOP
from armarius.store import SagaReader, SagaStore

MIST = SpellDraft(
    name="The Wandering Mist",
    technique="creo",
    form="auram",
    requisites=("mentem",),
    level=25,
    range="Touch",
    duration="Until sunrise",
    target="Group",
    page=4,
    text="Mist " * 200,
    summary="Mist rises.",
)
SIGHT = AbilityDraft(
    name="Mist Sight",
    type="supernatural",
    needs_experience=True,
    realm="faerie",
    virtue="major",
)

FULL_VIRTUE: dict[str, Any] = {
    **MARSH_BORN,
    "id": "practice:warden",
    "name": "Warden of the {pass}",
    "size": "major",
    "category": "supernatural",
    "realm": "magic",
    "most_copies": None,
    "most_alike": 1,
    "and_categories": ["social_status"],
    "status_class": "rights_of_men",
    "usual_realm": "faerie",
    "beside_name": ["foe"],
    "replaces_stages": ["stage_childhood"],
    "choices_differ": True,
    "choice_groups": [["pass"], ["foe"]],
    "handler": "lowest_art_again",
    "blanks": [
        {"name": "pass", "kind": "words", "starts": "High Pass"},
        {"name": "foe", "kind": "words"},
        {"name": "skills", "kind": "ability", "several": True, "count": 2},
    ],
    "modifiers": [
        {"total": "soak", "amount": 1},
        {
            "kind": "ratio",
            "total": "soak",
            "change": "increase",
            "numerator": 1,
            "denominator": 2,
        },
        {
            "total": "attack",
            "amount": 2,
            "when": {"kind": "circumstance", "circumstance": "in_the_fen"},
        },
    ],
    "grants": {
        "abilities": [{"id": "ab_awareness"}],
        "traits": [{"name": "Protective", "score": 2}],
    },
    "facts": [
        {"name": "opens", "target": "abtype_martial"},
        {"name": "trained_in", "target": "hermetic_magic"},
        {"name": "barred_from", "target": "hermetic_magic"},
        {"name": "removes_confidence"},
    ],
    "requires": [
        {"condition": {"kind": "character_type", "type": "magus"}},
        {
            "condition": {"kind": "age", "least": 25},
            "words": "Must be at least 25.",
        },
    ],
    "creation": {"halves_xp": True},
    "creation_xp": {
        "xp": 30,
        "ability_types": ["general"],
        "abilities": [{"id": "ab_awareness"}],
    },
    "trait_limit": {"most": 4},
    "must_spend": {"xp": 15, "abilities": [{"id": "ab_awareness"}]},
    "advise_if_known": [
        {"ability": "ab_awareness", "words": "Check with your troupe."}
    ],
    "not_applied": [{"effect": "The elders watch your oath.", "at_table": "story"}],
}
FULL_ABILITY: dict[str, Any] = {
    **FEN_LORE,
    "type": "supernatural",
    "realm": "faerie",
    "is_language": False,
    "takes_specialization": False,
    "never_rolled": True,
    "protects_from_the_gift": True,
    "magus_default": True,
    "is_teaching": True,
    "is_literacy": True,
    "is_craft": True,
    "lore_of": "faerie",
    "copying_detail": "Scribe",
    "practice_qualities": [5],
    "is_worship": True,
    "worship_detail": "Church",
    "may_penetrate": True,
    "opened_by_penetrating": True,
    "tends": ["injury"],
    "house": "house_bjornaer",
    "summary": "Fen.",
    "not_applied": [{"effect": "The fen answers.", "at_table": "story"}],
}
FULL_SPELL: dict[str, Any] = {
    "id": "practice:mist",
    "kind": "spell",
    "name": "Mist",
    "technique": "creo",
    "form": "auram",
    "requisites": ["mentem"],
    "level": 25,
    "range": "Touch",
    "duration": "Sun",
    "target": "Group",
    "ritual": True,
    "text": MIST.text.strip(),
    "summary": "Mist rises.",
    "book": "Practice Pack",
    "page": 4,
    "verified": False,
}
FULL_TRADITION: dict[str, Any] = {
    **PACK_TRADITION,
    "text": "w" * (LONG_TEXT + 1),
    "summary": "They keep the fen.",
    "founder": "Ana",
    "history": "Old.",
    "year_founded": "1040",
    "culture": "Fenfolk",
    "favored_tribunals": "Stonehenge",
    "house_gifts": [
        {**gift, "or_similar": "Or its like."} for gift in PACK_TRADITION["house_gifts"]
    ],
    "required": {
        **PACK_TRADITION["required"],
        "picks": [
            {
                "key": "gift",
                "name": "Gift",
                "options": [{"id": "vf_second_sight"}, {"id": "vf_animal_ken"}],
            }
        ],
        "flaws": [
            {
                "key": "burden",
                "name": "Burden",
                "entry": {"id": "vf_blatant_gift"},
                "size": "major",
            }
        ],
    },
}


def own(path: Path, at: int = 0) -> SagaSource:
    with SagaReader.open(path) as saga:
        return saga.saga_sources()[at]


def written(source: SagaSource, entry_id: str) -> Mapping[str, Any]:
    return json.loads(kept(source, entry_id).entry)


def kept(source: SagaSource, entry_id: str) -> SourceEntry:
    return next(entry for entry in source.entries if entry.id == entry_id)


def save(writer: SingleWriter, draft: Draft, source_id: str = "") -> None:
    done = answer(writer, SaveHouseRule(actor=Desk(), source_id=source_id, draft=draft))
    assert isinstance(done, Applied), done


def counter(path: Path) -> int:
    with SagaReader.open(path) as saga:
        return saga.change_counter


def edit(
    source: SagaSource,
    entry_id: str,
    draft: Draft,
    *,
    confirm_at: int | None = None,
) -> SaveHouseRule:
    return SaveHouseRule(
        actor=Desk(),
        source_id=source.id,
        entry_id=entry_id,
        instead_of=kept(source, entry_id).entry,
        draft=draft,
        confirm_at=confirm_at,
    )


def delete(path: Path, entry_id: str) -> DeleteHouseRule:
    source = own(path)
    return DeleteHouseRule(
        actor=Desk(),
        source_id=source.id,
        entry_id=entry_id,
        instead_of=SeenEntry.of(kept(source, entry_id)),
    )


def test_the_first_house_rule_makes_its_source_with_it_in_one_change(path: Path):
    with writer_on(path) as writer:
        broken = replace(MIST, requisites=("auram",))
        refused = SaveHouseRule(actor=Desk(), source_id="", draft=broken)
        assert_refused_unchanged(writer, path, refused)

        save(writer, NIGHT_LORE)
        source = own(path)
        assert (source.prefix, source.abbreviation, source.title) == (
            "house_rules",
            "HR",
            "House Rules",
        )
        assert source.in_play
        assert [(e.id, e.delivered) for e in source.entries] == [
            ("house_rules:ab_night_lore", None)
        ]
        lore = played(writer, path).get("house_rules:ab_night_lore")
        assert isinstance(lore, Ability)
        assert (lore.citation.printed, lore.verified) == ("House Rules", False)

        again = SaveHouseRule(actor=Desk(), source_id="", draft=NIGHT_LORE)
        assert_refused_unchanged(writer, path, again, match="has a source now")
        for draft in (NIGHT_LORE, MIST, replace(NIGHT_LORE, name="夜")):
            save(writer, draft, source.id)
        catalog = played(writer, path)
    assert [entry.id for entry in own(path).entries][1:] == [
        "house_rules:ab_night_lore_2",
        "house_rules:sp_the_wandering_mist",
        "house_rules:ab_ability",
    ]
    mist = catalog.get("house_rules:sp_the_wandering_mist")
    assert isinstance(mist, Spell)
    assert (mist.duration, mist.citation.page) == ("Until sunrise", 4)
    assert draft_of(mist) == replace(MIST, text=MIST.text.strip())


@pytest.mark.parametrize("name", ["Mist Sight", "Sight of {place}"])
def test_a_supernatural_ability_comes_with_the_virtue_that_gives_it(
    path: Path, name: str
):
    with writer_on(path) as writer:
        save(writer, replace(SIGHT, name=name))
        catalog = played(writer, path)
        wrong = replace(NIGHT_LORE, virtue="minor")
        only = SaveHouseRule(actor=Desk(), source_id=own(path).id, draft=wrong)
        assert_refused_unchanged(writer, path, only, match="Only a Supernatural")
    ability, virtue = (catalog.get(entry.id) for entry in own(path).entries)
    assert isinstance(ability, Ability) and isinstance(virtue, VirtueOrFlaw)
    assert virtue.name == ability.name == name
    assert (virtue.kind, virtue.size, virtue.category) == (
        "virtue",
        "major",
        "supernatural",
    )
    assert virtue.realm == ability.realm == "faerie"
    [given] = virtue.grants.abilities
    assert (given.id, given.chosen) == (ability.id, ability.blank)
    assert [blank.name for blank in virtue.blanks] == [
        ability.blank
    ] * ability.has_blank


def test_an_edit_leaves_what_its_form_does_not_ask_as_the_pack_wrote_it(
    tmp_path: Path, path: Path
):
    theirs = {
        **FEN_LORE,
        "type": "supernatural",
        "takes_specialization": False,
        "may_penetrate": True,
        "opened_by_penetrating": True,
        "house": None,
    }
    with writer_on(path) as writer:
        bring_in(writer, pack(tmp_path, theirs))
        source = own(path)
        lore = played(writer, path).get("practice:fen_lore")
        assert isinstance(lore, Ability)
        draft = draft_of(lore)
        assert isinstance(draft, AbilityDraft)
        assert isinstance(answer(writer, edit(source, lore.id, draft)), Applied)
        assert own(path) == source

        louder = replace(draft, page=None, text="Mist " * 200, summary="Mist.")
        assert isinstance(answer(writer, edit(source, lore.id, louder)), Applied)
        now = kept(own(path), lore.id)
        assert now.delivered == kept(source, lore.id).entry
        expected = {**theirs, "text": louder.text.strip(), "summary": "Mist."}
        del expected["page"], expected["house"]
        paired = edit(own(path), lore.id, replace(louder, virtue="minor"))
        assert_refused_unchanged(writer, path, paired, match="with a new Ability")
        assert json.loads(now.entry) == expected

        stale = edit(source, lore.id, draft)
        assert_refused_unchanged(writer, path, stale, match="Look it over again.")

        short = replace(louder, type="general", realm=None, text="M" * LONG_TEXT)
        assert isinstance(answer(writer, edit(own(path), lore.id, short)), Applied)
        after = written(own(path), lore.id)
        assert after.keys().isdisjoint({"summary", "realm", "may_penetrate"})
        assert after["takes_specialization"] is False

        spell = edit(own(path), lore.id, MIST)
        assert_refused_unchanged(writer, path, spell, match="another kind")


def test_editing_a_live_house_rule_applies_without_rewriting_characters_and_marks_unfit_in_creation(
    path: Path,
):
    with writer_on(path) as writer:
        save(writer, replace(NIGHT_LORE, name="Night Lore: {night}"))
        source = own(path)
        [lore] = source.entries
        vf = VirtueFlawDraft(
            kind="virtue",
            name="Gift of the {craft}",
            size="minor",
            category="supernatural",
            realm="magic",
            repeatable=True,
            different_choice=True,
            blanks=(BlankDraft(name="craft", kind="ability"),),
            modifiers=(
                ModifierDraft(total="characteristic", target="stamina", amount=1),
            ),
        )
        save(writer, vf, source.id)
    source = own(path)
    lore, gift = source.entries
    alys_creating = Character(
        id="alys",
        name="Alys",
        play_state="In Creation",
        abilities=(AbilityXp(id=lore.id, detail="Midsummer", xp=5),),
        virtues_and_flaws=(
            TakenEntry(
                id=gift.id,
                copy_id="g1",
                realm="magic",
                choices=(Chosen(blank="craft", value="ab_awareness"),),
            ),
            TakenEntry(
                id=gift.id,
                copy_id="g2",
                realm="magic",
                choices=(Chosen(blank="craft", value="ab_brawl"),),
            ),
        ),
    )
    gunnar_playing = replace(
        alys_creating,
        id="gunnar",
        name="Gunnar",
        known=False,
        storyguide_id="sg1",
        play_state="In Play",
    )
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(alys_creating)
        tx.put(gunnar_playing)
    with writer_on(path) as writer:
        unconfirmed = edit(own(path), lore.id, NIGHT_LORE)
        refused = assert_refused_unchanged(writer, path, unconfirmed, match="• Alys")
        assert (
            "• A character another storyguide runs" in refused.words
            and "Gunnar" not in refused.words
        )
        prose_only = replace(NIGHT_LORE, name="Night Lore: {night}", text="Revised.")
        assert isinstance(answer(writer, edit(own(path), lore.id, prose_only)), Applied)
        assert isinstance(
            answer(
                writer, edit(own(path), lore.id, NIGHT_LORE, confirm_at=counter(path))
            ),
            Applied,
        )
        edited = VirtueFlawDraft(
            kind="flaw",
            name="Gift of the Fen",
            size="minor",
            category="general",
            repeatable=False,
            modifiers=(
                ModifierDraft(total="characteristic", target="stamina", amount=2),
            ),
        )
        assert_refused_unchanged(
            writer, path, edit(own(path), gift.id, edited), match="• Alys"
        )
        assert isinstance(
            answer(writer, edit(own(path), gift.id, edited, confirm_at=counter(path))),
            Applied,
        )
        catalog = played(writer, path)
    with SagaReader.open(path) as saga:
        alys_stored, gunnar_stored = (
            saga.get(Character, "alys"),
            saga.get(Character, "gunnar"),
        )
        diary = [entry.words for entry in saga.diary()]
    assert alys_stored is not None and gunnar_stored is not None
    alys_after, gunnar_after = alys_stored.record, gunnar_stored.record
    assert (alys_after.abilities, alys_after.virtues_and_flaws) == (
        alys_creating.abilities,
        alys_creating.virtues_and_flaws,
    )
    assert gunnar_after.virtues_and_flaws == gunnar_playing.virtues_and_flaws
    assert {
        "Night Lore was updated in House Rules.",
        "Gift of the Fen was updated in House Rules.",
    } <= set(diary)
    info = SagaInfo(name="Test", date=INFO.date)
    # Updated modifier propagates live on Gunnar (In Play, capped to 1 copy × +2).
    ctx_play = RuleContext(
        saga=info, character=gunnar_after, aura=NO_AURA, catalog=catalog
    )
    assert characteristic_total(ctx_play, "stamina").total == 2
    assert check_virtues_and_flaws_fit(ctx_play) == ()
    # In Creation checks flag unfitting Ability detail, Virtue choices, realm, and copy count ✘.
    ctx_create = RuleContext(
        saga=info, character=alys_after, aura=NO_AURA, catalog=catalog
    )
    vf_checks = check_virtues_and_flaws_fit(ctx_create)
    assert len(vf_checks) == 2 and all(c.mark == "✘" for c in vf_checks)
    assert any("more times" in c.words for c in vf_checks)
    exp_checks = check_experience(ctx_create)
    assert any(c.mark == "✘" and "Night Lore" in c.words for c in exp_checks)

    # A words blank with `starts` fits In Creation even when saved with no choice.
    turb = Character(
        id="turb",
        name="Turb",
        play_state="In Creation",
        virtues_and_flaws=(TakenEntry(id="vf_turb_trained", copy_id="t1"),),
    )
    ctx_turb = RuleContext(saga=info, character=turb, aura=NO_AURA, catalog=catalog)
    assert check_virtues_and_flaws_fit(ctx_turb) == ()


def test_virtue_and_flaw_draft_builds_working_entries_and_maps_repeatable(path: Path):
    with writer_on(path) as writer:
        virtue = VirtueFlawDraft(
            kind="virtue",
            name="Fen-Wise {craft}",
            size="major",
            category="supernatural",
            realm="faerie",
            repeatable=True,
            different_choice=True,
            page=9,
            text="Raised by the fen elders.",
            blanks=(
                BlankDraft(
                    name="craft",
                    kind="ability",
                    types=("general", "supernatural"),
                    no_languages=True,
                    several=False,
                ),
                BlankDraft(name="season", kind="list", options=("Spring", "Winter")),
                BlankDraft(name="motto", kind="words"),
            ),
            modifiers=(
                ModifierDraft(total="ability", chosen="craft", amount=2),
                ModifierDraft(total="soak", amount=1),
            ),
            granted_abilities=(
                GivenAbilityDraft(id="ab_awareness"),
                GivenAbilityDraft(id="ab_area_lore", chosen="motto"),
            ),
            granted_entries=("vf_second_sight",),
            granted_reputations=(
                GivenReputationDraft(
                    type="table_reputation_local",
                    bad=False,
                    score=2,
                    content="Friend of the Fen",
                ),
            ),
            creation_xp=CreationXpDraft(xp=50, ability_types=("general", "arcane")),
            opens=("abtype_martial", "abtype_academic"),
            hermetic_magic="trained",
            no_untrained_use=False,
            bars_positive_reputation=False,
            allowed_types=("magus", "companion", "Mythic Companion"),
        )
        save(writer, virtue)
        source_id = own(path).id
        plain_repeat = VirtueFlawDraft(
            kind="flaw",
            name="Unlucky",
            size="minor",
            category="general",
            repeatable=True,
            different_choice=True,
            hermetic_magic="barred",
            no_untrained_use=True,
            bars_positive_reputation=True,
            allowed_types=("grog",),
        )
        save(writer, plain_repeat, source_id)
        catalog = played(writer, path)
    source = own(path)
    raw_v = written(source, "house_rules:vf_fen_wise")
    raw_f = written(source, "house_rules:vf_unlucky")
    assert "repeatable" not in raw_v and "repeatable" not in raw_f
    assert (raw_v.get("most_copies"), raw_v.get("most_alike")) == (None, 1)
    assert (raw_f.get("most_copies"), raw_f.get("most_alike")) == (None, None)
    entry_v = catalog.get("house_rules:vf_fen_wise")
    entry_f = catalog.get("house_rules:vf_unlucky")
    assert isinstance(entry_v, VirtueOrFlaw) and isinstance(entry_f, VirtueOrFlaw)
    assert (entry_v.most_copies, entry_v.most_alike) == (None, 1)
    assert (entry_f.most_copies, entry_f.most_alike) == (None, None)
    assert draft_of(entry_v) == replace(
        virtue,
        blanks=tuple(replace(b, was_name=b.name) for b in virtue.blanks),
    )
    assert draft_of(entry_f) == replace(plain_repeat, different_choice=False)


def test_list_option_ids_deduplicate_never_reuse_removed_and_blank_rename_keeps_extras(
    tmp_path: Path, path: Path
):
    pack_virtue: dict[str, Any] = {
        **MARSH_BORN,
        "id": "practice:tides",
        "name": "Tides of {pass}",
        "blanks": [
            {
                "name": "pass",
                "kind": "words",
                "starts": "High Pass",
                "tells_apart": False,
            },
            {
                "name": "colour",
                "kind": "list",
                "options": [
                    {"id": "c", "name": "C"},
                    {"id": "red", "name": "Crimson"},
                ],
            },
            {
                "name": "side",
                "kind": "list",
                "options": [
                    {"id": "north", "name": "Border"},
                    {"id": "south", "name": "Border"},
                ],
            },
        ],
    }
    holder_c = Character(
        id="alys",
        name="Alys",
        play_state="In Creation",
        virtues_and_flaws=(
            TakenEntry(
                id="practice:tides",
                copy_id="t1",
                choices=(
                    Chosen(blank="pass", value="High Pass"),
                    Chosen(blank="colour", value="c"),
                    Chosen(blank="side", value="north"),
                ),
            ),
        ),
    )
    with SagaStore.open(path) as saga, saga.write() as tx:
        tx.put(holder_c)
    info = SagaInfo(name="Test", date=INFO.date)
    with writer_on(path) as writer:
        bring_in(writer, pack(tmp_path, pack_virtue))
        entry = played(writer, path).get("practice:tides")
        assert isinstance(entry, VirtueOrFlaw)
        draft = draft_of(entry)
        assert isinstance(draft, VirtueFlawDraft)
        # Save 1: rename pass -> place, remove "C" (held by Alys), keep duplicate "Border" ids.
        save1 = replace(
            draft,
            name="Tides of {place}",
            blanks=(
                replace(draft.blanks[0], name="place"),
                replace(draft.blanks[1], options=("Red", "Crimson")),
                draft.blanks[2],
            ),
        )
        assert isinstance(
            answer(writer, edit(own(path), entry.id, save1, confirm_at=counter(path))),
            Applied,
        )
        raw1 = written(own(path), entry.id)
        assert raw1["blanks"][0]["starts"] == "High Pass"
        assert raw1["blanks"][0]["tells_apart"] is False
        opts1 = {opt["name"]: opt["id"] for opt in raw1["blanks"][1]["options"]}
        assert opts1["Crimson"] == "red" and opts1["Red"] != "red"
        assert [opt["id"] for opt in raw1["blanks"][2]["options"]] == ["north", "south"]
        cat1 = played(writer, path)
        checks1 = check_virtues_and_flaws_fit(
            RuleContext(saga=info, character=holder_c, aura=NO_AURA, catalog=cat1)
        )
        assert any(c.mark == "✘" for c in checks1)

        # Save 2: adding "C++" in a later save still cannot reuse held removed id "c".
        entry2 = cat1.get("practice:tides")
        assert isinstance(entry2, VirtueOrFlaw)
        draft2 = draft_of(entry2)
        assert isinstance(draft2, VirtueFlawDraft)
        save2 = replace(
            draft2,
            blanks=(
                draft2.blanks[0],
                replace(draft2.blanks[1], options=("Red", "Crimson", "C++")),
                draft2.blanks[2],
            ),
        )
        assert isinstance(
            answer(writer, edit(own(path), entry.id, save2, confirm_at=counter(path))),
            Applied,
        )
        raw2 = written(own(path), entry.id)
        opts2 = {opt["name"]: opt["id"] for opt in raw2["blanks"][1]["options"]}
        assert opts2["C++"] != "c"
        cat2 = played(writer, path)
        checks2 = check_virtues_and_flaws_fit(
            RuleContext(saga=info, character=holder_c, aura=NO_AURA, catalog=cat2)
        )
        assert any(c.mark == "✘" for c in checks2)

        colliding = VirtueFlawDraft(
            kind="virtue",
            name="Signs",
            size="minor",
            category="general",
            blanks=(BlankDraft(name="sign", kind="list", options=("C", "C++")),),
        )
        save(writer, colliding, own(path).id)
        new_opts = written(own(path), "practice:vf_signs")["blanks"][0]["options"]
        assert len({opt["id"] for opt in new_opts}) == 2

        bad_opens = VirtueFlawDraft(
            kind="virtue",
            name="Bad Open",
            size="minor",
            category="general",
            opens=cast("tuple[Any, ...]", ("abtype_nope",)),
        )
        assert_refused_unchanged(
            writer,
            path,
            SaveHouseRule(actor=Desk(), source_id=own(path).id, draft=bad_opens),
            match="abtype_nope",
        )


def test_editing_pack_virtue_preserves_unexposed_fields_and_drops_cleared_sections(
    tmp_path: Path, path: Path
):
    with writer_on(path) as writer:
        bring_in(writer, pack(tmp_path, FULL_VIRTUE))
        source = own(path)
        entry = played(writer, path).get("practice:warden")
        assert isinstance(entry, VirtueOrFlaw)
        draft = draft_of(entry)
        assert isinstance(draft, VirtueFlawDraft)
        assert isinstance(answer(writer, edit(source, entry.id, draft)), Applied)
        assert own(path) == source

        # Edit flat modifier, untick `several` on count=2 blank, attempt simple xp, keep pack fields.
        changed = replace(
            draft,
            text="M" * 800,
            summary="Warden summary.",
            blanks=(
                draft.blanks[0],
                draft.blanks[1],
                replace(draft.blanks[2], several=False),
            ),
            modifiers=(),
            granted_abilities=(),
            creation_xp=CreationXpDraft(xp=10, ability_types=("general",)),
            opens=(),
            allowed_types=(),
        )
        assert isinstance(answer(writer, edit(own(path), entry.id, changed)), Applied)
        raw = written(own(path), entry.id)
        assert raw["choices_differ"] is True
        assert raw["choice_groups"] == [["pass"], ["foe"]]
        assert raw["handler"] == "lowest_art_again"
        assert raw["creation"] == {"halves_xp": True}
        assert raw["advise_if_known"] == [
            {"ability": "ab_awareness", "words": "Check with your troupe."}
        ]
        assert raw["trait_limit"] == {"most": 4}
        assert raw["must_spend"] == {"xp": 15, "abilities": [{"id": "ab_awareness"}]}
        assert raw["not_applied"] == [
            {"effect": "The elders watch your oath.", "at_table": "story"}
        ]
        assert raw["grants"] == {"traits": [{"name": "Protective", "score": 2}]}
        assert any(f.get("name") == "removes_confidence" for f in raw["facts"])
        assert any(f.get("name") == "trained_in" for f in raw["facts"])
        assert any(f.get("name") == "barred_from" for f in raw["facts"])
        assert len(raw["modifiers"]) == 2
        assert raw["creation_xp"] == FULL_VIRTUE["creation_xp"]
        assert "count" not in raw["blanks"][2]
        assert (
            len(raw["requires"]) == 1
            and raw["requires"][0]["words"] == "Must be at least 25."
        )
        assert raw["blanks"][0]["starts"] == "High Pass"

        # Shortening description <= 750 clears summary and leaving Supernatural clears realm.
        short = replace(
            changed,
            category="general",
            realm=None,
            text="Short.",
        )
        assert isinstance(answer(writer, edit(own(path), entry.id, short)), Applied)
        after_short = written(own(path), entry.id)
        assert "summary" not in after_short and "realm" not in after_short
        assert after_short["choices_differ"] is True


def test_a_house_rule_in_use_is_not_deleted_and_names_only_who_may_be_known(
    tmp_path: Path, path: Path
):
    marsh = TakenEntry(id="practice:marsh_born", copy_id="m")
    holding(path, marsh)
    with SagaStore.open(path) as saga, saga.write() as tx:
        hob = Character(id="hob", name="Hob", virtues_and_flaws=(marsh,))
        tx.put(replace(hob, storyguide_id="ana"))
    with writer_on(path) as writer:
        source_id = bring_in(writer, pack(tmp_path, MARSH_BORN, FEN_LORE))
        held = delete(path, marsh.id)
        assert_refused_unchanged(
            writer,
            path,
            held,
            match="Marsh-Born can't be deleted while a character has it.\n\n• Alys\n"
            "• A character another storyguide runs\n\nTake it off them first.",
        )
        writer.admit("ana", "storyguide")
        by_ana = replace(held, actor=Seat("ana"))
        assert_refused_unchanged(writer, path, by_ana, match="• Alys\n• Hob\n")

        save(writer, SIGHT, source_id)
        sight = delete(path, "practice:ab_mist_sight")
        off = SwitchSource(actor=Desk(), source_id=source_id, in_play=False)
        assert isinstance(answer(writer, off), Applied)
        assert_refused_unchanged(
            writer,
            path,
            sight,
            match="The Ability Mist Sight can't be deleted while another entry uses "
            "it.\n\n• Virtue: Mist Sight\n\nDelete or change that one first.",
        )
        for command in (delete(path, "practice:vf_mist_sight"), sight):
            assert isinstance(answer(writer, command), Applied)
        assert_refused_unchanged(writer, path, sight, match="no longer has")
        gone = ("practice:vf_mist_sight", "practice:ab_mist_sight")
        assert own(path).deleted_ids == gone

        assert isinstance(answer(writer, delete(path, "practice:fen_lore")), Applied)
        assert own(path).deleted_ids == (*gone, "practice:fen_lore")


def test_a_house_rule_this_version_cannot_read_is_deleted_but_not_edited(
    tmp_path: Path, path: Path
):
    others: list[dict[str, Any]] = [
        {**FEN_LORE, "id": f"practice:lore_{n}", "name": f"Lore {n}"} for n in "ab"
    ]
    with writer_on(path) as writer:
        bring_in(writer, pack(tmp_path, MARSH_BORN, *others))
    for other in others:
        uses = {"grants": {"abilities": [{"id": "practice:marsh_born"}]}}
        damage(path, other["id"], {**other, "tidal": 3, **uses})
    with writer_on(path) as writer:
        source = own(path)
        torn = edit(source, "practice:lore_a", NIGHT_LORE)
        refused = assert_refused_unchanged(writer, path, torn, match="Lore a can't be")
        assert "tidal" not in refused.words
        save(writer, NIGHT_LORE, source.id)
        used = delete(path, "practice:marsh_born")
        assert_refused_unchanged(writer, path, used, match="• Ability: Lore a\n")
        for other in others:
            assert "practice:marsh_born" not in played(writer, path)
            gone = delete(path, other["id"])
            assert isinstance(answer(writer, gone), Applied)
        assert "practice:marsh_born" in played(writer, path)
        assert "practice:ab_night_lore" in played(writer, path)


def test_a_source_disabled_while_it_cannot_be_read_is_not_put_in_play(
    tmp_path: Path, path: Path
):
    with writer_on(path) as writer:
        source_id = bring_in(writer, pack(tmp_path, FEN_LORE))
        off = SwitchSource(actor=Desk(), source_id=source_id, in_play=False)
        assert isinstance(answer(writer, off), Applied)
    damage(path, "practice:fen_lore", {**FEN_LORE, "tidal": 3})
    with writer_on(path) as writer:
        assert_refused_unchanged(writer, path, replace(off, in_play=True))


@pytest.mark.parametrize("changing", [False, True])
def test_a_pack_update_keeps_house_rules_written_or_changed_here(
    tmp_path: Path, path: Path, changing: bool
):
    with writer_on(path) as writer:
        source_id = bring_in(writer, pack(tmp_path, FEN_LORE))
        if changing:
            ours = edit(own(path), "practice:fen_lore", NIGHT_LORE)
            assert isinstance(answer(writer, ours), Applied)
        else:
            save(writer, NIGHT_LORE, source_id)
        source = own(path)
        folder = pack(tmp_path / "newer", FEN_LORE, MARSH_BORN)
        with SagaReader.open(path) as saga:
            catalog = writer.catalog_for(saga)
            act = port.bring_in(folder, saga, DESKTOP, lambda: catalog)
        assert isinstance(act, Act)
        replacing = ReplaceSource(
            actor=Desk(),
            source_id=source_id,
            instead_of=SourceSnapshot.of(source),
            entries=source_entries(read_pack(folder)),
        )
        assert isinstance(answer(writer, replacing), Applied)
        after = own(path)
        assert "practice:marsh_born" in {e.id for e in after.entries}
        if changing:
            assert "Night Lore" in kept(after, "practice:fen_lore").entry
        else:
            assert kept(after, "practice:ab_night_lore").delivered is None


def test_a_house_rule_deleted_and_written_again_is_deleted_no_longer(
    tmp_path: Path, path: Path
):
    theirs: dict[str, Any] = {**FEN_LORE, "id": "practice:ab_night_lore"}
    with writer_on(path) as writer:
        source_id = bring_in(writer, pack(tmp_path, theirs, MARSH_BORN))
        gone = delete(path, theirs["id"])
        assert isinstance(answer(writer, gone), Applied)
        assert own(path).deleted_ids == (theirs["id"],)
        save(writer, NIGHT_LORE, source_id)
        assert_refused_unchanged(writer, path, gone, match="Look it over again.")
    assert own(path).deleted_ids == ()
    assert kept(own(path), theirs["id"]).delivered is None


TABLES = {
    VirtueFlawDraft: VIRTUE_FIELDS,
    AbilityDraft: ABILITY_FIELDS,
    SpellDraft: SPELL_FIELDS,
    WeaponDraft: WEAPON_FIELDS,
    ArmorDraft: ARMOR_FIELDS,
    TraditionDraft: TRADITION_FIELDS,
}
#: Fields no one Virtue can say beside those `FULL_VIRTUE` says.
NOT_BESIDE_THE_REST = {"or_categories", "tainted", "realm_blank", "same_as"}


def test_every_kind_of_draft_has_a_table():
    assert set(TABLES) == set(get_args(Draft))


@pytest.mark.parametrize("draft", TABLES)
def test_every_entry_field_is_asked_by_its_form_or_left_alone(draft: type[Draft]):
    for model, sides in TABLES[draft].items():
        assert is_dataclass(model)
        every = {each.name for each in fields(model)}
        for name in sorted(every | sides.asked | sides.left):
            where = f"{draft.__name__}: {model.__name__}.{name}"
            assert name in every, f"{where} is in the table and not on the model"
            assert (name in sides.asked) != (name in sides.left), (
                f"{where} must be on one side of its table: asked (the form's "
                "draft carries it) or left alone (the form keeps what is stored)"
            )


@pytest.mark.parametrize(
    "stored", [FULL_VIRTUE, FULL_ABILITY, FULL_SPELL, FULL_TRADITION]
)
def test_a_save_of_one_asked_field_keeps_every_other_stored_key(
    tmp_path: Path, path: Path, stored: dict[str, Any]
):
    with writer_on(path) as writer:
        bring_in(writer, pack(tmp_path, stored))
        source = own(path)
        entry = played(writer, path).get(stored["id"])
        assert isinstance(entry, VirtueOrFlaw | Ability | Spell | MagicalTradition)
        draft = replace(draft_of(entry), page=9)
        left = TABLES[type(draft)][type(entry)].left - {"id"}
        assert left - NOT_BESIDE_THE_REST <= stored.keys(), "fill the fixture"
        before = written(source, entry.id)
        assert isinstance(answer(writer, edit(source, entry.id, draft)), Applied)
        assert written(own(path), entry.id) == {**before, "page": 9}
