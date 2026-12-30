"""How a roll fell, in one line: the die and each doubling, what was added, the
total, the most it was held to and what it had to reach, then the botch dice.
"""

from __future__ import annotations

from ..rules import Die, Roll


def _die(die: Die) -> str:
    if die.mode == "simple":
        return f"Simple die {die.result}"
    if len(die.faces) == 1:
        return f"Stress die {die.result}"
    # Only as the first throw is a 0 not ten.
    *ones, last = die.faces
    thrown = ", ".join(map(str, (*ones, last or 10)))
    doubled = f"{last or 10} × {2 ** len(ones)} = {die.result}"
    return f"Stress die {thrown} → {doubled}"


def _botch_dice(roll: Roll) -> str:
    faces = roll.die.botch_faces
    zeros, always = faces.count(0), roll.breakdown.always_botches
    came = f"botch, {zeros} zero{'s' if zeros > 1 else ''}" if zeros else "no zeros"
    if roll.botched and not zeros and always is not None:
        came = f"botch all the same ({always.label})"
    if not faces:
        return f"; {came}" if roll.botched else ""
    dice = "die" if len(faces) == 1 else "dice"
    return f"; {len(faces)} botch {dice} {', '.join(map(str, faces))}: {came}"


def _came_to(roll: Roll) -> str:
    most = roll.breakdown.most
    line = f"{roll.total}"
    if most is not None and not roll.botched and roll.uncapped > roll.total:
        line = f"{roll.uncapped}, counted as {roll.total} ({most.label})"
    if (outcome := roll.outcome) is not None and roll.target is not None:
        line += f" vs {roll.target.amount}"
        if not roll.botched:  # a botch fails, even one that reaches 0
            did = "succeeds" if outcome.met else "fails"
            line += f": {did} by {abs(outcome.margin)}"
    mark = " (entered by the storyguide)" if roll.die.entered else ""
    return line + _botch_dice(roll) + mark


def dice_line(roll: Roll, added: str) -> str:
    """`added` is what was added to the die, in a few words."""
    return f"{_die(roll.die)}, {added} = {_came_to(roll)}"


def summed(roll: Roll) -> str:
    """What was added to the die by name, then the sum itself."""
    named = (
        "Confidence" if line.source_id == "confidence" else line.label
        for line in roll.lines
    )
    names = " + ".join(named) or "Nothing added"
    die = _die(roll.die)
    added = "".join(
        f" {'-' if line.amount < 0 else '+'} {abs(line.amount)}" for line in roll.lines
    )
    comma = "," if "=" in die and added else ""
    return f"{names}: {die[0].lower()}{die[1:]}{comma}{added} = {_came_to(roll)}"
