"""How a Virtue or Flaw gained, or a Flaw lost, in play came about (Grogs
pp. 61-63, with Warping from DE p. 391).

Pattern: Strategy, reduced to a dict: a row of `CAUSES` for each way.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Final, Literal, NamedTuple

#: What may change among a character's Virtues and Flaws during the saga.
type InPlayChange = Literal[
    "gain_flaw", "gain_virtue", "lose_flaw", "social_status", "exchange"
]
#: A Flaw and a Virtue gained share only a way with the same sentence, as what is
#: gained may turn into the other kind before the change is made.
type Cause = Literal[
    "mishap",
    "actions",
    "curse",
    "gift",
    "initiation",
    "deeds",
    "warping",
    "magic",
    "story",
]


class CauseRow(NamedTuple):
    #: What a list to choose from calls it.
    label: str
    #: The Diary's sentence for it.
    told: str
    #: What the books say of it.
    note: str


#: The ways each kind of change may come about, in the order they are offered. The
#: books list none for the last two.
CAUSES: Final[Mapping[InPlayChange, Mapping[Cause, CauseRow]]] = {
    "gain_flaw": {
        "mishap": CauseRow(
            "Mishap: injury, amputation, disease",
            "It came about by mishap: injury, amputation or disease.",
            "Most often a General Flaw of the body: a lost hand is always Missing "
            "Hand (Grogs p. 62).",
        ),
        "actions": CauseRow(
            "Their own actions",
            "It came about by their own actions.",
            "A feud, a debt, an animal companion or offending a faerie, for "
            "instance. A Story Flaw needs the storyguide's approval (Grogs p. 62).",
        ),
        "curse": CauseRow(
            "Magic: a curse",
            "It came about by magic: a curse.",
            "Curses usually last only a while. A creature that spends Might can lay "
            "a permanent one (Grogs p. 62).",
        ),
        "warping": CauseRow(
            "Warping",
            "It came about by Warping.",
            "Warping brings Flaws to anyone not aligned to a realm (Grogs p. 62; "
            "DE p. 391).",
        ),
    },
    "gain_virtue": {
        "gift": CauseRow(
            "Magic: a supernatural being's gift",
            "It came about by magic: a supernatural being's gift.",
            "Most magical gifts last only a while. A permanent one comes from a "
            "supernatural being or the Goetic Arts, and is never frivolous (Grogs "
            "p. 63).",
        ),
        "initiation": CauseRow(
            "Initiation into a cult or tradition",
            "It came about by Initiation into a cult or tradition.",
            "Initiation takes ordeals, quests, sacrifices or study, and a score in "
            "the cult's or tradition's Organization Lore first (Grogs p. 63).",
        ),
        "deeds": CauseRow(
            "Their own actions in a story",
            "It came about by their own actions in a story.",
            "Social Contacts or Protection, for instance, from someone who is more "
            "than a passing association (Grogs p. 63).",
        ),
        "warping": CauseRow(
            "Warping",
            "It came about by Warping.",
            "Severe Warping may bring a Virtue that reflects the power behind it "
            "(Grogs p. 63; DE p. 391).",
        ),
    },
    "lose_flaw": {
        "magic": CauseRow(
            "Supernatural means",
            "It came about by supernatural means.",
            "Magic can take away a Flaw that nothing ordinary will, such as a lost "
            "hand (Grogs p. 63).",
        ),
        "initiation": CauseRow(
            "Initiation",
            "It came about by Initiation.",
            "Not every Flaw yields to Initiation: a lost hand can't grow back that "
            "way (Grogs p. 63).",
        ),
        "story": CauseRow(
            "A story: a curse lifted, a debt paid",
            "It came about in a story: a curse lifted or a debt paid.",
            "A story may rid them of a Flaw, as when a curse is lifted (Grogs p. 63).",
        ),
    },
    "social_status": {},
    "exchange": {},
}
