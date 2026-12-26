"""Exhaustive field classification guard for catalog entry-id references vs plain data."""

from __future__ import annotations

import json
from dataclasses import fields, is_dataclass
from pathlib import Path
from typing import Any

import pytest
from conftest import assert_refused_unchanged, write_content_pack

from armarius import records
from armarius.catalog import (
    FIELD_ROLES,
    CatalogError,
    FieldRole,
    catalog_ids,
    held_by,
    load_definitive_edition,
    load_pack,
    models,
    used_by,
)
from armarius.catalog.models import Authored
from armarius.commands import Create, Desk, SingleWriter
from armarius.records import (
    AbilityXp,
    ArtXp,
    Character,
    Chosen,
    CreationSpend,
    Grant,
    Kept,
    LabSeasons,
    PersonalityTrait,
    Reputation,
    SagaSource,
    Secret,
    SourceEntry,
    TakenEntry,
    closed_words,
)

PREFIX = "probe"


def _source_entry(entry_id: str, kind: str = "virtue", **extra: Any) -> SourceEntry:
    base: dict[str, Any] = {
        "id": entry_id,
        "kind": kind,
        "name": f"Probe {entry_id}",
        "book": "House Rules",
        "page": 1,
        "verified": False,
        **extra,
    }
    raw = json.dumps(base)
    return SourceEntry(id=entry_id, entry=raw, delivered=raw)


def _target_source(entries: list[SourceEntry]) -> SagaSource:
    return SagaSource(
        id="src-target",
        prefix=PREFIX,
        title="Probe Pack",
        abbreviation="PRB",
        in_play=True,
        entries=tuple(entries),
    )


def _pack_source(prefix: str, entries: list[dict[str, Any]]) -> SagaSource:
    kept = tuple(
        SourceEntry(id=item["id"], entry=text, delivered=text)
        for item in entries
        for text in (json.dumps(item),)
    )
    return SagaSource(
        id=f"src-{prefix}",
        prefix=prefix,
        title=f"Pack {prefix}",
        abbreviation=prefix.upper()[:4],
        in_play=True,
        entries=kept,
    )


def test_every_record_and_entry_field_is_classified() -> None:
    """Every Kept dataclass in armarius.records and Authored dataclass in
    armarius.catalog.models has every init field classified in FIELD_ROLES."""
    valid_roles = set(closed_words(FieldRole))
    discovered: set[type[Kept | Authored]] = set()
    for module, base in ((records, Kept), (models, Authored)):
        for value in vars(module).values():
            if (
                isinstance(value, type)
                and issubclass(value, base)
                and is_dataclass(value)
            ):
                discovered.add(value)

    missing_classes = sorted(cls.__name__ for cls in discovered - FIELD_ROLES.keys())
    stale_classes = sorted(cls.__name__ for cls in FIELD_ROLES.keys() - discovered)
    problems: list[str] = []
    if missing_classes:
        problems.append(
            "Unclassified dataclasses (add to FIELD_ROLES in "
            f"armarius/catalog/sources.py): {', '.join(missing_classes)}"
        )
    if stale_classes:
        problems.append(
            "Stale dataclasses in FIELD_ROLES (remove from "
            f"armarius/catalog/sources.py): {', '.join(stale_classes)}"
        )

    for cls in sorted(discovered & FIELD_ROLES.keys(), key=lambda c: c.__name__):
        declared = FIELD_ROLES[cls]
        assert is_dataclass(cls)
        actual = {f.name for f in fields(cls) if f.init}
        for name in sorted(actual - declared.keys()):
            problems.append(
                f"{cls.__name__}.{name}: unclassified field "
                "(classify in FIELD_ROLES in armarius/catalog/sources.py)"
            )
        for name in sorted(declared.keys() - actual):
            problems.append(
                f"{cls.__name__}.{name}: stale field in FIELD_ROLES "
                "(remove from armarius/catalog/sources.py)"
            )
        for name, role in sorted(declared.items()):
            if role not in valid_roles:
                problems.append(
                    f"{cls.__name__}.{name}: invalid role {role!r} in FIELD_ROLES"
                )

    assert not problems, "\n".join(problems)


