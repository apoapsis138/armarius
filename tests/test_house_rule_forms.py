"""The House rules of a saga as its page lists them, and what the boxes that
write, change and delete one ask."""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import pytest
from conftest import assert_refused_unchanged, writer_on
from sources_kit import (
    FEN_LORE,
    MARSH_BORN,
    NIGHT_LORE,
    answer,
    damage,
    pack,
    with_sources,
)

from armarius.commands import (
    AbilityDraft,
    Applied,
    BlankDraft,
    CreationXpDraft,
    Desk,
    GivenAbilityDraft,
    GivenReputationDraft,
    ModifierDraft,
    SaveHouseRule,
    SingleWriter,
    SpellDraft,
    SwitchSource,
    VirtueFlawDraft,
)
from armarius.port import (
    ActForm,
    AddHouseRuleForm,
    Answer,
    DeleteHouseRuleForm,
    EditHouseRuleForm,
    FormRequest,
    HouseRuleView,
    SagaContentView,
    Ticked,
    saga_content_view,
)
from armarius.port.form_box import OTHER
from armarius.port.house_rules import ConfirmHouseRuleEdit
from armarius.records import AbilityXp, Character, TakenEntry
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader, SagaStore

LONG = "Mist " * 200
TIDE: dict[str, Any] = {
    "id": "vale:tide",
    "kind": "spell",
    "name": "Call the Tide",
    "technique": "rego",
    "form": "aquam",
    "requisites": ["mentem", "corpus"],
    "level": 30,
    "range": "Sight",
    "duration": "Until the tide turns",
    "target": "Part",
    "ritual": True,
    "text": LONG.strip(),
    "summary": "The tide comes in.",
    "book": "The Vale",
    "verified": False,
}
SIGHT: dict[str, Any] = {
    **FEN_LORE,
    "id": "practice:sight",
    "name": "Second Sight: {thing}",
    "type": "supernatural",
    "takes_specialization": False,
    "specialties": ["rivers, especially fords", "reeds"],
    "may_penetrate": True,
}
RESTLESS: dict[str, Any] = {
    **MARSH_BORN,
    "id": "practice:restless",
    "kind": "flaw",
    "name": "Restless",
    "size": "free",
    "category": "personality",
    "most_copies": None,
    "blanks": [{"name": "place", "kind": "words"}],
    "book": "Fen Tales",
}
CULTURE: dict[str, Any] = {
    "id": "practice:fenfolk",
    "kind": "culture",
    "name": "Fenfolk",
    "statuses": ["vf_branded_criminal"],
    "book": "Practice Pack",
    "verified": False,
}


@pytest.fixture(name="full")
def full_fixture(tmp_path: Path, path: Path) -> Path:
    """A saga with two sources, the second out of play. The first has a culture
    too, which is no House rule of its own."""
    ours = pack(tmp_path, SIGHT, CULTURE, RESTLESS, FEN_LORE, MARSH_BORN)
    vale = pack(tmp_path, TIDE, name="vale")
    with_sources(path, tmp_path, ("PP", "Practice Pack", ours), ("HV", "Vale", vale))
    with writer_on(path) as writer:
        off = SwitchSource(actor=Desk(), source_id=ids(path)["vale"], in_play=False)
        assert isinstance(answer(writer, off), Applied)
    return path


def ids(path: Path) -> dict[str, str]:
    with SagaReader.open(path) as saga:
        return {source.prefix: source.id for source in saga.saga_sources()}


def view(path: Path, viewer: Viewer = DESKTOP) -> SagaContentView:
    with writer_on(path) as writer, SagaReader.open(path) as saga:
        return saga_content_view(saga, viewer, writer.catalog_for(saga))


def rules(path: Path, viewer: Viewer = DESKTOP) -> dict[str, HouseRuleView]:
    return {rule.entry.key: rule for rule in view(path, viewer).rules}


