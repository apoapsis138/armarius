"""What a Social Status gives, and which may be held together.

Books cited, all in Ars Magica Fifth Edition: Definitive Edition:
- One Social Status, unless the book says two go together: p. 63
- Baccalaureus, and who may hold it: p. 71
- Doctor in (Faculty) and Magister in Medicina: pp. 76 and 94
- Failed Master: p. 128
- Jurist and Knight: pp. 87 and 88
- Landed Noble, Lone Redcap and Mamluk: pp. 89, 91 and 95
- Mazdean Priest, Muqtaʿ and Paid Rights: pp. 97, 99 and 100
- Outsider: p. 140
- Senior Clergy: p. 107
- Templar Administrator and Templar Commander: p. 111
- Famous, Frightful Presence, Physician of Salerno, Protection and Templar
  Prestige: pp. 80, 82, 103, 105 and 112
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import INFO, ref, taken_as
from creation_kit import (
    MAKING,
    checks_of,
    drop,
    edit,
    held,
    path_fixture,  # noqa: F401
    send,
    step_of,
    strict_fixture,  # noqa: F401
    writer_fixture,  # noqa: F401
)

from armarius.catalog import EntryRef, load_definitive_edition
from armarius.commands import (
    Applied,
    FinishCreation,
    FinishSteps,
    Refused,
    SingleWriter,
    TakeVirtueOrFlaw,
)
from armarius.records import CharacterType, Chosen, TakenEntry
from armarius.rules import NO_AURA, Mark, RuleContext, held_reputations
from armarius.rules.requirements import check_social_statuses

LOCAL = "table_reputation_local"
CHURCH = "table_reputation_ecclesiastical"
SCHOOL = "table_reputation_academic"
GOOD = {"reputation": "good"}
BAD = {"reputation": "bad"}
KNIGHTED = ("vf_brother_knight", "vf_temporal_influence")
TOGETHER = FinishSteps(checks=(check_social_statuses,))


def _bishops(score: str, of: str, how: dict[str, str]) -> dict[str, str]:
    known = {"score": score, "type of reputation": of}
    return {"protector": "the Bishop", **how, **known}


def _famed(kind: str) -> dict[str, str]:
    return {"kind of reputation": kind, "reputation": "Swordsman"}


def _outside(level: str) -> dict[str, str]:
    return {"group": "Jews", "level": level}


def holding(writer: SingleWriter, path: Path, kind: CharacterType, *ids: str) -> None:
    """Make them of that type, with those."""
    taken = tuple(TakenEntry(id=key) for key in ids)
    edit(writer, path, type=kind, virtues_and_flaws=taken)


@pytest.mark.parametrize(
    ("status", "answers", "gives", "reputations", "page"),
    [
        ("vf_templar_commander", {}, KNIGHTED, {(LOCAL, 3, False)}, 111),
        ("vf_senior_clergy", GOOD, (), {(LOCAL, 4, False), (CHURCH, 4, False)}, 107),
        ("vf_senior_clergy", BAD, (), {(LOCAL, 4, True), (CHURCH, 4, True)}, 107),
        ("vf_failed_master", {}, (), {(LOCAL, 4, True)}, 128),
        ("vf_protection", _bishops("3", LOCAL, GOOD), (), {(LOCAL, 3, False)}, 105),
        ("vf_protection", _bishops("5", CHURCH, BAD), (), {(CHURCH, 5, True)}, 105),
        ("vf_famous", _famed("local"), (), {(LOCAL, 4, False)}, 80),
        ("vf_famous", _famed("ecclesiastical"), (), {(CHURCH, 4, False)}, 80),
        ("vf_frightful_presence", _famed("good"), (), {(LOCAL, 2, False)}, 82),
        ("vf_frightful_presence", _famed("bad"), (), {(LOCAL, 2, True)}, 82),
        ("vf_templar_prestige", {}, (), {(CHURCH, 4, False)}, 112),
        ("vf_physician_of_salerno", {}, (), {(SCHOOL, 2, False)}, 103),
        ("vf_major_outsider", _outside("1"), (), {(LOCAL, 1, True)}, 140),
        ("vf_minor_outsider", _outside("3"), (), {(LOCAL, 3, True)}, 140),
    ],
)
def test_an_entry_gives_what_the_book_says_until_it_is_dropped(
    writer: SingleWriter,
    path: Path,
    status: str,
    answers: dict[str, str],
    gives: Collection[str],
    reputations: set[tuple[str, int, bool]],
    page: int,
):
    catalog = load_definitive_edition()
    choices = tuple(Chosen(blank=each, value=said) for each, said in answers.items())

    def given() -> tuple[set[str], set[tuple[str, int, bool]], set[int]]:
        now = held(path)[0]
        known = held_reputations(
            RuleContext(saga=INFO, character=now, place=NO_AURA, catalog=catalog)
        )
        return (
            {taken.id for taken in now.virtues_and_flaws} - {status},
            {(each.type, each.line.amount, each.bad) for each in known},
            {each.line.citation.page for each in known if each.line.citation},
        )

    before = given()
    taken = send(
        writer, path, TakeVirtueOrFlaw, entry=EntryRef(id=status, choices=choices)
    )
    assert isinstance(taken, Applied)
    assert given() == (
        before[0] | set(gives),
        before[1] | reputations,
        before[2] | {page},
    )
    if gives:
        together = step_of(taken, "Social Statuses together")
        assert together and together.mark == "✔"
    assert isinstance(drop(writer, path, status, "".join(answers.values())), Applied)
    assert given() == before


@pytest.mark.parametrize(
    ("status", "page"), [("vf_doctor_in_faculty", 76), ("vf_magister_in_medicina", 94)]
)
def test_a_poor_doctor_is_known_for_what_befell_them(status: str, page: int) -> None:
    """DE p. 76, and p. 94, which "offers the same benefits"."""
    catalog = load_definitive_edition()
    doctor = taken_as(status, "medicine" if status == "vf_doctor_in_faculty" else "")

    def known(*taken: TakenEntry) -> set[tuple[int, bool, int | None]]:
        who = replace(MAKING, virtues_and_flaws=taken)
        context = RuleContext(saga=INFO, character=who, place=NO_AURA, catalog=catalog)
        return {
            (each.line.amount, each.bad, each.line.citation and each.line.citation.page)
            for each in held_reputations(context)
        }

    poor = TakenEntry(id="vf_poor")
    assert known(doctor) - known() == {(3, False, page)}
    assert known(doctor, poor) - known(poor) == {(3, False, page), (2, True, page)}


@pytest.mark.parametrize(
    ("ids", "apart"),
    [
        (("vf_knight", "vf_landed_noble"), ""),
        (("vf_paid_rights", "vf_knight"), ""),
        # Her own fief is what p. 100 says a woman may pay to hold.
        (("vf_paid_rights", "vf_landed_noble"), ""),
        (("vf_landed_noble", "vf_knight", "vf_paid_rights"), ""),
        (("vf_merchant", "vf_knight"), "Merchant and Knight"),
        (
            ("vf_paid_rights", "vf_templar_administrator"),
            "Paid Rights and Templar Administrator",
        ),
        (
            ("vf_knight", "vf_landed_noble", "vf_merchant"),
            "Knight and Merchant, Landed Noble and Merchant",
        ),
        # What goes with the status she paid for goes with Paid Rights.
        (("vf_paid_rights", "vf_jurist", "vf_baccalaureus"), ""),
        (("vf_paid_rights", "vf_baccalaureus"), "Paid Rights and Baccalaureus"),
        (("vf_paid_rights", "vf_muqta", "vf_emir"), ""),
        # "All rules for the Landed Noble Virtue apply" (p. 99).
        (("vf_paid_rights", "vf_muqta"), ""),
        (("vf_minor_outsider", "vf_mazdean_priest"), ""),
        (("vf_major_outsider", "vf_mazdean_priest"), ""),
    ],
)
def test_more_than_one_social_status_only_where_the_book_says_so(
    path: Path, writer: SingleWriter, strict: bool, ids: tuple[str, ...], apart: str
):
    """DE pp. 63, 71, 87, 88, 97, 99, 100 and 111."""
    holding(writer, path, "companion", ids[0])
    step = "Social Statuses together"
    assert all(check.step != step for check in checks_of(writer, path))
    for key in ids[1:]:
        result = send(writer, path, TakeVirtueOrFlaw, entry=ref(key))
        assert isinstance(result, Applied)
    found = next(c for c in checks_of(writer, path) if c.step == step)
    assert (found.mark, found.citation.page) == ("✘" if apart else "✔", 63)
    assert found.words.endswith(f": {apart}.") or not apart
    refused = strict and apart
    assert isinstance(
        send(writer, path, FinishCreation, steps=TOGETHER),
        Refused if refused else Applied,
    )


@pytest.mark.parametrize(
    ("kind", "status", "beside", "page", "mark"),
    [
        ("grog", "Mamluk", "vf_emir", 95, "✘"),
        ("companion", "Mamluk", "vf_emir", 95, "✔"),
        ("Mythic Companion", "Mamluk", "vf_muqta", 95, "✔"),
        ("magus", "Lone Redcap", "vf_hermetic_magus", 91, "✘"),
        ("companion", "Lone Redcap", "vf_redcap", 91, "✘"),
        ("companion", "Lone Redcap", "vf_merchant", 91, "✔"),
    ],
)
def test_two_statuses_go_together_only_for_whom_the_book_lets(
    path: Path,
    writer: SingleWriter,
    kind: CharacterType,
    status: str,
    beside: str,
    page: int,
    mark: Mark,
):
    """DE p. 95, "for Companion characters only", and p. 91, "any other mundane
    Social Status Virtue"."""
    entry = f"vf_{status.lower().replace(' ', '_')}"
    holding(writer, path, kind, entry, beside)
    step = f"What {status} requires"
    found = [check for check in checks_of(writer, path) if check.step == step]
    broken = {check.citation.page for check in found if check.mark == "✘"}
    assert broken == ({page} if mark == "✘" else set())
