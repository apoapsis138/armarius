"""Hunger for (Form) Magic, which takes a pawn of vis each season or a Long-Term
Fatigue level (DE p. 133), and a vow not to own any (DE p. 138)."""

from __future__ import annotations

import tempfile
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import INFO, KeepAsIs, assert_refused_unchanged, diary_read
from hypothesis import given, settings
from hypothesis import strategies as st
from seat_permissions_kit import ANA, ANAS, BEN, BENS, OTHER_SG, SEEDED, SG
from sources_kit import MARSH_BORN, practice
from test_character_conditions import day, of, seated
from test_raw_vis import INFERNAL, applied, saga_with, version
from test_spending_vis import FAERIE, lot

from armarius.calendarium import last_night, season_of
from armarius.catalog import load_definitive_edition
from armarius.commands import (
    Actor,
    Advance,
    AdvanceSeason,
    Applied,
    Command,
    ConsumeVisPawn,
    Desk,
    DropVirtueOrFlaw,
    FatigueLost,
    Put,
    RecordsRead,
    RefusedFor,
    Rest,
    SetDate,
    SingleWriter,
    SwitchSource,
    UndoAdvance,
    WholeSaga,
)
from armarius.records import (
    MOST_FATIGUE,
    Character,
    Chosen,
    SagaDate,
    SeasonYear,
    TaintedVisUsed,
    TakenEntry,
    VisHunger,
    VisLot,
)
from armarius.rules import (
    NO_AURA,
    RuleContext,
    check_raw_vis,
    fatigue_level,
)
from armarius.seats import Viewer
from armarius.store import SagaReader

THIRST = {
    **MARSH_BORN,
    "id": "practice:thirst",
    "kind": "flaw",
    "name": "Thirst for {form} (Practice)",
    "blanks": [{"name": "form", "kind": "form"}],
    "facts": [{"name": "hungers_for_vis", "chosen": "form"}],
}
SPRING, SUMMER = SeasonYear("Spring", 1220), SeasonYear("Summer", 1220)


def hunger_for(form: str, copy_id: str = "") -> TakenEntry:
    return TakenEntry(
        id="vf_hunger_for_form_magic",
        copy_id=copy_id or f"c-{form}",
        choices=(Chosen(blank="form", value=form),),
    )


HUNGRY = replace(
    BENS,
    play_state="In Play",
    virtues_and_flaws=(hunger_for("ignem"),),
    known=True,
    # A season waits for a magus's or companion's plan, and not for a grog's.
    type="grog",
)


def hungering(levels: int, *lots: VisLot, other: int = 0) -> Character:
    """Having lost so many levels to it, and `other` Long-Term ones besides."""
    return replace(
        HUNGRY,
        long_term_fatigue=levels + other,
        vis_hungers=(VisHunger(form="ignem", levels_lost=levels),) if levels else (),
        raw_vis=lots,
    )


def consume(actor: Actor, lot_id: str = "v", who: str = "bens") -> ConsumeVisPawn:
    read = RecordsRead({who: SEEDED})
    return ConsumeVisPawn(actor=actor, read=read, character_id=who, lot_id=lot_id)


def whole(path: Path) -> WholeSaga:
    with SagaReader.open(path) as saga:
        return WholeSaga(saga.change_counter)


def moved(writer: SingleWriter, path: Path, to: SagaDate | None = None) -> Applied:
    """What moving on a season came to, or only to a day."""
    asked: Command = AdvanceSeason(actor=SG, read=whole(path))
    if to is not None:
        asked = Advance(actor=SG, read=whole(path), target=to)
    done = writer.submit(asked).result(10)
    assert isinstance(done, Applied) and done.move, done
    return done


def set_to(writer: SingleWriter, path: Path, to: SagaDate) -> None:
    asked = SetDate(actor=SG, read=whole(path), target=to)
    assert isinstance(writer.submit(asked).result(10), Applied)


def diary(path: Path, viewer: Viewer) -> list[str]:
    with SagaReader.open(path) as saga:
        return [entry.words for entry in diary_read(saga, viewer)]