def facts(rule: HouseRuleView) -> dict[str, str]:
    assert rule.entry.details is not None
    return {fact.label: fact.value for fact in rule.entry.details.facts}


def asked(writer: SingleWriter, path: Path, form: ActForm) -> FormRequest:
    with SagaReader.open(path) as saga:
        request = form.request(saga, DESKTOP, writer.catalog_for(saga))
    assert request is not None
    return cast("FormRequest", request)


def labels(form: FormRequest, given: Mapping[str, Answer]) -> list[str]:
    return [question.label for question in form.asked(given).questions]


def filled(form: FormRequest, given: Mapping[str, Answer]) -> SaveHouseRule:
    """The Command, with everything not `given` left as it starts."""
    answers = {each.key: each.now for each in form.asked(given).questions}
    command = form.command(answers)
    assert isinstance(command, SaveHouseRule)
    return command


def test_house_rules_are_listed_by_kind_and_say_what_they_are(full: Path):
    marsh = TakenEntry(id="practice:marsh_born", copy_id="m")
    with SagaStore.open(full) as saga, saga.write() as tx:
        for who, name in (("alys", "Alys"), ("gunnar", "Gunnar")):
            tx.put(
                Character(
                    id=who, name=name, known=who == "alys", virtues_and_flaws=(marsh,)
                )
            )
    shown = view(full)
    assert [
        (rule.entry.cells[0], rule.line, rule.filed, rule.badge, rule.in_play)
        for rule in shown.rules
    ] == [
        ("Marsh-Born", "Minor Virtue: costs 1 point", "General  ·  PP", "Minor", True),
        ("Restless", "Free Flaw: no points", "Personality  ·  PP", "Free", True),
        ("Fen Lore", "General Ability", "PP", "", True),
        ("Second Sight: thing", "Supernatural Ability", "Magic  ·  PP", "", True),
        (
            "Call the Tide",
            "ReAq(Me, Co) Ritual  ·  Sight, Until the tide turns, Part",
            "HV",
            "Level 30",
            False,
        ),
    ]
    assert ("House Rules", "5") in [(f.label, f.value) for f in shown.summary.facts]
    every = {rule.entry.key: rule for rule in shown.rules}
    assert facts(every["practice:restless"]) == {
        "Category": "Personality",
        "Points": "Free Flaw: no points. May be taken more than once.",
        "Asks for": "place",
        "Source": "Practice Pack (Fen Tales, p. 1)",
    }
    assert facts(every["practice:fen_lore"])["Source"] == "Practice Pack, p. 1"
    assert facts(every["vale:tide"])["Source"] == "Vale"
    tide = every["vale:tide"].entry.details
    assert tide is not None
    assert (tide.abridged, tide.full_description) == (True, TIDE["text"])
    assert tide.passages[0].lead == "Out of play, because Vale is disabled."

    assert facts(every["practice:marsh_born"])["Held by"] == "Alys, Gunnar"
    seen = rules(full, Viewer("p1", "player"))
    assert facts(seen["practice:marsh_born"])["Held by"] == "Alys"
    assert not any(rule.entry.acts for rule in seen.values())
    listed = view(full, Viewer("p1", "player")).listed_rules
    assert (listed.acts, listed.entry_acts) == ((), ())


def test_one_this_version_cannot_read_says_so_beside_the_rest(full: Path):
    damage(full, "practice:fen_lore", {**FEN_LORE, "tidal": 3})
    every = rules(full)
    lore, marsh = every["practice:fen_lore"], every["practice:marsh_born"]
    assert (lore.line, lore.filed, lore.in_play) == ("Ability", "PP", False)
    assert lore.problem == "✘ This version can't read it"
    assert lore.entry.details is not None and marsh.entry.details is not None
    problem, mend = lore.entry.details.passages
    assert problem.lines == (
        "Ability: Fen Lore has something this version doesn't know.",
    )
    assert mend.lead == "Import a mended copy of the pack, or delete it."
    [why] = marsh.entry.details.passages
    assert why.lead == (
        "Out of play, because Practice Pack doesn't pass this version's checks."
    )
    form = EditHouseRuleForm(
        source_id=ids(full)["practice"], entry_id="practice:fen_lore"
    )
    with writer_on(full) as writer:
        request = asked(writer, full, form)
        assert not request.asked().questions and not request.asked().says
        said = "Fen Lore can't be edited, because this version"
        assert_refused_unchanged(writer, full, request.command({}), match=said)

        other = replace(form, entry_id=CULTURE["id"])
        assert not asked(writer, full, other).asked().questions


