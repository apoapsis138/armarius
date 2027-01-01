"""A character's printed sheet: its blocks, what each copy holds, and where
its pages break, with no UI library."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from itertools import pairwise
from pathlib import Path

import pytest
from conftest import INFO, new_saga, taken_as, worn

from armarius import print_layout as pl
from armarius.catalog import load_definitive_edition
from armarius.markdown_sheet import render
from armarius.port.printing import (
    MarkdownForm,
    PrintForm,
    PrintTroupeForm,
    file_stem,
    printed_sheet,
    printed_troupe,
)
from armarius.records import (
    TROUPE,
    AbilityXp,
    ArtXp,
    Character,
    Covenant,
    Goal,
    PersonalityTrait,
    Reputation,
    Secret,
    TakenEntry,
    VisLot,
)
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader

CATALOG = load_definitive_edition()
MAGUS = Character(
    id="ch-flamma",
    name="Flamma",
    type="magus",
    house="house_flambeau",
    covenant_id="cov-hidden",
    sigil_holder_id="ch-hidden",
    wizard_sigil="A faint smell of woodsmoke.",
    presence=-1,
    stamina=1,
    gear=(replace(worn("armor_metal_reinforced_leather", "partial"), id="armor"),),
    arts=(ArtXp(art="creo", xp=15), ArtXp(art="ignem", xp=55)),
    abilities=(
        AbilityXp(id="ab_lost", xp=5),
        AbilityXp(id="ab_awareness", xp=30, specialty="searching"),
        AbilityXp(id="ab_magic_theory", xp=30),
    ),
    spells=(
        TakenEntry(id="spell_lost"),
        TakenEntry(id="spell_vipers_gaze"),
        TakenEntry(id="spell_agony_of_the_beast"),
        TakenEntry(id="spell_pilum_of_fire"),
        TakenEntry(id="spell_transformation_of_the_ravenous_beast_to_the_torpid_toad"),
    ),
    virtues_and_flaws=(
        TakenEntry(id="vf_lost"),
        TakenEntry(id="vf_tough"),
        TakenEntry(id="vf_large"),
        TakenEntry(id="vf_poor_formulaic_magic"),
    ),
    personality_traits=(PersonalityTrait(name="Brave", score=3),),
    reputations=(Reputation(content="Hothead", type="rep_local", bad=False, xp=15),),
    private_notes="Owes the redcap.\n\nTwice.",
    appearance="Singed eyebrows.",
    secrets=(
        Secret(id="s1", title="The Letter", text="They burned it."),
        Secret(id="s2", title="Their Name", text="Not their own.", revealed=INFO.date),
    ),
)
#: Home to a magus, unknown to the players.
HIDDEN = Covenant(id="cov-hidden", name="Val-Negra")
HOLDER = Character(id="ch-hidden", name="Quintus", type="magus")
STORYGUIDE = pl.PrintOptions(copy=pl.STORYGUIDE_COPY)


def printed(
    folder: Path,
    options: pl.PrintOptions = STORYGUIDE,
    who: Character = MAGUS,
    viewer: Viewer = DESKTOP,
) -> pl.Document | None:
    fresh = folder / str(len(list(folder.iterdir())))
    fresh.mkdir()
    with SagaReader.open(new_saga(fresh, HIDDEN, HOLDER, who)) as saga:
        return printed_sheet(saga, viewer, who.id, CATALOG, options)


def test_what_is_asked_starts_from_the_last_answers_that_still_fit(tmp_path: Path):
    known = replace(MAGUS, known=True, sigil_holder_id=None)
    form = PrintForm(character_id=MAGUS.id)
    bad = {"sheet": 3, "paper": "Legal", "theme": None, "background": []}
    with SagaReader.open(new_saga(tmp_path, HIDDEN, known)) as saga:

        def asked(kept: object, viewer: Viewer = DESKTOP) -> dict[str, object]:
            request = replace(form, kept=kept).request(saga, viewer, CATALOG)
            assert request is not None
            return {q.key: q.now for q in request.asked().questions}

        first = asked(None)
        assert first["copy"] == pl.PLAYER_COPY and first["sheet"] == pl.FULL_RECORD
        for kept in ("A4", ["A4"], bad, {"copy": pl.STORYGUIDE_COPY}):
            assert asked(kept) == first
        assert asked({"paper": pl.A4}) == {**first, "paper": pl.A4}
        # Only a storyguide is asked which copy, and gets a Player copy unasked.
        player = Viewer("someone-else", "player")
        assert "copy" not in asked(None, player)
        request = form.request(saga, player, CATALOG)
        assert request is not None
        answers = {q.key: q.now for q in request.asked().questions}
        assert request.build(answers) == pl.PrintOptions()
        nobody = replace(form, character_id="ch-none")
        assert nobody.request(saga, DESKTOP, CATALOG) is None


@pytest.mark.parametrize(
    ("typed", "written"),
    [
        ("Flamma", "Flamma.md"),
        ('"sub/a.b"', "sub/a.b.md"),
        *((bad, None) for bad in ("", '" "', ".", "..", "sub/", "sub/.", "there")),
    ],
)
def test_the_markdown_file_is_a_file_in_the_exports_folder(
    tmp_path: Path, typed: str, written: str | None
):
    folder = tmp_path / "exports"  # there is none until something is written
    if typed == "there":
        (folder / typed).mkdir(parents=True)
    form = MarkdownForm(character_id=MAGUS.id, folder=folder)
    with SagaReader.open(new_saga(tmp_path, HIDDEN, HOLDER, MAGUS)) as saga:
        request = form.request(saga, DESKTOP, CATALOG)
    assert request is not None
    answers = {q.key: q.now for q in request.asked().questions} | {"file": typed}
    asked = request.asks(answers)
    assert bool(asked.problem) == (written is None)
    if written:
        assert request.build(answers).path == folder / written
    names = ('a:b\x00?"c. ', "...", "Ünna of X")
    assert [file_stem(name) for name in names] == ["abc", "Untitled", "Ünna of X"]


def _every(blocks: list[pl.Block] | tuple[pl.Block, ...]) -> Iterator[pl.Block]:
    """Each block, and those set within it."""
    for block in blocks:
        yield block
        if isinstance(block, pl.Flow):
            yield from _every(block.blocks)
        if isinstance(block, pl.Columns):
            yield from _every((*block.left, *block.right))


def _of[T](doc: pl.Document | None, kind: type[T]) -> list[T]:
    assert doc is not None
    return [block for block in _every(doc.blocks) if isinstance(block, kind)]


def _chapters(doc: pl.Document | None) -> list[str]:
    return [heading.text for heading in _of(doc, pl.Heading) if heading.level == 1]


def test_a_magus_full_record_follows_the_page_plan(tmp_path: Path):
    doc = printed(tmp_path)
    assert doc is not None
    assert _chapters(doc) == [
        "Abilities",
        "Combat & Condition",
        "Virtues & Flaws",
        "Hermetic Background",
        "Hermetic Arts",
        "Description & Biography",
        "Notes",
        "Secrets",
    ]
    assert [b for a, b in pairwise(doc.blocks) if isinstance(a, pl.NewPage)] == [
        pl.Heading("Hermetic Background"),
        pl.Heading("Description & Biography"),
        pl.GrimoireTitle("Flamma"),
    ]
    abilities = next(t for t in _of(doc, pl.Table) if t.two_up)
    # One the catalog lacks is in no group, and comes first.
    assert abilities.groups == ((1, "General"), (2, "Arcane"))
    assert [cell.text for cell in abilities.rows[1]] == [
        "Awareness",
        "searching",
        "3",
        "30/50",
    ]
    (scores,) = _of(doc, pl.ScoreBoxes)
    assert ("Presence", "−1") in scores.items
    # One the catalog lacks is still named, before the Virtues.
    assert _of(doc, pl.Entry)[0].name == "Lost"
    assert pl.Heading("Wizard's Sigil", 2) in doc.blocks
    assert pl.Paragraph("A faint smell of woodsmoke.") in doc.blocks


def test_a_printed_magus_has_a_parens_and_filii_as_far_as_its_copy_may_say(
    tmp_path: Path,
):
    trained = [
        replace(HOLDER, id=f"ch-{name}", name=name, parens_id=MAGUS.id, known=known)
        for name, known in (("Marcus", True), ("Secundus", False))
    ]
    magus = replace(MAGUS, known=True, parens_id=HOLDER.id)
    path = new_saga(tmp_path, HIDDEN, HOLDER, magus, *trained)
    with SagaReader.open(path) as saga:
        for copy, names in (
            (pl.STORYGUIDE_COPY, ("Marcus", "Secundus")),
            (pl.PLAYER_COPY, ("Marcus",)),
        ):
            options = replace(STORYGUIDE, copy=copy)
            doc = printed_sheet(saga, DESKTOP, MAGUS.id, CATALOG, options)
            assert doc is not None
            at = doc.blocks.index(pl.Heading("Filii", 2))
            said = tuple(("No House", name) for name in names)
            assert doc.blocks[at + 1] == pl.Facts(said, 3)
            written = render(doc).partition("### Filii\n")[2]
            for name in ("Marcus", "Secundus"):
                row = f"| **No House** | {name} |"
                assert (row in written) == (name in names)
            # The players don't know of Quintus, who trained them.
            told = copy == pl.STORYGUIDE_COPY
            facts = [pair for block in _of(doc, pl.Facts) for pair in block.facts]
            assert (("Parens", "Quintus") in facts) == told
            assert any(label == "Parens" for label, _ in facts) == told
            assert ("| **Parens** | Quintus |" in render(doc)) == told


def test_the_grimoire_gives_each_spell_in_full(tmp_path: Path):
    *known, lost = _of(printed(tmp_path), pl.Spell)
    # By Form, the highest level first, then by name; the unknown last.
    assert [spell.name for spell in known] == [
        "Transformation of the Ravenous Beast to the Torpid Toad",
        "Agony of the Beast",
        "Viper's Gaze",
        "Pilum of Fire",
    ]
    assert lost == pl.Spell("spell_lost", "Not in the catalog", "", "")
    pilum = known[-1]
    assert pilum.arts == "CrIg 20"
    assert pilum.parameters == "R: Voice, D: Momentary, T: Individual"
    # Creo 5 + Ignem 10 + Stamina 1 - Encumbrance 1, and Poor Formulaic
    # Magic's -5, which only the total has (DE pp. 213).
    assert pilum.casting == "Casting Total 10 + die"
    assert pilum.description.startswith("A 2-foot, thick, spear-shaped jet of fire")


def test_a_copy_holds_only_what_its_reader_may_read(tmp_path: Path):
    """The players know neither the character, the covenant nor who holds
    their voting sigil."""
    whole, players = printed(tmp_path), printed(tmp_path, pl.PrintOptions())
    hidden = (
        "The Letter",
        "They burned it.",
        "Owes the redcap",
        "Val-Negra",
        "Quintus",
    )
    assert all(words in repr(whole) for words in hidden)
    assert not any(words in repr(players) for words in hidden)
    assert "Not their own." in repr(players)
    # Not even what the storyguide printing it reads as one who plays them.
    played = replace(MAGUS, owner=TROUPE, storyguide_id="ana", known=True)
    for reader in (DESKTOP, Viewer("ana", "storyguide")):
        copy = printed(tmp_path, pl.PrintOptions(), played, reader)
        assert copy is not None and "Owes the redcap" not in repr(copy)
    assert "Owes the redcap" in repr(
        printed(tmp_path, pl.PrintOptions(), played, Viewer("ana", "player"))
    )
    goals = (Goal(id="a", words="Find Quill"), Goal(id="b", words="Rest", shared=True))
    aims = replace(played, goals=goals)
    own = printed(tmp_path, pl.PrintOptions(), aims, Viewer("ana", "player"))
    assert "Find Quill" in repr(own)
    copy = repr(printed(tmp_path, pl.PrintOptions(), aims))
    assert "Rest" in copy and "Find Quill" not in copy
    # Asking for a Storyguide copy gives nobody else more than they may read.
    other, known = Viewer("someone-else", "player"), replace(MAGUS, known=True)
    assert printed(tmp_path, viewer=other) is None
    assert printed(tmp_path, who=known, viewer=other) == printed(
        tmp_path, pl.PrintOptions(), known
    )


def test_the_troupe_prints_whoever_has_a_player_as_the_copys_reader_may_have_them(
    tmp_path: Path,
):
    played = (
        replace(MAGUS, player_name="Ana"),
        Character(id="ch-alys", name="Alys", owner="ana"),
        Character(id="ch-wat", name="Wat", type="grog", owner=TROUPE),
    )
    others = HIDDEN, HOLDER, Character(id="ch-bo", name="Bo")
    seat, form = Viewer("ana", "player"), PrintTroupeForm()
    with SagaReader.open(new_saga(tmp_path, *others, *played)) as saga:

        def titles(viewer: Viewer) -> list[str]:
            made = printed_troupe(saga, viewer, CATALOG, STORYGUIDE)
            return [doc.title for doc in made]

        whole = printed_troupe(saga, DESKTOP, CATALOG, STORYGUIDE)
        copies = printed_troupe(saga, DESKTOP, CATALOG, pl.PrintOptions())
        # In the order The Troupe lists them, each as their own sheet prints.
        assert [doc.title for doc in whole] == ["Alys", "Flamma", "Wat"]
        assert whole[1] == printed_sheet(saga, DESKTOP, MAGUS.id, CATALOG, STORYGUIDE)
        assert "They burned it." in repr(whole)
        for hidden in ("The Letter", "They burned it.", "Owes the redcap", "Val-Negra"):
            assert hidden not in repr(copies)
        assert len(copies) == 3
        # A player has only those they know of, and isn't asked which copy.
        assert titles(seat) == ["Alys", "Wat"]
        for viewer, asked in ((DESKTOP, True), (seat, False)):
            request = form.request(saga, viewer, CATALOG)
            assert request is not None and request.title == "Print to PDF"
            questions = [q.key for q in request.asked().questions]
            assert ("copy" in questions) == asked and "paper" in questions
    (tmp_path / "none").mkdir()
    with SagaReader.open(new_saga(tmp_path / "none", *others)) as saga:
        assert form.request(saga, DESKTOP, CATALOG) is None
        assert printed_troupe(saga, DESKTOP, CATALOG, STORYGUIDE) == ()


@pytest.mark.parametrize(
    ("size", "light", "incapacitating", "dead"),
    [(-5, "1", "4", "5+"), (0, "1–5", "16–20", "21+"), (3, "1–8", "25–32", "33+")],
)
def test_wound_ranges_follow_size(
    size: int, light: str, incapacitating: str, dead: str
):
    """DE p. 404's Damage Table."""
    rows = pl.condition(size).wounds
    assert [rows[0].range, rows[3].range, rows[4].range] == [
        light,
        incapacitating,
        dead,
    ]


