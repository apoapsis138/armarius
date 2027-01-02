"""Exhaustive field classification guard for catalog entry-id references vs plain data."""

from __future__ import annotations

import ast
import importlib
import inspect
import json
import pkgutil
import typing
from dataclasses import fields, is_dataclass
from pathlib import Path
from typing import Any

from ast_kit import parsed
from catalog_kit import SWORD, TEMPLATE, quick_start_cases
from sources_kit import brought_in, pack_source, renamed

from armarius import catalog as shapes
from armarius import records
from armarius.catalog import (
    FIELD_ROLES,
    Authored,
    FieldRole,
    load_definitive_edition,
    used_by,
)
from armarius.catalog.fact_names import NamedFact
from armarius.records import (
    Kept,
    SagaSource,
    SourceEntry,
    closed_words,
)

PREFIX = "probe"
NEVER_IN_A_PACK = {"character_template", "quick_start", "sample_childhood"}

#: Every module an authored shape may be written in.
CATALOG_MODULES = [
    importlib.import_module(f"{shapes.__name__}.{found.name}")
    for found in pkgutil.iter_modules(shapes.__path__)
]

#: Never authored or stored as themselves: what `Catalog.budget` works out, and
#: each base whose subclasses are classified.
NEVER_AUTHORED: frozenset[type[Kept | Authored]] = frozenset(
    {
        shapes.GivenStage,
        shapes.CreationChange,
        NamedFact,
        shapes.AnyFact,
        shapes.AbilityFact,
        shapes.FactOfBlank,
        shapes.AnyModifier,
        shapes.AmountModifier,
    }
)

#: Entry own-id fields validated with `check_catalog_id` that identify the entry
#: itself rather than referencing another catalog entry.
OWN_ID_FIELDS: frozenset[tuple[type[Kept | Authored], str]] = frozenset(
    {(shapes.CatalogEntry, "id"), (SourceEntry, "id")}
)


def source_entry(entry_id: str, kind: str = "virtue", **extra: Any) -> SourceEntry:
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


def target_source(entries: list[SourceEntry]) -> SagaSource:
    return SagaSource(
        id="src-target",
        prefix=PREFIX,
        title="Probe Pack",
        abbreviation="PRB",
        in_play=True,
        entries=tuple(entries),
    )


def _self_attr(node: ast.expr) -> str | None:
    if (
        isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == "self"
    ):
        return node.attr
    return None


def _checked_catalog_id_fields(module: Any) -> dict[str, set[str]]:
    """Return `{ClassName: {field_name, ...}}` for fields validated by
    `check_catalog_id` in `__post_init__`."""
    tree = parsed(Path(inspect.getsourcefile(module) or ""))
    found: dict[str, set[str]] = {}
    for node in tree.body:
        if not isinstance(node, ast.ClassDef):
            continue
        post_init = next(
            (
                item
                for item in node.body
                if isinstance(item, ast.FunctionDef) and item.name == "__post_init__"
            ),
            None,
        )
        if post_init is None:
            continue
        loop_fields: dict[str, set[str]] = {}
        for stmt in ast.walk(post_init):
            if isinstance(stmt, ast.For) and isinstance(stmt.target, ast.Name):
                if attr := _self_attr(stmt.iter):
                    loop_fields.setdefault(stmt.target.id, set()).add(attr)
                elif isinstance(stmt.iter, (ast.Tuple, ast.List)):
                    for elt in stmt.iter.elts:
                        if attr := _self_attr(elt):
                            loop_fields.setdefault(stmt.target.id, set()).add(attr)
        for call in ast.walk(post_init):
            if (
                isinstance(call, ast.Call)
                and isinstance(call.func, ast.Name)
                and call.func.id == "check_catalog_id"
                and call.args
            ):
                arg = call.args[0]
                if attr := _self_attr(arg):
                    found.setdefault(node.name, set()).add(attr)
                elif isinstance(arg, ast.Name) and arg.id in loop_fields:
                    found.setdefault(node.name, set()).update(loop_fields[arg.id])
    return found