def test_an_ability_is_asked_only_what_its_type_has(path: Path):
    with writer_on(path) as writer:
        form = asked(writer, path, AddHouseRuleForm())
        assert "saving makes one for it: House Rules (HR)" in form.asked().says
        assert labels(form, {}) == ["Kind"]
        given: dict[str, Answer] = {"kind": "ability", "name": "Fen Lore"}
        common = ["Kind", "Name", "Type", "Needs experience", "Suggested specialties"]
        last = ["Page", "Description"]
        assert labels(form, given) == [*common, "Language", *last]
        assert filled(form, given).draft == AbilityDraft(
            name="Fen Lore", type="general", needs_experience=False, is_language=False
        )
        assert labels(form, {**given, "type": "arcane"}) == [*common, *last]
        given |= {
            "type": "supernatural",
            "specialties": " reeds, , causeways",
            "page": "7",
            "text": LONG,
            "summary": "Mist.",
        }
        virtue = ["Realm", "Also add its Supernatural Virtue", "The Virtue's size"]
        assert labels(form, given) == [*common, *virtue, *last, "Summary"]
        made = filled(form, given)
        assert made.draft == AbilityDraft(
            name="Fen Lore",
            type="supernatural",
            needs_experience=True,
            specialties=("reeds", "causeways"),
            realm="magic",
            page=7,
            text=LONG.strip(),
            summary="Mist.",
            virtue="major",
        )
        alone = filled(form, {**given, "with_virtue": False}).draft
        assert isinstance(alone, AbilityDraft) and alone.virtue is None
        for wrong, why in (
            ({"name": " "}, "✘ Give it a name."),
            ({"page": "vii"}, "✘ Page is a whole number, or nothing."),
            ({"page": "0"}, "✘ Page is a whole number, or nothing."),
            ({"summary": ""}, "✘ Write a Summary."),
            (
                {"summary": "M" * 751},
                "✘ The Summary is 751 characters. Keep it to 750.",
            ),
        ):
            assert form.asked({**given, **wrong}).problem == why
        assert isinstance(answer(writer, made), Applied)
        assert "Source" in labels(asked(writer, path, AddHouseRuleForm()), given)


def test_a_spell_is_asked_its_arts_and_any_range_a_book_may_print(path: Path):
    with writer_on(path) as writer:
        form = asked(writer, path, AddHouseRuleForm())
        given: dict[str, Answer] = {"kind": "spell", "name": "The Wandering Mist"}
        assert form.asked(given).problem == "Technique: choose one."
        given |= {
            "technique": "creo",
            "form": "auram",
            "requisites": (Ticked(value="mentem"), Ticked(value="auram")),
            "duration": OTHER,
            "duration_words": "Until sunrise",
        }
        arts = next(q for q in form.asked(given).questions if q.key == "requisites")
        assert arts.listing is not None and arts.ticked == "Mentem"
        assert {"creo", "auram"}.isdisjoint(arts.values)
        made = filled(form, given)
        assert made.draft == SpellDraft(
            name="The Wandering Mist",
            technique="creo",
            form="auram",
            requisites=("mentem",),
            level=5,
            range="Voice",
            duration="Until sunrise",
            target="Individual",
        )
        for wrong, why in (
            ({"level": 0}, "✘ Level is 1 or more."),
            ({"duration_words": ""}, "✘ Say which Duration."),
        ):
            assert form.asked({**given, **wrong}).problem == why
        assert isinstance(answer(writer, made), Applied)