def test_a_year_without_vis_leaves_them_dazed_and_one_pawn_makes_them_tired(
    tmp_path: Path,
):
    """The book's own example (DE p. 133)."""
    path = saga_with(tmp_path, HUNGRY)
    with seated(path) as writer:
        levels: list[str] = []
        for _ in range(4):
            moved(writer, path)
            levels.append(fatigue_level(of(path, "bens")).name)
        assert levels == ["Winded", "Weary", "Tired", "Dazed"]
        fed = replace(of(path, "bens"), raw_vis=(lot("v", pawns=1),))
        applied(writer, path, _placed(fed))
        applied(writer, path, consume(BEN))
    after = of(path, "bens")
    assert fatigue_level(after).name == "Tired"
    assert after.long_term_fatigue == 3
    assert [each.levels_lost for each in after.vis_hungers] == [3]


def _placed(who: Character) -> Command:
    return KeepAsIs(record=who, read=RecordsRead({who.id: SEEDED}))


@pytest.mark.parametrize(
    ("lots", "left", "lost", "said"),
    [
        ((), {}, 1, "no Ignem vis to consume"),
        ((lot("old"), lot("new")), {"old": 2, "new": 3}, 0, "consumed 1 pawn"),
        ((lot("v", pawns=1),), {}, 0, "consumed 1 pawn"),
        # A hidden Taint gives no warning. It is taken as ordinary vis is.
        ((lot("v", INFERNAL),), {"v": 2}, 0, "Infernal, which the players"),
        ((lot("v", FAERIE, known=True),), {"v": 2}, 0, "was Faerie."),
        ((lot("v", INFERNAL, known=True),), {"v": 3}, 1, "known to be Infernal"),
        (
            (lot("bad", INFERNAL, known=True), lot("good")),
            {"bad": 3, "good": 2},
            0,
            "consumed 1 pawn",
        ),
        ((replace(lot("v"), art="creo"),), {"v": 3}, 1, "no Ignem vis to consume"),
        ((replace(lot("v"), art="aquam"),), {"v": 3}, 1, "no Ignem vis to consume"),
    ],
)
def test_a_seasons_last_night_takes_a_pawn_or_a_level(
    tmp_path: Path, lots: tuple[VisLot, ...], left: dict[str, int], lost: int, said: str
):
    path = saga_with(tmp_path, replace(HUNGRY, raw_vis=lots))
    with seated(path) as writer:
        moved(writer, path, day(5, 31))
        assert of(path, "bens").raw_vis == lots
        # It waits for nobody, and is done once, whichever way the night comes.
        reached = moved(writer, path, day(5, 31, night=True)).move
        assert reached and reached.stopped == "target"
        assert said in " ".join(worked.words for worked in reached.worked)
        after = of(path, "bens")
        moved(writer, path)
    assert of(path, "bens") == after
    assert {each.id: each.pawns for each in after.raw_vis} == left
    assert after.long_term_fatigue == lost
    hidden = any(each.taint == INFERNAL and not each.taint_known for each in lots)
    counted = (TaintedVisUsed(taint=INFERNAL, pawns=1),) if hidden else ()
    assert after.tainted_vis_used == counted
    theirs = " ".join(diary(path, Viewer("ben", "player")))
    assert theirs
    # Its player is told of a Taint they know of, and nothing of any other.
    assert ("nfernal" in theirs) is ("known to be Infernal" in said)


