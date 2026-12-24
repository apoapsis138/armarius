"""What a Virtue or Flaw gives for free, what each type of character must and
should hold, and what each costs (DE pp. 55-64)."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import INFO, made_up_pack, writer_on
from creation_kit import (  # noqa: F401
    RANKED,
    checks_of,
    chooser_fixture,
    drop,
    edit,
    everything,
    from_copy,
    held,
    houses_fixture,
    path_fixture,
    picked,
    send,
    stands,
    step_of,
    strict_fixture,
)

from armarius.catalog import (
    DE_BOOK,
    Catalog,
    CatalogError,
    EntryRef,
    load_definitive_edition,
)
from armarius.commands import (
    Applied,
    ChooseHouse,
    ChooseMythicKind,
    Desk,
    FinishCreation,
    FinishSteps,
    Refused,
    SingleWriter,
    TakeVirtueOrFlaw,
)
from armarius.records import CharacterType, Grant, TakenEntry
from armarius.rules import (
    NO_AURA,
    VIRTUE_AND_FLAW_CHECKS,
    Check,
    RuleContext,
    has_the_gift,
    is_from_creation,
)

TWO = [{"id": "vf_luck"}, {"id": "vf_omen"}]
#: One that gives a Virtue, a Minor Flaw and an Ability, and offers two choices.
GIVING = {
    "id": "vf_giving",
    "name": "Giving",
    "kind": "virtue",
    "size": "minor",
    "category": "general",
    "grants": {
        "entries": [{"id": "vf_scholar"}, {"id": "vf_slip"}],
        "abilities": [{"id": "ab_awareness"}],
        "picks": [{"key": "pick", "name": "Pick", "options": TWO}],
        "slots": [
            {"key": "slot", "name": "Slot", "kind": "virtue", "size": "minor"}
            | {"category": "hermetic"}
        ],
    },
}
LUCK, QUIET = ("pick", "vf_luck", ""), ("slot", "vf_quiet", "")
GIVES = "What Giving gives"


def _entry(key: str, kind: str, size: str) -> dict[str, object]:
    return {"id": key, "name": key, "kind": kind, "size": size, "category": "general"}


@pytest.fixture(name="pack")
def pack_fixture(tmp_path: Path, houses: Catalog) -> Catalog:
    slips = (_entry(f"vf_slip_{n}", "flaw", "minor") for n in range(5))
    return made_up_pack(tmp_path / "giving", GIVING, *slips, base=houses)


@pytest.fixture(name="taker")
def taker_fixture(path: Path, pack: Catalog):
    with writer_on(path, catalog=pack) as single:
        single.admit("ana", "player")
        yield single


def take(writer: SingleWriter, path: Path, entry: str, *picks: tuple[str, str, str]):
    ref = EntryRef(id=entry)
    return send(writer, path, TakeVirtueOrFlaw, entry=ref, picks=picked(*picks))


def the(checks: tuple[Check, ...], step: str) -> Check:
    return next(check for check in checks if check.step == step)


def test_a_pick_the_entry_doesnt_offer_is_refused(path: Path, taker: SingleWriter):
    before = everything(path)
    for entry, *picks in (
        ("vf_giving", ("elsewhere", "vf_luck", "")),
        ("vf_giving", LUCK, ("pick", "vf_omen", "")),
        ("vf_giving", ("pick", "vf_elsewhere", "")),
        ("vf_giving", ("slot", "ab_awareness", "")),
        ("vf_giving", LUCK, ("slot", "vf_luck", "")),
        # What it gives outright leaves no room for another.
        ("vf_giving", LUCK, ("slot", "vf_scholar", "")),
        # Nothing could answer the choices of what is picked.
        ("vf_giving", LUCK, ("slot", "vf_giving", "")),
        ("vf_tough", LUCK),
    ):
        refused = take(taker, path, entry, *picks)
        assert isinstance(refused, Refused) and refused.reason == "invalid"
        assert "_" not in refused.words and "elsewhere" not in refused.words
        assert everything(path) == before


def test_an_entry_gives_what_it_says_in_the_same_write(
    path: Path, taker: SingleWriter, strict: bool
):
    """DE pp. 63 and 105: what comes with one costs nothing and is outside the
    limit on Minor Flaws."""
    slips = tuple(TakenEntry(id=f"vf_slip_{n}") for n in range(5))
    edit(taker, path, type="companion", virtues_and_flaws=slips)
    plain = the(checks_of(taker, path), "Flaws").budget
    result = take(taker, path, "vf_giving", LUCK, QUIET)
    assert isinstance(result, Applied)
    now, _ = held(path)
    giver, *given = now.virtues_and_flaws[5:]
    assert giver.grant is None
    assert [(t.id, t.grant and (t.grant.by_copy, t.grant.choice)) for t in given] == [
        ("vf_scholar", (giver.copy_id, "")),
        ("vf_slip", (giver.copy_id, "")),
        ("vf_luck", (giver.copy_id, "pick")),
        ("vf_quiet", (giver.copy_id, "slot")),
    ]
    assert [(a.id, a.granted_xp) for a in now.abilities] == [("ab_awareness", 5)]
    flaws, virtues = (the(result.checks, step).budget for step in ("Flaws", "Virtues"))
    assert plain and flaws and virtues and flaws.total == plain.total
    assert [(li.source_id, li.amount) for li in virtues.lines if li.amount < 0] == [
        ("vf_giving", -1)
    ]
    assert the(result.checks, GIVES).mark == "✔"

    # Dropped, it takes all of that with it.
    assert isinstance(drop(taker, path, "vf_giving"), Applied)
    now, _ = held(path)
    assert ([t.id for t in now.virtues_and_flaws], now.abilities) == (
        [slip.id for slip in slips],
        (),
    )
    # A copy of their own leaves no room for the one it gives, nor does it come
    # back by itself once theirs has gone.
    assert isinstance(take(taker, path, "vf_scholar"), Applied)
    begun = the(take_checks(taker, path), GIVES)
    assert begun.mark == "✘" and "vf_scholar, which can be taken only" in begun.words
    assert "Dropping both and taking the Virtue again" in begun.words
    result = drop(taker, path, "vf_scholar")
    assert isinstance(result, Applied)
    assert "is missing" in the(result.checks, GIVES).words

    # One gained in play still leaves no room, back in creation.
    drop(taker, path, "vf_giving")
    later = Grant(gained="In Play", reason="Later", book="House Rules", page=9)
    gained = TakenEntry(id="vf_scholar", grant=later)
    edit(taker, path, virtues_and_flaws=(*slips, gained))
    assert "can be taken only" in the(take_checks(taker, path), GIVES).words
    edit(taker, path, virtues_and_flaws=slips)

    # What an edit says it gave, and it doesn't give, is marked.
    take(taker, path, "vf_tough")
    now, _ = held(path)
    stray = from_copy(now.virtues_and_flaws[-1].copy_id)
    odd = TakenEntry(id="vf_scholar", grant=stray)
    edit(taker, path, virtues_and_flaws=(*now.virtues_and_flaws, odd))
    found = the(checks_of(taker, path), "What Tough gives")
    assert found.mark == "✘" and "doesn't give them" in found.words
    drop(taker, path, "vf_tough")

    # A fit the book doesn't allow is saved and marked, and alone holds them
    # back.
    ranked = (*slips, *RANKED)
    edit(taker, path, virtues_and_flaws=ranked)
    assert isinstance(finish(taker, path), Applied)
    edit(taker, path, play_state="In Creation")
    result = take(taker, path, "vf_giving", LUCK, ("slot", "vf_sight", ""))
    assert isinstance(result, Applied) and the(result.checks, GIVES).mark == "✘"
    assert isinstance(finish(taker, path), Refused if strict else Applied)


def take_checks(writer: SingleWriter, path: Path) -> tuple[Check, ...]:
    result = take(writer, path, "vf_giving")
    assert isinstance(result, Applied)
    return result.checks


def _offering(entry: str) -> dict[str, object]:
    options = [{"id": entry}, {"id": "vf_luck"}]
    return {"key": "pick", "name": "Pick", "options": options}


@pytest.mark.parametrize(
    ("grants", "words"),
    [
        ({"entries": [{"id": "vf_giving"}]}, "has a choice to make"),
        ({"entries": [{"id": "vf_plain"}]}, "gives more in turn"),
        ({"picks": [_offering("vf_giving")]}, "has a choice to make"),
        ({"picks": [_offering("vf_plain")]}, "gives more in turn"),
    ],
)
def test_a_gift_is_refused_that_no_take_could_finish(
    tmp_path: Path, pack: Catalog, grants: dict[str, Any], words: str
):
    gives_one = {"entries": [{"id": "vf_scholar"}]}
    plain = {**GIVING, "id": "vf_plain", "grants": gives_one}
    outer = {**GIVING, "id": "vf_outer", "grants": grants}
    with pytest.raises(CatalogError, match=words):
        made_up_pack(tmp_path / "loops", plain, outer, base=pack)


#: What the two kinds with points of their own require, at the sizes DE gives.
REQUIRED = (
    _entry("vf_devil_child", "virtue", "free"),
    _entry("vf_demonic_blood", "virtue", "major"),
    _entry("vf_demonic_might", "virtue", "minor"),
    _entry("vf_puissant_ability", "virtue", "minor") | {"name": "Puissant {ability}"},
    _entry("vf_tragic_life", "flaw", "major"),
    _entry("vf_nephilim", "virtue", "free"),
    _entry("vf_strong_angelic_heritage", "virtue", "minor"),
    _entry("vf_blood_of_the_nephilim", "virtue", "major"),
    _entry("vf_greater_immunity", "virtue", "major") | {"name": "Immune to {hazard}"},
    _entry("vf_great_characteristic", "virtue", "minor")
    | {"name": "Great {characteristic}", "most_copies": 2, "most_alike": 2},
    _entry("vf_improved_characteristics", "virtue", "minor"),
    _entry("vf_sense_holiness_and_unholiness", "virtue", "minor"),
    *(_entry(f"vf_bane_{n}", "flaw", "major") for n in range(5)),
    *(_entry(f"vf_boon_{n}", "virtue", "major") for n in range(8)),
)


@pytest.mark.parametrize(
    ("name", "picks", "page", "banes", "steps"),
    [
        # (Flaws they may still take, Virtues left) with none of the Major
        # Flaws they choose for themselves, and with each more. The last is one
        # too many, and pays only up to the limit.
        (
            "devil_child",
            (("free_virtue", "vf_demonic_might", ""),),
            56,
            3,
            [(7, 3), (4, 9), (1, 15), (-2, 17)],
        ),
        ("nephilim", (), 58, 4, [(10, -10), (7, -4), (4, 2), (1, 8), (-2, 10)]),
    ],
)
def test_a_kinds_own_points_stand_in_place_of_its_types(
    path: Path,
    tmp_path: Path,
    houses: Catalog,
    name: str,
    picks: tuple[tuple[str, str, str], ...],
    page: int,
    banes: int,
    steps: list[tuple[int, int]],
):
    """DE pp. 56 and 58: what it gives is free, what it requires counts, and
    the Flaws of its own pay as its own text says."""
    catalog = made_up_pack(
        tmp_path / "kinds",
        *(entry for entry in REQUIRED if houses.get(str(entry["id"])) is None),
        base=houses,
    )
    with writer_on(path, catalog=catalog) as writer:
        writer.admit("ana", "player")
        edit(writer, path, type="Mythic Companion")
        result = send(
            writer, path, ChooseMythicKind, kind=f"kind_{name}", picks=picked(*picks)
        )
        found: list[tuple[int, int]] = []
        for n in range(banes + 1):
            assert isinstance(result, Applied)
            now = checks_of(writer, path)
            flaws, virtues = (the(now, step) for step in ("Flaws", "Virtues"))
            assert flaws.budget and virtues.budget
            assert {c.citation.page for c in (flaws, virtues)} == {page}
            assert flaws.citation.book == DE_BOOK
            lines = virtues.budget.lines
            found.append((flaws.budget.total, virtues.budget.total))
            assert virtues.mark == ("✘" if found[-1][1] < 0 else "✔")
            result = take(writer, path, f"vf_bane_{n}")
        assert found == steps
        free_lines = [li for li in lines if "(free, " in li.label]
        assert {(li.amount, li.citation.page) for li in free_lines} == {(0, page)}
        kind_name = name.replace("_", " ").title()
        assert all(kind_name in li.label.partition("(free, ")[2] for li in free_lines)
        free = {li.source_id for li in free_lines}
        assert free >= {f"vf_{name}", *(pick[1] for pick in picks)}
        assert flaws.mark == "✘"
        for n in range(8):
            result = take(writer, path, f"vf_boon_{n}")
        assert isinstance(result, Applied)
        assert (
            "more than any Flaws could pay for" in the(result.checks, "Virtues").words
        )


def test_a_kinds_points_are_for_whoever_is_of_it_and_holds_what_it_requires(
    path: Path, tmp_path: Path, houses: Catalog
):
    """DE p. 56: the Flaw a Devil Child must take pays for what they must."""
    catalog = made_up_pack(tmp_path / "kinds", *REQUIRED, base=houses)

    def points() -> list[tuple[int, int]]:
        now = checks_of(writer, path)
        budgets = [the(now, step).budget for step in ("Flaws", "Virtues")]
        return [(b.lines[0].amount, b.total) for b in budgets if b]

    with writer_on(path, catalog=catalog) as writer:
        writer.admit("ana", "player")
        edit(writer, path, type="Mythic Companion")
        might = picked(("free_virtue", "vf_demonic_might", ""))
        of_it: dict[str, Any] = {"kind": "kind_devil_child", "picks": might}
        send(writer, path, ChooseMythicKind, **of_it)
        assert points() == [(10, 7), (3, 3)]
        # The three at no cost are there to balance that Flaw, so without it
        # nothing pays for the four that the kind requires.
        drop(writer, path, "vf_tragic_life")
        assert points() == [(10, 10), (0, -4)]
        # Their own copy pays as any other Flaw does, two for each point.
        take(writer, path, "vf_tragic_life")
        assert points() == [(10, 7), (6, 2)]
        # Nor does one that may not stand in its place balance anything: a
        # Minor Flaw, a Virtue, and one gained since creation.
        for instead, expected in (
            ("vf_slip", [(10, 9), (2, -2)]),
            ("vf_boon_0", [(10, 10), (0, -7)]),
            ("vf_bane_0", [(10, 7), (3, 3)]),
        ):
            edit(writer, path, virtues_and_flaws=())
            pick = picked(
                ("free_virtue", "vf_demonic_might", ""), ("flaw", instead, "")
            )
            send(writer, path, ChooseMythicKind, kind="kind_devil_child", picks=pick)
            assert points() == expected
        now, _ = held(path)
        later = tuple(
            replace(t, grant=replace(t.grant, gained="gained In Play"))
            if t.grant and t.grant.choice == "flaw"
            else t
            for t in now.virtues_and_flaws
        )
        edit(writer, path, virtues_and_flaws=later)
        assert points() == [(10, 10), (0, -4)]
        # Flaws could still pay for 21 points of Virtues and no more, whatever
        # they hold: with what the kind requires, and with none of it.
        boons = tuple(TakenEntry(id=f"vf_boon_{n}") for n in range(7))
        minor = tuple(TakenEntry(id=key) for key in ("vf_hex", "vf_luck", "vf_omen"))
        for most in ((*later, *boons[:5], *minor[:2]), boons):
            edit(writer, path, virtues_and_flaws=most)
            assert "than any Flaws" not in the(checks_of(writer, path), "Virtues").words
            edit(writer, path, virtues_and_flaws=(*most, minor[2]))
            assert (
                "more than any Flaws" in the(checks_of(writer, path), "Virtues").words
            )
        edit(writer, path, virtues_and_flaws=())
        send(writer, path, ChooseMythicKind, **of_it)
        # What it gave is free only while it is their kind, and open to them.
        now, _ = held(path)
        # Before the catalog says what it is, the Flaw itself pays, and another
        # it knows nothing of doesn't.
        known = [entry for entry in REQUIRED if entry["id"] != "vf_tragic_life"]
        without = made_up_pack(tmp_path / "without", *known, base=houses)
        of_kind = {"type": now.type, "mythic_kind": now.mythic_kind}
        for key, left in (("vf_tragic_life", 3), ("vf_unheard_of", -4)):
            listed = tuple(
                replace(t, id=key) if t.id == "vf_tragic_life" else t
                for t in now.virtues_and_flaws
            )
            found = stands(without, **of_kind, virtues_and_flaws=listed)
            budget = found["Virtues"].budget
            assert budget and budget.total == left
        edit(writer, path, mythic_kind=None)
        assert points() == [(10, 7), (6, 1)]
        edit(writer, path, mythic_kind=now.mythic_kind, type="grog")
        assert points() == [(3, 0), (3, -2)]


GREEDY = {"kind": "holds", "entry": "vf_greedy", "least": 1}
HERMETIC = {"kind": "holds", "category": "hermetic", "least": 1}
MAGI_ONLY = {"kind": "character_type", "type": "magus"}
#: A Virtue that must have a Flaw which counts, as Blood of the Nephilim does
#: (DE p. 72), one only for the trained, and Flaws to have too many of.
HELD_TO: tuple[dict[str, object], ...] = (
    _entry("vf_blood", "virtue", "minor")
    | {"requires": [{"condition": GREEDY, "words": "They must be Greedy."}]},
    _entry("vf_trained", "virtue", "minor")
    | {"category": "hermetic", "requires": [{"condition": MAGI_ONLY}]},
    _entry("vf_flexible", "virtue", "major") | {"category": "hermetic"},
    *(
        _entry(key, "flaw", size) | {"category": category}
        for key, size, category in (
            *(
                ("vf_greedy", "minor", "personality"),
                ("vf_meek", "minor", "personality"),
            ),
            *(
                ("vf_proud", "major", "personality"),
                ("vf_vain", "major", "personality"),
                ("vf_cruel", "major", "personality"),
            ),
            *(("vf_feud", "minor", "story"), ("vf_plague", "major", "story")),
        )
    ),
)
#: What finishing asks of their Virtues and Flaws alone.
HOLDING = FinishSteps(checks=VIRTUE_AND_FLAW_CHECKS)
MAGUS = ("vf_the_gift", "vf_hermetic_magus")
#: What each type must hold.
ENOUGH: dict[CharacterType, tuple[str, ...]] = {
    "grog": ("vf_rank",),
    "companion": ("vf_rank",),
    "Mythic Companion": ("vf_rank", "vf_scholar"),
    "magus": MAGUS,
}
#: One that was given counts, and one gained in play doesn't.
TWO_PROUD = ("free vf_proud", "later vf_vain")
NOT_THEIRS = "Virtues and Flaws for their type"


@pytest.fixture(name="asked")
def asked_fixture(path: Path, tmp_path: Path, houses: Catalog):
    catalog = made_up_pack(tmp_path / "asked", *HELD_TO, base=houses)
    with writer_on(path, catalog=catalog) as single:
        single.admit("ana", "player")
        yield single


def holding(writer: SingleWriter, path: Path, kind: CharacterType, *ids: str) -> None:
    """Make them of that type, with those. One written `free x` was given, and
    `later x` was gained In Play."""
    free = Grant(reason="Ours", book="House Rules", page=9)
    how = {"": None, "free": free, "later": replace(free, gained="gained In Play")}
    split = (key.rpartition(" ") for key in ids)
    taken = tuple(TakenEntry(id=key, grant=how[given]) for given, _, key in split)
    edit(writer, path, play_state="In Creation", type=kind, virtues_and_flaws=taken)
    ours = "kind_ours" if kind == "Mythic Companion" else None
    edit(writer, path, mythic_kind=ours)


def finish(writer: SingleWriter, path: Path) -> Applied | Refused:
    result = send(writer, path, FinishCreation, steps=HOLDING)
    assert isinstance(result, Applied | Refused)
    return result


@pytest.mark.parametrize(
    ("kind", "step", "page", "missing"),
    [
        ("grog", "Social Status", 62, "vf_rank"),
        ("companion", "Social Status", 62, "vf_rank"),
        ("Mythic Companion", "Social Status", 62, "vf_rank"),
        ("Mythic Companion", "The Virtue of their kind", 63, "vf_scholar"),
        ("magus", "The Gift", 63, "vf_the_gift"),
        ("magus", "Hermetic Magus", 63, "vf_hermetic_magus"),
        # The one is the other for a magus (DE p. 85).
        ("magus", "Social Status", 62, "vf_hermetic_magus"),
        # What an entry requires is asked of whoever holds it.
        ("companion", "What vf_blood requires", 9, "vf_greedy"),
    ],
)
def test_what_they_must_hold_is_begun_until_they_do(
    path: Path,
    asked: SingleWriter,
    strict: bool,
    kind: CharacterType,
    step: str,
    page: int,
    missing: str,
):
    """DE pp. 62, 63, 72 and 85."""
    more = {"Mythic Companion": ("vf_slip",), "companion": ("vf_blood", "vf_greedy")}
    all_of_it = (*ENOUGH[kind], *more.get(kind, ()))
    holding(asked, path, kind, *(key for key in all_of_it if key != missing))
    before = the(checks_of(asked, path), step)
    assert (before.mark, before.citation.page) == ("○", page)
    assert isinstance(finish(asked, path), Refused if strict else Applied)
    edit(asked, path, play_state="In Creation")
    result = take(asked, path, missing)
    assert isinstance(result, Applied) and the(result.checks, step).mark == "✔"
    # It counts as any other does, for all that they had to take it.
    flaws, virtues = (the(result.checks, name).budget for name in ("Flaws", "Virtues"))
    assert flaws and virtues
    counted = {li.source_id for li in (*flaws.lines, *virtues.lines) if li.amount < 0}
    assert (missing in counted) == (missing in ("vf_scholar", "vf_greedy"))
    assert isinstance(finish(asked, path), Applied)


@pytest.mark.parametrize(
    ("kind", "there", "last", "step", "page"),
    [
        ("companion", (), "vf_hermetic_magus", NOT_THEIRS, 63),
        ("companion", ("vf_the_gift",), "vf_trained", NOT_THEIRS, 63),
        ("companion", (), "vf_quiet", "Hermetic Virtues and Flaws", 64),
        ("Mythic Companion", (), "vf_weak", "Hermetic Virtues and Flaws", 64),
        ("magus", ("free vf_flexible",), "vf_major_magical_focus")
        + ("Major Hermetic Virtues", 63),
        *(
            (kind, TWO_PROUD, "vf_cruel", "Major Personality Flaws", 63)
            for kind in ("grog", "companion", "Mythic Companion", "magus")
        ),
    ],
)
def test_what_they_may_not_hold_together_is_saved_and_marked(
    path: Path,
    asked: SingleWriter,
    strict: bool,
    kind: CharacterType,
    there: tuple[str, ...],
    last: str,
    step: str,
    page: int,
):
    """DE pp. 63, 64 and 85."""
    # Nothing else holds them back, but that no grog may have a Major Flaw.
    paying = () if kind == "grog" else ("vf_fault",)
    holding(asked, path, kind, *ENOUGH[kind], *paying, *there)
    now = next((c for c in checks_of(asked, path) if c.step == step), None)
    assert now is None or now.mark == "✔"
    ready = kind != "grog" or not strict
    assert isinstance(finish(asked, path), Applied if ready else Refused)
    edit(asked, path, play_state="In Creation")
    detail = "candles" if last == "vf_major_magical_focus" else ""
    entry = EntryRef(id=last, detail=detail)
    result = send(asked, path, TakeVirtueOrFlaw, entry=entry)
    assert isinstance(result, Applied)
    found = the(result.checks, step)
    assert (found.mark, found.citation.page) == ("✘", page)
    before = everything(path)
    assert isinstance(finish(asked, path), Refused if strict else Applied)
    assert (everything(path) == before) is strict


def test_the_gift_is_what_their_virtues_say_and_is_missed_once_dropped(
    path: Path, asked: SingleWriter, strict: bool
):
    """DE pp. 64 and 83."""
    hermetic = "Hermetic Virtues and Flaws"

    def gifted() -> bool:
        catalog = load_definitive_edition()
        return has_the_gift(
            RuleContext(
                saga=INFO, character=held(path)[0], place=NO_AURA, catalog=catalog
            )
        )

    paid = ("vf_redcap", "vf_fault", "vf_slip")
    holding(asked, path, "magus", *MAGUS, "vf_quiet", *paid)
    assert isinstance(finish(asked, path), Applied)
    edit(asked, path, play_state="In Creation")
    assert gifted() and the(checks_of(asked, path), hermetic).mark == "✔"
    result = drop(asked, path, "vf_the_gift")
    assert isinstance(result, Applied) and not gifted()
    marks = {step: the(result.checks, step).mark for step in ("The Gift", hermetic)}
    assert marks == {"The Gift": "○", hermetic: "✘"}
    before = everything(path)
    assert isinstance(finish(asked, path), Refused if strict else Applied)
    assert (everything(path) == before) is strict


def test_one_the_catalog_lacks_may_be_what_is_asked_for(
    tmp_path: Path, houses: Catalog
):
    """It can't be judged, so it is advice, but it makes nothing so."""
    wary = {"kind": "not", "condition": HERMETIC}
    asks = {"requires": [{"condition": wary, "words": "Nothing Hermetic."}]}
    shy = _entry("vf_shy", "virtue", "minor") | asks
    catalog = made_up_pack(tmp_path / "shy", shy, base=houses)
    lost, step = TakenEntry(id="vf_lost"), "What vf_shy requires"

    def found(*ids: str, type: CharacterType = "magus") -> dict[str, str]:
        entries = (*(TakenEntry(id=key) for key in ids), lost)
        checks = stands(catalog, type=type, virtues_and_flaws=entries)
        return {name: check.mark for name, check in checks.items()}

    assert found("vf_shy")[step] == "☞"
    assert found("vf_shy", "vf_quiet")[step] == "✘"
    assert (found()["Social Status"], found()["The Gift"]) == ("☞", "○")


