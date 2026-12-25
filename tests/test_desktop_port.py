"""The core's port for the desktop: what a sheet shows a viewer, section by
section, and the questions a change asks before it becomes one Command."""

from __future__ import annotations

import ast
import re
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import new_saga

from armarius import ROOT
from armarius.catalog import (
    DE_BOOK,
    Catalog,
    Citation,
    Modifier,
    Spell,
    VirtueOrFlaw,
    load_definitive_edition,
)
from armarius.commands import Applied, Desk, Refused, SingleWriter
from armarius.port import (
    SECTIONS,
    Answer,
    Asked,
    Choice,
    Entry,
    Fact,
    FormRequest,
    Group,
    LedgerLine,
    Question,
    RefundCreationForm,
    Section,
    SectionView,
    SheetView,
    SpendCreationForm,
    Summary,
    character_sheet,
    switch_rule,
)
from armarius.records import (
    AbilityXp,
    ArtXp,
    Character,
    Covenant,
    CreationSpend,
    Grant,
    Secret,
    TakenEntry,
)
from armarius.rules import Line, RuleContext, SeededDice, is_on
from armarius.seats import DESKTOP, FIELDS, Field, Viewer
from armarius.store import SagaReader, export_saga

CATALOG = load_definitive_edition()
PORT = ROOT / "armarius" / "port"
_DOCUMENTED = ast.Module | ast.ClassDef | ast.FunctionDef | ast.AsyncFunctionDef
#: A markup tag ([b], </i>, <span class="dim">), or the markup module or a
#: 5.x layout hint as a word of its own or one part of a name.
DRAWING = re.compile(
    r"\[/?[a-z]+[^\]]*\]|</?[a-z]+[^>]*>"
    r"|(?<![a-z])(markup|cards|anchor|inspector)(?![a-z])",
    re.IGNORECASE,
)

#: A bonus to an Ability or an Art is added to its score wherever it is used
#: (DE pp. 30, 105).
KEENS_CATALOG = Catalog(
    {
        **CATALOG.entries,
        "vf_keen": VirtueOrFlaw(
            id="vf_keen",
            name="Keen",
            citation=Citation(book="The Troupe's Pack", page=7, verified=False),
            kind="virtue",
            size="minor",
            category="general",
            modifiers=(
                Modifier(total="ability", target="ab_awareness", amount=2),
                Modifier(total="art", target="creo", amount=3),
            ),
        ),
    }
)
KEEN = Character(
    id="ch-keen",
    name="Keen",
    type="magus",
    abilities=(AbilityXp(id="ab_awareness", xp=30),),
    arts=(ArtXp(art="creo", xp=15),),
    virtues_and_flaws=(TakenEntry(id="vf_keen"),),
)

#: Creo 5, Ignem 10 and Stamina 1, so Pilum of Fire is cast at 16 with no
#: aura (DE p. 213). 35 experience points is an Ability score of 3, which
#: costs 30, and a score of 4 costs 50 (DE p. 49, Advancement Table).
#: The catalog has no such spell as the second, and no such Ability as the
#: last two, which only what fills their blank tells apart.
FLAMMA = Character(
    id="ch-flamma",
    name="Flamma",
    concept="Fire maga",
    known=True,
    type="magus",
    house="house_flambeau",
    year_of_birth=1185,
    covenant_id="cov-known",
    stamina=1,
    arts=(ArtXp(art="creo", xp=15), ArtXp(art="ignem", xp=55)),
    abilities=(
        AbilityXp(id="ab_pack_lore", detail="Rhine", xp=30),
        AbilityXp(id="ab_artes_liberales", xp=30, specialty="astronomy"),
        AbilityXp(id="ab_pack_lore", detail="Normandy", xp=15),
        AbilityXp(id="ab_awareness", xp=35, specialty="searching"),
    ),
    spells=(
        TakenEntry(id="spell_pilum_of_fire"),
        TakenEntry(id="spell_from_a_pack"),
        TakenEntry(id="spell_weave"),
    ),
    virtues_and_flaws=(
        TakenEntry(id="vf_major_magical_focus", detail="fire"),
        TakenEntry(
            id="vf_tough",
            copy_id="c-tough",
            grant=Grant(
                by="house_flambeau",
                by_house=True,
                reason="House Flambeau",
                book=DE_BOOK,
                page=46,
            ),
        ),
    ),
)


