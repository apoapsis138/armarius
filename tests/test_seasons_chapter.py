"""The saga's Seasons chapter and its forms at the port: who went, who the
season still waits for, and the seasons that were played."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import MAY_CAST, new_saga, writer_on
from season_kit import LOST, SPRING, STUDY, plans

from armarius.calendarium import SeasonYear
from armarius.catalog import load_definitive_edition
from armarius.commands import Applied, Command
from armarius.port import AdvanceSeasonForm, DaysAwayForm, FormRequest, Ticked
from armarius.port.needs_you import needs_you
from armarius.port.saga import SagaView, saga_view
from armarius.records import AbilityXp, Character, SeasonPlan
from armarius.seats import DESKTOP, Viewer
from armarius.store import SagaReader

CATALOG = load_definitive_edition()
ANA, SG = Viewer("ana", "player"), Viewer("sg", "storyguide")
OTHER = Viewer("other", "storyguide")
MARCUS = Character(
    id="marcus", name="Marcus", type="magus", owner="ana", virtues_and_flaws=MAY_CAST
)
JOCOSA = Character(
    id="jocosa", name="Jocosa", type="companion", owner="ben", known=True
)
#: Nobody but the storyguide `other` knows of them.
HIDDEN = Character(id="hidden", name="Tremere", type="grog", storyguide_id="other")


def planned(who: str, year: int = 1220, **said: Any) -> SeasonPlan:
    asked: dict[str, Any] = {"season": "Spring", "activity": STUDY} | said
    return SeasonPlan(id=f"{who}-{year}", character_id=who, year=year, **asked)


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return new_saga(
        tmp_path,
        *(MARCUS, JOCOSA, HIDDEN),
        planned("marcus", days_away=10),
        planned("marcus", 1218, applied=True),
        planned("hidden", 1219, season="Winter", applied=True),
        # Passed over by a change of the date, so it was never played.
        planned("hidden", 1217),
    )


def asked(path: Path, form: Any, viewer: Viewer = DESKTOP) -> FormRequest[Any] | None:
    with SagaReader.open(path) as saga:
        return form.request(saga, viewer, CATALOG)


def went(*who: str, days: int = 40) -> dict[str, Any]:
    return {"days": days, "who": tuple(Ticked(value=each) for each in who)}


def submitted(path: Path, request: FormRequest[Any], given: dict[str, Any]) -> None:
    command = request.command(given)
    assert isinstance(command, Command)
    with writer_on(path) as writer:
        assert isinstance(writer.submit(command).result(10), Applied)


def page(path: Path, viewer: Viewer) -> SagaView:
    with SagaReader.open(path) as saga:
        return saga_view(saga, viewer, CATALOG)


def test_days_away_lists_whoever_the_storyguide_runs_and_replaces_their_days(
    path: Path,
):
    form = DaysAwayForm(season=SPRING)
    request = asked(path, form)
    assert request is not None and request.title == "Days Away: Spring 1220"
    days, who = request.asked().questions
    assert who.listing is not None and "Tremere" not in repr(who.listing)
    assert [each.cells for each in who.listing.entries] == [
        ("", "Jocosa", "Companion", "No plan", "0"),
        ("", "Marcus", "Magus", "Exposure: Magic Theory", "10"),
    ]
    assert (days.now, who.label) == (0, "Who Went (0)")
    assert request.asked().problem == "Tick who went."
    assert request.asked(went("marcus", days=93)).problem == "Spring 1220 has 92 days."
    assert request.asked(went("marcus", "jocosa")).questions[1].label == "Who Went (2)"
    # Somebody else's character, whom it never listed, is no answer.
    with pytest.raises(ValueError):
        request.command(went("marcus", "hidden"))
    submitted(path, request, went("marcus", "jocosa"))
    assert {each.days_away for each in plans(path, "marcus")} == {0, 40}
    assert [each.days_away for each in plans(path, "jocosa")] == [40]
    assert asked(path, form, ANA) is None
    assert asked(path, DaysAwayForm(season=SeasonYear("Summer", 1220))) is None


def test_days_away_says_what_a_grog_does_by_default_and_leaves_out_a_season_over(
    tmp_path: Path,
):
    grog = replace(HIDDEN, abilities=(AbilityXp(id="ab_athletics", xp=5),))
    path = new_saga(tmp_path, MARCUS, grog, planned("marcus", applied=True))
    request = asked(path, DaysAwayForm(season=SPRING), OTHER)
    assert request is not None
    listing = request.asked().questions[1].listing
    assert listing is not None
    assert [each.cells for each in listing.entries] == [
        ("", "Tremere", "Grog", "Exposure: Athletics", "0")
    ]


def test_advance_season_lists_who_it_waits_for_until_no_one_is_left(tmp_path: Path):
    path = new_saga(tmp_path, MARCUS, JOCOSA, planned("marcus", activity=LOST))
    form = AdvanceSeasonForm(ends=SPRING)
    request = asked(path, form)
    assert request is not None
    now = request.asked()
    assert now.intro == "Two plans are needed before Spring 1220 can end."
    assert now.says == "Everyone else follows their default plan."
    assert now.to_settle is not None and now.to_settle.title == "Still to Plan"
    rows = [
        (*each.cells[:2], each.cells[2][:1], *(act.label for act in each.acts))
        for each in now.to_settle.entries
    ]
    assert rows == [
        ("Jocosa", "Companion", "N", "Plan"),
        ("Marcus", "Magus", "✘", "Edit"),
    ]
    with pytest.raises(ValueError, match="Two plans are needed"):
        request.command({})

    whole = tmp_path / "planned"
    whole.mkdir()
    ready = new_saga(whole, MARCUS, planned("marcus"))
    request = asked(ready, form)
    assert request is not None
    now = request.asked()
    # Nothing to answer or to read first: it is made at once.
    assert (now.questions, now.says, now.problem, now.to_settle) == ((), "", "", None)
    submitted(ready, request, {})


def test_the_chapter_says_which_seasons_were_played_and_what_waits(path: Path):
    # A season only a character they don't know of had is none to anyone else.
    for viewer, years, last in (
        (OTHER, "2", "Winter 1219"),
        (DESKTOP, "1", "Spring 1218"),
        (ANA, "1", "Spring 1218"),
    ):
        seen = page(path, viewer)
        facts = [(each.label, each.value) for each in seen.seasons_played]
        assert facts == [("Years", years), ("Last", last)]
        assert (seen.days_away is not None) == (viewer != ANA)
    assert [group.key for group in page(path, DESKTOP).needs_you] == ["no_plan"]
    assert page(path, ANA).needs_you == ()
    (waits,) = page(path, SG).needs_you
    assert waits.listed.entries[0].cells[0] == replace(JOCOSA).name


def test_what_waits_among_two_hundred_takes_no_more_reads_than_among_two(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    asked: list[str] = []

    def count(name: str) -> None:
        reads = getattr(SagaReader, name)

        def counted(*given: object, **said: object) -> object:
            asked.append(name)
            return reads(*given, **said)

        monkeypatch.setattr(SagaReader, name, counted)

    for name in ("get", "find", "look_up", "season_plans"):
        count(name)
    found: list[int] = []
    for many in (2, 200):
        folder = tmp_path / str(many)
        folder.mkdir()
        people = [replace(JOCOSA, id=f"c{at}") for at in range(many)]
        unable = [planned(each.id, activity=LOST) for each in people[::2]]
        with SagaReader.open(new_saga(folder, *people, *unable)) as saga:
            asked.clear()
            groups = needs_you(saga, DESKTOP, CATALOG)
            found.append(len(asked))
        assert [len(each.rows) for each in groups] == [many // 2, many // 2]
    few, more = found
    assert few == more and few