@pytest.mark.parametrize(
    ("actor", "lot_id", "changed", "expected"),
    [
        (SG, "v", {}, ""),
        (BEN, "v", {}, ""),
        (ANA, "v", {}, "not permitted"),
        (OTHER_SG, "v", {}, "not permitted"),
        (BEN, "gone", {}, "no longer has that vis"),
        (BEN, "creo", {}, "hunger for Creo vis"),
        (BEN, "v", {"virtues_and_flaws": ()}, "hunger for Ignem vis"),
        (BEN, "v", {"play_state": "In Creation"}, "In Creation"),
        (
            BEN,
            "v",
            {"dead_on": day(3, 1), "death_cause": "injury"},
            "dead",
        ),
    ],
)
def test_who_may_consume_which_vis(
    tmp_path: Path,
    actor: Actor,
    lot_id: str,
    changed: dict[str, object],
    expected: str,
):
    lots = (lot("v"), replace(lot("creo"), art="creo"))
    who = replace(HUNGRY, raw_vis=lots, **changed)
    path = saga_with(tmp_path, ANAS, who)
    with seated(path) as writer:
        if not expected:
            applied(writer, path, consume(actor, lot_id))
            # It was read before that pawn went.
            assert_refused_unchanged(writer, path, consume(actor), reason="stale")
            return
        reason: RefusedFor = "invalid"
        if expected == "not permitted":
            reason, expected = expected, "may not"
        assert_refused_unchanged(
            writer, path, consume(actor, lot_id), reason=reason, match=expected
        )


def test_someone_hidden_and_someone_absent_are_refused_alike(tmp_path: Path):
    """Nor do the words tell whether the lot is there."""
    hidden = replace(HUNGRY, known=False, raw_vis=(lot("v"),))
    path = saga_with(tmp_path, ANAS, hidden)
    with seated(path) as writer:
        for actor in (ANA, OTHER_SG):
            words = {
                assert_refused_unchanged(
                    writer, path, consume(actor, lot_id, who), reason="not permitted"
                ).words
                for who, lot_id in (("bens", "v"), ("bens", "gone"), ("nobody", "v"))
            }
            assert len(words) == 1


def test_an_edit_changes_nothing_of_a_hunger_or_of_what_was_used(tmp_path: Path):
    used = (TaintedVisUsed(taint=INFERNAL, pawns=4),)
    who = replace(hungering(2, lot("v")), tainted_vis_used=used)
    path = saga_with(tmp_path, who)
    fed_by_hand = VisHunger(form="ignem", last_season_covered=SPRING)
    with seated(path) as writer:
        for actor in (SG, BEN):
            for changed in (
                replace(who, vis_hungers=()),
                replace(who, vis_hungers=(fed_by_hand,)),
                replace(who, tainted_vis_used=()),
            ):
                read = RecordsRead({"bens": version(path, "bens")})
                asked = Put(actor=actor, read=read, record=changed, words="Changed.")
                # Refused, or kept as it was.
                writer.submit(asked).result(10)
                kept = of(path, "bens")
                assert kept.vis_hungers == who.vis_hungers
                assert kept.tainted_vis_used == used


def test_a_level_is_said_to_be_lost_only_if_there_was_one_to_lose(tmp_path: Path):
    path = saga_with(tmp_path, hungering(0, other=MOST_FATIGUE))
    with seated(path) as writer:
        reached = moved(writer, path, day(5, 31, night=True)).move
    assert reached
    [worked] = reached.worked
    assert "could lose no more" in worked.words
    assert "lost a Long-Term" not in worked.words


def test_consuming_vis_ends_a_hunger_they_no_longer_have(tmp_path: Path):
    """As any other change to them does."""
    gone = VisHunger(form="aquam", levels_lost=2)
    who = hungering(1, lot("v"), other=2)
    path = saga_with(tmp_path, replace(who, vis_hungers=(*who.vis_hungers, gone)))
    with seated(path) as writer:
        applied(writer, path, consume(BEN))
    after = of(path, "bens")
    assert after.long_term_fatigue == 2
    assert [each.levels_lost for each in after.vis_hungers] == [0, 0]


