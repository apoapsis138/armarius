"""What every Command that changes one character does alike: what it refuses,
what it saves, what its words and checks may tell, and that a form previews
what it writes."""

from __future__ import annotations

import gc
import re
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace
from inspect import isabstract
from pathlib import Path
from typing import Any, ClassVar

import pytest
from conftest import assert_refused_unchanged, new_saga, ref, writer_on
from creation_kit import LATER, MAKING, P48, drawn, held, send

from armarius.catalog import MythicCompanionKind
from armarius.commands import (
    AggravateLingeringInjury,
    Applied,
    AwardConfidence,
    BuyCharacteristics,
    ChangeVirtuesAndFlaws,
    ChooseHouse,
    ChooseMythicKind,
    ChooseTradition,
    Command,
    ConsumeVisPawn,
    DeclareLabSeasons,
    Desk,
    DrawOnReserves,
    DropVirtueOrFlaw,
    LowerTeacherScores,
    NoteDeed,
    RaiseConfidenceScore,
    RecordsRead,
    RefundCreationXp,
    RenameAbility,
    SetCreationXp,
    SetDefaultPlan,
    SetMagicalAid,
    SingleWriter,
    SpendCreationXp,
    Take,
    TakeStartingSpell,
    TakeStartingSpells,
    XpSpend,
)
from armarius.commands.character_command import CharacterCommand, ChecksOf
from armarius.commands.permissions import PERMISSIONS
from armarius.port.forms import Answer, FormRequest
from armarius.port.houses import EditHouseForm, StatusVirtueForm, told
from armarius.port.traditions import ChooseTraditionForm
from armarius.records import (
    Activity,
    Character,
    Covenant,
    PlanSubject,
    PlayState,
    Secret,
    TakenEntry,
)
from armarius.rules import NO_AURA, Check, DeedFor, RuleContext
from armarius.seats import DESKTOP
from armarius.store import SagaReader

RANK = TakenEntry(id="vf_rank", copy_id="rank")
EX_MISC, BEASTS = "house_ex_miscellanea", "tradition_beast_masters"


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    other = replace(MAKING, id="other", name="Bea")
    return new_saga(tmp_path, replace(MAKING, virtues_and_flaws=(RANK,)), other)


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path, catalog=drawn()) as single:
        single.admit("ana", "player")
        yield single


#: One change of each kind that its rule refuses, and the rule's own words.
REFUSED: tuple[tuple[type[CharacterCommand], dict[str, Any], str], ...] = (
    (BuyCharacteristics, {"scores": {}}, "That isn't a Characteristic."),
    (
        SetDefaultPlan,
        {
            "activity": Activity(
                name="exposure", subjects=(PlanSubject(ability_id="vf_rank"),)
            )
        },
        "The catalog has no such Ability.",
    ),
    (ChooseHouse, {"house": "vf_rank"}, "The catalog has no such House."),
    (
        ChooseTradition,
        {"tradition_id": "vf_rank"},
        "The catalog has no such magical tradition.",
    ),
    (
        ChooseMythicKind,
        {"kind": "vf_rank"},
        "The catalog has no such kind of Mythic Companion.",
    ),
    (DropVirtueOrFlaw, {"copy_id": "x"}, "They don't have that Virtue or Flaw."),
    (ChangeVirtuesAndFlaws, {}, "There is nothing to take or drop."),
    (
        SpendCreationXp,
        {"budget": LATER, "target": "vf_rank", "amount": 5},
        "The catalog has no such Art or Ability.",
    ),
    (SetCreationXp, {"budget": LATER, "spends": ()}, "No Art or Ability was named."),
    (
        TakeStartingSpell,
        {"budget": "x", "spell": "spell_5"},
        "The catalog has no such creation budget.",
    ),
    (
        TakeStartingSpells,
        {"budget": LATER, "spells": (), "within_focus": frozenset({"spell_5"})},
        "A spell within their Focus isn't one of those taken.",
    ),
    (
        DeclareLabSeasons,
        {"budget": "x", "age": 20, "seasons": 1},
        "The catalog has no such creation budget.",
    ),
    (RefundCreationXp, {"line": 0}, "The creation ledger has no such line."),
    (
        RenameAbility,
        {"target": "ignem", "detail": "", "to": ""},
        "An Art can't be given another name.",
    ),
    (
        RaiseConfidenceScore,
        {"note": " "},
        "Say which story event raised the Confidence Score.",
    ),
    (
        AwardConfidence,
        {"points": 1, "bonus": 2},
        "An award has at most one bonus point.",
    ),
    (
        NoteDeed,
        {
            "deed": "Slew a dragon",
            "to": DeedFor(content="Brave", type="table_reputation_local", bad=False),
        },
        "Darius has no such Reputation.",
    ),
    (
        LowerTeacherScores,
        {"year": 1215, "scores": ()},
        "Darius is still being made, so their own seasons say their scores.",
    ),
    (DrawOnReserves, {}, "Darius is still In Creation and can't tire."),
    (
        AggravateLingeringInjury,
        {},
        "Darius is still In Creation and can't be hurt.",
    ),
    (
        ConsumeVisPawn,
        {"lot_id": "v"},
        "Darius is In Creation, so no season asks for vis yet.",
    ),
    (SetMagicalAid, {"aid": None}, "Darius is still In Creation and can't be hurt."),
)