def _contains_classified_model(annotation: object, classified: set[type[Any]]) -> bool:
    if isinstance(annotation, type) and annotation in classified:
        return True
    return any(
        _contains_classified_model(arg, classified)
        for arg in typing.get_args(annotation)
    )


def test_every_record_and_entry_field_is_classified() -> None:
    """Every Kept dataclass in armarius.records and authored Authored dataclass
    in armarius.catalog has every init field classified in FIELD_ROLES,
    with nested types and check_catalog_id validations consistent."""
    valid_roles = set(closed_words(FieldRole))
    discovered: set[type[Kept | Authored]] = set()
    for module in (records, *CATALOG_MODULES):
        for value in vars(module).values():
            if (
                isinstance(value, type)
                and issubclass(value, Kept | Authored)
                and is_dataclass(value)
                and value not in NEVER_AUTHORED
            ):
                discovered.add(value)

    missing_classes = sorted(cls.__name__ for cls in discovered - FIELD_ROLES.keys())
    stale_classes = sorted(cls.__name__ for cls in FIELD_ROLES.keys() - discovered)
    problems: list[str] = []
    if missing_classes:
        problems.append(
            "Unclassified dataclasses (add to FIELD_ROLES in "
            f"armarius/catalog/field_roles.py): {', '.join(missing_classes)}"
        )
    if stale_classes:
        problems.append(
            "Stale dataclasses in FIELD_ROLES (remove from "
            f"armarius/catalog/field_roles.py): {', '.join(stale_classes)}"
        )

    checked_ids = {
        name: found
        for module in (records, *CATALOG_MODULES)
        for name, found in _checked_catalog_id_fields(module).items()
    }
    assert {"Character", "AbilityFact", "Opens", "Holds"} <= checked_ids.keys()
    classified_set: set[type[Any]] = set(FIELD_ROLES)

    for cls in sorted(discovered & FIELD_ROLES.keys(), key=lambda c: c.__name__):
        declared = FIELD_ROLES[cls]
        assert is_dataclass(cls)
        actual = {f.name for f in fields(cls) if f.init}
        for name in sorted(actual - declared.keys()):
            problems.append(
                f"{cls.__name__}.{name}: unclassified field "
                "(classify in FIELD_ROLES in armarius/catalog/field_roles.py)"
            )
        for name in sorted(declared.keys() - actual):
            problems.append(
                f"{cls.__name__}.{name}: stale field in FIELD_ROLES "
                "(remove from armarius/catalog/field_roles.py)"
            )
        hints = typing.get_type_hints(cls, include_extras=True)
        for name, role in sorted(declared.items()):
            if role not in valid_roles:
                problems.append(
                    f"{cls.__name__}.{name}: invalid role {role!r} in FIELD_ROLES"
                )
                continue
            if name in hints:
                has_nested = _contains_classified_model(hints[name], classified_set)
                if role == "nested" and not has_nested:
                    problems.append(
                        f"{cls.__name__}.{name}: marked 'nested' but holds no "
                        "classified dataclass"
                    )
                elif role != "nested" and has_nested:
                    problems.append(
                        f"{cls.__name__}.{name}: holds a classified dataclass and "
                        "must be marked 'nested' in FIELD_ROLES"
                    )
        checked = {
            name
            for base in cls.__mro__
            for name in checked_ids.get(base.__name__, ())
            if (base, name) not in OWN_ID_FIELDS
        }
        for field_name in sorted(checked):
            if declared.get(field_name) != "entry_id":
                problems.append(
                    f"{cls.__name__}.{field_name}: validated by check_catalog_id "
                    "and must be classified as 'entry_id' in FIELD_ROLES"
                )

    assert not problems, "\n".join(problems)


