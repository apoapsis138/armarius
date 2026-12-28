"""The realm of a Supernatural Virtue or Flaw, and what others ask of whoever
takes them, each case citing its page of the Definitive Edition."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import INFO, writer_on
from creation_kit import MAKING, edit, held, saga_at

from armarius.catalog import Ability, CreationStage, load_definitive_edition
from armarius.commands import Applied, SingleWriter
from armarius.port.forms import Answer, FormRequest, Question, Ticked
from armarius.port.taking import AddVirtuesForm, EditVirtueForm
from armarius.records import PlayState, TakenEntry
from armarius.rules import NO_AURA, RuleContext, ability_access, check_requirements
from armarius.seats import DESKTOP
from armarius.store import SagaReader

SHIPPED = load_definitive_edition()
REALM = "+associated with"
DIVINE = "☞ The Divine realm needs the troupe's approval."
INFERNAL = "☞ The Infernal realm needs the troupe's approval."
SPIRIT = "☞ A spirit of another realm needs the troupe's agreement."
WARPING = "☞ Warping from another realm needs the troupe's permission."


@pytest.fixture(name="path")
def path_fixture(tmp_path: Path) -> Path:
    return saga_at(tmp_path, strict=False)


@pytest.fixture(name="writer")
def writer_fixture(path: Path) -> Iterator[SingleWriter]:
    with writer_on(path, catalog=SHIPPED) as single:
        yield single


def adding(path: Path, entry: str) -> FormRequest[Ticked]:
    """What ticking `entry` in the Add box asks."""
    found = SHIPPED.get(entry)
    form = AddVirtuesForm(
        character_id="ch",
        kind=getattr(found, "kind", "virtue"),
        play_state=held(path)[0].play_state,
    )
    with SagaReader.open(path) as saga:
        request = form.request(saga, DESKTOP, SHIPPED)
    assert request is not None
    return request.tick_request({}, "entries", entry, ())


def asks(path: Path, entry: str, given: Mapping[str, Answer]) -> dict[str, Question]:
    return {q.key: q for q in adding(path, entry).asked(given).questions}


def add(
    writer: SingleWriter, path: Path, entry: str, given: Mapping[str, Answer]
) -> None:
    """Take `entry` as the Add box does, each question left as it stands but
    for those `given` an answer."""
    ticking = adding(path, entry)
    answers = {q.key: q.now for q in ticking.asked(given).questions} | dict(given)
    ticked = ticking.command(answers)
    found = SHIPPED.get(entry)
    form = AddVirtuesForm(
        character_id="ch",
        kind=getattr(found, "kind", "virtue"),
        play_state=held(path)[0].play_state,
    )
    with SagaReader.open(path) as saga:
        request = form.request(saga, DESKTOP, SHIPPED)
    assert request is not None
    command = request.command({"entries": (ticked,)})
    assert isinstance(writer.submit(command).result(10), Applied)


def change(
    writer: SingleWriter, path: Path, copy_id: str, given: Mapping[str, Answer]
) -> dict[str, Answer]:
    """Choose that copy again with those answers: what the form started from."""
    with SagaReader.open(path) as saga:
        form = EditVirtueForm(character_id="ch", copy_id=copy_id)
        request = form.request(saga, DESKTOP, SHIPPED)
    assert request is not None
    started = {q.key: q.now for q in request.asked().questions}
    answers = {q.key: q.now for q in request.asked(given).questions} | dict(given)
    assert isinstance(writer.submit(request.command(answers)).result(10), Applied)
    return started


def realms(path: Path) -> dict[str, str | None]:
    return {t.id: t.realm for t in held(path)[0].virtues_and_flaws}


@pytest.mark.parametrize(
    ("entry", "given", "key", "start", "notes"),
    [
        # DE p. 64: Magic unless they say, and two need the troupe's approval.
        ("vf_second_sight", {}, REALM, "magic", (DIVINE, INFERNAL)),
        # DE pp. 85 and 124: Infernal by nature, so that needs no approval.
        ("vf_hex", {}, REALM, "infernal", (DIVINE, "")),
        ("vf_cursed_guile", {}, REALM, "infernal", (DIVINE, "")),
        # DE pp. 120, 142 and 138: the realm they name comes first.
        ("vf_bound_to_realm", {"realm": "faerie"}, REALM, "faerie", (DIVINE, INFERNAL)),
        (
            "vf_realm_stigmatic",
            {"realm": "divine"},
            REALM,
            "divine",
            (DIVINE, INFERNAL),
        ),
        ("vf_necessary_aura", {"realm": "infernal"}, REALM, "infernal")
        + ((DIVINE, INFERNAL),),
        # DE pp. 81 and 136: the realm they are of is one of their blanks.
        ("vf_folk_magic", {}, "realm", "", (DIVINE, INFERNAL)),
        ("vf_manifest_sin", {}, "realm", "", (DIVINE, INFERNAL)),
        # DE pp. 109 and 151: any other realm is for the troupe, Faerie included.
        ("vf_spiritual_pact", {}, REALM, "magic", (SPIRIT, SPIRIT)),
        ("vf_warped_by_magic", {}, REALM, "magic", (WARPING, WARPING)),
        # DE pp. 144, 110 and 121: what one gives has a realm too.
        ("vf_servant_of_the_land", {}, f"+vf_prohibition{REALM}", "magic")
        + ((DIVINE, INFERNAL),),
        ("vf_strong_faerie_blood", {}, f"+vf_second_sight{REALM}", "faerie")
        + ((DIVINE, INFERNAL),),
        ("vf_bound_to_role", {REALM: "divine"}, f"+vf_unaging{REALM}", "divine")
        + ((DIVINE, INFERNAL),),
    ],
)
def test_the_realm_is_asked_and_what_it_needs_is_said_at_once(
    path: Path,
    entry: str,
    given: dict[str, Answer],
    key: str,
    start: str,
    notes: tuple[str, str],
):
    asked = asks(path, entry, given)
    assert asked[key].now == start
    for realm, note in zip(("divine", "infernal"), notes, strict=True):
        assert asks(path, entry, {**given, key: realm})[key].note == note
    of_faerie = notes[0] if notes[0] == notes[1] else ""
    if entry != "vf_manifest_sin":
        assert asks(path, entry, {**given, key: "faerie"})[key].note == of_faerie
    if key == "realm":
        assert not any(REALM in each for each in asked)


def test_what_is_given_is_of_the_realm_they_say_and_stays_so(
    path: Path, writer: SingleWriter
):
    """DE pp. 64, 121, 144 and 151, given outright and picked in turn."""
    add(writer, path, "vf_servant_of_the_land", {"land": "Pyrenees"})
    assert realms(path)["vf_prohibition"] == "magic"
    servant, given = held(path)[0].virtues_and_flaws
    of = f"+vf_prohibition{REALM}"
    started = change(writer, path, servant.copy_id, {of: "faerie"})
    assert started[of] == "magic" and realms(path)["vf_prohibition"] == "faerie"
    # What isn't changed stays, the given copy's id included.
    started = change(writer, path, servant.copy_id, {"land": "Rhine"})
    assert started[of] == "faerie" and realms(path)["vf_prohibition"] == "faerie"
    assert held(path)[0].virtues_and_flaws[1].copy_id == given.copy_id

    edit(writer, path, virtues_and_flaws=())
    choice = "+warping_flaw"
    flaw = "vf_manifest_sin"
    within = f"{choice}:0:{flaw}:"
    add(
        writer,
        path,
        "vf_warped_by_magic",
        {
            f"{choice}:0": flaw,
            f"{within}sin": "theft",
            f"{within}realm": "divine",
            REALM: "faerie",
        },
    )
    assert realms(path) == {"vf_warped_by_magic": "faerie", flaw: "divine"}


def test_a_realm_is_advised_of_until_play_and_opens_its_lore():
    """DE pp. 64 and 151: the troupe has agreed by the time play starts."""
    warped = TakenEntry(id="vf_warped_by_magic", realm="divine")
    pact = TakenEntry(id="vf_spiritual_pact", realm="faerie")

    def said(state: PlayState, *holds: TakenEntry) -> set[str]:
        who = replace(MAKING, virtues_and_flaws=holds, play_state=state)
        context = RuleContext(saga=INFO, character=who, place=NO_AURA, catalog=SHIPPED)
        return {f"{c.mark} {c.words}" for c in check_requirements(context)}

    assert {SPIRIT, WARPING} <= said("In Creation", warped, pact)
    assert not {SPIRIT, WARPING} & said("In Play", warped, pact)
    learns = replace(MAKING, virtues_and_flaws=(warped,))
    context = RuleContext(saga=INFO, character=learns, place=NO_AURA, catalog=SHIPPED)
    later = SHIPPED.get("stage_later_life")
    assert isinstance(later, CreationStage)
    lores = {f"ab_{of}_lore" for of in ("magic", "faerie", "infernal", "dominion")}
    assert {
        lore
        for lore in lores
        if isinstance(ability := SHIPPED.get(lore), Ability)
        and ability_access(context, ability, later).allowed
    } == {"ab_dominion_lore"}
