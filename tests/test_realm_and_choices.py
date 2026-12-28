"""The realm of a Supernatural Virtue or Flaw, and what others ask of whoever
takes them, each case citing its page of the Definitive Edition."""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import INFO, assert_refused_unchanged, made_up_pack, writer_on
from creation_kit import MAKING, edit, held, saga_at, send

from armarius.catalog import (
    Ability,
    CreationStage,
    EntryRef,
    GivenStage,
    load_definitive_edition,
)
from armarius.commands import (
    Applied,
    ChooseHouse,
    ChooseMythicKind,
    Desk,
    Result,
    SingleWriter,
    TakeVirtueOrFlaw,
)
from armarius.port.forms import Answer, FormRequest, Question, Ticked
from armarius.port.houses import StatusVirtueForm
from armarius.port.taking import AddVirtuesForm, EditVirtueForm
from armarius.port.views import character_sheet
from armarius.records import AbilityXp, Chosen, PlayState, TakenEntry
from armarius.rules import (
    NO_AURA,
    Pick,
    RuleContext,
    ability_access,
    ability_total,
    characteristic_total,
    check_requirements,
    held_reputations,
)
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


def test_changing_another_answer_leaves_their_house_of_origin(
    path: Path, tmp_path: Path
):
    """Edit House changes that one, with what that House gives (DE p. 84)."""
    origin = {"name": "house of origin", "kind": "house", "or_none": "None."}
    sworn = {
        "id": "vf_sworn",
        "kind": "virtue",
        "name": "Sworn to {patron}",
        "size": "minor",
        "category": "hermetic",
        "blanks": [
            {"name": "patron", "kind": "words"},
            {**origin, "leaves_out": ["house_criamon"]},
        ],
        "facts": [
            {"name": "created_as_another_house", "house": "house_criamon"}
            | {"chosen": "house of origin"}
        ],
    }
    catalog = made_up_pack(tmp_path / "sworn", sworn, base=SHIPPED)
    with writer_on(path, catalog=catalog) as writer:
        edit(writer, path, type="magus")
        send(writer, path, ChooseHouse, actor=Desk(), house="house_bjornaer")
        patron = Chosen(blank="patron", value="Ana")
        taken = EntryRef(id="vf_sworn", choices=(patron,))
        send(writer, path, TakeVirtueOrFlaw, actor=Desk(), entry=taken)
        before, _ = held(path)
        (copy,) = (t for t in before.virtues_and_flaws if t.id == "vf_sworn")
        assert len(copy.choices) == 2
        with SagaReader.open(path) as saga:
            form = EditVirtueForm(character_id="ch", copy_id=copy.copy_id)
            request = form.request(saga, DESKTOP, catalog)
        assert request is not None
        assert [q.key for q in request.asked().questions] == ["patron"]
        command = request.command({"patron": "Bran"})
        assert isinstance(writer.submit(command).result(10), Applied)

    now, _ = held(path)
    (changed,) = (t for t in now.virtues_and_flaws if t.id == "vf_sworn")
    said = {each.blank: each.value for each in changed.choices}
    assert said == {"patron": "Bran", "house of origin": "house_bjornaer"}
    assert now.house == "house_criamon"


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


def taken(entry: str, /, **answers: str | tuple[str, ...]) -> TakenEntry:
    """That entry with those answers, `_` in a blank's name for its spaces."""
    choices = tuple(
        Chosen(blank=blank.replace("_", " "), value=value)
        for blank, values in answers.items()
        for value in ((values,) if isinstance(values, str) else values)
    )
    return TakenEntry(id=f"vf_{entry}", copy_id=entry, choices=choices)


def whoever(*holds: TakenEntry, **changed: Any) -> RuleContext:
    who = replace(MAKING, **{"virtues_and_flaws": holds, **changed})
    return RuleContext(saga=INFO, character=who, place=NO_AURA, catalog=SHIPPED)


