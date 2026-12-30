"""Who may reveal a character to the players or hide them again, and when."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from conftest import assert_refused_unchanged, new_saga, writer_on

from armarius.catalog import load_definitive_edition
from armarius.commands import Applied, Put
from armarius.port.known import RevealForm
from armarius.records import TROUPE, Character
from armarius.seats import DESKTOP, TABLE, Viewer
from armarius.store import SagaReader

CATALOG = load_definitive_edition()
VILLAIN = Character(id="char-villain", name="Villain")
REVEAL = RevealForm(character_id=VILLAIN.id, reveal=True)


@pytest.mark.parametrize(
    ("villain", "viewer"),
    [
        (VILLAIN, TABLE),
        (VILLAIN, Viewer("ana", "player")),
        (replace(VILLAIN, known=True), DESKTOP),
        (replace(VILLAIN, owner="ana"), DESKTOP),
        (replace(VILLAIN, owner=TROUPE), DESKTOP),
        (replace(VILLAIN, storyguide_id="seat-beta"), Viewer("alex", "storyguide")),
        (replace(VILLAIN, id="char-other"), DESKTOP),
    ],
)
def test_no_one_is_asked_to_reveal_whom_they_cannot(
    tmp_path: Path, villain: Character, viewer: Viewer
):
    with SagaReader.open(new_saga(tmp_path, villain)) as saga:
        assert REVEAL.request(saga, viewer, CATALOG) is None


def test_a_reveal_agreed_to_late_leaves_the_saga_as_it_is(tmp_path: Path):
    path = new_saga(tmp_path, VILLAIN)
    with writer_on(path) as writer, SagaReader.open(path) as saga:
        first, second = (REVEAL.request(saga, DESKTOP, CATALOG) for _ in range(2))
        assert first is not None and second is not None
        reveal, late = first.build({}), second.build({})
        assert isinstance(reveal, Put) and isinstance(late, Put)
        assert isinstance(writer.submit(reveal).result(5), Applied)
        assert_refused_unchanged(writer, path, late, reason="stale")
        assert REVEAL.request(saga, DESKTOP, CATALOG) is None
        assert saga.get(Character, VILLAIN.id).record.known
