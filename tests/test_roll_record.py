"""The standard roll card's record: each roll a form makes at the table is
kept in its Chronicle entry beside the text lines (who, for what, its
terms in the Breakdown's order, the die, any division or multiplier, the
total, what it was against and the verdict), written by the host alone
(DE pp. 213-214: Casting Score, Formulaic, Ritual and Spontaneous Casting
Totals)."""

from __future__ import annotations

from dataclasses import replace
from typing import Any, TypedDict

from ars_magica_manager import chronicle, roll_record, table_rolls, viewing
from ars_magica_manager.forms import cast_spell
from ars_magica_manager.models import Character, Saga
from ars_magica_manager.rules.dice import DieResult
from tests.test_cast_spell import _saga, _session


def _cast(saga: Saga, magus: Character, **kw: Any) -> chronicle.Entry:
    form = cast_spell.cast_form(saga, magus)
    values = {f.key: f.value for f in form.fields()}
    values |= {cast_spell.spell_key(magus): "bolt"} | kw
    form.apply(values | {table_rolls.VISIBILITY: chronicle.PUBLIC})
    book = chronicle.read(saga, saga.sessions[0])
    return [e for e in book.entries if e.kind == chronicle.FORM_ROLL][-1]


def test_a_formulaic_cast_keeps_its_terms_die_total_and_verdict(monkeypatch: Any):
    saga, magus, _ = _saga()
    _session(saga, monkeypatch, 4)
    entry = _cast(saga, magus)
    [roll] = entry.body["rolls"]
    assert roll["who"] == "Flambeau"
    assert roll["what"] == "Pilum of Fire"
    assert roll["terms"] == [
        ("Creo", 10),
        ("Ignem", 8),
        ("Stamina", 2),
        ("Aura (Magic 3)", 3),
    ]
    assert roll["score"] == 23
    assert roll["die"] == {"stress": True, "faces": [4], "botch_faces": []}
    assert roll["total"] == 27
    assert roll["against"] == 20
    assert roll["verdict"] == "✓ Cast, 7 over"
    assert "Casting Score 23 + stress die 4 = Casting Total 27" in entry.body["lines"]


def test_an_older_reader_takes_a_cast_with_its_rolls_and_reads_its_lines(
    monkeypatch: Any,
):
    # A seat on a version from before the rolls were kept checks the entry
    # against its own body type, which has no "rolls": it still fits.
    import typing

    from ars_magica_manager import shapes

    saga, magus, _ = _saga()
    _session(saga, monkeypatch, 4)
    entry = _cast(saga, magus)
    hints = typing.get_type_hints(chronicle.FormRollBody, include_extras=True)
    older = {key: hint for key, hint in hints.items() if key != "rolls"}
    assert shapes.why_not_fits(entry.body, TypedDict("Older", older)) is None
    assert entry.body["lines"]


def test_a_blind_cast_s_rolls_reach_no_player():
    # A Blind roll's number is the storyguide's alone, and its rolls with it.
    from tests.test_chronicle import _begun

    saga, session, book = _begun()
    roll = _roll(die=DieResult(value=4, faces=(4,))).as_body()
    die = roll.get("die")
    assert die is not None
    chronicle.form_roll(
        book,
        saga,
        session,
        form="Cast a Spell",
        character_id="aelfric",
        visibility=chronicle.BLIND,
        faces=[4],
        thrown=chronicle.Thrown([dict(die)], rolls=[roll]),
        lines=["Casting Score 18 + stress die 4 = Casting Total 22"],
        by=viewing.HOST,
    )
    for who in ("ana", "ben", ""):
        assert not any("rolls" in e.body for e in book.seen_by(who, session)), who
    assert any("rolls" in e.body for e in book.seen_by(viewing.HOST, session))


