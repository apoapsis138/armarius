"""The core's port for the desktop: what a sheet shows a viewer, section by
section, and the questions a change asks before it becomes one Command."""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from pathlib import Path

import pytest

from armarius import ROOT
from armarius.catalog import DE_BOOK, Citation, load_definitive_edition
from armarius.commands import Applied, Desk, SingleWriter
from armarius.port import (
    SECTIONS,
    Entry,
    Question,
    SectionView,
    character_sheet,
    switch_rule,
)
from armarius.records import AbilityXp, ArtXp, Character, SagaInfo, TakenEntry
from armarius.rules import Line, RuleContext, SeededDice, is_on
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader, SagaStore

INFO = SagaInfo(name="Durenmar", year=1220, season="Spring")
CATALOG = load_definitive_edition()
PORT = ROOT / "armarius" / "port"
_DOCUMENTED = ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef
#: A markup tag ([b], </i>), the markup module, or a 5.x layout hint.
DRAWING = re.compile(
    r"\[/?[a-z]+\]|</?[a-z]+>|\bmarkup\b|\b(cards|anchor|inspector)\b",
    re.IGNORECASE,
)

#: Creo 5, Ignem 10 and Stamina 1, so Pilum of Fire is cast at 16 with no
#: aura (DE p. 213). 30 experience points is an Ability score of 3 (DE p. 49).
#: The catalog has no such spell as the second.
FLAMMA = Character(
    id="ch-flamma",
    name="Flamma",
    concept="Fire maga",
    known=True,
    stamina=1,
    arts=(ArtXp(art="creo", xp=15), ArtXp(art="ignem", xp=55)),
    abilities=(AbilityXp(id="ab_awareness", xp=30, specialty="searching"),),
    spells=(TakenEntry(id="spell_pilum_of_fire"), TakenEntry(id="spell_from_a_pack")),
    virtues_and_flaws=(
        TakenEntry(id="vf_major_magical_focus", detail="fire"),
        TakenEntry(id="vf_tough"),
    ),
)


#: Another storyguide's, and not yet known to the troupe.
HIDDEN = Character(id="ch-hidden", name="Umbra", storyguide_id="seat-beta")
#: Ana's own character, with notes only she and its storyguide may read.
PLAYED = Character(
    id="ch-played", name="Ana's maga", owner="ana", private_notes="Fears fire."
)


def _notes(context: RuleContext) -> SectionView:
    """A section a feature adds, showing a field not everyone may read."""
    return SectionView(
        title="Notes", entries=(Entry(label=context.character.private_notes),)
    )


def _cited(page: int) -> Citation:
    return Citation(book=DE_BOOK, page=page, verified=True)


def _line(source_id: str, label: str, amount: int, page: int) -> Line:
    return Line(source_id=source_id, label=label, amount=amount, citation=_cited(page))


@pytest.fixture
def saga(tmp_path: Path) -> Iterator[SagaReader]:
    path = tmp_path / "Durenmar.armarius"
    with SagaStore.create(path, INFO) as store, store.write() as tx:
        for record in (FLAMMA, HIDDEN, PLAYED):
            tx.put(record)
    with SagaReader.open(path) as reader:
        yield reader


def test_a_sheet_shows_each_kind_with_its_page_and_its_worked_total(
    saga: SagaReader,
) -> None:
    sheet = character_sheet(saga, DESKTOP, "ch-flamma", CATALOG)

    assert sheet is not None
    assert (sheet.name, sheet.subtitle) == ("Flamma", "Fire maga")
    abilities, virtues, spells = sheet.sections
    assert abilities == SectionView(
        title="Abilities",
        entries=(Entry(label="Awareness", value="3", citation=_cited(161)),),
    )
    assert virtues == SectionView(
        title="Virtues and Flaws",
        entries=(
            Entry(
                label="Major Magical Focus (fire)",
                value="Major Virtue",
                citation=_cited(94),
            ),
            Entry(label="Tough", value="Minor Virtue", citation=_cited(113)),
        ),
    )
    assert spells.title == "Spells"
    pilum, unknown = spells.entries
    assert (pilum.label, pilum.value) == ("Pilum of Fire", "Creo Ignem 20")
    assert pilum.citation == _cited(344)
    assert pilum.breakdown is not None
    assert pilum.breakdown.total == 16
    assert pilum.breakdown.lines == (
        _line("creo", "Creo", 5, 213),
        _line("ignem", "Ignem", 10, 213),
        _line("stamina", "Stamina", 1, 213),
    )
    # Kept and shown as it was saved, never dropped.
    assert unknown == Entry(label="spell_from_a_pack", value="Not in the catalog")


def test_a_viewer_is_shown_only_the_sheets_and_sections_they_may_read(
    saga: SagaReader, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(SECTIONS, "private_notes", _notes)
    ana, ben = Viewer("ana", "player"), Viewer("ben", "player")

    # The host is told no more of another storyguide's than of none at all.
    assert character_sheet(saga, DESKTOP, "ch-hidden", CATALOG) is None
    assert character_sheet(saga, DESKTOP, "ch-nobody", CATALOG) is None
    mine = character_sheet(saga, ana, "ch-played", CATALOG)
    theirs = character_sheet(saga, ben, "ch-played", CATALOG)
    assert mine is not None
    assert theirs is not None
    assert mine.sections[-1] == SectionView(
        title="Notes", entries=(Entry(label="Fears fire."),)
    )
    assert [section.title for section in theirs.sections] == [
        "Abilities",
        "Virtues and Flaws",
        "Spells",
    ]


def test_a_forms_answers_become_one_command_the_writer_applies(
    saga: SagaReader,
) -> None:
    request = switch_rule(saga.info(), "magical_focus", Desk())
    assert request.questions == (
        Question(key="on", label="Use Magical Focus", kind="yes_no", now=True),
    )

    # Nothing is asked of the writer until every answer is in and of its kind.
    for answers in ({}, {"on": "no"}, {"on": False, "more": 1}):
        with pytest.raises(ValueError, match="Magical Focus"):
            request.command(answers)
    writer = SingleWriter(saga.path, dice=SeededDice(1220))
    try:
        result = writer.submit(request.command({"on": False})).result(timeout=10)
    finally:
        writer.close()

    assert isinstance(result, Applied)
    assert not is_on(saga.info(), "magical_focus")


def test_the_port_names_nothing_of_how_it_is_drawn() -> None:
    """No markup, and none of the layout hints 5.x's forms carried (ADR
    0051); `tests/test_import_contracts.py` keeps Qt out of the whole core."""
    found: list[str] = []
    modules = sorted(PORT.rglob("*.py"))
    assert modules
    for path in modules:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        docstrings = {
            id(node.body[0].value)
            for node in ast.walk(tree)
            if isinstance(node, _DOCUMENTED)
            and node.body
            and isinstance(node.body[0], ast.Expr)
        }
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom | ast.Import):
                names = [node.module or "" if isinstance(node, ast.ImportFrom) else ""]
                names += [alias.name for alias in node.names]
                said = " ".join(names)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                said = "" if id(node) in docstrings else node.value
            else:
                said = " ".join(
                    str(getattr(node, name, ""))
                    for name in ("id", "attr", "arg", "name")
                )
            if DRAWING.search(said):
                found.append(f"{path.name}:{getattr(node, 'lineno', 0)}: {said!r}")

    assert not found, "\n".join(found)