def test_a_pack_out_of_play_leaves_what_its_hunger_took_to_rest(tmp_path: Path):
    flaw = TakenEntry(
        id="practice:thirst",
        copy_id="c-thirst",
        choices=(Chosen(blank="form", value="aquam"),),
    )
    took = (VisHunger(form="aquam", levels_lost=2),)
    who = replace(
        HUNGRY, virtues_and_flaws=(flaw,), long_term_fatigue=2, vis_hungers=took
    )
    path = saga_with(tmp_path, who)
    practice(path, tmp_path, THIRST)
    with SagaReader.open(path) as saga:
        [source] = saga.saga_sources()
    with seated(path) as writer:
        moved(writer, path, day(3, 10))
        assert of(path, "bens") == who
        off = SwitchSource(actor=Desk(), source_id=source.id, in_play=False)
        assert isinstance(writer.submit(off).result(10), Applied)
        moved(writer, path, day(3, 20))
    after = of(path, "bens")
    assert after.long_term_fatigue == after.vis_hungers[0].levels_lost == 0
    told = diary(path, Viewer("sg", "storyguide"))
    assert sum("no longer hungers for Aquam vis" in words for words in told) == 1


def test_every_pawn_gives_back_a_level_and_the_first_covers_the_season(
    tmp_path: Path,
):
    path = saga_with(tmp_path, hungering(2, lot("v", pawns=4), other=1))
    with seated(path) as writer:
        for levels in (1, 0, 0):
            applied(writer, path, consume(BEN))
            [hunger] = of(path, "bens").vis_hungers
            assert hunger.levels_lost == levels
            assert hunger.last_season_covered == SPRING
        assert of(path, "bens").long_term_fatigue == 1
        # Covered already, so the last night takes nothing.
        moved(writer, path, day(5, 31, night=True))
        assert of(path, "bens").raw_vis == (lot("v", pawns=1),)
        moved(writer, path)
        moved(writer, path)
    assert of(path, "bens").raw_vis == ()
    assert of(path, "bens").vis_hungers[0].last_season_covered == SUMMER


def test_only_the_storyguide_is_told_that_what_a_player_consumed_was_tainted(
    tmp_path: Path,
):
    """Nor does that line keep their storyguide from taking back a move made
    before it."""
    path = saga_with(tmp_path, replace(HUNGRY, raw_vis=(lot("v", INFERNAL),)))
    with seated(path) as writer:
        moved(writer, path, day(5, 1))
        before = of(path, "bens")
        applied(writer, path, consume(BEN))
        theirs = diary(path, Viewer("ben", "player"))
        line = f"{HUNGRY.name} consumed 1 pawn of Ignem vis."
        assert theirs == [f"{line} They are Fresh."]
        told = diary(path, Viewer("sg", "storyguide"))[-2:]
        assert told[0] == theirs[0]
        assert told[1].endswith("was Infernal, which the players don't know.")
        assert "nfernal" not in " ".join(diary(path, Viewer("other", "storyguide")))
        used = (TaintedVisUsed(taint=INFERNAL, pawns=1),)
        assert of(path, "bens").tainted_vis_used == used

        asked = UndoAdvance(actor=SG, confirm_at=whole(path).change_counter)
        assert isinstance(writer.submit(asked).result(10), Applied)
    assert of(path, "bens") == before


def test_a_hunger_for_each_of_two_forms_is_fed_by_its_own(tmp_path: Path):
    """A Content pack's, as the book's own is taken once alone (DE p. 63)."""
    other = TakenEntry(
        id="practice:thirst",
        copy_id="c-thirst",
        choices=(Chosen(blank="form", value="aquam"),),
    )
    both = (hunger_for("ignem"), other)
    lots = (replace(lot("v"), art="aquam"),)
    path = saga_with(tmp_path, replace(HUNGRY, virtues_and_flaws=both, raw_vis=lots))
    practice(path, tmp_path, THIRST)
    with seated(path) as writer:
        moved(writer, path)
    lost = {each.form: each.levels_lost for each in of(path, "bens").vis_hungers}
    assert lost == {"aquam": 0, "ignem": 1}


def test_no_night_gives_back_what_the_hunger_took(tmp_path: Path):
    path = saga_with(tmp_path, hungering(2, other=2))
    asleep = replace(
        hungering(2, other=3),
        night_terrors_sleeping_until=day(3, 3),
        fatigue_counts_from=day(3, 1),
    )
    with seated(path) as writer:
        # Something has to begin their nights, as whatever tired them would.
        applied(writer, path, _by_hand(4))
        moved(writer, path, day(4, 1))
        assert of(path, "bens").long_term_fatigue == 2
        applied(writer, path, _placed(asleep))
        set_to(writer, path, day(3, 2))
        moved(writer, path, day(3, 9))
    woken = of(path, "bens")
    assert woken.night_terrors_sleeping_until is None
    assert woken.long_term_fatigue == woken.vis_hungers[0].levels_lost == 2


