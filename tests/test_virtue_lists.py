"""The shipped Virtues and Flaws beside the lists the book prints of them, and
what each says of an effect that nothing here applies, and the ids the shipped
catalog names before it has them.

Books cited, all in Ars Magica Fifth Edition: Definitive Edition:
- List of Virtues: pp. 67-68
- List of Flaws: pp. 117-118
- Cultures: p. 65
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from conftest import made_up_pack

from armarius.catalog import (
    STAGE_TOTALS,
    Asked,
    Catalog,
    CatalogError,
    CreationStage,
    Culture,
    Grants,
    House,
    MythicCompanionKind,
    VirtueFlawAllowance,
    VirtueOrFlaw,
    entries_named,
    houses_named,
    load_definitive_edition,
)

#: Each list as the book prints it, by kind and then by heading.
LISTS: dict[str, dict[str, list[str]]] = json.loads(
    (Path(__file__).parent / "printed_virtue_lists.json").read_text("utf-8")
)
#: How many printed there have no entry yet. It may only shrink.
NOT_YET = {"virtue": 48, "flaw": 141}
#: Each printed in one place in a list and another in its own entry, which is
#: right: where the entry says it belongs, and the entry's page. The lists leave
#: the last three out, and Folk Magic is a Virtue and no Flaw.
DIFFERS: dict[tuple[str, str], tuple[set[str], int]] = {
    ("flaw", "True Love (NPC)"): ({"Story, Major", "Story, Minor"}, 147),
    ("flaw", "Bound to (Role) Role"): ({"Supernatural, Minor"}, 121),
    ("flaw", "Broken Vessel"): ({"Supernatural, Minor"}, 121),
    ("flaw", "False Power"): ({"Supernatural, Major", "Supernatural, Minor"}, 128),
    ("flaw", "Weak Personality"): ({"Personality, Minor"}, 153),
    ("flaw", "Vengeful Powers"): ({"Story, Major", "Hermetic, Major"}, 150),
    ("flaw", "Folk Magic"): (set(), 81),
    ("virtue", "Lupus (the Wolf)"): ({"Social Status, Minor"}, 92),
    ("virtue", "Minor Enchantments"): ({"Supernatural, Minor"}, 98),
    ("virtue", "Turb Trained"): ({"Social Status, Minor"}, 114),
}
#: Each the lists print by another name than its own entry does, which is what
#: it goes by, with the entry's page.
NAMED_OTHERWISE = {
    ("virtue", "Latent Magical Ability"): ("Latent Magic Ability", 89),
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
    for (kind, listed), (named, page) in NAMED_OTHERWISE.items():
        printed[kind, named] = printed.pop((kind, listed))
        assert page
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
    whole = ("Personality, ", "Story, ")
    assert not [
        key
        for key in printed
        if key[0] == "flaw"
        and key not in shipped
        and any(own.startswith(whole) for own in printed[key])
    ]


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
            or entry.creation_xp
            or entry.must_spend
            or entry.trait_limit
            or entry.not_applied
        ), entry.id
        for effect in entry.not_applied:
            assert effect.at_table or effect.moment in MOMENTS, (entry.id, effect)


#: Ids the shipped catalog names before it has an entry for them. An id leaves it
#: when its entry ships, and joins it only with the entry that names it.
AWAITING = {
    "ab_animal_ken",
    "ab_corpse_magic",
    "ab_crafters_healing",
    "ab_curse_throwing",
    "ab_dowsing",
    "ab_embitterment",
    "ab_enchanting",
    "ab_entrancement",
    "ab_font_of_knowledge",
    "ab_hex",
    "ab_induction",
    "ab_magic_sensitivity",
    "ab_persona",
    "ab_premonitions",
    "ab_sense_holiness_and_unholiness",
    "ab_sense_passions",
    "ab_shapeshifter",
    "ab_summon_animals",
    "ab_whistle_up_the_wind",
    "ab_wilderness_sense",
    "vf_blatant_gift",
    "vf_faerie_magic",
    "vf_gentle_gift",
    "vf_heartbeast",
    "vf_life_boost",
    "vf_magical_air",
    "vf_poor",
    "vf_the_enigma",
    "vf_verditius_magic",
}


def ids_in(condition: Asked | None) -> set[str]:
    """Every id a condition names."""
    if condition is None:
        return set()
    return {*entries_named(condition), *houses_named(condition)}


def ids_named(catalog: Catalog) -> set[str]:
    """Every id one entry of the catalog names another by."""
    named: set[str] = set()

    def give(grants: Grants) -> None:
        options = (option for pick in grants.picks for option in pick.options)
        flaws = (flaw.entry for flaw in grants.flaws)
        given = (*grants.entries, *grants.abilities, *options, *flaws)
        named.update(ref.id for ref in given)

    for entry in catalog.entries.values():
        if isinstance(entry, VirtueOrFlaw | VirtueFlawAllowance):
            named.update(*(ids_in(need.condition) for need in entry.requires))
        if isinstance(entry, VirtueOrFlaw):
            give(entry.grants)
            named.update(*(ids_in(fact.when) for fact in entry.facts))
            for spent in (entry.creation_xp, entry.must_spend):
                named.update(each.id for each in (spent.abilities if spent else ()))
            opened = entry.facts_named("opens")
            named.update(fact.target for fact in opened if fact.target)
            named.update(
                modifier.target
                for modifier in entry.modifiers
                if modifier.target and modifier.total in (*STAGE_TOTALS, "ability")
            )
        elif isinstance(entry, CreationStage):
            named.update(entry.abilities)
            others = (entry.apart_from, entry.until, entry.follows)
            named.update(filter(None, (*others, entry.lab_ability)))
            named.update(need.id for need in entry.minimums)
            if advice := entry.advice:
                needs = (*advice.recommended, *advice.seldom_above)
                named.update(need.id for need in needs)
        elif isinstance(entry, House):
            give(entry.grants)
        elif isinstance(entry, MythicCompanionKind):
            give(entry.free)
            give(entry.required)
            named.update(need.id for need in entry.minimums)
    return named


def test_every_id_the_shipped_catalog_names_is_in_it_or_awaited() -> None:
    catalog = load_definitive_edition()
    missing = {named for named in ids_named(catalog) if named not in catalog}
    assert missing == AWAITING


def _culture(folder: Path, *statuses: object) -> Culture:
    """A pack's own culture offering these, beside a made-up General Virtue."""
    general = {"id": "vf_general", "kind": "virtue", "name": "General"}
    general |= {"size": "minor", "category": "general"}
    ours = {"id": "culture_ours", "kind": "culture", "name": "Ours"}
    catalog = made_up_pack(
        folder,
        general,
        {**ours, "statuses": list(statuses)},
        base=load_definitive_edition(),
    )
    found = catalog.get("culture_ours")
    assert isinstance(found, Culture)
    return found


