"""What the Supernatural Virtues and Flaws give, and who may hold them.

Books cited, all in Ars Magica Fifth Edition: Definitive Edition:
- Blood of the Nephilim, Demonic Blood and Demonic Might: pp. 72 and 75-76
- Folk Magic and Strong Faerie Blood: pp. 81-82 and 110
- Bound to (Role), Cursed Guile and False Power: pp. 121, 124 and 128-129
- Flawed Powers: p. 130
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
from conftest import INFO, Falls, new_saga, writer_on
from creation_kit import (
    drop,
    edit,
    held,
    path_fixture,  # noqa: F401
    send,
    strict_fixture,  # noqa: F401
    writer_fixture,  # noqa: F401
)
from rules_kit import FLAMMA, LOOK, MUNDANE, cited_line, roll_made

from armarius.catalog import EntryRef, load_definitive_edition
from armarius.commands import Applied, BotchDice, SingleWriter, TakeVirtueOrFlaw
from armarius.records import Chosen, TakenEntry
from armarius.rules import NO_AURA, RuleContext, points_held
from armarius.store import SagaReader


@pytest.mark.parametrize(("ability", "cursed"), [("ab_guile", 1), ("ab_charm", 0)])
def test_cursed_guile_throws_three_more_botch_dice_with_guile_alone(
    tmp_path: Path, ability: str, cursed: int
) -> None:
    """DE p. 124: "three extra botch dice when using Guile"."""
    guile = TakenEntry(id="vf_cursed_guile")
    path = new_saga(tmp_path, replace(FLAMMA, virtues_and_flaws=(guile,)))
    asked = replace(LOOK, ability_id=ability, place=MUNDANE)
    # No experience of the Ability adds 3 to the one.
    dice = Falls(0, *[5] * (4 + 3 * cursed))
    with writer_on(path, dice=dice) as writer:
        with SagaReader.open(path) as saga:
            base = writer.base_botch_dice(asked, saga)
        made, _ = roll_made(writer, asked)
    assert isinstance(base, BotchDice)
    line = cited_line("vf_cursed_guile", "Cursed Guile", 3, 124)
    assert base.lines[2:] == (line,) * cursed
    assert len(made.die.botch_faces) == 4 + 3 * cursed


def test_a_grog_bound_to_a_role_has_unaging_for_nothing_until_it_is_dropped(
    path: Path, writer: SingleWriter
) -> None:
    """DE p. 121: "This Flaw also includes the effects of the Unaging Virtue"."""
    edit(writer, path, type="grog", virtues_and_flaws=())
    watchman = EntryRef(
        id="vf_bound_to_role", choices=(Chosen(blank="role", value="Watchman"),)
    )
    assert isinstance(send(writer, path, TakeVirtueOrFlaw, entry=watchman), Applied)
    now, _ = held(path)
    (given,) = (e for e in now.virtues_and_flaws if e.id == "vf_unaging")
    assert given.grant and given.grant.by == "vf_bound_to_role"
    assert given.grant.page == 121
    context = RuleContext(
        saga=INFO, character=now, place=NO_AURA, catalog=load_definitive_edition()
    )
    assert (points_held(context, "virtue"), points_held(context, "flaw")) == (0, 1)
    assert isinstance(drop(writer, path, "vf_bound_to_role", "Watchman"), Applied)
    assert held(path)[0].virtues_and_flaws == ()