def _kinds(base: type[CharacterCommand]) -> Iterator[type[CharacterCommand]]:
    for kind in base.__subclasses__():
        if not isabstract(kind) and kind.__module__.startswith("armarius."):
            yield kind
        yield from _kinds(kind)


def test_every_kind_is_asked_what_it_refuses():
    # `slots=True` makes each class twice, and the first may not be gone yet.
    gc.collect()
    assert {each[0] for each in REFUSED} == {*_kinds(CharacterCommand)}


@pytest.mark.parametrize(
    ("command", "asked", "words"), REFUSED, ids=[each[0].__name__ for each in REFUSED]
)
def test_what_a_rule_refuses_or_was_not_read_changes_nothing(
    path: Path,
    writer: SingleWriter,
    command: type[CharacterCommand],
    asked: Mapping[str, Any],
    words: str,
):
    by_rule = assert_refused_unchanged(
        writer, path, lambda: send(writer, path, command, actor=Desk(), **asked)
    )
    assert by_rule.words == words
    unread = command(actor=Desk(), read=RecordsRead({}), character_id="ch", **asked)
    confidence = command in (AwardConfidence, RaiseConfidenceScore)
    before = "its Confidence changed" if confidence else "this step"
    refused = assert_refused_unchanged(writer, path, unread)
    assert refused.words == f"'ch' wasn't read before {before}."
    # Naming someone else would keep the Diary's line from their storyguide.
    _, read = held(path)
    both = replace(unread, read=RecordsRead({**read.versions, "other": 1}))
    refused = assert_refused_unchanged(writer, path, both)
    assert refused.words == f"{command.called} reads its own character and nobody else."


@pytest.mark.parametrize(
    ("command", "asked", "saved", "told_step"),
    [
        (BuyCharacteristics, {"scores": {"strength": 0}}, False, "Characteristics"),
        (ChooseHouse, {"house": None}, False, None),
        (ChooseTradition, {}, False, None),
        (ChooseMythicKind, {"kind": None}, False, None),
        (
            SetCreationXp,
            {"budget": LATER, "spends": (XpSpend(target="ab_swim", amount=0),)},
            False,
            "Later Life",
        ),
        (
            ChangeVirtuesAndFlaws,
            {"takes": (Take(entry=ref("vf_rank"), instead_of="rank"),)},
            True,
            "Virtues",
        ),
    ],
)
def test_a_change_that_leaves_them_as_they_were(
    path: Path,
    writer: SingleWriter,
    command: type[Command],
    asked: Mapping[str, Any],
    saved: bool,
    told_step: str | None,
):
    """Only Virtues and Flaws taken again have their Diary entry all the
    same. How they stand is told either way: `told_step` is one of the steps,
    or None where no check is told."""
    was, read = held(path)
    result = send(writer, path, command, **asked)
    assert isinstance(result, Applied)
    now, read_after = held(path)
    assert now == was
    steps = {check.step for check in result.checks}
    assert told_step in steps if told_step else not steps
    assert (result.event is not None, read_after != read) == (saved, saved)
    with SagaReader.open(path) as saga:
        assert [entry.words for entry in saga.diary()] == (
            ["Rank became Rank for Darius."] if saved else []
        )