def _by_hand(long_term: int) -> Rest:
    lost = FatigueLost(short_term=0, long_term=long_term)
    return Rest(
        actor=SG, read=RecordsRead({"bens": SEEDED}), character_id="bens", to=lost
    )


def test_fatigue_set_by_hand_clears_what_the_hunger_took_and_feeds_nothing(
    tmp_path: Path,
):
    path = saga_with(tmp_path, hungering(3, lot("v", pawns=1)))
    with seated(path) as writer:
        applied(writer, path, _by_hand(1))
        [hunger] = of(path, "bens").vis_hungers
        assert (hunger.levels_lost, hunger.last_season_covered) == (1, None)
        applied(writer, path, _by_hand(0))
        applied(writer, path, _by_hand(2))
        # Those two are no hunger's, so a pawn owes nothing for them.
        applied(writer, path, consume(BEN))
    after = of(path, "bens")
    assert after.long_term_fatigue == 2
    assert after.vis_hungers[0].levels_lost == 0


@pytest.mark.parametrize("edited", [False, True])
def test_a_flaw_dropped_leaves_its_levels_to_rest_and_the_season_covered(
    tmp_path: Path, edited: bool
):
    path = saga_with(tmp_path, hungering(3, lot("v")))
    with seated(path) as writer:
        applied(writer, path, consume(BEN))
        drop: Command = DropVirtueOrFlaw(
            actor=SG,
            read=RecordsRead({"bens": SEEDED}),
            character_id="bens",
            copy_id="c-ignem",
        )
        if edited:
            without = replace(of(path, "bens"), virtues_and_flaws=())
            read = RecordsRead({"bens": SEEDED})
            drop = Put(actor=SG, read=read, record=without, words="Changed.")
        applied(writer, path, drop)
        dropped = of(path, "bens")
        assert dropped.long_term_fatigue == 2
        assert dropped.vis_hungers[0].levels_lost == 0
        moved(writer, path, day(3, 20))
        assert of(path, "bens").long_term_fatigue == 0
        # Taken again in the season its pawn covered.
        flaws = (hunger_for("ignem"),)
        again = replace(of(path, "bens"), virtues_and_flaws=flaws)
        applied(writer, path, _placed(again))
        moved(writer, path)
    assert of(path, "bens").raw_vis == (lot("v", pawns=2),)


def test_a_date_set_by_hand_works_out_no_hunger_and_only_the_living_have_one(
    tmp_path: Path,
):
    being_made = replace(HUNGRY, id="made", play_state="In Creation")
    dead = replace(HUNGRY, id="dead", dead_on=day(3, 1), death_cause="injury")
    path = saga_with(tmp_path, HUNGRY, being_made, dead)
    with seated(path) as writer:
        set_to(writer, path, day(11, 30, night=True))
        assert of(path, "bens") == HUNGRY
        moved(writer, path)
    assert of(path, "bens").long_term_fatigue == 1
    assert (of(path, "made"), of(path, "dead")) == (being_made, dead)


def test_baneful_circumstances_keep_the_level_from_coming_back_until_they_end(
    tmp_path: Path,
):
    """They recover no Fatigue then (DE p. 119), and what they consumed has
    freed the level for rest to give back."""
    who = replace(hungering(2, lot("v")), baneful_circumstances=True)
    path = saga_with(tmp_path, who)
    with seated(path) as writer:
        applied(writer, path, consume(BEN))
    after = of(path, "bens")
    assert after.long_term_fatigue == 2
    [hunger] = after.vis_hungers
    assert (hunger.levels_lost, hunger.last_season_covered) == (1, SPRING)


_LOTS = st.lists(
    st.tuples(
        st.integers(1, 3),
        st.sampled_from([None, INFERNAL, FAERIE]),
        st.booleans(),
        st.booleans(),
    ),
    max_size=3,
)


