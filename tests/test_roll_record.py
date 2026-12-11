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
    assert roll["verdict"] == "Cast, 7 over"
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
    assert roll["verdict"].startswith("Cast, 1 over: costs ")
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


def test_the_working_shows_the_die_then_the_score_and_each_step():
    # As a sheet roll's card: the die first, then what it adds to. Each
    # division is a step of its own after the die (DE p. 214).
    assert roll_record.working(_roll()) == "die 4 + 18"
    assert roll_record.working(_roll(divisor=2, total=11)) == "(die 4 + 18) × ½"
    assert roll_record.working(_roll(die=None, divisor=5, total=3)) == "18 × ⅕"
    # A Deficient Art halves the total, die included (TtA p. 78).
    halved = _roll(multiplier="1/2", total=11)
    assert roll_record.working(halved) == "(die 4 + 18) × ½"
    assert roll_record.casting_line(halved) == (
        "(Casting Score 18 + stress die 4) × ½ = Casting Total 11"
    )
    # A die that doubled shows how, as a sheet roll's does.
    doubled = DieResult(value=20, faces=(1, 1, 5))
    assert roll_record.working(_roll(die=doubled, total=38)) == "die 5 × 4 = 20 + 18"


def test_a_botch_s_working_says_it_counts_as_zero():
    # A botched casting roll's total counts as zero (DE p. 213), so its
    # working names the botch, not a sum that doesn't add up.
    botched = _roll(die=DieResult(value=0, faces=(0,), botch_faces=(0,)), total=0)
    assert botched.botched and not _roll().botched
    assert roll_record.working(botched) == "botch"
    assert roll_record.working(replace(botched, divisor=2)) == "botch"


def test_the_outcome_reads_against_the_level_like_a_sheet_roll():
    assert roll_record.outcome(_roll(against=20)) == "die 4 + 18 · vs 20: succeeds by 2"
    assert roll_record.outcome(_roll(against=22)) == "die 4 + 18 · vs 22: succeeds by 0"
    assert roll_record.outcome(_roll(against=25)) == "die 4 + 18 · vs 25: fails by 3"
    botched = _roll(
        die=DieResult(value=0, faces=(0,), botch_faces=(0,)), total=0, against=20
    )
    assert roll_record.outcome(botched) == "botch · vs 20: fails by 20"
    # A botch fails whatever it is read against, an Ease Factor of 0 too
    # (DE p. 7).
    assert roll_record.outcome(replace(botched, against=0)) == "botch · vs 0: fails"
    # A negative score, with no die, reads with a true minus.
    assert roll_record.outcome(_roll(die=None, score=-3, total=-3)) == "−3"
    # Nothing to read it against: the working alone.
    assert roll_record.outcome(_roll()) == "die 4 + 18"


def test_the_terms_line_is_the_terms_alone():
    terms = (("Creo", 10), ("Ignem", 8), ("Fatigue", -1), ("Aura", 2.5))
    assert roll_record.terms_line(_roll(terms=terms, score=19)) == (
        "Creo +10, Ignem +8, Fatigue −1, Aura +5/2"
    )


def test_the_title_names_the_spell_and_the_level_it_was_cast_against():
    assert roll_record.title(_roll(against=20)) == "Cast Pilum of Fire (20)"
    assert roll_record.title(_roll()) == "Cast Pilum of Fire"


def test_the_verdict_is_in_words_alone():
    # DE p. 213: at or over the level it is cast; 1 to 10 short of it, cast
    # for a Fatigue level; more than 10 short, it fails and costs one still.
    assert roll_record.verdict(27, 20, cast=True) == "Cast, 7 over"
    assert roll_record.verdict(20, 20, cast=True) == "Cast"
    assert roll_record.verdict(26, 35, cast=True, cost="1 Fatigue level") == (
        "Cast short by 9: costs 1 Fatigue level"
    )
    assert roll_record.verdict(
        28, 40, cast=False, cost="4 long-term Fatigue levels"
    ) == ("Failed by 12: costs 4 long-term Fatigue levels")
    assert roll_record.verdict(0, 20, cast=False, botch=(2, 3)) == (
        "Botch: 2 zeros on 3 botch dice"
    )


def test_a_spontaneous_spell_s_notes_are_the_card_s_too() -> None:
    roll = _roll(divisor=2, total=8, against=10)

    said = roll_record.said_by_card(roll)

    assert roll_record.COSTS_FATIGUE in said
    assert roll_record.short_sentence(roll) in said
    assert roll_record.short_sentence(roll) == (
        "Flambeau's spell falls short of level 10 (8)."
    )


