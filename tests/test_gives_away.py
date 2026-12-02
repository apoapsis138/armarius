"""A stage Gives away chosen Secrets of the records its story Involves:
picking one ties it to the story (Part of), and recording the stage's
outcome offers the given-away Secrets not yet revealed, ticked, to Reveal
on Save (each its own record's Reveal and Diary line)."""

from __future__ import annotations

from typing import Any

import pytest

from ars_magica_manager import players, stories, viewing
from ars_magica_manager.commands import Choose, Form
from ars_magica_manager.models import (
    Covenant,
    Creature,
    Link,
    Neighbour,
    Saga,
    Secret,
)


@pytest.fixture(autouse=True)
def _reset_viewer():
    yield
    viewing.use(viewing.STORYGUIDE_VIEWER)


def _saga() -> Saga:
    """A waiting Threat with two stages, Involving a lord (two Secrets)
    and a wolf (one); a hermit it doesn't Involve has one too."""
    saga = Saga(id="s", name="S", current_year=1220, current_season="Spring")
    saga.covenants.append(Covenant(id="home", saga_id="s", name="Home", played=True))
    saga.neighbours += [
        Neighbour(
            id="feud",
            name="The Feud",
            kind="story",
            known=True,
            details={
                "story_kind": "Threat",
                "stages": [
                    {"title": "Cattle go missing", "outcome": "Pending"},
                    {"title": "The ford is held", "outcome": "Pending"},
                ],
            },
            links=[Link("neighbours", "lord"), Link("creatures", "wolf")],
        ),
        Neighbour(
            id="lord",
            name="Lord Otto",
            known=True,
            secrets=[
                Secret("Debt", "In debt.", id="debt"),
                Secret("Heir", "A bastard.", id="heir"),
            ],
        ),
        Neighbour(
            id="hermit", name="The Hermit", secrets=[Secret("Old", "Old.", id="old")]
        ),
    ]
    saga.creatures.append(
        Creature(
            id="wolf", name="The Wolf", secrets=[Secret("Man", "A man.", id="man")]
        )
    )
    return saga


def _story(saga: Saga) -> Neighbour:
    found = saga.neighbour("feud")
    assert found is not None
    return found


def _edit(saga: Saga, row: int) -> Form:
    ops = stories.stage_ops(saga, _story(saga))
    assert ops.edit is not None
    form = ops.edit(row)
    assert isinstance(form, Form)
    return form


def _shown(form: Form) -> dict[str, Any]:
    return {f.key: f.value for f in form.fields()}


def test_a_stage_gives_away_secrets_of_the_records_its_story_involves() -> None:
    saga = _saga()
    form = _edit(saga, 0)
    field = next(f for f in form.fields() if f.key == stories.GIVES_AWAY)
    assert field.items is not None
    choose = field.items.entry(None)
    assert isinstance(choose, Choose)
    # The hermit isn't involved, so his Secret isn't offered.
    assert [c.value for c in choose.choices()] == ["debt", "heir", "man"]
    form.apply({**_shown(form), stories.GIVES_AWAY: ["heir", "man"]})
    assert stories.stages(_story(saga))[0].get(stories.GIVES_AWAY) == ["heir", "man"]
    # Picking one ties it to the story.
    lord, wolf = saga.neighbour("lord"), saga.creatures[0]
    assert lord is not None
    assert [s.part_of for s in lord.secrets] == [[], ["feud"]]
    assert wolf.secrets[0].part_of == ["feud"]


def _giving(saga: Saga, *secret_ids: str) -> None:
    stories.stages(_story(saga))[0][stories.GIVES_AWAY] = list(secret_ids)


def test_picking_ties_the_secret_offered_and_ties_it_again_on_each_save() -> None:
    saga = _saga()
    # An older save's made-up ids: the hermit's Secret shares the lord's.
    hermit = saga.neighbour("hermit")
    assert hermit is not None
    hermit.secrets[0].id = "debt"
    saga.neighbours.remove(hermit)
    saga.neighbours.insert(0, hermit)
    form = _edit(saga, 0)
    form.apply({**_shown(form), stories.GIVES_AWAY: ["debt"]})
    lord = saga.neighbour("lord")
    assert lord is not None
    assert lord.secrets[0].part_of == ["feud"] and hermit.secrets[0].part_of == []
    # Untied from its Secrets form, it is tied again as the stage is saved.
    lord.secrets[0].part_of = []
    form = _edit(saga, 0)
    form.apply(_shown(form))
    assert lord.secrets[0].part_of == ["feud"]