@pytest.mark.parametrize(
    ("kind", "ids", "step", "page"),
    [
        ("grog", ("vf_feud",), "Story Flaws", 63),
        ("grog", ("vf_greedy", "free vf_meek"), "Personality Flaws", 63),
        *(
            (kind, held_now, step, 63)
            for kind in ("companion", "Mythic Companion", "magus")
            for step, held_now in (
                ("Story Flaws", ("vf_feud", "vf_plague")),
                ("Personality Flaws", ("vf_greedy", "vf_meek", "vf_proud")),
            )
        ),
        ("magus", ("vf_quiet",), "Hermetic Flaws", 63),
        ("companion", ("vf_the_gift",), "The Gift", 64),
    ],
)
def test_what_the_book_only_advises_holds_no_one_back(
    path: Path,
    asked: SingleWriter,
    kind: CharacterType,
    ids: tuple[str, ...],
    step: str,
    page: int,
):
    """DE pp. 63 and 64."""
    within = ("vf_weak",) if step == "Hermetic Flaws" else ids[1:]
    for held_now, advised in ((ids, True), (within, False)):
        holding(asked, path, kind, *ENOUGH[kind], *held_now, "vf_slip")
        result = finish(asked, path)
        assert isinstance(result, Applied)
        found = {c.step: (c.mark, c.citation.page) for c in result.checks}
        assert found.get(step) == (("☞", page) if advised else None)