def test_what_the_saga_does_not_keep_is_left_to_pencil_in(tmp_path: Path):
    doc = printed(tmp_path)
    (condition,) = _of(doc, pl.Condition)
    assert [(row.penalty, row.recovery) for row in condition.fatigue] == [
        ("", ""),
        ("0", "2 min."),
        ("−1", "10 min."),
        ("−3", "30 min."),
        ("−5", "1 hr."),
        ("", "2 hr."),
    ]
    # Large makes them Size 1, and Tough adds 3 to Soak.
    assert condition.wounds[0].range == "1–6"
    assert _of(doc, pl.CombatSummary) == [pl.CombatSummary("+6", "1")]
    assert _of(doc, pl.Weapons) == [pl.Weapons(5)]
    assert _of(doc, pl.Equipment) == [pl.Equipment(5)]


def test_a_play_sheet_is_what_is_rolled(tmp_path: Path):
    doc = printed(tmp_path, replace(STORYGUIDE, sheet=pl.PLAY_SHEET))
    assert _chapters(doc) == ["Abilities", "Combat & Condition", "Hermetic Arts"]
    assert not _of(doc, pl.Spell) and not _of(doc, pl.Entry)
    spells = _of(doc, pl.Table)[-1]
    assert [cell.text for cell in spells.rows[3]] == [
        "Pilum of Fire",
        "CrIg 20",
        "Voice / Momentary / Individual",
        "10",
    ]