def test_the_lines_the_card_says_itself_are_named_from_the_record():
    # What the form writes and the card shows come from one place, so the
    # card can leave them out of the words without the two drifting apart.
    roll = _roll(against=20, total=22)
    says = roll_record.said_by_card(roll)
    assert roll_record.casting_line(roll) in says
    assert roll_record.cast_sentence(roll) == (
        "Flambeau casts Pilum of Fire: 22 against level 20."
    )
    assert roll_record.cast_sentence(roll) in says
    assert roll_record.failed_sentence(roll) in says
    assert roll_record.SHORT_NOTE in says and roll_record.FAILS_NOTE in says
    die = DieResult(value=0, faces=(0,), botch_faces=(0, 4))
    assert roll_record.botch_note(die) == "Casting: a botch (1 on the botch dice)"
    assert roll_record.botch_note(die) in roll_record.said_by_card(
        _roll(die=die, total=0)
    )


def test_a_botched_ritual_s_verdict_keeps_its_long_term_fatigue():
    # A botched Ritual still costs its long-term Fatigue: the verdict says so.
    botched = _roll(
        die=DieResult(value=0, faces=(0,), botch_faces=(0, 0)), total=0, against=30
    )
    judged = roll_record.casting_verdict(botched, cast=False, fatigue=3, long_term=True)
    assert judged.verdict == (
        "Botch: 2 zeros on 2 botch dice, costs 3 long-term Fatigue levels"
    )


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
    roll = _roll(divisor=2, against=10, verdict="Cast", entered_by="Ana")
    assert roll_record.from_body(roll.as_body()) == roll
    assert roll_record.rolls_of({"rolls": [roll.as_body()]}) == [roll]


def test_an_old_saves_cast_reads_back_with_its_terms_unchanged():
    kept = {
        "who": "Flambeau",
        "what": "Pilum of Fire",
        "terms": [["Creo", 10], ["Ignem", 8], ["Stamina", 2], ["Aura (Magic 3)", 3]],
        "score": 23,
        "die": {"stress": True, "faces": [4], "botch_faces": []},
        "total": 27,
        "divisor": 1,
        "multiplier": "1/2",
        "against": 20,
        "exceeds": False,
        "verdict": "Cast, 7 over",
    }
    [roll] = roll_record.rolls_of({"rolls": [kept]}) or []
    assert [tuple(t) for t in kept["terms"]] == list(roll.terms)
    assert (roll.score, roll.multiplier, roll.total) == (23, "1/2", 27)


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
    assert roll["verdict"] == "Cast, 4 over: costs 1 Fatigue level"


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
    assert roll["verdict"] == "Cast"


def test_a_botched_cast_counts_as_zero(monkeypatch: Any):
    # A 0 on the stress die, then a 0 on the botch die: the total is 0.
    saga, magus, _ = _saga()
    _session(saga, monkeypatch, 0, 0)
    [roll] = _cast(saga, magus).body["rolls"]
    assert roll["die"] == {"stress": True, "faces": [0], "botch_faces": [0]}
    assert roll["total"] == 0
    # Its 0 is read against the level as any total: short, for Fatigue (DE
    # pp. 213, 227).
    assert roll["verdict"] == "Botch: 1 zero on 1 botch die, costs 1 Fatigue level"


def test_a_calm_cast_keeps_a_simple_die(monkeypatch: Any):
    # Cast calmly, a Formulaic spell takes a simple die: a 0 reads 10 and
    # never botches (DE p. 213).
    saga, magus, _ = _saga()
    _session(saga, monkeypatch, 0)
    entry = _cast(saga, magus, calm=True)
    [roll] = entry.body["rolls"]
    assert roll["die"] == {"stress": False, "faces": [0], "botch_faces": []}
    assert roll["total"] == roll["score"] + 10
    assert any(" + simple die 10 = " in line for line in entry.body["lines"])


def test_the_form_says_which_die_it_rolls():
    saga, magus, _ = _saga()
    values = {f.key: f.value for f in cast_spell.fields(saga, magus)}
    values[cast_spell.spell_key(magus)] = "bolt"
    assert "+ stress die," in cast_spell.live(saga, values)
    assert "+ simple die," in cast_spell.live(saga, values | {"calm": True})
    # A saga that rolls simple dice only rolls one under pressure too.
    saga.rule_options["simple_dice_only"] = True
    assert "+ simple die," in cast_spell.live(saga, values)


def test_the_line_names_a_simple_die():
    simple = DieResult(value=4, faces=(4,), stress=False)
    assert roll_record.casting_line(_roll(die=simple)) == (
        "Casting Score 18 + simple die 4 = Casting Total 22"
    )


# -- sheet rolls, Free rolls and Roll requests (DE pp. 7-8) --


def _free(*faces: int, **asked: Any) -> chronicle.Entry:
    from tests.test_chronicle import Faces, _begun

    saga, session, book = _begun()
    request = chronicle.RollRequest(**asked)
    return chronicle.free_roll(book, saga, session, request, by=HOST, rng=Faces(*faces))