def test_a_held_entry_says_whether_they_began_play_with_it(
    path: Path, taker: SingleWriter
):
    """DE p. 211: only what they began with is in their Essential Nature."""
    chosen = (TakenEntry(id="vf_chosen"),)
    edit(taker, path, type="magus", virtues_and_flaws=chosen)
    send(taker, path, ChooseMythicKind, kind="kind_ours")
    ours = picked(("gift", "vf_hex", ""))
    send(taker, path, ChooseHouse, house="house_ours", picks=ours)
    take(taker, path, "vf_giving", LUCK, QUIET)
    unchecked = FinishSteps[RuleContext](checks=())
    send(taker, path, FinishCreation, steps=unchecked)
    entry = EntryRef(id="vf_sight")
    result = send(taker, path, TakeVirtueOrFlaw, entry=entry, actor=Desk())
    assert isinstance(result, Applied)
    now = held(path)[0].virtues_and_flaws
    begun_with = {taken.id for taken in now if is_from_creation(taken)}
    assert {taken.id for taken in now} - begun_with == {"vf_sight"}
    # From the kind, the House, their own choice and what that gave.
    marks = [taken.grant for taken in now if is_from_creation(taken)]
    assert any(mark and mark.by_kind for mark in marks)
    assert begun_with >= {"vf_scholar", "vf_hex", "vf_giving", "vf_luck", "vf_quiet"}