def test_character_entry_id_fields_are_extracted_and_plain_fields_ignored() -> None:
    """Every Character entry_id field is extracted by held_by, and plain text
    fields holding a source entry id are never treated as holding it."""
    catalog = load_definitive_edition()
    probe_ids = {
        "house": f"{PREFIX}:house_x",
        "mythic_kind": f"{PREFIX}:kind_x",
        "vf": f"{PREFIX}:vf_x",
        "vf_grant_by": f"{PREFIX}:house_grant_vf",
        "chosen_ability": f"{PREFIX}:ab_chosen",
        "spell": f"{PREFIX}:spell_x",
        "spell_grant_by": f"{PREFIX}:house_grant_spell",
        "ability": f"{PREFIX}:ab_x",
        "ability_grant_by": f"{PREFIX}:house_grant_ab",
        "rep_type": f"{PREFIX}:table_rep",
        "rep_replaces_type": f"{PREFIX}:table_rep_old",
        "spend_budget": f"{PREFIX}:stage_spend",
        "spend_target": f"{PREFIX}:ab_spend",
        "lab_budget": f"{PREFIX}:stage_lab",
    }
    plain_id = f"{PREFIX}:vf_plain_only"

    source = _target_source(
        [
            _source_entry(probe_ids["house"], kind="house"),
            _source_entry(
                probe_ids["mythic_kind"],
                kind="mythic_companion_kind",
                type_virtue="vf_tough",
                free={"entries": [{"id": "vf_tough"}]},
            ),
            _source_entry(
                probe_ids["vf"], kind="virtue", size="minor", category="general"
            ),
            _source_entry(probe_ids["vf_grant_by"], kind="house"),
            _source_entry(
                probe_ids["chosen_ability"],
                kind="ability",
                type="general",
                needs_experience=False,
            ),
            _source_entry(
                probe_ids["spell"],
                kind="spell",
                technique="creo",
                form="ignem",
                level=5,
            ),
            _source_entry(probe_ids["spell_grant_by"], kind="house"),
            _source_entry(
                probe_ids["ability"],
                kind="ability",
                type="general",
                needs_experience=False,
            ),
            _source_entry(probe_ids["ability_grant_by"], kind="house"),
            _source_entry(
                probe_ids["rep_type"],
                kind="table",
                measures="reputation_type",
                columns={"distance": "text"},
                rows=[],
            ),
            _source_entry(
                probe_ids["rep_replaces_type"],
                kind="table",
                measures="reputation_type",
                columns={"distance": "text"},
                rows=[],
            ),
            _source_entry(probe_ids["spend_budget"], kind="creation_stage", xp=45),
            _source_entry(
                probe_ids["spend_target"],
                kind="ability",
                type="general",
                needs_experience=False,
            ),
            _source_entry(probe_ids["lab_budget"], kind="creation_stage", xp=30),
            _source_entry(plain_id, kind="virtue", size="minor", category="general"),
        ]
    )

    character = Character(
        id="ch-1",
        name=plain_id,
        concept=plain_id,
        house=probe_ids["house"],
        mythic_kind=probe_ids["mythic_kind"],
        arts=(ArtXp(art="creo", xp=5),),
        abilities=(
            AbilityXp(
                id=probe_ids["ability"],
                detail=plain_id,
                xp=5,
                specialty=plain_id,
                granted_xp=5,
                grants=(
                    Grant(
                        by=probe_ids["ability_grant_by"],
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
                id=probe_ids["vf"],
                detail=plain_id,
                grant=Grant(
                    by=probe_ids["vf_grant_by"],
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
                        value=probe_ids["chosen_ability"],
                        detail=plain_id,
                    ),
                ),
            ),
            TakenEntry(
                id="vf_dark_secret",
                choices=(Chosen(blank="secret", value=plain_id),),
            ),
        ),
        spells=(
            TakenEntry(
                id=probe_ids["spell"],
                detail=plain_id,
                grant=Grant(
                    by=probe_ids["spell_grant_by"],
                    by_house=True,
                    reason=plain_id,
                    book=plain_id,
                    page=1,
                ),
            ),
        ),
        reputations=(
            Reputation(
                content=plain_id,
                type=probe_ids["rep_type"],
                bad=False,
                xp=5,
                reach=plain_id,
                replaces=plain_id,
                replaces_type=probe_ids["rep_replaces_type"],
            ),
        ),
        creation_ledger=(
            CreationSpend(
                budget=probe_ids["spend_budget"],
                buys="abilities",
                target=probe_ids["spend_target"],
                detail=plain_id,
                amount=5,
                note=plain_id,
            ),
            LabSeasons(budget=probe_ids["lab_budget"], age=25, seasons=1),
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

    covered_record_fields = {
        (Character, "house"),
        (Character, "mythic_kind"),
        (TakenEntry, "id"),
        (Grant, "by"),
        (Chosen, "value"),
        (AbilityXp, "id"),
        (Reputation, "type"),
        (Reputation, "replaces_type"),
        (CreationSpend, "budget"),
        (CreationSpend, "target"),
        (LabSeasons, "budget"),
    }
    declared_record_fields = {
        (cls, name)
        for cls, roles in FIELD_ROLES.items()
        if issubclass(cls, Kept)
        for name, role in roles.items()
        if role == "entry_id"
    }
    assert covered_record_fields == declared_record_fields


def test_catalog_entry_id_fields_are_extracted_and_plain_fields_ignored() -> None:
    """Every CatalogEntry entry_id field is extracted by used_by, and plain text
    fields naming a source's entry id do not create a dependency."""
    catalog = load_definitive_edition()
    head: dict[str, Any] = {"book": "House Rules", "page": 1, "verified": False}
    target_id = f"{PREFIX}:ab_target"
    stage_id = f"{PREFIX}:stage_target"
    vf_id = f"{PREFIX}:vf_target"
    house_id = f"{PREFIX}:house_target"
    group_id = f"{PREFIX}:group_target"
    rep_table_id = f"{PREFIX}:table_rep_target"
    target = _target_source(
        [
            _source_entry(
                target_id, kind="ability", type="general", needs_experience=False
            ),
            _source_entry(stage_id, kind="creation_stage", xp=45),
            _source_entry(vf_id, kind="virtue", size="minor", category="social_status"),
            _source_entry(house_id, kind="house"),
            _source_entry(group_id, kind="ability_group", abilities=["ab_awareness"]),
            _source_entry(
                rep_table_id,
                kind="table",
                measures="reputation_type",
                columns={"distance": "text"},
                rows=[],
            ),
        ]
    )

    # Each case exercises one entry_id reference site on a CatalogEntry model.
    cases: dict[str, dict[str, Any]] = {
        "Modifier.target (ability)": {
            **head,
            "id": "use:vf_mod_ab",
            "kind": "virtue",
            "name": "Mod Ab",
            "size": "minor",
            "category": "general",
            "modifiers": [{"total": "ability", "target": target_id, "amount": 1}],
        },
        "Modifier.target (stage)": {
            **head,
            "id": "use:vf_mod_stage",
            "kind": "virtue",
            "name": "Mod Stage",
            "size": "minor",
            "category": "general",
            "modifiers": [{"total": "creation_xp", "target": stage_id, "amount": 15}],
        },
        "GivenReputation.type": {
            **head,
            "id": "use:vf_rep",
            "kind": "virtue",
            "name": "Rep",
            "size": "minor",
            "category": "general",
            "grants": {
                "reputations": [
                    {"type": rep_table_id, "bad": False, "score": 1, "content": "Known"}
                ]
            },
        },
        "PickOne.options": {
            **head,
            "id": "use:vf_pick",
            "kind": "virtue",
            "name": "Pick",
            "size": "minor",
            "category": "general",
            "grants": {
                "picks": [
                    {
                        "key": "p",
                        "name": "P",
                        "options": [{"id": vf_id}, {"id": "vf_tough"}],
                    }
                ]
            },
        },
        "EntryRef.choices (ability blank)": {
            **head,
            "id": "use:vf_grant_choice",
            "kind": "virtue",
            "name": "Grant Choice",
            "size": "minor",
            "category": "general",
            "grants": {
                "entries": [
                    {
                        "id": "vf_puissant_ability",
                        "choices": [{"blank": "ability", "value": target_id}],
                    }
                ]
            },
        },
        "RequiredFlaw.entry": {
            **head,
            "id": "use:house_flaw",
            "kind": "house",
            "name": "House Flaw",
            "grants": {
                "flaws": [
                    {"key": "f", "name": "F", "entry": {"id": vf_id}, "size": "minor"}
                ]
            },
        },
        "Grants.abilities": {
            **head,
            "id": "use:vf_ab",
            "kind": "virtue",
            "name": "Grant Ab",
            "size": "minor",
            "category": "general",
            "grants": {"abilities": [{"id": target_id}]},
        },
        "Fact.target": {
            **head,
            "id": "use:vf_fact_target",
            "kind": "virtue",
            "name": "Fact Target",
            "size": "minor",
            "category": "general",
            "facts": [{"name": "opens", "target": target_id}],
        },
        "Fact.stage": {
            **head,
            "id": "use:vf_fact_stage",
            "kind": "virtue",
            "name": "Fact Stage",
            "size": "minor",
            "category": "general",
            "facts": [{"name": "opens", "target": "ab_awareness", "stage": stage_id}],
        },
        "Holds.entry": {
            **head,
            "id": "use:vf_holds",
            "kind": "virtue",
            "name": "Holds",
            "size": "minor",
            "category": "general",
            "requires": [
                {
                    "condition": {"kind": "holds", "entry": vf_id, "least": 1},
                    "words": "Need.",
                }
            ],
        },
        "Holds.if_chosen (ability blank)": {
            **head,
            "id": "use:vf_holds_chosen",
            "kind": "virtue",
            "name": "Holds Chosen",
            "size": "minor",
            "category": "general",
            "requires": [
                {
                    "condition": {
                        "kind": "holds",
                        "entry": "vf_puissant_ability",
                        "if_chosen": {"blank": "ability", "value": target_id},
                        "least": 1,
                    },
                    "words": "Need.",
                }
            ],
        },
        "HasFact.fact.target": {
            **head,
            "id": "use:vf_has_fact",
            "kind": "virtue",
            "name": "Has Fact",
            "size": "minor",
            "category": "general",
            "requires": [
                {
                    "condition": {
                        "kind": "fact",
                        "fact": {"name": "opens", "target": target_id},
                    },
                    "words": "Need.",
                }
            ],
        },
        "IsOfHouse.house": {
            **head,
            "id": "use:vf_house_cond",
            "kind": "virtue",
            "name": "House Cond",
            "size": "minor",
            "category": "general",
            "requires": [
                {"condition": {"kind": "house", "house": house_id}, "words": "Need."}
            ],
        },
        "CreationXp.abilities": {
            **head,
            "id": "use:vf_cxp_ab",
            "kind": "virtue",
            "name": "Cxp Ab",
            "size": "minor",
            "category": "general",
            "creation_xp": {"xp": 15, "abilities": [{"id": target_id}]},
        },
        "CreationXp.ability_groups": {
            **head,
            "id": "use:vf_cxp_grp",
            "kind": "virtue",
            "name": "Cxp Grp",
            "size": "minor",
            "category": "general",
            "creation_xp": {"xp": 15, "ability_groups": [group_id]},
        },
        "MustSpend.abilities": {
            **head,
            "id": "use:vf_ms_ab",
            "kind": "virtue",
            "name": "Ms Ab",
            "size": "minor",
            "category": "general",
            "must_spend": {"xp": 5, "abilities": [{"id": target_id}]},
        },
        "Ability.house": {
            **head,
            "id": "use:ab_house",
            "kind": "ability",
            "name": "House Ab",
            "type": "general",
            "needs_experience": False,
            "house": house_id,
        },
        "AbilityGroup.abilities": {
            **head,
            "id": "use:grp_ab",
            "kind": "ability_group",
            "name": "Grp Ab",
            "abilities": [target_id],
        },
        "AbilityGroup.adds_to": {
            **head,
            "id": "use:grp_adds",
            "kind": "ability_group",
            "name": "Grp Adds",
            "abilities": ["ab_awareness"],
            "adds_to": group_id,
        },
        "Culture.statuses": {
            **head,
            "id": "use:culture_st",
            "kind": "culture",
            "name": "Culture",
            "statuses": [vf_id],
        },
        "MythicCompanionKind.type_virtue": {
            **head,
            "id": "use:kind_tv",
            "kind": "mythic_companion_kind",
            "name": "Kind",
            "type_virtue": vf_id,
            "free": {"entries": [{"id": vf_id}]},
        },
        "MythicCompanionKind.minimums": {
            **head,
            "id": "use:kind_min",
            "kind": "mythic_companion_kind",
            "name": "Kind Min",
            "type_virtue": "vf_tough",
            "free": {"entries": [{"id": "vf_tough"}]},
            "minimums": [{"id": target_id, "score": 1}],
        },
        "CreationStage.abilities": {
            **head,
            "id": "use:stage_ab",
            "kind": "creation_stage",
            "name": "Stage Ab",
            "xp": 45,
            "abilities": [target_id],
        },
        "CreationStage.until": {
            **head,
            "id": "use:stage_until",
            "kind": "creation_stage",
            "name": "Stage Until",
            "xp": 45,
            "until": stage_id,
        },
        "CreationStage.follows": {
            **head,
            "id": "use:stage_follows",
            "kind": "creation_stage",
            "name": "Stage Follows",
            "yearly_xp": 30,
            "follows": stage_id,
        },
        "CreationStage.apart_from": {
            **head,
            "id": "use:stage_apart",
            "kind": "creation_stage",
            "name": "Stage Apart",
            "xp": 45,
            "apart_from": stage_id,
        },
        "CreationStage.lab_ability": {
            **head,
            "id": "use:stage_lab_ab",
            "kind": "creation_stage",
            "name": "Stage Lab Ab",
            "xp": 45,
            "lab_ability": target_id,
        },
        "CreationStage.minimums": {
            **head,
            "id": "use:stage_min",
            "kind": "creation_stage",
            "name": "Stage Min",
            "xp": 45,
            "minimums": [{"id": target_id, "score": 1}],
        },
        "StageAdvice.recommended": {
            **head,
            "id": "use:stage_rec",
            "kind": "creation_stage",
            "name": "Stage Rec",
            "xp": 45,
            "advice": {"page": 1, "recommended": [{"id": target_id, "score": 1}]},
        },
        "StageAdvice.seldom_above": {
            **head,
            "id": "use:stage_seldom",
            "kind": "creation_stage",
            "name": "Stage Seldom",
            "xp": 45,
            "advice": {"page": 1, "seldom_above": [{"id": target_id, "score": 1}]},
        },
    }

    missed = [
        label
        for label, entry in cases.items()
        if used_by(_pack_source("use", [entry]), [target], catalog) != [target]
    ]
    assert not missed, f"Missed catalog entry_id dependencies: {missed}"

    covered_catalog_fields = {
        (models.Modifier, "target"),
        (models.GivenReputation, "type"),
        (models.EntryRef, "id"),
        (models.ScoreOf, "id"),
        (models.Fact, "target"),
        (models.Fact, "stage"),
        (models.Holds, "entry"),
        (models.Answer, "value"),
        (models.IsOfHouse, "house"),
        (models.CreationXp, "ability_groups"),
        (models.Ability, "house"),
        (models.AbilityGroup, "abilities"),
        (models.AbilityGroup, "adds_to"),
        (models.Culture, "statuses"),
        (models.MythicCompanionKind, "type_virtue"),
        (models.CreationStage, "abilities"),
        (models.CreationStage, "until"),
        (models.CreationStage, "follows"),
        (models.CreationStage, "apart_from"),
        (models.CreationStage, "lab_ability"),
    }
    declared_catalog_fields = {
        (cls, name)
        for cls, roles in FIELD_ROLES.items()
        if issubclass(cls, Authored) and cls is not models.GivenStage
        for name, role in roles.items()
        if role == "entry_id"
    }
    assert covered_catalog_fields == declared_catalog_fields

    plain_only = _pack_source(
        "plain",
        [
            {
                **head,
                "id": "plain:vf_words",
                "kind": "virtue",
                "name": f"Mentions {target_id}",
                "size": "minor",
                "category": "general",
                "text": f"See {target_id} and {vf_id}.",
                "summary": f"Summary {target_id}.",
                "not_applied": [{"effect": target_id, "at_table": vf_id}],
                "grants": {
                    "entries": [
                        {
                            "id": "vf_dark_secret",
                            "choices": [{"blank": "secret", "value": target_id}],
                        }
                    ],
                    "reputations": [
                        {
                            "type": "table_reputation_local",
                            "bad": False,
                            "score": 1,
                            "content": target_id,
                        }
                    ],
                    "traits": [{"name": target_id, "score": 1}],
                },
                "requires": [
                    {
                        "condition": {"kind": "kind_virtue"},
                        "words": f"Must hold {target_id}.",
                    }
                ],
            }
        ],
    )
    assert used_by(plain_only, [target], catalog) == []


def test_audit_fixes_validate_replaces_type_and_has_fact_references(
    tmp_path: Path, path: Path, writer: SingleWriter
) -> None:
    """Reputation.replaces_type is checked by catalog_ids/Create, and
    HasFact.fact references are validated by load_pack."""
    bad_rep = Character(
        id="",
        name="Aldo",
        reputations=(
            Reputation(
                content="Pious",
                type="table_reputation_local",
                bad=False,
                xp=5,
                replaces="Sinner",
                replaces_type="table_no_such_rep_type",
            ),
        ),
    )
    assert ("Reputation type", "table_no_such_rep_type") in list(catalog_ids(bad_rep))
    refused = assert_refused_unchanged(
        writer, path, Create(actor=Desk(), record=bad_rep, words="Add Aldo.")
    )
    assert "Reputation type" in refused.words
    folder = write_content_pack(
        tmp_path / "badfact",
        {
            "vf.json": [
                {
                    "id": "mypack:vf_bad",
                    "kind": "virtue",
                    "name": "Bad Fact",
                    "book": "House Rules",
                    "page": 1,
                    "verified": False,
                    "size": "minor",
                    "category": "general",
                    "requires": [
                        {
                            "condition": {
                                "kind": "fact",
                                "fact": {
                                    "name": "opens",
                                    "target": "vf_tough",
                                    "detail": "wrong",
                                },
                            },
                            "words": "Bad.",
                        }
                    ],
                }
            ]
        },
    )
    with pytest.raises(CatalogError, match="requires.0.fact.target"):
        load_pack(folder, base=load_definitive_edition())