def test_an_edit_starts_from_what_is_written_and_says_what_it_leaves(full: Path):
    sources = ids(full)
    with writer_on(full) as writer:

        def edit(source: str, entry_id: str) -> FormRequest:
            form = EditHouseRuleForm(source_id=sources[source], entry_id=entry_id)
            return asked(writer, full, form)

        sight = edit("practice", "practice:sight")
        assert not {"Kind", "Source", "Also add its Supernatural Virtue"} & {
            *labels(sight, {})
        }
        [kept] = sight.asked().passages
        assert "whether it takes a specialty and that it may have to" in kept.lead
        [less] = sight.asked({"type": "arcane"}).passages
        assert "Magic Resistance" not in less.lead

        tide = edit("vale", "vale:tide")
        start = {each.key: each.now for each in tide.asked().questions}
        assert start["duration"] == OTHER
        assert start["duration_words"] == TIDE["duration"]
        for form in (sight, tide):
            assert isinstance(answer(writer, filled(form, {})), Applied)
        with SagaReader.open(full) as saga:
            stored = [e for source in saga.saga_sources() for e in source.entries]
        assert all(each.entry == each.delivered for each in stored)

        more = filled(sight, {"specialties": "fens, rivers, especially fords"})
        assert isinstance(more.draft, AbilityDraft)
        assert more.draft.specialties == ("fens", "rivers, especially fords")

        short = filled(tide, {"text": "The tide comes in.", "level": 35})
        assert isinstance(answer(writer, short), Applied)
        with SagaReader.open(full) as saga:
            [now] = saga.saga_sources()[1].entries
        expected = {**TIDE, "text": "The tide comes in.", "level": 35}
        del expected["summary"]
        assert json.loads(now.entry) == expected

        ours = replace(NIGHT_LORE, is_language=True)
        source_id = sources["practice"]
        saving = SaveHouseRule(actor=Desk(), source_id=source_id, draft=ours)
        assert isinstance(answer(writer, saving), Applied)
        tongue = edit("practice", "practice:ab_night_lore")
        [kept] = tongue.asked({"type": "academic"}).passages
        assert kept.lead.startswith("This Ability has more than this box shows")


def test_deleting_asks_first_unless_it_would_be_refused(full: Path):
    source_id = ids(full)["practice"]
    marsh = TakenEntry(id="practice:marsh_born", copy_id="m")
    with SagaStore.open(full) as saga, saga.write() as tx:
        tx.put(Character(id="alys", name="Alys", virtues_and_flaws=(marsh,)))
    with writer_on(full) as writer:
        form = DeleteHouseRuleForm(source_id=source_id, entry_id="practice:restless")
        request = asked(writer, full, form)
        assert (request.title, request.confirm) == ("Delete Restless?", "Delete")
        says = "Restless leaves this saga. No character has it."
        assert request.asked().says == says
        assert isinstance(answer(writer, request.command({})), Applied)
        held = asked(writer, full, replace(form, entry_id=marsh.id))
        assert (held.title, held.asked().says) == ("Delete Marsh-Born", "")
        assert_refused_unchanged(writer, full, held.command({}), match="has it")
        with SagaReader.open(full) as saga:
            catalog = writer.catalog_for(saga)
            for gone in (form, replace(form, entry_id=marsh.id)):
                viewer = DESKTOP if gone is form else Viewer("p1", "player")
                assert gone.request(saga, viewer, catalog) is None


