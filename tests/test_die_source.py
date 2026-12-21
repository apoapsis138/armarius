"""The die-source seam (ADR 0018): every die comes from an injected source,
so a seeded one gives the same faces each time it is run."""

from __future__ import annotations

from ars_magica_manager.rules.dice import DieSource, SeededDice, SystemDice


def faces(source: DieSource, count: int) -> list[int]:
    return [source.face(10) for _ in range(count)]


def test_a_seeded_source_replays_the_same_faces():
    first = faces(SeededDice(1220), 40)

    assert faces(SeededDice(1220), 40) == first
    assert faces(SeededDice(1221), 40) != first
    assert set(first) <= set(range(1, 11))
    assert len(set(first)) > 1


def test_a_source_throws_every_face_of_the_die_asked_for_and_no_other():
    for source in (SeededDice(1220), SystemDice()):
        for sides in (6, 10):
            thrown = {source.face(sides) for _ in range(400)}
            assert thrown == set(range(1, sides + 1))