def test_a_secret_of_a_record_no_longer_involved_can_be_taken_off() -> None:
    saga = _saga()
    _giving(saga, "debt")
    _story(saga).links = [
        link for link in _story(saga).links if link.target_id != "lord"
    ]
    form = _edit(saga, 0)
    assert _shown(form)[stories.GIVES_AWAY] == ["debt"]
    form.apply({**_shown(form), stories.GIVES_AWAY: []})
    assert stories.given_away(stories.stages(_story(saga))[0]) == []


def test_a_stage_left_pending_reveals_nothing_though_ticked() -> None:
    saga = _saga()
    _giving(saga, "debt")
    form = _edit(saga, 0)
    form.apply(_shown(form))
    lord = saga.neighbour("lord")
    assert lord is not None and not lord.secrets[0].revealed


def test_recording_an_outcome_reveals_the_ticked_secrets_it_gives_away() -> None:
    saga = _saga()
    _giving(saga, "debt", "heir", "man")
    lord = saga.neighbour("lord")
    assert lord is not None
    lord.secrets[1].revealed_year, lord.secrets[1].revealed_season = 1219, "Winter"
    form = _edit(saga, 0)
    ticks = {f.key: f for f in form.fields() if f.key.startswith(stories.REVEAL)}
    # The heir is known already, so only the debt and the man are offered,
    # ticked, and only once an outcome other than Pending is chosen.
    assert [f.label for f in ticks.values()] == [
        "Reveal Lord Otto: Debt",
        "Reveal The Wolf: Man",
    ]
    assert all(f.value is True for f in ticks.values())
    debt, man = ticks.values()
    assert debt.show_if is not None
    assert not debt.show_if({"outcome": "Pending"})
    assert debt.show_if({"outcome": "Stopped"})
    form.apply({**_shown(form), "outcome": "Stopped", man.key: False})
    assert lord.secrets[0].revealed and not saga.creatures[0].secrets[0].revealed
    assert saga.covenants[0].diary[-1].name == "Revealed: Lord Otto: Debt"
    assert not any(
        k.startswith(stories.REVEAL) for k in stories.stages(_story(saga))[0]
    )


def test_a_stage_already_marked_offers_no_reveal() -> None:
    saga = _saga()
    _giving(saga, "debt")
    stories.stages(_story(saga))[0]["outcome"] = "Stopped"
    form = _edit(saga, 0)
    assert not [f for f in form.fields() if f.key.startswith(stories.REVEAL)]


def test_the_stage_says_what_it_gives_away_to_its_storyguide_alone() -> None:
    saga = _saga()
    _giving(saga, "debt", "man")
    line = "Gives away:[/] Lord Otto: Debt"
    assert line + ", The Wolf: Man" in stories.stage_text(saga, _story(saga), 0)
    anna = players.add(saga, {"name": "Anna", "role": players.STORYGUIDE})
    bruno = players.add(saga, {"name": "Bruno", "role": players.STORYGUIDE})
    player = players.add(saga, {"name": "Pia"})
    saga.creatures[0].storyguide_id = bruno.id
    viewing.use(viewing.viewer_for(anna), saga)
    # Bruno's wolf isn't Anna's to read.
    text = stories.stage_text(saga, _story(saga), 0)
    assert line in text and "Wolf" not in text
    viewing.use(viewing.viewer_for(player), saga)
    assert "Gives away" not in stories.stage_text(saga, _story(saga), 0)


def test_another_storyguide_s_secrets_are_never_offered_and_are_kept() -> None:
    saga = _saga()
    anna = players.add(saga, {"name": "Anna", "role": players.STORYGUIDE})
    bruno = players.add(saga, {"name": "Bruno", "role": players.STORYGUIDE})
    lord = saga.neighbour("lord")
    assert lord is not None
    lord.storyguide_id = bruno.id
    _giving(saga, "debt", "man")
    viewing.use(viewing.viewer_for(anna), saga)
    form = _edit(saga, 0)
    fields = {f.key: f for f in form.fields()}
    assert fields[stories.GIVES_AWAY].value == ["man"]
    assert [f.label for f in fields.values() if f.key.startswith(stories.REVEAL)] == [
        "Reveal The Wolf: Man"
    ]
    form.apply({**_shown(form), stories.GIVES_AWAY: [], "outcome": "Stopped"})
    # Bruno's debt stays given away and hidden; Anna took her wolf's off.
    assert stories.given_away(stories.stages(_story(saga))[0]) == ["debt"]
    assert not lord.secrets[0].revealed
    # Taken off as the outcome was recorded, it isn't revealed either.
    assert not saga.creatures[0].secrets[0].revealed
