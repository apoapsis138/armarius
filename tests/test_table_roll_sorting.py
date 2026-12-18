"""Every module that rolls is sorted into Table rolls or not Table rolls
(table_rolls.TABLE, NOT_TABLE; the glossary's Table roll), so a new
rolling form must be sorted before it ships. A Table roll module takes the
Session's die source and hands its forms to table_rolls.form or
table_rolls.rolled (or rolls in table_rolls.drawing, for a roll made outside
a form); a fight posts its
blows through fight_posts instead."""

from __future__ import annotations

import re
from collections.abc import Iterator
from pathlib import Path

from ars_magica_manager import table_rolls

PACKAGE = Path(table_rolls.__file__).parent
#: Where the dice are rolled for the Chronicle itself, the recording die
#: source, and the front-ends'
#: own drawing (a picture's jitter), which roll nothing for the rules.
LEFT_OUT = {"chronicle", "recorded_dice", "table_rolls"}
#: A project's roll (a tower's, a menagerie's, a staged project's) goes
#: through staged_projects.project_roll, which hands it to `away`.
BUILDS_A_SOURCE = re.compile(
    r"random\.Random\(|SystemRandom\(|table_rolls\.(dice|drawing|rolled|away|away_for)\("
    r"|\brecording\(|\bstaged\.project_roll\("
)
#: The one wrapper for a rolling form: it takes the Session's dice and hands
#: the form to table_rolls.form itself.
WRAPPED = "table_rolls.rolled("


def _name(path: Path) -> str:
    return ".".join(path.relative_to(PACKAGE).with_suffix("").parts)


def _rolling() -> dict[str, str]:
    """Each core module that builds a source of chance, with its text."""
    found: dict[str, str] = {}
    for path in sorted(PACKAGE.rglob("*.py")):
        name = _name(path)
        if name.split(".")[0] in ("gui", "tui") or name in LEFT_OUT:
            continue
        text = path.read_text(encoding="utf-8")
        if BUILDS_A_SOURCE.search(text):
            found[name] = text
    return found


def test_every_rolling_module_is_sorted_once() -> None:
    lists = {
        "TABLE": table_rolls.TABLE,
        "NOT_TABLE": table_rolls.NOT_TABLE,
    }
    problems: list[str] = []
    for name in _rolling():
        holders = [label for label, held in lists.items() if name in held]
        if len(holders) != 1:
            problems.append(f"{name}: in {holders or 'none of the lists'}")
    assert not problems, "Sort each rolling module once:\n" + "\n".join(problems)


def test_the_lists_name_only_modules_that_roll() -> None:
    rolling = _rolling()
    named = table_rolls.TABLE | table_rolls.NOT_TABLE

    stale = sorted(name for name in named if name not in rolling)

    assert not stale, f"These no longer roll: {stale}"


#: Fights, whose blows post through fight_posts as the fight is played,
#: rolling with the dice the Session's fight is given.
POSTS_AS_ITS_FIGHT = {"fights", "fight_turns"}


def test_a_table_roll_module_takes_the_sessions_dice_and_posts() -> None:
    rolling = _rolling()
    problems = [
        f"{name}: its blows never reach the Chronicle"
        for name in sorted(POSTS_AS_ITS_FIGHT)
        if "fight_posts." not in rolling.get(name, "")
    ]
    for name in sorted(table_rolls.TABLE - POSTS_AS_ITS_FIGHT):
        text = rolling.get(name, "")
        drawn = "table_rolls.drawing(" in text or WRAPPED in text
        if "table_rolls.dice(" not in text and not drawn:
            problems.append(f"{name}: builds its own source of chance")
        if "table_rolls.form(" not in text and not drawn:
            problems.append(f"{name}: its rolls never reach the Chronicle")
    assert not problems, "\n".join(problems)


#: A die written by hand into a roll's result ("die {value}", "Die {shown}"),
#: rather than in dice_text's words (STORY-2348).
HAND_WRITTEN_DIE = re.compile(r"""f["'][^"'\n]*\b(?:[Ss]tress |[Ss]imple )?[Dd]ie \{""")

#: Modules that may still write "die {...}" by hand, and why.
WRITES_ITS_OWN_DIE = {
    # An ordination's record keeps only the die's value: the roll's
    # result gets the dice line when it is made.
    "forms.church": "a kept record of the die's value",
    # The live sum shown before the roll ("Stress die +5 against 9"): no
    # die has been rolled yet.
    "baraka": "a preview before rolling",
    "devotion": "a preview before rolling",
    "forms.ships": "a preview before rolling",
    "forms.tmre_spirits": "a preview before rolling",
    "health": "a Recovery Total's sum, die first",
}


def test_every_table_roll_says_its_dice_in_the_one_dice_line() -> None:
    """A Table roll (a fight's too) writes its die through dice_text, so a roll
    shows its doublings and botch dice once, in the same words everywhere."""
    rolling = _rolling()
    problems = []
    for name in sorted(table_rolls.TABLE):
        if name in WRITES_ITS_OWN_DIE:
            continue
        for number, line in enumerate(rolling.get(name, "").splitlines(), 1):
            if HAND_WRITTEN_DIE.search(line):
                problems.append(f"{name}:{number}: {line.strip()}")
    assert not problems, "Write the die with dice_text:\n" + "\n".join(problems)


#: What a module that never posts may take from table_rolls: the one
#: wrapper, never posting (`away` never does), and its dice line and mark.
NEVER_POSTS = re.compile(r"table_rolls\.(rolled|away|away_for|off_the_table|marked)\(")


def wrapper_calls(text: str) -> Iterator[str]:
    """The arguments of each call of the wrapper in `text`."""
    for found in re.finditer(re.escape(WRAPPED), text):
        depth, at = 1, found.end()
        while depth:
            depth += {"(": 1, ")": -1}.get(text[at], 0)
            at += 1
        yield text[found.end() : at - 1]


def test_a_module_that_never_posts_takes_no_table_dice() -> None:
    rolling = _rolling()
    found = []
    for name in sorted(table_rolls.NOT_TABLE):
        text = rolling.get(name, "")
        if "table_rolls." in NEVER_POSTS.sub("", text):
            found.append(f"{name}: uses table_rolls beyond the wrapper")
        for call in wrapper_calls(text):
            if "Posting.AS_BUILT" not in call:
                found.append(f"{name}: its wrapper posts")
    assert not found, "Not Table rolls:\n" + "\n".join(found)
