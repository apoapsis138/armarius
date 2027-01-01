"""Which catalog entries a character holds, by every field that may name one."""

from __future__ import annotations

from test_field_classification import PREFIX, source_entry, target_source

from armarius import records
from armarius.catalog import FIELD_ROLES, held_by, load_definitive_edition
from armarius.records import (
    AbilityXp,
    Activity,
    ArtXp,
    Character,
    Chosen,
    CreationSpend,
    GearItem,
    Grant,
    Kept,
    LabSeasons,
    PersonalityTrait,
    PlanSubject,
    Reputation,
    Secret,
    SourceEntry,
    TakenEntry,
)


def _ability_entry(entry_id: str) -> SourceEntry:
    return source_entry(
        entry_id, kind="ability", type="general", needs_experience=False
    )


def test_character_entry_id_fields_are_extracted_and_plain_fields_ignored() -> None:
    """Every Character entry_id field is extracted by held_by, and plain text
    fields holding a source entry id are never treated as holding it."""
    catalog = load_definitive_edition()
    probe_ids: dict[tuple[type[Kept], str, str], str] = {
        (Character, "house", "house"): f"{PREFIX}:house_x",
        (Character, "parens_house", "parens_house"): f"{PREFIX}:house_of_parens",
        (Character, "mythic_kind", "mythic_kind"): f"{PREFIX}:kind_x",
        (Character, "tradition_id", "tradition_id"): f"{PREFIX}:tradition_x",
        (TakenEntry, "id", "vf"): f"{PREFIX}:vf_x",
        (Grant, "by", "vf"): f"{PREFIX}:house_grant_vf",
        (Chosen, "value", "ability"): f"{PREFIX}:ab_chosen",
        (TakenEntry, "id", "spell"): f"{PREFIX}:spell_x",
        (Grant, "by", "spell"): f"{PREFIX}:house_grant_spell",
        (AbilityXp, "id", "ability"): f"{PREFIX}:ab_x",
        (Grant, "by", "ability"): f"{PREFIX}:house_grant_ab",
        (GearItem, "entry", "gear"): f"{PREFIX}:weapon_x",
        (Reputation, "type", "type"): f"{PREFIX}:table_rep",
        (Reputation, "replaces_type", "replaces_type"): f"{PREFIX}:table_rep_old",
        (CreationSpend, "budget", "spend"): f"{PREFIX}:stage_spend",
        (CreationSpend, "target", "spend"): f"{PREFIX}:ab_spend",
        (LabSeasons, "budget", "lab"): f"{PREFIX}:stage_lab",
        (PlanSubject, "ability_id", "default"): f"{PREFIX}:ab_default",
        (records.VisLot, "taint", "taint"): f"{PREFIX}:taint_x",
        (records.TaintedVisUsed, "taint", "taint"): f"{PREFIX}:taint_used",
    }
    plain_id = f"{PREFIX}:vf_plain_only"

    source = target_source(
        [
            source_entry(probe_ids[(Character, "house", "house")], kind="house"),
            source_entry(
                probe_ids[(Character, "parens_house", "parens_house")], kind="house"
            ),
            source_entry(
                probe_ids[(Character, "mythic_kind", "mythic_kind")],
                kind="mythic_companion_kind",
                type_virtue="vf_tough",
                free={"entries": [{"id": "vf_tough"}]},
            ),
            source_entry(
                probe_ids[(Character, "tradition_id", "tradition_id")],
                kind="magical_tradition",
            ),
            source_entry(
                probe_ids[(TakenEntry, "id", "vf")],
                kind="virtue",
                size="minor",
                category="general",
            ),
            source_entry(probe_ids[(Grant, "by", "vf")], kind="house"),
            _ability_entry(probe_ids[(Chosen, "value", "ability")]),
            source_entry(
                probe_ids[(TakenEntry, "id", "spell")],
                kind="spell",
                technique="creo",
                form="ignem",
                level=5,
            ),
            source_entry(probe_ids[(Grant, "by", "spell")], kind="house"),
            _ability_entry(probe_ids[(AbilityXp, "id", "ability")]),
            source_entry(probe_ids[(Grant, "by", "ability")], kind="house"),
            source_entry(
                probe_ids[(GearItem, "entry", "gear")],
                kind="armor",
                partial={"protection": 1, "load": 2},
                cost="inexpensive",
            ),
            *(
                source_entry(
                    probe_ids[(Reputation, name, name)],
                    kind="table",
                    measures="reputation_type",
                    columns={"distance": "text"},
                    rows=[],
                )
                for name in ("type", "replaces_type")
            ),
            source_entry(
                probe_ids[(CreationSpend, "budget", "spend")],
                kind="creation_stage",
                xp=45,
            ),
            _ability_entry(probe_ids[(CreationSpend, "target", "spend")]),
            _ability_entry(probe_ids[(PlanSubject, "ability_id", "default")]),
            source_entry(
                probe_ids[(LabSeasons, "budget", "lab")], kind="creation_stage", xp=30
            ),
            source_entry(probe_ids[(records.VisLot, "taint", "taint")], kind="taint"),
            source_entry(
                probe_ids[(records.TaintedVisUsed, "taint", "taint")], kind="taint"
            ),
            source_entry(plain_id, kind="virtue", size="minor", category="general"),
        ]
    )

    learns = PlanSubject(ability_id=f"{PREFIX}:ab_default", detail=plain_id)
    hidden = Chosen(blank="secret", value=plain_id)
    taint = probe_ids[(records.VisLot, "taint", "taint")]
    lot = records.VisLot(id="lot-1", art="ignem", pawns=1, words=plain_id, taint=taint)
    character = Character(
        id="ch-1",
        name=plain_id,
        concept=plain_id,
        house=probe_ids[(Character, "house", "house")],
        parens_name=plain_id,
        parens_house=probe_ids[(Character, "parens_house", "parens_house")],
        mythic_kind=probe_ids[(Character, "mythic_kind", "mythic_kind")],
        tradition_id=probe_ids[(Character, "tradition_id", "tradition_id")],
        arts=(ArtXp(art="creo", xp=5),),
        default_plan=Activity(name="exposure", subjects=(learns,)),
        abilities=(
            AbilityXp(
                id=probe_ids[(AbilityXp, "id", "ability")],
                detail=plain_id,
                xp=5,
                specialty=plain_id,
                granted_xp=5,
                grants=(
                    Grant(
                        by=probe_ids[(Grant, "by", "ability")],
                        by_house=True,
                        gained=plain_id,
                        reason=plain_id,
                        book=plain_id,
                        page=1,
                    ),
                ),
            ),
        ),
        virtues_and_flaws=(
            TakenEntry(
                id=probe_ids[(TakenEntry, "id", "vf")],
                detail=plain_id,
                grant=Grant(
                    by=probe_ids[(Grant, "by", "vf")],
                    by_house=True,
                    reason=plain_id,
                    book=plain_id,
                    page=1,
                ),
            ),
            TakenEntry(
                id="vf_puissant_ability",
                choices=(
                    Chosen(
                        blank="ability",
                        value=probe_ids[(Chosen, "value", "ability")],
                        detail=plain_id,
                    ),
                ),
            ),
            TakenEntry(id="vf_dark_secret", choices=(hidden,)),
        ),
        spells=(
            TakenEntry(
                id=probe_ids[(TakenEntry, "id", "spell")],
                detail=plain_id,
                grant=Grant(
                    by=probe_ids[(Grant, "by", "spell")],
                    by_house=True,
                    reason=plain_id,
                    book=plain_id,
                    page=1,
                ),
            ),
        ),
        gear=(
            GearItem(entry=probe_ids[(GearItem, "entry", "gear")]),
            GearItem(name=plain_id, description=plain_id),
        ),
        raw_vis=(lot,),
        tainted_vis_used=(
            records.TaintedVisUsed(
                taint=probe_ids[(records.TaintedVisUsed, "taint", "taint")], pawns=1
            ),
        ),
        reputations=(
            Reputation(
                content=plain_id,
                type=probe_ids[(Reputation, "type", "type")],
                bad=False,
                xp=5,
                reach=plain_id,
                replaces=plain_id,
                replaces_type=probe_ids[(Reputation, "replaces_type", "replaces_type")],
            ),
        ),
        creation_ledger=(
            CreationSpend(
                budget=probe_ids[(CreationSpend, "budget", "spend")],
                buys="abilities",
                target=probe_ids[(CreationSpend, "target", "spend")],
                detail=plain_id,
                amount=5,
                note=plain_id,
            ),
            LabSeasons(
                budget=probe_ids[(LabSeasons, "budget", "lab")], age=25, seasons=1
            ),
        ),
        personality_traits=(PersonalityTrait(name=plain_id, score=1),),
        secrets=(Secret(id="s-1", title=plain_id, text=plain_id),),
        private_notes=plain_id,
        player_name=plain_id,
        birth_name=plain_id,
        race_nationality=plain_id,
        place_of_origin=plain_id,
        religion=plain_id,
        title_profession=plain_id,
        hair=plain_id,
        eyes=plain_id,
        appearance=plain_id,
        biography=plain_id,
    )

    found = {entry.id for entry in held_by(character, source, catalog)}
    assert found == set(probe_ids.values())
    assert plain_id not in found

    covered_record_fields = {(cls, field) for cls, field, _ in probe_ids}
    declared_record_fields = {  # No character holds the two left out.
        (cls, name)
        for cls, roles in FIELD_ROLES.items()
        if issubclass(cls, Kept) and cls not in (records.SagaInfo, records.DayRating)
        for name, role in roles.items()
        if role == "entry_id"
    }
    assert covered_record_fields == declared_record_fields