def test_a_virtue_or_flaw_reveals_inline_rule_rows_progressively(path: Path):
    with writer_on(path) as writer:
        form = asked(writer, path, AddHouseRuleForm())
        kind_q = form.asked().questions[0]
        assert [c.value for c in kind_q.choices] == [
            "virtue",
            "flaw",
            "ability",
            "spell",
            "weapon",
            "armor",
        ]
        given: dict[str, Answer] = {"kind": "virtue", "name": "Gift of the {craft}"}
        base = labels(form, given)
        assert "Choice 1" in base and "Choice 2" not in base
        assert "Modifier 1" in base and "Modifier 2" not in base
        assert "Granted Reputation 1" in base and "Granted Reputation 2" not in base
        assert "Creation experience" in base and "Spent on Ability types" not in base
        assert "Realm" not in base and "Different choice each time" not in base

        # Supernatural reveals Realm; Repeatable + Choice reveals Different choice.
        given |= {
            "size": "major",
            "category": "supernatural",
            "realm": "magic",
            "repeatable": True,
            "c1_kind": "ability",
            "c1_name": "craft",
            "c1_types": (Ticked(value="general"), Ticked(value="supernatural")),
            "c1_nolang": True,
            "c1_several": False,
            "c2_kind": "list",
            "c2_name": "season",
            "c2_opts": "Spring, Summer",
            "c3_kind": "words",
            "c3_name": "home",
        }
        with_choices = labels(form, given)
        assert "Realm" in with_choices
        assert "Different choice each time" in with_choices
        assert "Choice 4" in with_choices

        given |= {
            "m1_total": "ability",
            "m1_target": "chosen:craft",
            "m1_amount": 2,
            "m2_total": "soak",
            "m2_amount": -1,
        }
        with_mods = labels(form, given)
        assert "Modifier 1 target" in with_mods and "Modifier 2 target" not in with_mods
        assert "Modifier 3" in with_mods

        # Blanked granted Ability tick sub-form accepts chosen words blank or detail.
        tick_req = form.tick_request(given, "g_abilities", "ab_area_lore", ())
        tick_qs = tick_req.asked().questions
        assert any(q.key == "how" for q in tick_qs)
        chosen_tick = tick_req.command({"how": "chosen:home"})
        assert chosen_tick == Ticked(
            value="ab_area_lore", answers=(("chosen", "home"),)
        )
        fixed_tick = tick_req.command({"how": "fixed", "detail": "The Fen"})
        assert fixed_tick == Ticked(
            value="ab_area_lore", answers=(("detail", "The Fen"),)
        )

        given |= {
            "g_abilities": (Ticked(value="ab_awareness"), chosen_tick, fixed_tick),
            "g_entries": (Ticked(value="vf_second_sight"),),
            "r1_type": "table_reputation_local",
            "r1_standing": "bad",
            "r1_score": 2,
            "r1_content": "Marsh-wanderer",
            "cxp": 30,
            "cxp_types": (Ticked(value="general"),),
            "opens_martial": True,
            "opens_academic": False,
            "opens_arcane": True,
            "hermetic": "trained",
            "no_untrained": True,
            "bars_pos_rep": True,
            "allowed_for": (Ticked(value="magus"), Ticked(value="companion")),
            "text": "Blessed by the fen.",
        }
        made = filled(form, given)
        assert made.draft == VirtueFlawDraft(
            kind="virtue",
            name="Gift of the {craft}",
            size="major",
            category="supernatural",
            realm="magic",
            repeatable=True,
            different_choice=True,
            text="Blessed by the fen.",
            blanks=(
                BlankDraft(
                    name="craft",
                    kind="ability",
                    types=("general", "supernatural"),
                    no_languages=True,
                ),
                BlankDraft(name="season", kind="list", options=("Spring", "Summer")),
                BlankDraft(name="home", kind="words"),
            ),
            modifiers=(
                ModifierDraft(total="ability", chosen="craft", amount=2),
                ModifierDraft(total="soak", amount=-1),
            ),
            granted_abilities=(
                GivenAbilityDraft(id="ab_awareness"),
                GivenAbilityDraft(id="ab_area_lore", chosen="home"),
                GivenAbilityDraft(id="ab_area_lore", detail="The Fen"),
            ),
            granted_entries=("vf_second_sight",),
            granted_reputations=(
                GivenReputationDraft(
                    type="table_reputation_local",
                    bad=True,
                    score=2,
                    content="Marsh-wanderer",
                ),
            ),
            creation_xp=CreationXpDraft(xp=30, ability_types=("general",)),
            opens=("abtype_martial", "abtype_arcane"),
            hermetic_magic="trained",
            no_untrained_use=True,
            bars_positive_reputation=True,
            allowed_types=("magus", "companion"),
        )
        for wrong, why in (
            ({"c1_name": "Bad Name"}, "✘ Choice names use lower-case words."),
            ({"c2_name": "craft"}, "✘ Each choice needs a name of its own."),
            ({"c2_opts": " , "}, "✘ Give Choice 2 at least one option."),
            ({"m1_amount": 0}, "✘ Modifier amount can't be 0."),
            ({"r1_score": 0}, "✘ Reputation score is 1 or more."),
            ({"r1_content": "  "}, "✘ Say what the Reputation is known for."),
            (
                {"cxp_types": ()},
                "✘ Choose at least one Ability type for creation experience.",
            ),
        ):
            assert form.asked({**given, **wrong}).problem == why
        assert isinstance(answer(writer, made), Applied)