def test_fatigue_and_wound_penalties_are_terms_of_their_own(monkeypatch: Any):
    # Weary -1 (DE p. 403) and a Light Wound -1 (DE p. 404) come off the
    # Casting Score, each a term the card names.
    saga, magus, _ = _saga()
    magus.fatigue_level = "weary"
    magus.wounds.light = 1
    _session(saga, monkeypatch, 4)
    [roll] = _cast(saga, magus).body["rolls"]
    assert ("Wounds", -1) in roll["terms"]
    assert ("Fatigue", -1) in roll["terms"]
    assert sum(amount for _, amount in roll["terms"]) == roll["score"] == 21
    assert roll["total"] == 25


def test_the_known_spell_s_score_is_the_score_it_is_cast_at():
    # An aura aligned with the spell's Art counts again (RoP: Magic p. 16),
    # in the Known Spells inspector and in the cast alike.
    from support import everything_saga

    from ars_magica_manager.casting_text import known_spell_score
    from ars_magica_manager.models import KnownSpell, Spell
    from tests.test_aura_kinds import _placed

    saga = everything_saga()
    magus = _placed(saga, "Ignem")
    blaze = Spell("roll_card_blaze", "Blaze", "Creo", "Ignem", level=10)
    saga.spells.append(blaze)
    known = KnownSpell(blaze.id)
    magus.spells_known.append(known)
    values = {f.key: f.value for f in cast_spell.fields(saga, magus)}
    values[cast_spell.spell_key(magus)] = blaze.id
    cast = cast_spell.casting(saga, values)
    shown = known_spell_score(saga, magus, known, blaze)
    assert any(line.label.startswith("Aura aligned") for line in cast.score.lines)
    assert cast.score.total == shown.total


def test_an_aligned_aura_counts_in_a_spontaneous_cast_too():
    # RoP: Magic p. 16: the aligned aura adds to any casting of its Art.
    from support import everything_saga

    from tests.test_aura_kinds import _placed

    saga = everything_saga()
    magus = _placed(saga, "Ignem")
    values = {f.key: f.value for f in cast_spell.fields(saga, magus)}
    values |= _spontaneous(10, fatiguing=True)
    cast = cast_spell.casting(saga, values)
    assert any(line.label.startswith("Aura aligned") for line in cast.score.lines)


def test_every_known_spell_is_cast_at_the_score_the_sheet_shows():
    """Each known spell of every tutorial magus: the cast's Casting Score
    is the one the Known Spells inspector shows, Rituals included."""
    import json

    from ars_magica_manager import catalog, storage, tutorials
    from ars_magica_manager.casting_text import known_spell_score
    from ars_magica_manager.forms import cast_ritual

    differ: list[str] = []
    rituals = 0
    for tutorial in tutorials.listed():
        text = tutorial.path.read_text(encoding="utf-8")
        saga = storage.saga_from_data(json.loads(text))
        for magus in saga.characters:
            for known in magus.spells_known:
                spell = catalog.find_spell(saga, known.spell_id)
                if spell is None:
                    continue
                shown = int(known_spell_score(saga, magus, known, spell).total)
                if spell.ritual:
                    for art in (spell.technique, spell.form):
                        magus.raw_vis[art.lower()] = 99  # vis enough to cast it
                    found = cast_ritual.fields(saga, magus, spell_id=spell.id)
                    said = cast_ritual.live(saga, {f.key: f.value for f in found})
                    if "Casting Score" not in said:
                        continue  # can't be cast at all (a missing Virtue)
                    rituals += 1
                    cast = int(said.split("Casting Score ")[1].split(" ")[0])
                else:
                    found = cast_spell.fields(saga, magus)
                    values = {f.key: f.value for f in found}
                    values[cast_spell.spell_key(magus)] = spell.id
                    cast = int(cast_spell.casting(saga, values).score.total)
                if cast != shown:
                    differ.append(f"{tutorial.number} {magus.name}: {spell.name}")
    assert not differ
    assert rituals


