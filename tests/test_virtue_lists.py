"""The shipped Virtues and Flaws beside the lists the book prints of them, and
what each says of an effect that nothing here applies.

Books cited, all in Ars Magica Fifth Edition: Definitive Edition:
- List of Virtues: pp. 67-68
- List of Flaws: pp. 117-118
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from armarius.catalog import Grants, VirtueOrFlaw, load_definitive_edition

#: Each list as the book prints it, by kind and then by heading.
LISTS: dict[str, dict[str, list[str]]] = json.loads(
    (Path(__file__).parent / "printed_virtue_lists.json").read_text("utf-8")
)
#: How many printed there have no entry yet. It may only shrink.
NOT_YET = {"virtue": 285, "flaw": 290}
#: Each printed in one place in a list and another in its own entry, which is
#: right: where the entry says it belongs, and the entry's page. The lists leave
#: the last three out, and Folk Magic is a Virtue and no Flaw.
DIFFERS: dict[tuple[str, str], tuple[set[str], int]] = {
    ("flaw", "True Love (NPC)"): ({"Story, Major", "Story, Minor"}, 147),
    ("flaw", "Bound to (Role) Role"): ({"Supernatural, Minor"}, 121),
    ("flaw", "Broken Vessel"): ({"Supernatural, Minor"}, 121),
    ("flaw", "Weak Personality"): ({"Personality, Minor"}, 153),
    ("flaw", "Folk Magic"): (set(), 81),
    ("virtue", "Lupus (the Wolf)"): ({"Social Status, Minor"}, 92),
    ("virtue", "Minor Enchantments"): ({"Supernatural, Minor"}, 98),
    ("virtue", "Turb Trained"): ({"Social Status, Minor"}, 114),
}
SHIPPED = [
    entry
    for entry in load_definitive_edition().entries.values()
    if isinstance(entry, VirtueOrFlaw)
]
#: What an entry's name leaves to whoever takes it, with the space before it.
_BLANK = re.compile(r" ?\(?\{[^}]*\}\)?")
#: What the app grows to do, in the order it does.
MOMENTS = {
    "Make a companion or grog",
    "Make a magus",
    "Play a season",
    "Roll at the table",
    "A laboratory season",
    "Familiars and creatures",
    "Run the saga's world",
    "Found and run a covenant",
}


def _as_compared(name: str) -> str:
    """A printed name, or an entry's, whatever its brackets and case."""
    return re.sub(r"[(){}]", "", name).casefold()


def _printed() -> dict[tuple[str, str], set[str]]:
    """Each name the lists print and every size and type they print it under."""
    found: dict[tuple[str, str], set[str]] = {}
    for kind, sections in LISTS.items():
        for heading, names in sections.items():
            category, sizes = heading.split(", ")
            for name in names:
                found.setdefault((kind, name), set()).update(
                    f"{category}, {size}" for size in sizes.split(" or ")
                )
    return found


def test_each_entry_is_of_the_sizes_and_types_the_lists_print():
    """An entry printed at two sizes is two here, and one of several types is
    listed under each. Whatever a list and an entry disagree on is named."""
    printed = _printed()
    for key, (own, page) in DIFFERS.items():
        assert printed.pop(key, set()) != own and page
        if own:
            printed[key] = own
    by_name = {(kind, _as_compared(name)): (kind, name) for kind, name in printed}
    shipped: dict[tuple[str, str], list[str]] = {}
    for entry in SHIPPED:
        name = _as_compared(entry.name)
        # Its whole name as it is and without its size, and then without what it
        # leaves to be chosen, as it is and without its size.
        tried = (name, name.partition(" ")[2], _as_compared(_BLANK.sub("", entry.name)))
        tried = (*tried, tried[2].partition(" ")[2])
        found = [by_name[entry.kind, n] for n in tried if (entry.kind, n) in by_name]
        assert found, f"{entry.name} is on no list"
        types = (entry.category, *entry.and_categories, *entry.or_categories)
        shipped.setdefault(found[0], []).extend(
            f"{each.replace('_', ' ')}, {entry.size}".title() for each in types
        )
    # Sorted lists, so that two entries of one size and type don't pass for one.
    assert {key: sorted(own) for key, own in shipped.items()} == {
        key: sorted(printed[key]) for key in shipped
    }
    left = [kind for kind, name in printed if (kind, name) not in shipped]
    assert {kind: left.count(kind) for kind in NOT_YET} == NOT_YET


def test_no_entry_is_silent_about_what_it_does():
    """Whatever nothing here applies names the moment that will, or says why it
    stays at the table. A summary is never as long as what it stands in for: a
    screen shows a whole text of 750 characters."""
    for entry in SHIPPED:
        assert len(entry.summary) <= 750, entry.id
        assert (
            entry.modifiers
            or entry.handler
            or entry.facts
            or entry.requires
            or entry.grants != Grants()
            or entry.not_applied
        ), entry.id
        for effect in entry.not_applied:
            assert effect.at_table or effect.moment in MOMENTS, (entry.id, effect)