def test_editing_a_pack_virtue_preserves_unexposed_fields_and_allows_kind_switch(
    tmp_path: Path, path: Path
):
    rich = {
        **MARSH_BORN,
        "id": "practice:warden",
        "name": "Warden of the {pass}",
        "category": "social_status",
        "status_class": "rights_of_men",
        "modifiers": [{"total": "burden", "amount": 1}],
        "blanks": [
            {
                "name": "pass",
                "kind": "words",
                "starts": "High Pass",
                "tells_apart": False,
            }
        ],
        "not_applied": [
            {
                "effect": "Sworn to guard the pass.",
                "at_table": "Handled by the troupe.",
            }
        ],
    }
    with_sources(
        path, tmp_path, ("PP", "Practice Pack", pack(tmp_path, rich, FEN_LORE))
    )
    source_id = ids(path)["practice"]
    with writer_on(path) as writer:
        form = asked(
            writer,
            path,
            EditHouseRuleForm(source_id=source_id, entry_id="practice:warden"),
        )
        assert "Kind" in labels(form, {})
        [kept] = form.asked().passages
        assert kept.lead.startswith(
            "Its Content pack gives this Virtue more than this box shows:"
        )
        assert "Social Status class" in kept.lead
        assert "what of its text is left to you" in kept.lead

        # Unchanged round-trip preserves delivered JSON byte-for-byte.
        assert isinstance(answer(writer, filled(form, {})), Applied)
        with SagaReader.open(path) as saga:
            warden = next(
                e for e in saga.saga_sources()[0].entries if e.id == "practice:warden"
            )
        assert warden.entry == warden.delivered

        # Switching Kind to Flaw and renaming blank preserves starts/tells_apart.
        edited = filled(
            form,
            {
                "kind": "flaw",
                "name": "Warden of the {place}",
                "c1_name": "place",
            },
        )
        assert isinstance(answer(writer, edited), Applied)
        with SagaReader.open(path) as saga:
            saved = json.loads(
                next(
                    e.entry
                    for e in saga.saga_sources()[0].entries
                    if e.id == "practice:warden"
                )
            )
        assert saved["kind"] == "flaw"
        assert saved["status_class"] == "rights_of_men"
        assert saved["modifiers"] == rich["modifiers"]
        assert saved["blanks"] == [
            {
                "name": "place",
                "kind": "words",
                "starts": "High Pass",
                "tells_apart": False,
            }
        ]

    # Out-of-play source Virtue keeps unlisted grants, modifier targets, spell_mastery,
    # unexposed house blank most_alike, and advanced creation_xp intact on prose edit.
    off_ab = {**FEN_LORE, "id": "vale:ab_marsh", "name": "Marsh Craft: {fen}"}
    off_vf = {**MARSH_BORN, "id": "vale:vf_kin", "name": "Fen Kin"}
    off_or_cat = {
        **MARSH_BORN,
        "id": "vale:vf_dual",
        "name": "Dual Nature",
        "or_categories": ["story"],
    }
    off_cat = {
        **MARSH_BORN,
        "id": "vale:vf_split",
        "name": "Split Heritage",
        "most_copies": None,
        "most_alike": 1,
        "blanks": [
            {
                "name": "house",
                "kind": "house",
                "or_none": "None",
                "leaves_out": ["house_criamon"],
            }
        ],
        "facts": [
            {
                "name": "created_as_another_house",
                "house": "house_criamon",
                "chosen": "house",
            }
        ],
    }
    off_main = {
        **MARSH_BORN,
        "id": "vale:vf_elder",
        "name": "Fen Elder",
        "blanks": [
            {"name": "craft", "kind": "ability", "types": ["spell_mastery", "arcane"]},
        ],
        "modifiers": [
            {
                "total": "ability",
                "target": "vale:ab_marsh",
                "detail": "Reeds",
                "amount": 2,
            }
        ],
        "grants": {
            "abilities": [
                {"id": "vale:ab_marsh", "detail": "Reeds"},
                {"id": "ab_awareness"},
            ],
            "entries": [{"id": "vale:vf_split"}, {"id": "vf_second_sight"}],
        },
        "creation_xp": {
            "xp": 20,
            "ability_types": ["spell_mastery"],
            "abilities": [{"id": "vale:ab_marsh", "detail": "Reeds"}],
        },
    }
    with_sources(
        path,
        tmp_path,
        (
            "HV",
            "The Vale",
            pack(tmp_path, off_ab, off_vf, off_or_cat, off_cat, off_main, name="vale"),
        ),
    )
    vale_id = ids(path)["vale"]
    with writer_on(path) as writer:
        assert isinstance(
            answer(
                writer, SwitchSource(actor=Desk(), source_id=vale_id, in_play=False)
            ),
            Applied,
        )
        dual_form = asked(
            writer,
            path,
            EditHouseRuleForm(source_id=vale_id, entry_id="vale:vf_dual"),
        )
        assert "Different choice each time" not in labels(
            dual_form, {"repeatable": True}
        )
        assert isinstance(
            answer(writer, filled(dual_form, {"repeatable": True})), Applied
        )
        split_form = asked(
            writer,
            path,
            EditHouseRuleForm(source_id=vale_id, entry_id="vale:vf_split"),
        )
        assert "Different choice each time" in labels(split_form, {})
        assert isinstance(
            answer(writer, filled(split_form, {"text": "Dual nature."})), Applied
        )
        off_form = asked(
            writer,
            path,
            EditHouseRuleForm(source_id=vale_id, entry_id="vale:vf_elder"),
        )
        assert "Creation experience" not in labels(off_form, {})
        # Prose edit keeps unlisted grants in original position (no rule change).
        prose_cmd = filled(off_form, {"text": "Elder of the fen."})
        assert prose_cmd.confirm_at is None
        assert isinstance(answer(writer, prose_cmd), Applied)
        with SagaReader.open(path) as saga:
            entries_by_id = {
                e.id: json.loads(e.entry)
                for s in saga.saga_sources()
                if s.id == vale_id
                for e in s.entries
            }
        assert entries_by_id["vale:vf_dual"]["most_alike"] is None
        assert entries_by_id["vale:vf_split"]["most_alike"] == 1
        saved_off = entries_by_id["vale:vf_elder"]
        assert (saved_off["text"], saved_off["modifiers"], saved_off["grants"]) == (
            "Elder of the fen.",
            off_main["modifiers"],
            off_main["grants"],
        )
        assert (
            saved_off["creation_xp"],
            saved_off["blanks"][0]["types"],
        ) == (off_main["creation_xp"], ["spell_mastery", "arcane"])