def test_a_total_that_counts_the_focus_is_marked_and_explained_on_paper(
    tmp_path: Path,
):
    ticked = tuple(
        replace(each, within_focus=each.id in ("spell_pilum_of_fire", "spell_lost"))
        for each in MAGUS.spells
    )
    focus = taken_as("vf_major_magical_focus", "fire", copy_id="focus")
    held = replace(MAGUS, spells=ticked)
    focused = replace(held, virtues_and_flaws=(*held.virtues_and_flaws, focus))
    beneath = pl.Paragraph(
        "† Within Magical Focus: fire. Its lowest applicable Art, a requisite "
        "included, counts again (DE p. 94).",
        note=True,
    )
    play = replace(STORYGUIDE, sheet=pl.PLAY_SHEET)

    def casts(who: Character) -> tuple[list[pl.Block], list[str], list[pl.Block]]:
        doc, full = printed(tmp_path, play, who), printed(tmp_path, who=who)
        assert doc is not None and full is not None
        grimoire = full.blocks[full.blocks.index(pl.GrimoireTitle(who.name)) :]
        rows = _of(doc, pl.Table)[-1].rows
        return doc.blocks, [row[-1].text for row in rows], grimoire

    # Creo 5, the lower of Pilum of Fire's Arts, counts again.
    blocks, totals, grimoire = casts(focused)
    assert blocks[-1] == grimoire[1] == beneath
    assert totals[3:] == ["15 †", ""] and not any("†" in it for it in totals[:3])
    said = [each.casting for each in grimoire if isinstance(each, pl.Spell)]
    assert said[3:] == ["Casting Total 15 † + die", ""]
    # Ticked with no Focus, nothing is marked.
    blocks, totals, grimoire = casts(held)
    assert totals[3] == "10" and beneath not in (*blocks, *grimoire)