@pytest.mark.parametrize(
    ("statuses", "words"),
    [
        (["vf_general"], "statuses.0 names 'vf_general', which is no Social Status"),
        (["vf_knight", "vf_nothing"], "statuses.1 names unknown VirtueOrFlaw"),
        (["ab_brawl"], "statuses.0 names unknown VirtueOrFlaw 'ab_brawl'"),
        (["vf_knight", "vf_knight"], "statuses: Value error, each is named once"),
        ([], "statuses: Value error, a culture offers at least one"),
    ],
)
def test_a_culture_offers_only_social_statuses(
    tmp_path: Path, statuses: list[str], words: str
):
    """DE p. 64."""
    offered = _culture(tmp_path / "good", "vf_knight", "vf_outlaw").statuses
    assert offered == ("vf_knight", "vf_outlaw")
    with pytest.raises(CatalogError) as raised:
        _culture(tmp_path / "bad", *statuses)
    assert "pack.json: " in str(raised.value) and words in str(raised.value)


def test_the_shipped_cultures_offer_what_their_tables_print():
    """DE p. 65, and the statuses that none of its tables has."""
    catalog = load_definitive_edition()
    cultures = {
        entry.name: entry.statuses
        for entry in catalog.entries.values()
        if isinstance(entry, Culture)
    }
    assert {name: len(offered) for name, offered in cultures.items()} == {
        "All Cultures": 31,
        "Western Christendom": 41,
        "Eastern Christendom": 14,
        "Islamic": 8,
        "Hibernia": 3,
        "Iberia": 2,
        "North Africa": 1,
        "Provençal": 2,
        "Jewish": 4,
    }
    assert {name for name, offered in cultures.items() if "vf_knight" in offered} == {
        "Western Christendom",
        "Eastern Christendom",
    }
    somewhere = {status for offered in cultures.values() for status in offered}
    assert {
        entry.name
        for entry in SHIPPED
        if entry.category == "social_status" and entry.id not in somewhere
    } == {"Gabai", "Ineslemen", "Lupus (the Wolf)", "Rosh Beth Din", "Turb Trained"}