def test_catalog_entry_id_fields_are_extracted_and_plain_fields_ignored() -> None:
    """Every CatalogEntry entry_id field is extracted by used_by and written
    again for the saga a file goes to, and plain text fields naming a source's
    entry id do not create a dependency and stay as they were written."""
    catalog = load_definitive_edition()
    head: dict[str, Any] = {"book": "House Rules", "page": 1, "verified": False}
    virtue = {**head, "kind": "virtue", "size": "minor", "category": "general"}
    stage = {**head, "kind": "creation_stage", "xp": 45}
    target_id = f"{PREFIX}:ab_target"
    stage_id = f"{PREFIX}:stage_target"
    vf_id = f"{PREFIX}:vf_target"
    house_id = f"{PREFIX}:house_target"
    group_id = f"{PREFIX}:group_target"
    rep_table_id = f"{PREFIX}:table_rep_target"
    target = target_source(
        [
            source_entry(
                target_id, kind="ability", type="general", needs_experience=False
            ),
            source_entry(stage_id, kind="creation_stage", xp=45),
            source_entry(vf_id, kind="virtue", size="minor", category="social_status"),
            source_entry(house_id, kind="house"),
            source_entry(group_id, kind="ability_group", abilities=["ab_awareness"]),
            source_entry(
                rep_table_id,
                kind="table",
                measures="reputation_type",
                columns={"distance": "text"},
                rows=[],
            ),
        ]
    )

    added = {"total": "ability", "target": target_id, "amount": 1}
    with_house = {"kind": "other_person", "of_house": house_id}
    bars = {"of_type": "table_reputation_local", "in_house": "house_jerbiton"}
    # Keyed by (model, field, variant) so covered fields are derived directly.
    named: dict[tuple[type[Authored], str], dict[str, Any]] = {
        (shapes.CharacterTemplate, "house"): {"house": house_id},
        (shapes.CharacterTemplate, "spells"): {"spells": [f"{PREFIX}:spell_target"]},
        (shapes.CharacterTemplate, "within_focus"): {
            "spells": [f"{PREFIX}:spell_target"],
            "within_focus": [f"{PREFIX}:spell_target"],
        },
        (shapes.TemplateGear, "entry"): {"gear": [{"entry": f"{PREFIX}:weapon_x"}]},
        (shapes.TemplateAbility, "id"): {
            "abilities": [{"id": target_id, "score": 1, "specialty": "any"}]
        },
    }
    of_awareness = {"target": "ab_awareness"}
    cases: dict[tuple[type[Authored], str, str], dict[str, Any]] = {
        **quick_start_cases(
            head, stage_id, vf_id, target_id, group_id, f"{PREFIX}:kind_target"
        ),
        **{
            (*key, "template"): {**head, **TEMPLATE, "id": "use:template_a", **changed}
            for key, changed in named.items()
        },
        (shapes.Modifier, "target", "ability"): {
            **virtue,
            "id": "use:vf_mod_ab",
            "name": "Mod Ab",
            "modifiers": [added],
        },
        (shapes.Unstacked, "target", "ability"): {
            **virtue,
            "id": "use:vf_unstacked",
            "name": "Unstacked",
            "modifiers": [{**added, "kind": "unstacked"}],
        },
        (shapes.Modifier, "target", "stage"): {
            **virtue,
            "id": "use:vf_mod_stage",
            "name": "Mod Stage",
            "modifiers": [{"total": "creation_xp", "target": stage_id, "amount": 15}],
        },
        (shapes.GivenReputation, "type", "reputation"): {
            **virtue,
            "id": "use:vf_rep",
            "name": "Rep",
            "grants": {
                "reputations": [
                    {"type": rep_table_id, "bad": False, "score": 1, "content": "Known"}
                ]
            },
        },
        (shapes.EntryRef, "id", "pick"): {
            **virtue,
            "id": "use:vf_pick",
            "name": "Pick",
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
        (shapes.EntryRef, "id", "grant_choice"): {
            **virtue,
            "id": "use:vf_grant_choice",
            "name": "Grant Choice",
            "grants": {
                "entries": [
                    {
                        "id": "vf_puissant_ability",
                        "choices": [{"blank": "ability", "value": target_id}],
                    }
                ]
            },
        },
        (shapes.EntryRef, "id", "required_flaw"): {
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
        (shapes.GivenAbility, "id", "grant_ability"): {
            **virtue,
            "id": "use:vf_ab",
            "name": "Grant Ab",
            "grants": {"abilities": [{"id": target_id}]},
        },
        (shapes.OpenSlot, "entry", "slot"): {
            **virtue,
            "id": "use:vf_slot",
            "name": "Slot",
            "grants": {
                "slots": [
                    {
                        "key": "s",
                        "name": "S",
                        "kind": "virtue",
                        "size": "minor",
                        "entry": vf_id,
                    }
                ]
            },
        },
        **{
            (shape, field, f"{shape.name}_{field}"): {
                **virtue,
                "id": f"use:vf_{shape.name}_{field}",
                "name": "Makes It So",
                "facts": [{"name": shape.name, **said}],
            }
            for shape, field, said in (
                (shapes.Opens, "target", {"target": target_id}),
                (
                    shapes.StopsAt,
                    "target",
                    {"target": target_id, "most": 4, "unless": "if it is allowed"},
                ),
                (shapes.Opens, "stage", {**of_awareness, "stage": stage_id}),
                (shapes.Closes, "apart_from", {**of_awareness, "apart_from": stage_id}),
                (shapes.HeldByTurns, "entries", {"entries": ["vf_poor", vf_id]}),
            )
        },
        **{
            (shape, "target", name): {
                **virtue,
                "id": f"use:vf_{name}",
                "name": "Shuts",
                "facts": [
                    {"name": name, "target": target_id}
                    | ({"amount": 5} if shape is shapes.DecidedRollTeaches else {})
                ],
            }
            for name, shape in shapes.FACTS.items()
            if issubclass(shape, shapes.FactOfBlank)
        },
        **{
            (shapes.BarsPositiveReputation, field, field): {
                **virtue,
                "id": f"use:vf_{field}",
                "name": "Bars",
                "facts": [{"name": "bars_positive_reputation", **bars, field: named}],
            }
            for field, named in (("of_type", rep_table_id), ("in_house", house_id))
        },
        (shapes.CreatedAsAnotherHouse, "house", "created_as_another"): {
            **virtue,
            "id": "use:vf_guest",
            "name": "Guest",
            "blanks": [
                {"name": "it", "kind": "house", "or_none": "Choose it."}
                | {"tells_apart": False, "leaves_out": [house_id]}
            ],
            "facts": [
                {"name": "created_as_another_house", "house": house_id, "chosen": "it"}
            ],
        },
        (shapes.Blank, "leaves_out", "leaves_out"): {
            **virtue,
            "id": "use:vf_leaves_out",
            "name": "Leaves Out",
            "blanks": [{"name": "it", "kind": "ability", "leaves_out": [target_id]}],
        },
        (shapes.VirtueOrFlaw, "same_as", "same_as"): {
            **virtue,
            "id": "use:vf_same_as",
            "name": "Same As",
            "same_as": vf_id,
        },
        (shapes.VirtueOrFlaw, "replaces_stages", "replaces_stages"): {
            **virtue,
            "id": "use:vf_replaces_stages",
            "name": "Replaces Stages",
            "creation_xp": {"xp": 5, "abilities": [{"id": "ab_awareness"}]},
            "replaces_stages": [stage_id],
        },
        (shapes.Holds, "entry", "holds"): {
            **virtue,
            "id": "use:vf_holds",
            "name": "Holds",
            "requires": [
                {
                    "condition": {"kind": "holds", "entry": vf_id, "least": 1},
                    "words": "Need.",
                }
            ],
        },
        (shapes.HoldsShare, "entry", "a_reputation_s_when"): {
            **virtue,
            "id": "use:vf_known_when",
            "name": "Known When",
            "grants": {
                "reputations": [
                    {"type": "table_reputation_local", "content": "Deeds"}
                    | {"bad": True, "score": 1}
                    | {"when": {"kind": "holds_share", "entry": vf_id, "share": 2}}
                ]
            },
        },
        (shapes.Answer, "value", "holds_if_chosen"): {
            **virtue,
            "id": "use:vf_holds_chosen",
            "name": "Holds Chosen",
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
        (shapes.Opens, "target", "has_fact"): {
            **virtue,
            "id": "use:vf_has_fact",
            "name": "Has Fact",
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
        (shapes.IsOfHouse, "house", "house"): {
            **virtue,
            "id": "use:vf_house_cond",
            "name": "House Cond",
            "requires": [
                {"condition": {"kind": "house", "house": house_id}, "words": "Need."}
            ],
        },
        (shapes.OtherPersonIs, "of_house", "of_house"): {
            **virtue,
            "id": "use:vf_with_house",
            "name": "With House",
            "modifiers": [{"total": "every_roll", "amount": 1, "when": with_house}],
        },
        (shapes.EntryRef, "id", "creation_xp"): {
            **virtue,
            "id": "use:vf_cxp_ab",
            "name": "Cxp Ab",
            "creation_xp": {"xp": 15, "abilities": [{"id": target_id}]},
        },
        (shapes.CreationXp, "ability_groups", "group"): {
            **virtue,
            "id": "use:vf_cxp_grp",
            "name": "Cxp Grp",
            "creation_xp": {"xp": 15, "ability_groups": [group_id]},
        },
        (shapes.EntryRef, "id", "must_spend"): {
            **virtue,
            "id": "use:vf_ms_ab",
            "name": "Ms Ab",
            "must_spend": {"xp": 5, "abilities": [{"id": target_id}]},
        },
        (shapes.Ability, "house", "house"): {
            **head,
            "id": "use:ab_house",
            "kind": "ability",
            "name": "House Ab",
            "type": "general",
            "needs_experience": False,
            "house": house_id,
        },
        (shapes.AbilityGroup, "abilities", "abilities"): {
            **head,
            "id": "use:grp_ab",
            "kind": "ability_group",
            "name": "Grp Ab",
            "abilities": [target_id],
        },
        (shapes.AbilityGroup, "adds_to", "adds_to"): {
            **head,
            "id": "use:grp_adds",
            "kind": "ability_group",
            "name": "Grp Adds",
            "abilities": ["ab_awareness"],
            "adds_to": group_id,
        },
        (shapes.Culture, "statuses", "statuses"): {
            **head,
            "id": "use:culture_st",
            "kind": "culture",
            "name": "Culture",
            "statuses": [vf_id],
        },
        (shapes.Weapon, "ability", "ability"): {
            **SWORD,
            "id": "use:sword",
            "ability": target_id,
        },
        (shapes.MythicCompanionKind, "type_virtue", "type_virtue"): {
            **head,
            "id": "use:kind_tv",
            "kind": "mythic_companion_kind",
            "name": "Kind",
            "type_virtue": vf_id,
            "free": {"entries": [{"id": vf_id}]},
        },
        (shapes.ScoreOf, "id", "kind_minimums"): {
            **head,
            "id": "use:kind_min",
            "kind": "mythic_companion_kind",
            "name": "Kind Min",
            "type_virtue": "vf_tough",
            "free": {"entries": [{"id": "vf_tough"}]},
            "minimums": [{"id": target_id, "score": 1}],
        },
        **{
            (shapes.CreationStage, field, field): {
                **stage,
                "id": f"use:stage_{field}",
                "name": "Stage",
                field: named,
            }
            for field, named in (
                ("abilities", [target_id]),
                ("until", stage_id),
                ("during", stage_id),
                ("apart_from", stage_id),
                ("lab_ability", target_id),
            )
        },
        (shapes.CreationStage, "follows", "follows"): {
            **head,
            "id": "use:stage_follows",
            "kind": "creation_stage",
            "name": "Stage Follows",
            "yearly_xp": 30,
            "follows": stage_id,
        },
        (shapes.CreationStage, "interrupts", "interrupts"): {
            **stage,
            "id": "use:stage_interrupts",
            "name": "Stage Interrupts",
            "years": 3,
            "interrupts": stage_id,
        },
        (shapes.Ratio, "ability_groups", "ability_groups"): {
            **virtue,
            "id": "use:vf_ratio_grp",
            "name": "Ratio Grp",
            "modifiers": [
                {
                    "kind": "ratio",
                    "total": "experience_gained",
                    "change": "increase",
                    "numerator": 1,
                    "denominator": 2,
                    "ability_groups": [group_id],
                    "when": {"kind": "studying"},
                }
            ],
        },
        (shapes.XpIncrease, "ability_groups", "ability_groups"): {
            **virtue,
            "id": "use:vf_inc_grp",
            "name": "Inc Grp",
            "creation": {
                "xp_increases": [
                    {"numerator": 1, "denominator": 2, "ability_groups": [group_id]}
                ]
            },
        },
        (shapes.XpIncrease, "apart_from", "increase_apart_from"): {
            **virtue,
            "id": "use:vf_inc_apart",
            "name": "Inc Apart",
            "creation": {
                "xp_increases": [
                    {
                        "numerator": 1,
                        "denominator": 2,
                        "ability_groups": ["abgroup_languages"],
                        "apart_from": stage_id,
                    }
                ]
            },
        },
        (shapes.AbilityCap, "ability_groups", "ability_groups"): {
            **virtue,
            "id": "use:vf_cap_grp",
            "name": "Cap Grp",
            "creation": {"ability_caps": [{"most": 3, "ability_groups": [group_id]}]},
        },
        (shapes.AbilityCap, "apart_from", "cap_apart_from"): {
            **virtue,
            "id": "use:vf_cap_apart",
            "name": "Cap Apart",
            "creation": {
                "ability_caps": [
                    {
                        "most": 3,
                        "ability_groups": ["abgroup_languages"],
                        "apart_from": stage_id,
                    }
                ]
            },
        },
        (shapes.ScoreOf, "id", "required_score"): {
            **virtue,
            "id": "use:vf_score",
            "name": "Score",
            "requires": [
                {
                    "condition": {
                        "kind": "score",
                        "any_of": [{"id": target_id, "score": 1}],
                    },
                    "words": "Skilled.",
                }
            ],
        },
        (shapes.ScoreOf, "id", "stage_minimums"): {
            **stage,
            "id": "use:stage_min",
            "name": "Stage Min",
            "minimums": [{"id": target_id, "score": 1}],
        },
        (shapes.ScoreOf, "id", "advice_recommended"): {
            **stage,
            "id": "use:stage_rec",
            "name": "Stage Rec",
            "advice": {"page": 1, "recommended": [{"id": target_id, "score": 1}]},
        },
        (shapes.ScoreOf, "id", "advice_seldom_above"): {
            **stage,
            "id": "use:stage_seldom",
            "name": "Stage Seldom",
            "advice": {"page": 1, "seldom_above": [{"id": target_id, "score": 1}]},
        },
        (shapes.KnownAdvice, "ability", "advise_if_known"): {
            **virtue,
            "id": "use:vf_known_advice",
            "name": "Known Advice",
            "advise_if_known": [{"ability": target_id, "words": "Watch out."}],
        },
    }

    missed = [
        key
        for key, entry in cases.items()
        if used_by(pack_source("use", [entry]), [target], catalog) != [target]
    ]
    assert not missed, f"Missed catalog entry_id dependencies: {missed}"
    # A Content pack file has each of them written again for the saga it is for.
    unwritten = [
        key
        for key, entry in cases.items()
        if entry["kind"] not in NEVER_IN_A_PACK
        and brought_in(pack_source("use", [entry]), target, catalog)
        != renamed(entry, target)
    ]
    assert not unwritten, f"Ids left as the file has them: {unwritten}"
    covered_catalog_fields = {(cls, field) for cls, field, _ in cases}
    declared_catalog_fields = {
        (cls, name)
        for cls, roles in FIELD_ROLES.items()
        if issubclass(cls, Authored)
        for name, role in roles.items()
        if role == "entry_id"
    }
    assert covered_catalog_fields == declared_catalog_fields
    words: dict[str, Any] = {
        **virtue,
        "id": "use:vf_words",
        "name": f"Mentions {target_id}",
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
    plain = pack_source("use", [words])
    assert not used_by(plain, [target], catalog)
    assert brought_in(plain, target, catalog) == words | {"id": "ours:vf_words"}