AWAY = {"where_they_are": "away", "pretended_status": "Merchant"}
HOME = {"where_they_are": "nizaris"}
STUDIES = "☞ Philosophiae needs the troupe's approval."
BARRED = "✘ No one may have both Academic Concentration and Puissant Philosophiae."
OTHERS = "☞ Other Abilities need the troupe's approval."
GIFT = "✘ A mount that was a gift needs a Major Story Flaw, such as Favors or Enemies."
GROG = "✘ A grog can't have a mount that was a gift."
MISSION = "☞ Far from home, they should have a Story Flaw for their mission."
AGREED = "☞ The troupe must agree on both the restriction and the curse."
CHAPLAIN = (
    "☞ Their vow should include obedience, poverty and chastity: the Monastic "
    "Vows, Major Vow or Minor Vow Flaw."
)
FRIAR = "☞ The Monastic Vows Flaw is a natural choice for their vows."
PRIEST = "☞ Most Mazdean priests take the Minor Vow Flaw."
ASKED_FOR = {STUDIES, BARRED, OTHERS, GIFT, GROG, MISSION, AGREED} | {
    CHAPLAIN,
    FRIAR,
    PRIEST,
}
PHILOSOPHER = taken("academic_concentration", subject="metaphysics")
MOUNTED = taken("magical_mount", mount="gift")
VOWS = ("monastic_vows", "major_vow", "minor_vow")


@pytest.mark.parametrize(
    ("holds", "type_", "said"),
    [
        # DE p. 69: approval, and our reading of which Puissant it bars.
        ((PHILOSOPHER,), "companion", {STUDIES}),
        (
            (PHILOSOPHER, taken("puissant_ability", ability="ab_philosophiae")),
            "companion",
            {STUDIES, BARRED},
        ),
        ((taken("academic_concentration", subject="logic"),), "companion", set()),
        # DE p. 106
        ((taken("schooled_in_crime"),), "companion", set()),
        (
            (taken("schooled_in_crime", other_abilities="ab_carouse"),),
            "companion",
            {OTHERS},
        ),
        # DE p. 93
        ((taken("magical_mount", mount="trained"),), "grog", set()),
        ((MOUNTED,), "companion", {GIFT}),
        ((MOUNTED,), "grog", {GIFT, GROG}),
        ((MOUNTED, taken("enemies")), "companion", set()),
        # DE p. 81, and p. 89, which asks no Story Flaw of a Lasiq.
        ((taken("fidai", **AWAY),), "companion", {MISSION}),
        ((taken("fidai", **AWAY), taken("enemies")), "companion", set()),
        ((taken("fidai", **HOME),), "companion", set()),
        ((taken("lasiq", **AWAY),), "companion", set()),
        # DE p. 142
        ((taken("prohibition"),), "companion", {AGREED}),
        # DE pp. 73 and 97
        ((taken("brother_chaplain"),), "companion", {CHAPLAIN}),
        ((taken("mendicant_friar"),), "companion", {FRIAR}),
        ((taken("mazdean_priest"),), "companion", {PRIEST}),
        ((taken("mazdean_priest"), taken("monastic_vows")), "companion", {PRIEST}),
        *(
            ((taken(who), taken(vow)), "companion", set())
            for who in ("brother_chaplain", "mendicant_friar")
            for vow in VOWS
        ),
    ],
)
def test_what_was_chosen_is_checked_as_the_book_has_it(
    holds: tuple[TakenEntry, ...], type_: str, said: set[str]
):
    checks = check_requirements(whoever(*holds, type=type_))
    assert ASKED_FOR & {f"{c.mark} {c.words}" for c in checks} == said


def test_an_answer_says_what_the_experience_may_be_spent_on():
    """DE pp. 77 and 106, and p. 114's one dead language, Latin for a copy with
    none chosen."""

    def buys(held: TakenEntry) -> set[tuple[str, str]]:
        gives = whoever(held).budget(held.id)
        assert isinstance(gives, GivenStage)
        named = {(ref.id, ref.detail) for ref in gives.gives.abilities}
        plain = SHIPPED.budget(held.id)
        assert isinstance(plain, GivenStage)
        return named - {(ref.id, ref.detail) for ref in plain.gives.abilities}

    arabic = ("ab_living_language", "Arabic")
    for held_so, more in (
        (taken("educated_hebrew", **{"from": "east"}), {arabic}),
        (taken("educated_hebrew", **{"from": "elsewhere"}), set[Any]()),
        (taken("educated_hebrew"), set[Any]()),
        (
            taken("schooled_in_crime", other_abilities=("ab_carouse", "ab_swim")),
            {("ab_carouse", ""), ("ab_swim", "")},
        ),
        (taken("schooled_in_crime"), set[Any]()),
    ):
        assert buys(held_so) == more

    dead, later = SHIPPED.get("ab_dead_language"), SHIPPED.get("stage_later_life")
    assert isinstance(dead, Ability) and isinstance(later, CreationStage)
    for turb, opened in (
        (taken("turb_trained"), "Latin"),
        (taken("turb_trained", language="Greek"), "Greek"),
    ):
        context = whoever(turb)
        assert {
            kind
            for kind in ("Latin", "Greek")
            if ability_access(context, dead, later, kind).allowed
        } == {opened}