#: A spell with a requisite of each kind, which no DE entry has yet.
WEAVE = Spell(
    id="spell_weave",
    name="Weave",
    citation=Citation(book=DE_BOOK, page=1, verified=True),
    technique="intellego",
    form="vim",
    requisites=("imaginem", "creo"),
    level=10,
)
#: Another storyguide's, and not yet known to the troupe.
HIDDEN = Character(id="ch-hidden", name="Umbra", storyguide_id="seat-beta")
#: Seat beta's too, so the host may not know of it either.
LAIR = Covenant(id="cov-lair", name="Umbra's lair", storyguide_id="seat-beta")
KNOWN = Covenant(id="cov-known", name="Durenmar", known=True)
#: Ana's own character: notes only she and its storyguide may read, a Secret
#: not yet revealed, a link to a covenant neither may know of, and a state,
#: which is a plain id and no record part with read rules of its own.
PLAYED = Character(
    id="ch-played",
    name="Ana's maga",
    owner="ana",
    covenant_id="cov-lair",
    private_notes="Fears fire.",
    states=("berserk",),
    secrets=(Secret(id="s-oath", title="Oath", text="Sworn to another House."),),
)


def _notes(context: RuleContext) -> tuple[Entry, ...]:
    return (Entry(key="notes", cells=(context.character.private_notes,)),)


def _each(*read: str) -> tuple[Entry, ...]:
    return tuple(Entry(key=f"{at}", cells=(cell,)) for at, cell in enumerate(read))


def _peek(context: RuleContext) -> tuple[Entry, ...]:
    """What a careless section could read of the character it is handed."""
    character = context.character
    secrets = ", ".join(secret.title for secret in character.secrets)
    return _each(character.private_notes, character.covenant_id or "", secrets)


#: Sections a feature adds: one over a field not everyone may read, and one
#: that says it reads nothing.
NOTES = Section(
    title="Notes", columns=("Note",), reads=("private_notes",), entries=_notes
)
PEEK = Section(title="Peek", columns=("Read",), reads=(), entries=_peek)


def _peeked(*read: str) -> SectionView:
    return SectionView(
        key="peek", title="Peek", columns=("Read",), entries=_each(*read)
    )


def _section(sheet: SheetView, key: str) -> SectionView:
    return next(section for section in sheet.sections if section.key == key)


def _cited(page: int) -> Citation:
    return Citation(book=DE_BOOK, page=page, verified=True)


def _line(source_id: str, label: str, amount: int, page: int) -> Line:
    return Line(source_id=source_id, label=label, amount=amount, citation=_cited(page))


@pytest.fixture
def saga(tmp_path: Path) -> Iterator[SagaReader]:
    path = new_saga(tmp_path, KNOWN, FLAMMA, HIDDEN, LAIR, PLAYED)
    with SagaReader.open(path) as reader:
        yield reader