HOST = viewing.HOST


def test_a_free_roll_keeps_its_terms_die_total_and_verdict():
    # DE p. 7: the total equals or exceeds the Ease Factor, the action
    # succeeds; by how much says how well.
    entry = _free(
        5, modifier=9, ease_factor=12, character_id="aelfric", for_what="Climb"
    )
    [roll] = entry.body["rolls"]
    assert roll["who"] == "Aelfric"
    assert roll["what"] == "Climb"
    assert roll["terms"] == [("Modifier", 9)]
    assert roll["score"] == 9
    assert roll["die"] == {"stress": True, "faces": [5], "botch_faces": []}
    assert roll["total"] == 14
    assert roll["against"] == 12
    assert roll["verdict"] == "Succeeds, 2 over"


def test_a_roll_against_an_ease_factor_says_its_verdict_in_the_book_s_words():
    # DE p. 7: equal to the Ease Factor still succeeds; under it fails.
    def verdict(*faces: int, **asked: Any) -> str:
        return _free(*faces, **asked).body["rolls"][0]["verdict"]

    assert verdict(3, modifier=9, ease_factor=12) == "Succeeds"
    assert verdict(2, modifier=7, ease_factor=12) == "Fails by 3"
    # No Ease Factor, nothing to succeed or fail against: no verdict.
    assert verdict(2, modifier=7) == ""
    # A botch's total is no higher than 0, and its zeros say how bad (DE
    # pp. 7-8), against an Ease Factor or none.
    botched = _free(0, 0, 4, 0, botch_dice=3, modifier=7, ease_factor=6)
    [roll] = botched.body["rolls"]
    assert roll["total"] == 0
    assert roll["verdict"] == "Botch: 2 zeros on 3 botch dice"
    assert verdict(0, 0, modifier=7) == "Botch: 1 zero on 1 botch die"


def test_a_negative_modifier_reads_as_a_minus_in_the_working():
    entry = _free(4, modifier=-2)
    roll = roll_record.from_body(entry.body["rolls"][0])
    assert roll is not None
    assert roll_record.working(roll) == "die 4 − 2"


def test_a_roll_request_s_answer_keeps_its_record_against_its_ease_factor():
    from tests.test_chronicle import Faces, _begun

    saga, session, book = _begun()

    def answered(**asked: Any) -> roll_record.RollBody:
        call = chronicle.RollCall(("aelfric",), "Perception", **asked)
        request = chronicle.request_rolls(book, saga, session, call, by=HOST)
        entry = chronicle.answer(
            book,
            saga,
            session,
            request.number,
            "aelfric",
            by=HOST,
            rng=Faces(6),
            entered_by="Ana",
        )
        [roll] = entry.body["rolls"]
        return roll

    shown = answered(ease_factor=6, for_what="Tracks")
    assert (shown["what"], shown["total"], shown.get("against")) == ("Tracks", 6, 6)
    assert shown["verdict"] == "Succeeds"
    assert shown.get("entered_by") == "Ana"
    # A hidden Ease Factor is the storyguide's, beside the request: the
    # answer is read against nothing.
    hidden = answered(ease_factor=6, hide_ease=True)
    assert "against" not in hidden and hidden["verdict"] == ""


def test_the_storyguide_reads_an_answer_against_the_ease_factor_kept_back():
    from tests.test_chronicle import Faces, _begun

    saga, session, book = _begun()
    call = chronicle.RollCall(
        ("aelfric",),
        "Perception",
        ease_factor=9,
        hide_ease=True,
        visibility=chronicle.PUBLIC,
    )
    request = chronicle.request_rolls(book, saga, session, call, by=HOST)
    chronicle.answer(
        book, saga, session, request.number, "aelfric", by=HOST, rng=Faces(6)
    )

    storyguide = chronicle.Reader(book, HOST, session, saga)
    player = chronicle.Reader(book, "ana", session, saga)
    kept = storyguide.answer_roll(request, "aelfric")
    seen = player.answer_roll(request, "aelfric")
    assert kept is not None and (kept.against, kept.verdict) == (9, "Fails by 3")
    assert seen is not None and (seen.against, seen.verdict) == (None, "")
    assert storyguide.answer_roll(request, "nobody") is None


def test_a_blind_sheet_roll_s_record_reaches_no_player():
    # The player's line says only that it was rolled; the record stays in
    # the roll, which the storyguide alone reads.
    from tests.test_chronicle import _begun

    saga, session, book = _begun()
    chronicle.free_roll(
        book,
        saga,
        session,
        chronicle.RollRequest(character_id="aelfric", visibility=chronicle.BLIND),
        by=HOST,
    )
    reader = chronicle.Reader(book, "ana", session, saga)
    seen = [e for e in book.entries if reader.reads(e)]
    assert seen and all("rolls" not in e.body for e in seen)
