"""The core's port for the desktop: what a sheet shows a viewer, section by
section, and the questions a change asks before it becomes one Command."""

from __future__ import annotations

import ast
import json
import re
from collections.abc import Iterator
from dataclasses import fields, is_dataclass, replace
from pathlib import Path
from typing import Any

import pytest
from conftest import INFO, new_saga, taken_as, writer_on

from armarius import ROOT
from armarius.catalog import (
    DE_BOOK,
    Catalog,
    Citation,
    Modifier,
    OutOfPlay,
    Spell,
    VirtueOrFlaw,
    load_definitive_edition,
)
from armarius.commands import Applied, Desk, RecordsRead, SetPortrait
from armarius.port import (
    SECTIONS,
    Answer,
    Asked,
    Choice,
    Entry,
    Fact,
    FormRequest,
    Group,
    Question,
    Remark,
    Section,
    SectionView,
    SeenContext,
    SheetView,
    Summary,
    character_sheet,
    character_worksheet,
    saga_content_view,
    saga_view,
    switch_rule,
)
from armarius.port.description import known_secrets
from armarius.port.entry_choices import listing
from armarius.port.learned import AbilityForm, AddAbilityForm
from armarius.records import (
    AbilityXp,
    ArtXp,
    Character,
    Chosen,
    Covenant,
    CreationSpend,
    Grant,
    PersonalityTrait,
    Secret,
    TakenEntry,
)
from armarius.rules import Line, is_on
from armarius.seats import DESKTOP, FIELDS, Field, Viewer, as_seen
from armarius.store import SagaReader, SagaReads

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
        taken_as("vf_major_magical_focus", "fire"),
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
OATH = Secret(id="s-oath", title="Oath", text="Sworn to another House.")
REVEALED = Secret(
    id="s-debt",
    title="Debt",
    text="Owes the miller.",
    revealed_year=1219,
    revealed_season="Autumn",
)
#: Ana's own character: notes only she and its storyguide may read, a Secret
#: not yet revealed and one that is, a link to a covenant neither may know of,
#: and a state, which is a plain id and no record part with read rules of its
#: own.
PLAYED = Character(
    id="ch-played",
    name="Ana's maga",
    owner="ana",
    covenant_id="cov-lair",
    private_notes="Fears fire.",
    states=("berserk",),
    secrets=(OATH, REVEALED),
)


def _each(*read: str) -> tuple[Entry, ...]:
    return tuple(Entry(key=f"{at}", cells=(cell,)) for at, cell in enumerate(read))


def _peek(context: SeenContext) -> tuple[Entry, ...]:
    """What a careless section could read of the character it is handed."""
    character = context.character
    secrets = ", ".join(secret.title for secret in character.secrets)
    return _each(character.private_notes, character.covenant_id or "", secrets)


#: A section a feature adds that says it reads nothing.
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
    assert replace(rhine, acts=()) == Entry(
        key="ab_pack_lore Rhine",
        cells=("ab_pack_lore (Rhine)",),
        note="Not in the catalog",
        details=Summary(title="ab_pack_lore (Rhine)", note="Not in the catalog"),
    )
    assert replace(normandy, acts=()) == Entry(
        key="ab_pack_lore Normandy",
        cells=("ab_pack_lore (Normandy)",),
        note="Not in the catalog",
        details=Summary(title="ab_pack_lore (Normandy)", note="Not in the catalog"),
    )
    assert (virtues.key, virtues.title) == ("virtues_and_flaws", "Virtues and Flaws")
    assert virtues.columns == ("Virtue or Flaw", "Tier", "Category")
    # One their House gave costs them nothing (DE p. 63).
    assert [(group.key, group.title, group.empty) for group in virtues.groups] == [
        ("virtue", "Virtues  ·  3 points", "No Virtues."),
        ("flaw", "Flaws  ·  0 points", "No Flaws."),
    ]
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
            Fact(label="Tier", value="Free"),
            Fact(label="Why it is free", value="House Flambeau (DE p. 46)"),
        ),
        description="You can take physical punishment better than most people. "
        "You get a +3 bonus on your Soak score.",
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
    assert replace(unknown, acts=()) == Entry(
        key="spell_from_a_pack",
        cells=("spell_from_a_pack",),
        note="Not in the catalog",
        details=Summary(title="spell_from_a_pack", note="Not in the catalog"),
    )
    # A requisite follows its own kind of Art in the short form.
    assert weave.cells == ("Weave", "In(Cr)Vi(Im)", "10", "1")