def test_a_sheet_shows_each_kind_with_its_page_and_its_worked_total(
    saga: SagaReader,
) -> None:
    catalog = Catalog({**CATALOG.entries, WEAVE.id: WEAVE})
    sheet = character_sheet(saga, DESKTOP, "ch-flamma", catalog)

    assert sheet is not None
    assert (sheet.name, sheet.subtitle) == (
        "Flamma",
        "Magus of House Flambeau  ·  Durenmar  ·  Spring 1220",
    )
    assert sheet.summary == Summary(
        title="Flamma", facts=(Fact(label="Age", value="35"),)
    )
    abilities, virtues, spells = (
        _section(sheet, key) for key in ("abilities", "virtues_and_flaws", "spells")
    )
    assert (abilities.key, abilities.title) == ("abilities", "Abilities")
    assert abilities.columns == ("Ability", "Specialty", "Score", "Experience")
    # By type in the book's order, and what the catalog lacks last.
    assert [(group.key, group.title) for group in abilities.groups] == [
        ("general", "General"),
        ("academic", "Academic"),
    ]
    awareness, artes, rhine, normandy = abilities.entries
    assert (awareness.group, awareness.progress) == ("general", 0.25)
    assert (artes.group, rhine.group) == ("academic", "")
    assert (awareness.cells, awareness.citation) == (
        ("Awareness", "searching", "3", "35 / 50 xp"),
        _cited(161),
    )
    assert awareness.details is not None
    assert (awareness.details.title, awareness.details.subtitle) == (
        "Awareness",
        "General Ability  ·  searching",
    )
    assert (
        not awareness.details.abridged
        and "Noticing things" in awareness.details.description
    )
    # Entries over 750 characters hand over their short summary and full text.
    assert artes.details is not None and artes.details.abridged
    assert (
        len(artes.details.description) <= 750
        and len(artes.details.full_description) > 750
        and "seven liberal arts" in artes.details.description
    )
    assert rhine == Entry(
        key="ab_pack_lore Rhine",
        cells=("ab_pack_lore (Rhine)",),
        note="Not in the catalog",
        details=Summary(title="ab_pack_lore (Rhine)", note="Not in the catalog"),
    )
    assert normandy == Entry(
        key="ab_pack_lore Normandy",
        cells=("ab_pack_lore (Normandy)",),
        note="Not in the catalog",
        details=Summary(title="ab_pack_lore (Normandy)", note="Not in the catalog"),
    )
    assert (virtues.key, virtues.title) == ("virtues_and_flaws", "Virtues and Flaws")
    assert virtues.columns == ("Virtue or Flaw", "Tier", "Category")
    # One their House gave costs them nothing (DE p. 63).
    assert virtues.groups == (
        Group(key="virtue", title="Virtues  ·  3 points", empty="No Virtues."),
        Group(key="flaw", title="Flaws  ·  0 points", empty="No Flaws."),
    )
    focus, tough = virtues.entries
    assert focus.cells == ("Major Magical Focus (fire)", "Major", "Hermetic")
    assert focus.citation == _cited(94)
    assert focus.details is not None
    assert focus.details.subtitle == "Major  ·  Hermetic"
    assert (tough.key, tough.group) == ("#c-tough", "virtue")
    assert tough.cells == ("Tough", "Free", "General")
    assert tough.citation == _cited(113)
    assert tough.details == Summary(
        title="Tough",
        subtitle="Free  ·  General",
        facts=(
            Fact(label="Category", value="General"),
            Fact(label="Tier", value="Free Virtue"),
        ),
    )
    assert (spells.key, spells.title) == ("spells", "Known Spells")
    assert spells.columns == ("Spell", "Arts", "Level", "Casting Score")
    pilum, unknown, weave = spells.entries
    assert pilum.cells == ("Pilum of Fire", "CrIg", "20", "16")
    assert pilum.art == "ignem"
    assert pilum.facets == (
        Fact(label="Technique", value="Creo"),
        Fact(label="Form", value="Ignem"),
        Fact(label="Level", value="20"),
        Fact(label="Book", value=DE_BOOK),
    )
    assert pilum.citation == _cited(344)
    assert pilum.breakdown is not None
    assert pilum.breakdown.total == 16
    assert pilum.breakdown.lines == (
        _line("creo", "Creo", 5, 213),
        _line("ignem", "Ignem", 10, 213),
        _line("stamina", "Stamina", 1, 213),
    )
    assert pilum.details == Summary(
        title="Pilum of Fire",
        subtitle="CrIg",
        facts=(
            Fact(label="Arts", value="CrIg"),
            Fact(label="Level", value="20"),
            Fact(label="Casting Score", value="16"),
        ),
    )
    assert unknown == Entry(
        key="spell_from_a_pack",
        cells=("spell_from_a_pack",),
        note="Not in the catalog",
        details=Summary(title="spell_from_a_pack", note="Not in the catalog"),
    )
    # A requisite follows its own kind of Art in the short form.
    assert weave.cells == ("Weave", "In(Cr)Vi(Im)", "10", "1")