def test_editing_a_held_house_rule_warns_and_confirms_only_on_rule_changes(full: Path):
    source_id, vale_id = ids(full)["practice"], ids(full)["vale"]
    marsh = TakenEntry(id="practice:marsh_born", copy_id="m")
    lore = AbilityXp(id="practice:fen_lore", xp=5)
    tide = TakenEntry(id="vale:tide")
    with SagaStore.open(full) as saga, saga.write() as tx:
        tx.put(
            Character(
                id="alys",
                name="Alys",
                known=True,
                virtues_and_flaws=(marsh,),
                abilities=(lore,),
                spells=(tide,),
            )
        )
        tx.put(
            Character(
                id="gunnar",
                name="Gunnar",
                known=False,
                storyguide_id="sg1",
                virtues_and_flaws=(marsh,),
                abilities=(lore,),
            )
        )
    with writer_on(full) as writer:
        request = asked(
            writer,
            full,
            EditHouseRuleForm(source_id=source_id, entry_id="practice:marsh_born"),
        )
        advice = request.asked().advice
        assert advice.startswith("☞ Characters have Marsh-Born") and "Alys" in advice
        assert "Gunnar" not in advice and "another storyguide" in advice.lower()
        assert "characters In Play keep what they have." in advice

        prose_answers = {
            each.key: each.now for each in request.asked({"text": "Revised."}).questions
        }
        prose_built = request.command(prose_answers)
        assert isinstance(prose_built, SaveHouseRule) and prose_built.confirm_at is None
        assert isinstance(answer(writer, prose_built), Applied)

        request2 = asked(
            writer,
            full,
            EditHouseRuleForm(source_id=source_id, entry_id="practice:marsh_born"),
        )
        rule_answers = {
            each.key: each.now for each in request2.asked({"size": "major"}).questions
        }
        confirm_form = request2.command(rule_answers)
        assert isinstance(confirm_form, ConfirmHouseRuleEdit)
    with SagaStore.open(full) as saga, saga.write() as tx:
        tx.put(
            Character(id="beryl", name="Beryl", known=True, virtues_and_flaws=(marsh,))
        )
    with writer_on(full) as writer:
        confirm_req = asked(writer, full, confirm_form)
        assert (confirm_req.title, confirm_req.confirm) == (
            "Save changes to Marsh-Born?",
            "Save anyway",
        )
        says = confirm_req.asked().says
        assert says.startswith("Characters already have Marsh-Born:")
        assert {"• Alys", "• Beryl", "• A character another storyguide runs"} <= {
            line.strip() for line in says.splitlines()
        }
        assert (
            "characters In Play keep what they have." in says and "Gunnar" not in says
        )
        confirmed_cmd = confirm_req.command({})
        assert (
            isinstance(confirmed_cmd, SaveHouseRule)
            and confirmed_cmd.confirm_at is not None
        )
        assert isinstance(answer(writer, confirmed_cmd), Applied)

        for src, eid, title, change in (
            (source_id, "practice:fen_lore", "Fen Lore", {"type": "arcane"}),
            (vale_id, "vale:tide", "Call the Tide", {"level": 35}),
        ):
            req = asked(writer, full, EditHouseRuleForm(source_id=src, entry_id=eid))
            assert f"☞ Characters have {title}" in req.asked().advice
            ans = {q.key: q.now for q in req.asked(change).questions}
            confirm = req.command(ans)
            assert isinstance(confirm, ConfirmHouseRuleEdit)
            c_req = asked(writer, full, confirm)
            assert c_req.title == f"Save changes to {title}?"
            assert isinstance(answer(writer, c_req.command({})), Applied)