told_to: list[Character] = []


def _told(context: RuleContext) -> Check:
    told_to.append(context.character)
    return Check(step="Ours", mark="✔", words="Seen.", citation=P48)


@dataclass(frozen=True, slots=True, kw_only=True)
class _Muse(CharacterCommand):
    checks: ClassVar[ChecksOf[RuleContext]] = (_told,)

    def changed(self, context: RuleContext) -> Character:
        return replace(context.character, concept="Muse")

    def said(self, before: RuleContext, after: RuleContext) -> str:
        told_to.extend((before.character, after.character))
        return "Set."


def _anyone(*_: object) -> bool:
    return True


@pytest.mark.parametrize("state", ["In Creation", "In Play"])
def test_checks_and_words_have_only_what_whoever_plays_them_may_read(
    tmp_path: Path, state: PlayState
):
    """What the storyguide keeps from the player is in the Diary's words and
    the answer for no one. One In Play is told no checks."""
    hidden = Covenant(id="hidden", name="Unknown", storyguide_id="host")
    whole = replace(
        MAKING,
        play_state=state,
        storyguide_id="host",
        covenant_id="hidden",
        secrets=(Secret(id="s", title="Lineage", text="Merinita's."),),
    )
    path = new_saga(tmp_path, hidden, whole)
    told_to.clear()
    allowed: dict[Any, Any] = {**PERMISSIONS, _Muse: _anyone}
    with writer_on(path, permissions=allowed) as writer:
        result = send(writer, path, _Muse, actor=Desk())
    assert isinstance(result, Applied)
    assert held(path)[0] == replace(whole, concept="Muse")
    before = replace(MAKING, play_state=state)
    after = replace(before, concept="Muse")
    making = state == "In Creation"
    assert [check.step for check in result.checks] == ["Ours"] * making
    assert told_to == [*[after] * making, before, after]


def _by_order(who: Character) -> str:
    """All of them, with each random copy id known by when it first comes."""
    ids: dict[str, str] = {}
    return re.sub(
        "[0-9a-f]{32}",
        lambda found: ids.setdefault(found[0], f"copy {len(ids)}"),
        repr(who),
    )


@pytest.mark.parametrize(
    ("form", "who", "given"),
    [
        (
            EditHouseForm(character_id="ch"),
            {"type": "magus"},
            {"house": EX_MISC, "tradition": BEASTS},
        ),
        (
            ChooseTraditionForm(character_id="ch"),
            {"type": "magus", "house": EX_MISC},
            {"tradition": BEASTS},
        ),
        (
            StatusVirtueForm(character_id="ch"),
            {"type": "Mythic Companion"},
            {"kind": "kind_nephilim"},
        ),
    ],
    ids=["house", "tradition", "kind"],
)
def test_a_form_previews_what_its_save_writes(
    tmp_path: Path,
    form: EditHouseForm | ChooseTraditionForm | StatusVirtueForm,
    who: Mapping[str, Any],
    given: Mapping[str, Answer],
):
    was = replace(MAKING, **who)
    path = new_saga(tmp_path, was)
    catalog = drawn()
    with SagaReader.open(path) as saga:
        request = form.request(saga, DESKTOP, catalog)
        before = RuleContext(
            saga=saga.info(), character=was, aura=NO_AURA, catalog=catalog
        )
    assert isinstance(request, FormRequest)
    answers = {
        each.key: "wolves" if each.label == "Minor Magical Focus" else each.now
        for each in request.asked(given).questions
    }
    asked = request.asked(answers)
    assert not asked.problem
    command = request.command(answers)
    assert isinstance(command, CharacterCommand)
    with writer_on(path, catalog=catalog) as writer:
        assert isinstance(writer.submit(command).result(10), Applied)
    saved = held(path)[0]
    assert _by_order(command.changed(before)) == _by_order(saved)
    kind = catalog.get(str(given.get("kind", "")))
    of_kind = kind if isinstance(kind, MythicCompanionKind) else None
    written = list(told(before, saved, of_kind))
    assert written and asked.says.splitlines()[: len(written)] == written