@pytest.mark.parametrize(
    ("subject", "ability", "other"),
    [
        ("logic", "ab_artes_liberales", "ab_philosophiae"),
        ("natural_philosophy", "ab_philosophiae", "ab_artes_liberales"),
        ("metaphysics", "ab_philosophiae", "ab_artes_liberales"),
    ],
)
def test_a_concentration_helps_its_own_subject_and_hinders_the_rest(
    subject: str, ability: str, other: str
):
    """DE pp. 69 and 169: +3 to the one, -1 to the others of the same Ability."""
    held_so = taken("academic_concentration", subject=subject)
    known = tuple(AbilityXp(id=each, xp=5) for each in (ability, other))
    for claimed, own in (("their_subject", 3), ("another_subject", -1)):
        context = replace(
            whoever(held_so, abilities=known),
            claimed_circumstances=frozenset({claimed}),
        )
        for asked, added in ((ability, own), (other, 0)):
            entry = SHIPPED.get(asked)
            assert isinstance(entry, Ability)
            made = ability_total(
                context, entry, characteristic="intelligence", specialty=False
            )
            assert made.total == 1 + added


def test_what_isnt_in_a_name_is_told_in_the_inspector(path: Path, writer: SingleWriter):
    """DE pp. 77, 93, 105, 106, 114, 142 and 151. Copies taken before these were
    asked say nothing of them, and Protection stays Local at 3 (p. 105)."""
    protected = {"protector": "the Bishop", "reputation": "good"}
    church = {"score": "5", "type_of_reputation": "table_reputation_ecclesiastical"}
    other = taken("warped_senses", change="other", sensitivity="Iron")
    told: tuple[tuple[TakenEntry, str, dict[str, str]], ...] = (
        (
            taken("protection", **protected, **church),
            "Protection (the Bishop, Good)",
            {"Score": "5", "Type of reputation": "Ecclesiastical"},
        ),
        (taken("protection", **protected), "Protection (the Bishop, Good)", {}),
        (taken("magical_mount", mount="gift"), "Magical Mount", {"Mount": "A gift"}),
        (taken("magical_mount"), "Magical Mount", {}),
        (
            taken("educated_hebrew", **{"from": "east"}),
            "Educated (Hebrew)",
            {"From": "Iberia or the East"},
        ),
        (
            taken("schooled_in_crime", other_abilities=("ab_swim", "ab_carouse")),
            "Schooled in Crime",
            {"Other abilities": "Carouse, Swim"},
        ),
        (
            taken("turb_trained", language="Greek"),
            "Turb Trained",
            {"Language": "Greek"},
        ),
        (
            taken("lasiq", **AWAY),
            "Lasiq",
            {"Where they are": "Far from home", "Pretended status": "Merchant"},
        ),
        (
            replace(
                taken("prohibition", restriction="No iron", curse="Falls ill"),
                realm="faerie",
            ),
            "Prohibition (No iron)",
            {"Curse": "Falls ill", "Associated with": "Faerie"},
        ),
        (other, "Warped Senses (Iron)", {}),
    )
    for held_so, label, facts in told:
        edit(writer, path, virtues_and_flaws=(replace(held_so, copy_id=""),))
        with SagaReader.open(path) as saga:
            sheet = character_sheet(saga, DESKTOP, "ch", SHIPPED)
        assert sheet is not None
        rows = {e.cells[0]: e for s in sheet.sections for e in s.entries}
        details = rows[label].details
        assert details is not None
        said = {f.label: f.value for f in details.facts}
        assert {k: v for k, v in said.items() if k not in ("Category", "Tier")} == facts

    # An answer to another of its questions is no score, and no type.
    for odd in ({}, {"score": "good", "type_of_reputation": "good"}):
        (given,) = held_reputations(whoever(taken("protection", **protected, **odd)))
        assert (given.type, given.line.amount) == ("table_reputation_local", 3)
    warped = replace(
        whoever(other), claimed_circumstances=frozenset({"their_sensitivity"})
    )
    assert characteristic_total(warped, "perception").total == -2