def test_a_sheet_shows_each_characteristic_and_a_maguss_arts_and_casting_scores(
    saga: SagaReader, tmp_path: Path
) -> None:
    sheet = character_sheet(saga, DESKTOP, "ch-flamma", CATALOG)
    assert sheet is not None
    characteristics = _section(sheet, "characteristics").entries
    assert [entry.key for entry in characteristics] == [
        "intelligence",
        "perception",
        "strength",
        "stamina",
        "presence",
        "communication",
        "dexterity",
        "quickness",
    ]
    assert characteristics[0].cells == ("Intelligence", "0")
    stamina = characteristics[3]
    assert (stamina.cells, stamina.citation) == (("Stamina", "+1"), _cited(27))
    assert stamina.breakdown is None and stamina.details is not None
    assert stamina.details.subtitle == "Characteristic  ·  +1"
    assert "Spellcasting relies on Stamina" in stamina.details.description

    arts = _section(sheet, "arts")
    assert [group.title for group in arts.groups] == ["Technique", "Form"]
    assert [entry.group for entry in arts.entries] == ["technique"] * 5 + ["form"] * 10
    creo = arts.entries[0]
    assert (creo.key, creo.art, creo.progress) == ("creo", "creo", 0)
    assert creo.cells == ("Creo", "5", "15 / 21 xp")
    assert creo.details == Summary(
        title="Creo",
        subtitle="Technique  ·  Cr",
        facts=(
            Fact(label="Score", value="5"),
            Fact(label="XP", value="15 (score 6 at 21 xp)"),
        ),
    )

    scores = _section(sheet, "casting_scores").entries
    assert len(scores) == 50
    cast = next(entry for entry in scores if entry.key == "creo ignem")
    assert (cast.cells, cast.art) == (("Creo", "Ignem", "16"), "ignem")
    assert cast.breakdown is not None and cast.breakdown.total == 16
    assert cast.details is not None
    assert (cast.details.title, cast.details.subtitle) == (
        "Creo Ignem",
        "CrIg Casting Score",
    )

    # A boy of 13 is weaker than his saved score (DE p. 44), and is no magus.
    # Two of one Virtue are told apart, though neither has a copy id.
    young = Character(
        id="ch-young",
        name="Kit",
        known=True,
        year_of_birth=1207,
        strength=1,
        virtues_and_flaws=(TakenEntry(id="vf_ash_born"), TakenEntry(id="vf_ash_born")),
    )
    # A detail on an Ability of a single kind, which the book gives none.
    odd = Character(
        id="ch-odd",
        name="Odo",
        known=True,
        abilities=(AbilityXp(id="ab_awareness", detail="Rhine", xp=5),),
    )
    folder = tmp_path / "young"
    folder.mkdir()
    with SagaReader.open(new_saga(folder, young, odd, KEEN)) as reader:
        theirs = character_sheet(reader, DESKTOP, "ch-young", CATALOG)
        odos = character_sheet(reader, DESKTOP, "ch-odd", CATALOG)
        keens = character_sheet(reader, DESKTOP, KEEN.id, KEENS_CATALOG)
    assert theirs is not None and odos is not None and keens is not None
    for key, name, cell, score in (
        ("abilities", "Awareness", "3 (5)", "3+2"),
        ("arts", "Creo", "5 (8)", "5+3"),
    ):
        used = _section(keens, key).entries[0]
        assert used.cells[0] == name and cell in used.cells
        assert used.details is not None and used.breakdown is not None
        assert used.details.facts[0] == Fact(label="Score", value=score)
    (awareness,) = _section(odos, "abilities").entries
    assert awareness.cells[0] == "Awareness" and awareness.breakdown is None
    assert theirs.subtitle == "Companion  ·  no covenant  ·  Spring 1220"
    assert [section.key for section in theirs.sections] == [
        "characteristics",
        "abilities",
        "virtues_and_flaws",
    ]
    strength = theirs.sections[0].entries[2]
    assert strength.cells == ("Strength", "+1") and strength.breakdown is not None
    assert strength.details is not None
    assert strength.details.facts == (
        Fact(label="Used at", value="0 (-1 from Child aged 13)"),
    )
    keys = [entry.key for entry in theirs.sections[2].entries]
    assert len(set(keys)) == 2