def test_a_ritual_keeps_its_terms_with_artes_liberales_and_philosophiae(
    monkeypatch: Any,
):
    # A Ritual's Casting Score adds Artes Liberales and Philosophiae (DE p. 213).
    from ars_magica_manager.forms import cast_ritual
    from ars_magica_manager.models import Ability, Casting, Player, Session
    from tests.test_cast_ritual import _saga as _ritual_saga
    from tests.test_chronicle import Faces

    saga, magus = _ritual_saga()
    magus.abilities = [
        Ability("Artes Liberales", xp=5),
        Ability("Philosophiae", xp=15),
    ]
    saga.players = [Player("ana", "Ana")]
    saga.sessions = [Session("s1", coming=["ana"], castings=[Casting("ana", "m")])]
    chronicle.begin(saga, saga.sessions[0], by=viewing.HOST)
    monkeypatch.setattr(table_rolls, "host_source", lambda: Faces(*[9] * 10))
    form = cast_ritual.cast_form(saga, magus)
    values = {f.key: f.value for f in form.fields()}
    form.apply(values | {table_rolls.VISIBILITY: chronicle.PUBLIC})
    book = chronicle.read(saga, saga.sessions[0])
    [entry] = [e for e in book.entries if e.kind == chronicle.FORM_ROLL]
    [roll] = entry.body["rolls"]
    assert (roll["who"], roll["what"]) == ("Terrena", "The Stone Wall")
    # Creo 10 + Terram 4 + Stamina 2 + aura 3 + Artes Liberales 1 +
    # Philosophiae 2 = 22; + 9 = 31 against level 30.
    labels = [label for label, _ in roll["terms"]]
    assert labels[:3] == ["Creo", "Terram", "Stamina"]
    assert ("Artes Liberales", 1) in roll["terms"]
    assert ("Philosophiae", 2) in roll["terms"]
    assert (roll["score"], roll["die"]["faces"], roll["total"]) == (22, [9], 31)
    assert roll["against"] == 30
    assert roll["verdict"].startswith("✓ Cast, 1 over: ")
    assert "long-term Fatigue" in roll["verdict"]


def _roll(**kw: Any) -> roll_record.Roll:
    fields: dict[str, Any] = {
        "who": "Flambeau",
        "what": "Pilum of Fire",
        "terms": (("Creo", 10), ("Ignem", 8)),
        "score": 18,
        "die": DieResult(value=4, faces=(4,)),
        "total": 22,
    }
    return roll_record.Roll(**fields | kw)


def test_the_working_shows_each_step_from_score_to_total():
    # Each division is a step of its own after the die (DE p. 214).
    assert roll_record.working(_roll()) == "18 + 4 = 22"
    assert roll_record.working(_roll(divisor=2, total=11)) == "(18 + 4) × ½ = 11"
    assert roll_record.working(_roll(die=None, divisor=5, total=3)) == "18 × ⅕ = 3"
    # A Deficient Art halves the total, die included (TtA p. 78).
    halved = _roll(multiplier="1/2", total=11)
    assert roll_record.working(halved) == "(18 + 4) × ½ = 11"
    assert roll_record.casting_line(halved) == (
        "(Casting Score 18 + stress die 4) × ½ = Casting Total 11"
    )


def test_a_botch_s_working_says_it_counts_as_zero():
    # A botched casting roll's total counts as zero (DE p. 213), so its
    # working names the botch, not a sum that doesn't add up.
    botched = _roll(die=DieResult(value=0, faces=(0,), botch_faces=(0,)), total=0)
    assert botched.botched and not _roll().botched
    assert roll_record.working(botched) == "18 + botch = 0"
    assert roll_record.working(replace(botched, divisor=2)) == "18 + botch = 0"


def test_the_terms_line_says_what_the_roll_is_for_each_term_and_the_score():
    terms = (("Creo", 10), ("Ignem", 8), ("Fatigue", -1), ("Aura", 2.5))
    assert roll_record.terms_line(_roll(terms=terms, score=19)) == (
        "Pilum of Fire: Creo +10, Ignem +8, Fatigue −1, Aura +5/2 = Casting Score 19"
    )


def test_a_botched_ritual_s_verdict_keeps_its_long_term_fatigue():
    # A botched Ritual still costs its long-term Fatigue: the verdict says so.
    botched = _roll(
        die=DieResult(value=0, faces=(0,), botch_faces=(0, 0)), total=0, against=30
    )
    judged = roll_record.casting_verdict(botched, cast=False, fatigue=3, long_term=True)
    assert judged.verdict == "✸ Botch, 2 zeros: 3 long-term Fatigue levels"


