"""No rolling form keeps a typed-die field: every die a person starts is
rolled or entered through the one wrapper (`table_rolls.rolled`), or at
Advance Season's table. A typed face in a form of its own, or a fresh
`random.Random()` a person's roll draws from outside the wrapper, would
bring back a roll that entered dice can't reach."""

from __future__ import annotations

import inspect
import re
from pathlib import Path

from ars_magica_manager import table_rolls

PACKAGE = Path(table_rolls.__file__).parent

#: A form field holding a die's face: "die", "<what>_die", "botched" or a
#: "face", typed as a number. (A count of botch dice, or a Stress or Simple
#: choice, isn't a face.)
FACE_FIELD = re.compile(
    r'DialogField\(\s*"(die|\w+_die|botched|\w*faces?)",\s*"[^"]*",\s*"(int|optint)"'
)

#: Modules with a face field that is no roll's: why each stays.
FACE_FIELD_KEPT = {
    "forms.church": "an Ordination's stored stress die, corrected on a kept record",
}

#: An unseeded source of chance: `random.Random()`, or `random.Random` as
#: a default to make one.
UNSEEDED = re.compile(r"random\.Random\(\)|=\s*random\.Random\b(?!\()")

#: Modules that still make an unseeded source: why each stays. Drawings
#: and seeded generation use a seed, and aren't listed.
UNSEEDED_KEPT = {
    "table_rolls": "the wrapper itself: Roll for me's own source",
    "recorded_dice": "the dice machinery: a recording over the source given",
    "fights": "a fight's own I'll roll it, posted through the fight's posts",
    "forms.advance": "Advance Season's table asks for the season's dice",
    "forms.downtime": "downtime plays each season through Advance Season",
    "rules.activities": "season rolls, through Advance Season's table",
    "seasons.chance": "the season's source, through Advance Season's table",
    "seasons.experiment_results": "season rolls, through Advance Season's table",
    "meeting": (
        "the app's own world rolls (the voters' leanings, a Theban sortition); "
        "a Tribunal debate's rounds, on its own card"
    ),
    "forms.worksheet": "pre-play aging, on its own card to take entered dice",
    "forms.character": "Edit Aging's Warping, on its own card to take entered dice",
    "forms.constant_effect": "a Constant Effect's Warping, on its own card too",
    "tombs": "a tomb's Overcome It, on its own card as a Table roll",
    "forms.mystery_cults": "Experiment on a Script, on its own card",
}


def _modules(pattern: re.Pattern[str]) -> set[str]:
    found = set()
    for path in PACKAGE.rglob("*.py"):
        if "gui" in path.relative_to(PACKAGE).parts:
            continue
        if pattern.search(path.read_text(encoding="utf-8")):
            found.add(".".join(path.relative_to(PACKAGE).with_suffix("").parts))
    return found


def test_the_wrapper_takes_no_typed_die_fields():
    for wrapper in (table_rolls.form, table_rolls.rolled):
        assert "typed" not in inspect.signature(wrapper).parameters


def test_no_rolling_form_has_a_typed_face_field():
    assert _modules(FACE_FIELD) == set(FACE_FIELD_KEPT)


def test_every_unseeded_source_is_the_wrapper_s_or_kept_for_a_reason():
    assert _modules(UNSEEDED) == set(UNSEEDED_KEPT)