def test_a_viewer_is_shown_only_the_sheets_and_sections_they_may_read(
    saga: SagaReader, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setitem(SECTIONS, "notes", NOTES)
    monkeypatch.setitem(SECTIONS, "peek", PEEK)
    ana, ben = Viewer("ana", "player"), Viewer("ben", "player")

    # The host is told no more of another storyguide's than of none at all,
    # and a covenant has no character's sheet.
    for no_sheet in ("ch-hidden", "ch-nobody", "cov-known"):
        assert character_sheet(saga, DESKTOP, no_sheet, CATALOG) is None
    hosts, mine, theirs = (
        character_sheet(saga, viewer, "ch-played", CATALOG)
        for viewer in (DESKTOP, ana, ben)
    )
    assert hosts is not None
    assert mine is not None
    assert theirs is not None
    notes = SectionView(
        key="notes",
        title="Notes",
        columns=("Note",),
        entries=(Entry(key="notes", cells=("Fears fire.",)),),
    )
    # A section is handed only what its viewer may read, whatever it says it
    # reads: the Secret is its storyguide's, the hidden covenant no one's here.
    assert hosts.sections[-2:] == (notes, _peeked("Fears fire.", "", "Oath"))
    assert mine.sections[-2:] == (notes, _peeked("Fears fire.", "", ""))
    assert [section.key for section in theirs.sections] == [
        "characteristics",
        "abilities",
        "virtues_and_flaws",
        "peek",
    ]
    # No one here may know of the covenant, so its link says nothing of it.
    assert "no covenant" in theirs.subtitle
    assert theirs.sections[-1] == _peeked("", "", "")
    # A section is refused as it is made if it reads a field no character
    # has, and so is one whose entry says more than it has columns for, can't
    # be told from another or is in no group of its own.
    with pytest.raises(ValueError, match="Notes"):
        replace(NOTES, reads=("privat_notes",))
    one = Entry(key="a", cells=("a",))
    for refused in (
        (replace(one, cells=("a", "b")),),
        (replace(one, note="b"),),
        (one, one),
        (replace(one, key=""),),
        (replace(one, group="b"),),
    ):
        with pytest.raises(ValueError, match="Peek"):
            replace(_peeked(""), entries=refused)
    group = Group(key="g", title="G")
    for groups in ((group, group), (replace(group, key=""),)):
        with pytest.raises(ValueError, match="Peek"):
            replace(_peeked(""), groups=groups)
    # A covenant's name is read by its field's rule, and a total isn't shown
    # to one who may not read everything it is worked out from.
    with monkeypatch.context() as closed:
        closed.setitem(FIELDS[Covenant].fields, "name", Field("storyguide"))
        closed.setitem(FIELDS[Character].fields, "arts", Field("storyguide"))
        guarded = character_sheet(saga, ben, "ch-flamma", CATALOG)
    assert guarded is not None and "Durenmar" not in guarded.subtitle
    assert not {"arts", "casting_scores", "spells"} & {
        section.key for section in guarded.sections
    }
    # A link is read by its field's own rule before its record's.
    link = Field("storyguide", link=True)
    monkeypatch.setitem(FIELDS[Character].fields, "covenant_id", link)
    known = character_sheet(saga, ben, "ch-flamma", CATALOG)
    assert known is not None
    assert known.sections[-1] == _peeked("", "", "")


def test_a_forms_answers_become_one_command_the_writer_applies(
    saga: SagaReader,
) -> None:
    request = switch_rule(saga.info(), "magical_focus", Desk())
    assert request.asked().questions == (
        Question(key="on", label="Use Magical Focus", kind="yes_no", now=True),
    )

    # Nothing is asked of the writer until every answer is in and of its kind.
    for answers in ({}, {"on": "no"}, {"on": False, "more": 1}):
        with pytest.raises(ValueError, match="Magical Focus"):
            request.command(answers)
    with pytest.raises(ValueError, match="Magical Focus"):
        request.build({"on": "yes"})
    writer = SingleWriter(saga.path, dice=SeededDice(1220))
    try:
        result = writer.submit(request.command({"on": False})).result(timeout=10)
    finally:
        writer.close()

    assert isinstance(result, Applied)
    assert not is_on(saga.info(), "magical_focus")
    (asked,) = switch_rule(saga.info(), "magical_focus", Desk()).asked().questions
    assert asked.now is False
    # A pick not yet made is a problem, though the form says nothing of it.
    unmade = Question(
        key="who",
        label="Who",
        kind="pick",
        now="",
        choices=(Choice(value="a", label="A"),),
    )
    picking = FormRequest(
        title="Who", asks=lambda _: Asked(questions=(unmade,)), build=request.build
    )
    assert picking.asked().problem == "Who: choose one."
    with pytest.raises(ValueError, match="Who"):
        picking.command({"who": ""})
    # An empty value would read as none picked.
    with pytest.raises(ValueError, match="Nobody"):
        Choice(value="", label="Nobody")
    # A question starts from an answer of its own kind, and no two share a key.
    with pytest.raises(ValueError, match="Experience"):
        Question(key="xp", label="Experience", kind="number", now=True)
    with pytest.raises(ValueError, match="Magical Focus"):
        FormRequest(
            title="Magical Focus",
            asks=lambda _: Asked(questions=request.asked().questions * 2),
            build=request.build,
        ).asked()


#: Twenty in 1220, so Later Life gives 15 years of 15 points, 225 (DE p. 49).
#: 5 experience points are an Ability score of 1, 15 are a 2 and 30 a 3.
NOVA = Character(
    id="ch-nova",
    name="Nova",
    owner="ana",
    known=True,
    play_state="In Creation",
    year_of_birth=1200,
    abilities=(AbilityXp(id="ab_area_lore", detail="Rhine", xp=5, specialty="towns"),),
)


def _take_back(path: Path, viewer: Viewer) -> None:
    """The spend is shown on the sheet to whoever made it, and undone there."""
    ben = Viewer("ben", "player")
    with SagaReader.open(path) as reader:
        sheet = character_sheet(reader, viewer, "ch-nova", CATALOG)
        assert sheet is not None and sheet.creation is not None
        made = sheet.creation
        (spend,), (line,) = made.acts, made.ledger
        (take_back,) = line.acts
        assert (spend.label, take_back.label) == ("Spend Experience", "Take Back")
        assert spend.form == SpendCreationForm(character_id="ch-nova")
        assert replace(line, acts=()) == LedgerLine(
            bought="Area Lore: Rhine", source="Later Life", amount="10 xp"
        )
        assert take_back.in_full == "Take back Area Lore: Rhine, Later Life"
        # Holding an act lets nobody do more than they may.
        theirs = character_sheet(reader, ben, "ch-nova", CATALOG)
        assert theirs is not None and theirs.creation is None
        for act in (spend, take_back):
            assert act.form.request(reader, ben, CATALOG) is None
        assert isinstance(take_back.form, RefundCreationForm)
        older = replace(take_back.form, version=take_back.form.version - 1)
        stale = older.request(reader, viewer, CATALOG)
        undo = take_back.form.request(reader, viewer, CATALOG)
    assert stale is None and undo is not None
    assert undo.asked().says == "Take back the 10 xp spent on Area Lore: Rhine?"
    writer = SingleWriter(path, dice=SeededDice(1220))
    try:
        writer.admit("ana", "player")
        undone = writer.submit(undo.command({})).result(timeout=10)
    finally:
        writer.close()
    assert isinstance(undone, Applied), undone
    with SagaReader.open(path) as reader:
        nova = reader.get(Character, "ch-nova").record
    assert nova.creation_ledger == () and nova.abilities[0].xp == 5


def _saved(path: Path) -> str:
    """Everything the saga at `path` holds."""
    with SagaReader.open(path) as reader:
        return export_saga(reader)


def _specialty_stays_with_its_kind(path: Path, viewer: Viewer) -> None:
    """Two kinds differing only in case are two, and what was typed before the
    character had a kind is still there once another change gives it to them."""
    with SagaReader.open(path) as reader:
        request = SpendCreationForm(character_id="ch-twin").request(
            reader, viewer, CATALOG
        )
    assert request is not None
    given: dict[str, Answer] = {
        "budget": "stage_later_life",
        "ability": "ab_area_lore",
        "specialty:ab_area_lore/": "rivers",
        "specialty:ab_area_lore/Rhine": "fords",
    }

    def specialty(kind: str) -> Answer:
        asked = request.asked({**given, "detail:ab_area_lore": kind})
        return asked.questions[-1].now

    assert [specialty(kind) for kind in ("Rhine", "rhine", "Alps")] == [
        "fords",
        "rivers",
        "rivers",
    ]


#: Holds two kinds of Area Lore apart only by their case, and one more.
TWIN = replace(
    NOVA,
    id="ch-twin",
    abilities=(
        *NOVA.abilities,
        AbilityXp(id="ab_area_lore", detail="rhine", xp=5),
        AbilityXp(id="ab_area_lore", detail="Alps", xp=5),
    ),
)


@pytest.mark.parametrize(
    "viewer", [DESKTOP, Viewer("ana", "player")], ids=["desk", "seat"]
)
def test_an_experience_spend_is_asked_and_applied(
    tmp_path: Path, viewer: Viewer
) -> None:
    path = new_saga(tmp_path, KNOWN, NOVA, TWIN, FLAMMA)
    with SagaReader.open(path) as reader:
        spend = SpendCreationForm(character_id="ch-nova")
        request = spend.request(reader, viewer, CATALOG)
        # Only a character still being made has experience to spend, and
        # reading them isn't enough to be asked.
        in_play = replace(spend, character_id="ch-flamma")
        assert in_play.request(reader, DESKTOP, CATALOG) is None
        ben = Viewer("ben", "player")
        assert spend.request(reader, ben, CATALOG) is None
    assert request is not None
    assert (request.title, request.confirm) == ("Spend xp", "Spend")

    first = request.asked()
    assert [each.key for each in first.questions] == ["budget", "ability", "amount"]
    budget = first.questions[0]
    assert budget.now == "stage_native_language"
    assert Choice(value="stage_later_life", label="Later Life: 225 xp left") in (
        budget.choices
    )
    assert first.problem == first.says == "Choose an Ability."

    given: dict[str, Answer] = {
        "budget": "stage_later_life",
        "ability": "ab_area_lore",
    }
    narrowed = request.asked(given)
    detail, specialty = "detail:ab_area_lore", "specialty:ab_area_lore/Rhine"
    keys = ["budget", "ability", detail, "amount", "specialty:ab_area_lore/"]
    assert [each.key for each in narrowed.questions] == keys
    offered = {choice.value for choice in narrowed.questions[1].choices}
    # Later Life buys no Academic Ability for someone nothing opens one to.
    assert "ab_area_lore" in offered and "ab_dead_language" not in offered
    assert narrowed.problem == "Say which region."

    filled = request.asked({**given, detail: "Rhine", "amount": 10})
    assert filled.says == (
        "Area Lore: Rhine: gains 10 xp\nScore 2 · Score 3 at 30 xp (15 more pool xp)"
    )
    answers = {each.key: each.now for each in filled.questions}
    assert answers[specialty] == "towns"
    # Nor is what was said of one kind of an Ability carried to another.
    alps = request.asked({**answers, specialty: "rivers", detail: "Alps"})
    assert alps.questions[-1].now == ""
    # What was said of one Ability isn't carried to another.
    other = request.asked({**answers, specialty: "rivers", "ability": "ab_swim"})
    assert {each.key: each.now for each in other.questions} == {
        "budget": "stage_later_life",
        "ability": "ab_swim",
        "amount": 10,
        "specialty:ab_swim/": "",
    }
    command = request.command({**answers, specialty: " rivers "})
    writer = SingleWriter(path, dice=SeededDice(1220))
    try:
        writer.admit("ana", "player")
        result = writer.submit(command).result(timeout=10)
        spent = _saved(path)
        again, saved = writer.submit(command).result(timeout=10), _saved(path)
    finally:
        writer.close()

    assert isinstance(result, Applied), result
    with SagaReader.open(path) as reader:
        nova = reader.get(Character, "ch-nova").record
    assert nova.abilities == (
        AbilityXp(id="ab_area_lore", detail="Rhine", xp=15, specialty="rivers"),
    )
    assert nova.creation_ledger == (
        CreationSpend(
            budget="stage_later_life",
            target="ab_area_lore",
            detail="Rhine",
            amount=10,
        ),
    )
    # It names what was read, which the first spend has since changed.
    assert isinstance(again, Refused) and (again.reason, saved) == ("stale", spent)

    _take_back(path, viewer)
    _specialty_stays_with_its_kind(path, viewer)


def test_the_port_names_nothing_of_how_it_is_drawn() -> None:
    """No markup, and none of the layout hints 5.x's forms carried (ADR
    0051); `tests/test_import_contracts.py` keeps Qt out of the whole core."""
    for hint in ("show_cards", "markup_text", '<span class="dim">', "[color=red]"):
        assert DRAWING.search(hint)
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
                names += [f"{alias.name} {alias.asname}" for alias in node.names]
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