def test_a_roll_with_more_terms_than_the_card_draws_is_not_read():
    many = tuple((f"Term {n}", 1) for n in range(roll_record.MOST_TERMS + 1))
    assert roll_record.from_body(_roll(terms=many).as_body()) is None
    enough = many[: roll_record.MOST_TERMS]
    assert roll_record.from_body(_roll(terms=enough).as_body()) is not None


def test_the_dice_no_roll_names_are_left_over():
    rolled = _roll().as_body()["die"]
    aim = {"stress": False, "faces": [6], "botch_faces": []}
    kept = [aim, rolled, {"face": 7}, rolled]
    assert roll_record.leftover_dice(kept, [_roll(), _roll(die=None)]) == [
        aim,
        {"face": 7},
        rolled,
    ]


def test_a_kept_roll_reads_back_as_it_was_written():
    roll = _roll(divisor=2, against=10, verdict="✓ Cast", entered_by="Ana")
    assert roll_record.from_body(roll.as_body()) == roll
    assert roll_record.rolls_of({"rolls": [roll.as_body()]}) == [roll]


def test_a_roll_it_can_t_read_falls_back_to_the_text_card():
    body = _roll().as_body()
    assert roll_record.rolls_of({}) is None
    assert roll_record.rolls_of({"rolls": "nonsense"}) is None
    assert roll_record.rolls_of({"rolls": [body | {"score": "23"}]}) is None
    assert roll_record.rolls_of({"rolls": [body | {"terms": [["Creo"]]}]}) is None
    assert roll_record.rolls_of({"rolls": [{k: body[k] for k in ("who",)}]}) is None


def test_entered_dice_mark_only_a_roll_with_a_die():
    assert roll_record.from_body(_roll().entered("Ana").as_body()).entered_by == "Ana"
    assert "entered_by" not in _roll(die=None).entered("Ana").as_body()


def _spontaneous(level: int, *, fatiguing: bool) -> dict[str, Any]:
    return {
        "how": cast_spell.SPONTANEOUS,
        "technique": "Creo",
        "form": "Ignem",
        "level": level,
        "fatiguing": fatiguing,
    }


def test_a_fatiguing_spontaneous_cast_keeps_its_halving_and_cost(monkeypatch: Any):
    # (Casting Score + stress die) / 2, and a Fatigue level (DE p. 214).
    saga, magus, _ = _saga()
    _session(saga, monkeypatch, 5)
    [roll] = _cast(saga, magus, **_spontaneous(10, fatiguing=True)).body["rolls"]
    assert (roll["score"], roll["die"]["faces"], roll["total"]) == (23, [5], 14)
    assert roll["divisor"] == 2
    assert roll["against"] == 10
    assert roll["verdict"] == "✓ Cast, 4 over: 1 Fatigue level"


def test_a_non_fatiguing_spontaneous_cast_keeps_a_fifth_and_no_die(monkeypatch: Any):
    # Casting Score / 5, no die (DE p. 214). Aimed, so the entry has a die
    # (an entry is written only when dice were drawn).
    saga, magus, _ = _saga()
    _session(saga, monkeypatch, *[4] * 6)
    aimed = {"target": cast_spell.OTHER, "defence": 3, "aimed": True}
    entry = _cast(saga, magus, **_spontaneous(4, fatiguing=False) | aimed)
    [roll] = entry.body["rolls"]
    assert roll["die"] is None
    assert (roll["divisor"], roll["total"]) == (5, 4)
    assert roll["verdict"] == "✓ Cast"


def test_a_botched_cast_counts_as_zero(monkeypatch: Any):
    # A 0 on the stress die, then a 0 on the botch die: the total is 0.
    saga, magus, _ = _saga()
    _session(saga, monkeypatch, 0, 0)
    [roll] = _cast(saga, magus).body["rolls"]
    assert roll["die"] == {"stress": True, "faces": [0], "botch_faces": [0]}
    assert roll["total"] == 0
    assert roll["verdict"] == "✸ Botch, 1 zero"