def test_empty_sections_are_left_off(tmp_path: Path):
    grog = Character(id="ch-grog", name="Rolf", type="grog")
    full = printed(tmp_path, who=grog)
    # Every record says which hand they use.
    assert _chapters(full) == ["Combat & Condition", "Description & Biography"]
    assert not _of(full, pl.Blanks)
    play = printed(tmp_path, replace(STORYGUIDE, sheet=pl.PLAY_SHEET), grog)
    assert _chapters(play) == ["Combat & Condition"]


@pytest.mark.parametrize("sheet", [pl.FULL_RECORD, pl.PLAY_SHEET])
def test_raw_vis_is_printed_lot_by_lot_with_a_line_to_pencil_in_more(
    tmp_path: Path, sheet: str
):
    """A Player copy has a Taint only once the players know of it."""
    lots = (
        VisLot(id="v1", art="vim", pawns=5, words="amber", taint="taint_infernal"),
        VisLot(id="v2", art="creo", pawns=2, taint="taint_faerie", taint_known=True),
    )
    grog = Character(id="ch-grog", name="Rolf", type="grog", raw_vis=lots)
    hidden = {pl.STORYGUIDE_COPY: "Infernal (unknown)", pl.PLAYER_COPY: ""}
    for who, level in ((replace(MAGUS, raw_vis=lots), 2), (grog, 1)):
        for copy, taint in hidden.items():
            doc = printed(tmp_path, pl.PrintOptions(copy=copy, sheet=sheet), who)
            assert doc is not None
            at = doc.blocks.index(pl.Heading("Raw Vis", level))
            table, line = doc.blocks[at + 1 : at + 3]
            assert isinstance(table, pl.Table) and line == pl.Blanks(1)
            said = [
                [c.text for c in row if isinstance(c, pl.Cell)] for row in table.rows
            ]
            assert said == [["Vim", "5", "amber", taint], ["Creo", "2", "", "Faerie"]]
            assert ("Infernal" in render(doc)) is bool(taint)
            assert "amber" in render(doc)
    # A magus with none has the line alone.
    empty = printed(tmp_path, replace(STORYGUIDE, sheet=sheet))
    assert empty is not None
    at = empty.blocks.index(pl.Heading("Raw Vis", 2))
    assert empty.blocks[at + 1] == pl.Blanks(1)