@settings(max_examples=15, deadline=None)
@given(_LOTS, st.integers(0, 3), st.integers(0, 2), st.integers(0, 2))
def test_undoing_a_season_puts_a_hungry_character_back_whole(
    held: list[tuple[int, str | None, bool, bool]], levels: int, other: int, on: int
):
    lots = tuple(
        replace(
            lot(f"v{at}", taint, known=known and taint is not None, pawns=pawns),
            art="ignem" if feeds else "creo",
        )
        for at, (pawns, taint, known, feeds) in enumerate(held)
    )
    with tempfile.TemporaryDirectory() as folder:
        path = saga_with(Path(folder), hungering(levels, *lots, other=other))
        with seated(path) as writer:
            for _ in range(on):
                moved(writer, path)
            before = of(path, "bens")
            moved(writer, path)
            after = of(path, "bens")
            pawns = [sum(e.pawns for e in who.raw_vis) for who in (before, after)]
            lost = [sum(e.levels_lost for e in w.vis_hungers) for w in (before, after)]
            # A pawn or a level, and never both.
            ate = pawns[0] - pawns[1]
            assert ate in (0, 1)
            assert lost[1] == (max(0, lost[0] - 1) if ate else lost[0] + 1)
            assert after.vis_hungers[0].levels_lost <= after.long_term_fatigue
            assert isinstance(writer.submit(UndoAdvance(actor=SG)).result(10), Applied)
        assert of(path, "bens") == before


def test_what_is_said_of_the_vis_they_hold():
    """A vow not to own any (DE p. 138), and vis with a warning that is all there
    is for a hunger (DE p. 133)."""
    book = load_definitive_edition()
    vows = TakenEntry(id="vf_monastic_vows_hermetic", copy_id="c-vows")

    def said(who: Character, month: int = 5) -> list[tuple[str, int]]:
        context = RuleContext(
            saga=replace(INFO, date=day(month, 2)),
            character=who,
            aura=NO_AURA,
            catalog=book,
        )
        found = check_raw_vis(context)
        assert {check.mark for check in found} <= {"☞"}
        return [(check.words, check.citation.page) for check in found]

    vowed = replace(HUNGRY, virtues_and_flaws=(vows,), raw_vis=(lot("v"),))
    cannot = [("You cannot own vis.", 138)]
    assert said(vowed) == said(replace(vowed, play_state="In Creation")) == cannot
    assert said(replace(vowed, raw_vis=())) == []

    bad = lot("bad", INFERNAL, known=True)
    hungry = replace(HUNGRY, raw_vis=(bad,))
    only = "Only Infernal Ignem vis is left. Consume it, or go hungry."
    assert said(hungry) == [(only, 133)]
    covered = VisHunger(form="ignem", last_season_covered=SPRING)
    assert said(replace(hungry, vis_hungers=(covered,))) == []
    assert said(replace(hungry, vis_hungers=(covered,)), 6) != []
    for lots in ((), (bad, lot("good")), (lot("hidden", INFERNAL),)):
        assert said(replace(hungry, raw_vis=lots)) == []
    assert said(replace(hungry, play_state="In Creation")) == []


def test_a_hunger_no_saga_can_keep_is_refused():
    for wrong in (
        {"form": "creo"},
        {"levels_lost": -1},
        {"last_season_covered": SeasonYear("Spring", 0)},
        {"last_season_hungry": SeasonYear("Winter", 10_000)},
    ):
        with pytest.raises(ValueError, match="."):
            VisHunger(**{"form": "ignem", **wrong})
    last = last_night(season_of(SagaDate(year=1, month=1, day=1)))
    assert VisHunger(form="ignem", last_season_covered=season_of(last))
    with pytest.raises(ValueError, match="Long-Term"):
        replace(hungering(2), long_term_fatigue=1)
    with pytest.raises(ValueError, match="hunger"):
        replace(HUNGRY, vis_hungers=(VisHunger(form="ignem"),) * 2)