def test_a_virtue_or_flaw_says_what_the_book_does_and_what_is_wrong_with_it(
    tmp_path: Path,
) -> None:
    """Magic Items is only for a Redcap (DE p. 92), a Bard should be Educated in
    it, 20 or older and in Ireland (DE p. 71), no one but a magus is a Hermetic Magus (DE p. 85), and no two
    Social Statuses go together unless one says so (DE p. 63), and an Ability
    Block closes only what they could have learned (DE p. 119). What is gained
    in play answers to no rule of creation."""
    gained = Grant(reason="A story", book=DE_BOOK, page=272, gained="In Play")
    alys = Character(
        id="ch-alys",
        name="Alys",
        type="companion",
        play_state="In Play",
        owner="ana",
        known=True,
        virtues_and_flaws=(
            TakenEntry(id="vf_magic_items", copy_id="items"),
            TakenEntry(id="vf_magic_items", copy_id="more", grant=gained),
            TakenEntry(id="vf_bard", copy_id="bard"),
            TakenEntry(id="vf_hermetic_magus", copy_id="magus"),
            TakenEntry(id="vf_berserk", copy_id="berserk"),
            # As a damaged save may hold them, with no ids to tell them apart.
            TakenEntry(id="vf_second_sight", copy_id=""),
            TakenEntry(id="vf_second_sight", copy_id=""),
            TakenEntry(id="vf_tough", copy_id=""),
            TakenEntry(id="vf_minor_outsider", copy_id="outsider"),
            # As one was saved before its blank had a name.
            TakenEntry(
                id="vf_great_characteristic", detail="Strength", copy_id="great"
            ),
            TakenEntry(id="vf_weak_personality", copy_id="weak", grant=gained),
            TakenEntry(
                id="vf_ability_block",
                copy_id="block",
                choices=(
                    Chosen(blank="abilities", value="named"),
                    Chosen(blank="name of the group", value="Beasts"),
                    Chosen(blank="abilities in it", value="ab_heartbeast"),
                ),
            ),
        ),
        personality_traits=(PersonalityTrait(name="Brave", score=2),),
    )
    path = new_saga(tmp_path, alys)
    with SagaReader.open(path) as reader:
        sheets = [
            character_sheet(reader, viewer, alys.id, CATALOG)
            for viewer in (DESKTOP, Viewer("ana", "player"))
        ]
    # A player reads of their own just what the storyguide does.
    for sheet in sheets:
        assert sheet is not None
        shown = {e.key: e.details for e in _section(sheet, "virtues_and_flaws").entries}
        said = {key: details.remarks for key, details in shown.items() if details}
        apart = "Neither says it may be held with the other: "
        assert said == {
            "#items": (Remark(mark="✘", words="Magic Items is only for a Redcap."),),
            "#more": (),
            "#bard": (
                Remark(
                    mark="☞", words="They should take the Educated (Bardic) Virtue."
                ),
                Remark(
                    mark="☞",
                    words="They should be no younger than 20. Their age isn't known.",
                ),
                Remark(mark="☞", words="Only in Ireland."),
                Remark(
                    mark="✘",
                    words=f"{apart}Bard and Hermetic Magus, Bard and Minor Outsider.",
                ),
            ),
            # Each is told of its own pairs alone.
            "#magus": (
                Remark(mark="✘", words="Not for their type: Hermetic Magus."),
                Remark(
                    mark="✘",
                    words=f"{apart}Bard and Hermetic Magus, "
                    "Hermetic Magus and Minor Outsider.",
                ),
            ),
            "#outsider": (
                Remark(mark="☞", words="A companion should take the Major Outsider."),
                Remark(
                    mark="✘",
                    words=f"{apart}Bard and Minor Outsider, "
                    "Hermetic Magus and Minor Outsider.",
                ),
            ),
            "#berserk": (),
            "vf_second_sight": (
                Remark(mark="✘", words="Something the Virtue gives them is missing."),
            ),
            "vf_second_sight#": (),  # a copy too many counts for nothing
            "vf_tough": (),
            "#great": (
                Remark(
                    mark="✘",
                    words="Great (Strength) is for a score of at least +3, and their "
                    "Strength is 0.",
                ),
            ),
            "#weak": (),
            "#block": (
                Remark(
                    mark="✘",
                    words="It must close Abilities that they could learn without it.",
                ),
            ),
        }
        items, berserk = shown["#items"], shown["#berserk"]
        assert items is not None and berserk is not None
        assert items.description.startswith("You begin with 25 more starting levels")
        assert not items.abridged and not items.full_description
        assert berserk.abridged and len(berserk.description) <= 750
        assert len(berserk.full_description) > 750
    berserk, tough = (CATALOG.entries[id] for id in ("vf_berserk", "vf_tough"))
    assert isinstance(berserk, VirtueOrFlaw) and isinstance(tough, VirtueOrFlaw)
    listed = {
        entry.key: entry for entry in listing((berserk, tough), "Virtues").entries
    }
    long, short = (listed[each.id].details for each in (berserk, tough))
    assert long is not None and short is not None
    assert (long.description, long.full_description) == (berserk.summary, berserk.text)
    assert (short.description, short.abridged) == (tough.text, False)
    with SagaReader.open(path) as reader:
        form = AddAbilityForm(character_id=alys.id).request(reader, DESKTOP, CATALOG)
        # One whose pack went out of play since it was picked isn't added.
        held = {"ours:ab_gone": replace(CATALOG.entries["ab_swim"], id="ours:ab_gone")}
        pack = OutOfPlay(source_id="s", prefix="ours", title="Ours", entries=held)
        gone = AbilityForm(character_id=alys.id, ability_id="ours:ab_gone", new=True)
        without = replace(CATALOG, out_of_play=(pack,))
        assert without.known("ours:ab_gone") is not None
        assert gone.request(reader, DESKTOP, without) is None
    assert form is not None
    (which,) = form.asks({}).questions
    assert which.listing is not None
    abilities = {entry.key: entry.details for entry in which.listing.entries}
    arts = abilities["ab_artes_liberales"]
    assert arts is not None and arts.abridged and len(arts.full_description) > 750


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
    ignem = next(entry for entry in arts.entries if entry.key == "ignem")
    assert (creo.key, creo.art, creo.progress, creo.cells, creo.citation) == (
        "creo",
        "creo",
        0,
        ("Creo", "5", "15 / 21 xp"),
        _cited(207),
    )
    assert creo.details is not None and ignem.details is not None
    assert (
        creo.details.title,
        creo.details.subtitle,
        creo.details.facts,
        creo.details.abridged,
    ) == (
        "Creo",
        "Technique  ·  Cr  ·  \u201cI Create\u201d  ·  said CRAY-oh",
        (
            Fact(label="Score", value="5"),
            Fact(label="XP", value="15 (score 6 at 21 xp)"),
        ),
        True,
    )
    assert (
        creo.details.description.startswith("Creo makes things")
        and len(creo.details.description) <= 750
        and len(creo.details.full_description) > 750
    )
    assert (
        ignem.citation,
        ignem.details.title,
        ignem.details.subtitle,
        ignem.details.abridged,
        ignem.details.description,
    ) == (
        _cited(209),
        "Ignem",
        "Form  ·  Ig  ·  \u201cfire\u201d  ·  said IG-nem",
        False,
        "This Form concerns fire, heat, and light.\n\n"
        "Form bonus: Soak against fire and cold.",
    )

    scores = _section(sheet, "casting_scores").entries
    assert len(scores) == 50
    cast = next(entry for entry in scores if entry.key == "creo ignem")
    assert (cast.cells, cast.art) == (("Creo", "Ignem", "16"), "ignem")
    assert cast.breakdown is not None and cast.breakdown.total == 16
    assert cast.details is not None and (cast.details.title, cast.details.subtitle) == (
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
    for key, name, cell, score, used_at in (
        ("abilities", "Awareness", "3 (5)", "3+2", "5 (+2 from Keen)"),
        ("arts", "Creo", "5 (8)", "5+3", "8 (+3 from Keen)"),
    ):
        used = _section(keens, key).entries[0]
        assert used.cells[0] == name and cell in used.cells
        assert used.details is not None and used.breakdown is not None
        assert (used.details.facts[0], used.details.facts[2]) == (
            Fact(label="Score", value=score),
            Fact(label="Used at", value=used_at),
        )
        assert used.details.description
    (awareness,) = _section(odos, "abilities").entries
    assert awareness.cells[0] == "Awareness" and awareness.breakdown is None
    assert theirs.subtitle == "Companion  ·  no covenant  ·  Spring 1220"
    # No magus's section, and Secrets only before the storyguide.
    assert [section.key for section in theirs.sections] == [
        "characteristics",
        "personality_traits",
        "reputations",
        "notes",
        "biographical_detail",
        "abilities",
        "virtues_and_flaws",
        "secrets",
    ]
    strength = theirs.sections[0].entries[2]
    assert strength.cells == ("Strength", "+1") and strength.breakdown is not None
    assert strength.details is not None
    assert strength.details.facts == (
        Fact(label="Used at", value="0 (-1 from Child aged 13)"),
    )
    keys = [entry.key for entry in _section(theirs, "virtues_and_flaws").entries]
    assert len(set(keys)) == 2


def test_a_viewer_is_shown_only_the_sheets_and_sections_they_may_read(
    saga: SagaReader, monkeypatch: pytest.MonkeyPatch
) -> None:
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
    # A section is handed only what its viewer may read, whatever it says it
    # reads: the Secret is its storyguide's, the hidden covenant no one's here.
    assert hosts.sections[-1] == _peeked("Fears fire.", "", "Oath, Debt")
    assert mine.sections[-1] == _peeked("Fears fire.", "", "Debt")
    for sheet in (hosts, mine):
        (note,) = _section(sheet, "notes").entries
        assert note.cells == ("Fears fire.",)
    assert [section.key for section in theirs.sections] == [
        "characteristics",
        "personality_traits",
        "reputations",
        "biographical_detail",
        "abilities",
        "virtues_and_flaws",
        "known_secrets",
        "peek",
    ]
    # No one here may know of the covenant, so its link says nothing of it.
    assert "no covenant" in theirs.subtitle
    assert theirs.sections[-1] == _peeked("", "", "Debt")
    # A section is refused as it is made if it reads a field no character
    # has, and so is one whose entry says more than it has columns for, can't
    # be told from another or is in no group of its own.
    with pytest.raises(ValueError, match="Peek"):
        replace(PEEK, reads=("privat_notes",))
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


def test_a_hidden_secret_leaves_no_trace_on_a_players_sheet(tmp_path: Path) -> None:
    """The threat model's "Withholding doesn't show": a player's sheet, and
    that of a storyguide who doesn't run the character, is the one they would
    have if the Secret weren't there."""
    ana, ben = Viewer("ana", "player"), Viewer("ben", "player")
    sue, sam = Viewer("sue", "storyguide"), Viewer("sam", "storyguide")
    played = replace(PLAYED, storyguide_id=sue.id)
    sheets: dict[str, dict[Viewer, SheetView]] = {}
    for held, secrets in {"both": (OATH, REVEALED), "told": (REVEALED,)}.items():
        (tmp_path / held).mkdir()
        path = new_saga(
            tmp_path / held, LAIR, replace(played, secrets=secrets), info=INFO
        )
        with SagaReader.open(path) as reader:
            read = {
                v: character_sheet(reader, v, PLAYED.id, CATALOG)
                for v in (ana, ben, sam, sue)
            }
        sheets[held] = {viewer: sheet for viewer, sheet in read.items() if sheet}
    for viewer in (ana, ben, sam):
        assert sheets["both"][viewer] == sheets["told"][viewer]
        assert "Oath" not in repr(sheets["both"][viewer])
        (debt,) = _section(sheets["both"][viewer], "known_secrets").entries
        assert debt.cells == ("Debt", "Revealed Autumn 1219")
        assert debt.details is not None
        assert debt.details.description == "Owes the miller."
    assert [e.cells for e in _section(sheets["both"][sue], "secrets").entries] == [
        ("Oath", "Not revealed"),
        ("Debt", "Revealed Autumn 1219"),
    ]
    # Known withholds them itself, even when handed a storyguide's view.
    unmasked = SeenContext(
        seen=as_seen(PLAYED, "storyguide", lambda _: True),
        saga=INFO,
        catalog=CATALOG,
    )
    assert [e.key for e in known_secrets(unmasked)] == [REVEALED.id]
    # With none revealed they have no such section, and none is owned to.
    only_hers = replace(PLAYED, secrets=(OATH,))
    path = new_saga(tmp_path, LAIR, only_hers, info=replace(INFO, name="kept"))
    with SagaReader.open(path) as reader:
        kept = character_sheet(reader, ana, PLAYED.id, CATALOG)
    assert kept is not None
    assert not {"secrets", "known_secrets"} & {each.key for each in kept.sections}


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
    with writer_on(saga.path) as writer:
        result = writer.submit(request.command({"on": False})).result(timeout=10)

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


def _to_wire(value: Any, path: str = "root") -> Any:
    """Encode a pure frozen view/form graph to JSON-safe wire primitives,
    failing on callables, live handles, bytes, mutable sets, or non-string dict keys."""
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    if callable(value):
        raise AssertionError(f"{path}: callable {value!r}")
    if isinstance(value, (Catalog, SagaReads, SeenContext)):
        raise AssertionError(f"{path}: live {type(value).__name__}")
    if is_dataclass(value) and not isinstance(value, type):
        return {
            "__type__": type(value).__qualname__,
            **{
                f.name: _to_wire(getattr(value, f.name), f"{path}.{f.name}")
                for f in fields(value)
            },
        }
    if isinstance(value, tuple):
        return {"__tuple__": [_to_wire(v, f"{path}[{i}]") for i, v in enumerate(value)]}
    if isinstance(value, frozenset):
        items = [_to_wire(v, f"{path}<{i}>") for i, v in enumerate(value)]
        return {
            "__frozenset__": sorted(items, key=lambda x: json.dumps(x, sort_keys=True))
        }
    if isinstance(value, dict):
        out: dict[str, Any] = {}
        for k, v in value.items():
            if not isinstance(k, str):
                raise AssertionError(f"{path}: non-string key {k!r}")
            out[k] = _to_wire(v, f"{path}[{k!r}]")
        return out
    raise AssertionError(f"{path}: non-JSON-serializable {type(value).__name__}")


def _assert_json_roundtrip(value: object, name: str) -> None:
    encoded = _to_wire(value, name)
    raw = json.dumps(encoded, sort_keys=True, allow_nan=False)
    assert json.loads(raw) == encoded, name


def test_page_views_hold_only_pure_serializable_data(tmp_path: Path) -> None:
    """Every page view (`WorksheetView`, `SheetView`, `SagaView`,
    `SagaContentView`) round-trips cleanly through JSON/wire encoding with zero
    callables, `Catalog`, or `SagaReads` references."""
    creating = replace(
        FLAMMA,
        id="ch-creating",
        name="Creating",
        play_state="In Creation",
        creation_ledger=(
            CreationSpend(budget="stage_later_life", target="ab_awareness", amount=5),
        ),
    )
    path = new_saga(tmp_path, KNOWN, FLAMMA, creating)
    # Give `creating` a kept portrait so `PortraitEdits.another` is populated too.
    png = (
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01"
        b"\x08\x02\x00\x00\x00\x90wS\xde\x00\x00\x00\x0cIDATx\x9cc\xf8\xcf\xc0"
        b"\x00\x00\x03\x01\x01\x00\x18\xdd\x8d\xb0\x00\x00\x00\x00IEND\xaeB`\x82"
    )
    with writer_on(path) as writer:
        result = writer.submit(
            SetPortrait(
                actor=Desk(),
                read=RecordsRead({creating.id: 1}),
                character_id=creating.id,
                picture=png,
            )
        ).result(timeout=10)
        assert isinstance(result, Applied)
    with SagaReader.open(path) as reader:
        views = {
            "SagaView": saga_view(reader, DESKTOP, CATALOG),
            "SagaContentView": saga_content_view(reader, DESKTOP, CATALOG),
            "SheetView(In Play)": character_sheet(reader, DESKTOP, FLAMMA.id, CATALOG),
            "SheetView(In Creation)": character_sheet(
                reader, DESKTOP, creating.id, CATALOG
            ),
            "WorksheetView": character_worksheet(reader, DESKTOP, creating.id, CATALOG),
        }
    for name, view in views.items():
        assert view is not None, name
        _assert_json_roundtrip(view, name)


def test_asked_and_questions_hold_no_callables(tmp_path: Path) -> None:
    """`Asked` and every `Question` round-trip through JSON/wire encoding, and
    a `several` question without a `tick` builder is rejected."""
    from armarius.port.biography import AgeForm, BiographyForm
    from armarius.port.houses import EditHouseForm
    from armarius.port.in_play import GainOrLoseForm
    from armarius.port.new_character import NewCharacterForm
    from armarius.port.taking import AddVirtuesForm, EditVirtueForm

    block = TakenEntry(
        id="vf_ability_block",
        copy_id="c-block",
        choices=(
            Chosen(blank="abilities", value="named"),
            Chosen(blank="name of the group", value="Street"),
            Chosen(blank="abilities in it", value="ab_guile"),
        ),
    )
    creating = replace(
        FLAMMA,
        id="ch-creating",
        name="Creating",
        play_state="In Creation",
        virtues_and_flaws=(block,),
    )
    path = new_saga(tmp_path, KNOWN, FLAMMA, creating)
    with SagaReader.open(path) as reader:
        forms = {
            "AddVirtuesForm": AddVirtuesForm(
                character_id=creating.id, kind="virtue", play_state="In Creation"
            ).request(reader, DESKTOP, CATALOG),
            "EditVirtueForm": EditVirtueForm(
                character_id=creating.id, copy_id="c-block"
            ).request(reader, DESKTOP, CATALOG),
            "BiographyForm": BiographyForm(character_id=creating.id).request(
                reader, DESKTOP, CATALOG
            ),
            "AgeForm": AgeForm(character_id=creating.id).request(
                reader, DESKTOP, CATALOG
            ),
            "NewCharacterForm": NewCharacterForm().request(reader, DESKTOP, CATALOG),
            "EditHouseForm": EditHouseForm(character_id=creating.id).request(
                reader, DESKTOP, CATALOG
            ),
            "GainOrLoseForm": GainOrLoseForm(character_id=FLAMMA.id).request(
                reader, DESKTOP, CATALOG
            ),
        }
    for name, form in forms.items():
        assert form is not None, name
        _assert_json_roundtrip(form.asked(), f"{name}.asked")

    listing = SectionView(
        key="items",
        title="Items",
        columns=("Item",),
        entries=(Entry(key="a", cells=("A",)),),
    )
    missing_tick = FormRequest[dict[str, Answer]](
        title="Missing Tick",
        asks=lambda _: Asked(
            questions=(
                Question(
                    key="k", label="Items", kind="several", now=(), listing=listing
                ),
            )
        ),
        build=dict,
    )
    with pytest.raises(ValueError, match="nothing to tick"):
        missing_tick.asked()

    add_virtues = forms["AddVirtuesForm"]
    assert add_virtues is not None
    sub = add_virtues.tick_request({}, "entries", "vf_puissant_ability", ())
    _assert_json_roundtrip(sub.asked(), "AddVirtuesForm.tick.asked")
    edit_block = forms["EditVirtueForm"]
    assert edit_block is not None
    craft = edit_block.tick_request(
        {"abilities": "named"}, "abilities in it", "ab_craft", ()
    )
    _assert_json_roundtrip(craft.asked(), "EditVirtueForm.tick.asked")