# ---------------------------------------------------------------- pagination


def _pages(*pieces: pl.Piece) -> list[list[pl.Placement]]:
    return pl.paginate(pieces, 300)


def _indexes(*pieces: pl.Piece) -> list[list[int]]:
    return [[place.index for place in page] for page in _pages(*pieces)]


def test_pages_break_between_blocks():
    new, soft = pl.Piece(0, new_page=True), pl.Piece(0, new_page=True, soft=True)
    heading, body = pl.Piece(20, keep_with_next=True), pl.Piece(60)
    assert _indexes(*[pl.Piece(90, 10)] * 7) == [[0, 1, 2], [3, 4, 5], [6]]
    # A heading goes on with what it heads, and no page is left empty.
    assert _indexes(pl.Piece(260), heading, body) == [[0], [1, 2]]
    assert _indexes(body, new, new, body) == [[0], [3]]
    # A soft break only when little of the page is left.
    assert _indexes(pl.Piece(100), soft, body) == [[0, 2]]
    assert _indexes(pl.Piece(250), soft, pl.Piece(20)) == [[0], [2]]


def test_long_tables_and_columns_run_on():
    rows = (20.0,) * 30
    table = pl.Piece(620, header=20, rows=rows)
    parts = [p for page in _pages(pl.Piece(100), table) for p in page if p.index]
    assert (parts[0].first, parts[-1].last, len(parts)) == (0, 30, 3)
    assert all(a.last == b.first and b.header for a, b in pairwise(parts))
    tall = [p.top + table.header + sum(rows[p.first : p.last]) for p in parts]
    assert max(tall) <= 300
    # Lines to pencil in under a table go on with the last of its rows.
    for above in range(0, 300, 10):
        for n in (1, 5, 6, 13, 30):
            lots = pl.Piece(20 + 20 * n, 8, header=20, rows=(20.0,) * n, tail=26)
            pages = _pages(pl.Piece(above), lots, pl.Piece(18))
            assert [each.index for each in pages[-1]][-2:] == [1, 2], (above, n)
            assert pages[-1][-1].top + 18 <= 300
    # So does a table that fills a page without them, however few its rows.
    for above in range(0, 300, 10):
        lots = pl.Piece(285, 8, header=20, rows=(90.0, 90.0, 85.0), tail=26)
        pages = _pages(pl.Piece(above), lots, pl.Piece(18))
        assert [each.index for each in pages[-1]][-2:] == [1, 2], above
    # Few rows, but more than a page of them.
    few = pl.Piece(840, rows=(280.0,) * 3)
    for piece in (few, replace(few, two_up=True)):
        assert len(_pages(piece)) == (2 if piece.two_up else 3)
    # A column never ends on a heading.
    run, keeps = (20.0, 60.0, 20.0, 60.0), (True, False, True, False)
    columns = pl.Piece(160, runs=(run, ()), run_keeps=(keeps, ()))
    spans = [
        p.spans[0] for page in _pages(pl.Piece(200), columns) for p in page if p.index
    ]
    assert spans == [(0, 2), (2, 4)]
    # A table in two columns balances them at the start of a group.
    uneven = (29.0, 16.0, 16.0, 29.0, 16.0, 16.0, 16.0)
    two_up = pl.Piece(0, header=15, rows=uneven, two_up=True, breaks=(0, 3), cont=13)
    assert pl.balance(two_up, 0, len(uneven)) == 3
    # Rows above the first group have no name to set again.
    assert pl.column_height(replace(two_up, breaks=(3,)), 1, 3) == 32
    assert pl.column_height(two_up, 1, 3) == 32 + two_up.cont