def test_schooled_in_crime_takes_any_other_abilities_or_none(
    path: Path, writer: SingleWriter
):
    """DE p. 106: any other is for the troupe to allow. One it gives already
    can't be chosen, nor can a Supernatural Ability."""
    crime, key = "vf_schooled_in_crime", "other abilities"
    for chosen, says, advice in (
        ((), "Tick any other Ability related to thievery, or none.", ""),
        (
            (Ticked(value="ab_swim"),),
            "",
            "☞ Other Abilities need the troupe's approval.",
        ),
    ):
        asked = adding(path, crime).asked({key: chosen})
        assert (asked.says, asked.advice, asked.problem) == (says, advice, "")
        add(writer, path, crime, {key: chosen})
        (*_, last) = held(path)[0].virtues_and_flaws
        assert [c.value for c in last.choices] == [t.value for t in chosen]
        edit(writer, path, virtues_and_flaws=())
    writer.admit("ana", "player")
    for barred in ("ab_stealth", "ab_second_sight"):
        entry = EntryRef(id=crime, choices=(Chosen(blank=key, value=barred),))
        assert_refused_unchanged(
            writer,
            path,
            lambda entry=entry: send(writer, path, TakeVirtueOrFlaw, entry=entry),
            reason="invalid",
        )


def test_a_kind_asks_the_realm_of_what_it_gives(path: Path, writer: SingleWriter):
    """DE p. 58, by the reading of p. 64. What is said of the Second Sight that
    a picked Strong Faerie Blood gives (p. 110) isn't said of the kind's own."""
    writer.admit("ana", "player")
    edit(writer, path, type="Mythic Companion", virtues_and_flaws=())
    with SagaReader.open(path) as saga:
        request = StatusVirtueForm(character_id="ch").request(saga, DESKTOP, SHIPPED)
    assert request is not None
    for kind, given in (
        ("nephilim", ["Greater Immunity (Disease)"]),
        ("spirit_votary", ["Second Sight", "Spiritual Pact"]),
    ):
        asked = request.asked({"kind": f"kind_{kind}"}).questions
        assert [(q.label, q.now) for q in asked if REALM in q.key] == [
            (f"{name} associated with", "magic") for name in given
        ]

    own = Pick(choice="", entry=EntryRef(id="vf_second_sight"), realm="divine")
    heritage = Chosen(blank="heritage", value="dwarf_blood")
    blood = EntryRef(id="vf_strong_faerie_blood", choices=(heritage,))

    def choose(*gives: Pick) -> Result:
        major = Pick(choice="supernatural_virtue", entry=blood, gives=gives)
        kind = "kind_spirit_votary"
        return send(writer, path, ChooseMythicKind, kind=kind, picks=(own, major))

    assert isinstance(choose(replace(own, realm="infernal")), Applied)
    assert realms(path)["vf_second_sight"] == "divine"
    not_given = replace(own, entry=EntryRef(id="vf_hex"))
    assert_refused_unchanged(writer, path, lambda: choose(not_given), match="give that")


def test_a_realm_chosen_for_a_blank_is_the_realm_it_is_of(
    path: Path, writer: SingleWriter
):
    """DE p. 81: Folk Magic is never saved as Magic unasked, and changes realm
    with its answer however that is edited."""
    for realm, now in ((None, None), ("faerie", "faerie"), ("infernal", "infernal")):
        said = {} if realm is None else {"realm": realm}
        magic = taken("folk_magic", magic="divination", **said)
        saved = held(path)[0].virtues_and_flaws
        entry = replace(saved[0], choices=magic.choices) if saved else magic
        entry = entry if saved else replace(entry, copy_id="")
        edit(writer, path, virtues_and_flaws=(entry,))
        assert realms(path) == {"vf_folk_magic": now}
