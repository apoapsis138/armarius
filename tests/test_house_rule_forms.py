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
    Desk,
    SaveHouseRule,
    SingleWriter,
    SpellDraft,
    SwitchSource,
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
from armarius.port.house_rules import OTHER
from armarius.records import Character, TakenEntry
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
    assert [(f.label, f.value) for f in shown.summary.facts][1] == ("House Rules", "5")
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
