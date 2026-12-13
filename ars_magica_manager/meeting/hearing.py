"""Case hearing and debate-round step."""

from __future__ import annotations

import random
import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

from .. import entered_dice as entering
from .. import polemic, table_rolls
from ..blocs import AGAINST, FOR
from ..commands import Act, Answer, Command, Confirm, Form, Refuse, Then, notes
from ..form_spec import DialogField, pairs
from ..grids import Grid
from ..markup import escape
from ..models import (
    Case,
    Character,
    DebateProgress,
    DebateTactics,
    Meeting,
    Saga,
    Tribunal,
)
from ..rules import debate
from ..sheets import tribunal as tribunal_sheet
from .base import (
    Step,
    _flow,
    _join,
    _keep_note,
    _note_field,
    _note_text,
    _party,
    _then_or_end,
    certamen_winner,
    debate_of,
    magi_present,
    next_grand_tribunal,
    settled,
    strength,
)

#: Who can speak at a hearing besides the magi present: a Guernicus
#: advocate defends an absent accused, the Presiding Quaesitor prosecutes
#: a high crime no one else will, and a motion's proposer debates the
#: whole Tribunal (HoH: True Lineages, Tribunal Procedures; HoH:
#: Societates, Proposal Cases). A name entered before speakers were
#: chosen is kept as entered.
ADVOCATE, QUAESITOR, THE_TRIBUNAL, AS_ENTERED = (
    "@advocate",
    "@quaesitor",
    "@tribunal",
    "@as:",
)
_SPEAKERS = {
    ADVOCATE: "A Guernicus advocate",
    QUAESITOR: "The Presiding Quaesitor",
    THE_TRIBUNAL: "The Tribunal",
}


def speaker_name(saga: Saga, value: str) -> str:
    """Who `value` (a speaker choice) names."""
    if value in _SPEAKERS:
        return _SPEAKERS[value]
    if value.startswith(AS_ENTERED):
        return value.removeprefix(AS_ENTERED)
    found = saga.character(value)
    return found.name if found is not None else value


def speaker_options(
    saga: Saga, tribunal: Tribunal, meeting: Meeting, case: Case, side: str
) -> list[tuple[str, str]]:
    """Who can speak for (FOR) or against (AGAINST) `case`: the magi
    present, then the Presiding Quaesitor (prosecuting a charge), a
    Guernicus advocate (defending one) or the Tribunal (opposing a
    motion), and a name the case had before."""
    found = [
        (f"{escape(m.name)} ({escape(c.name)})", m.id)
        for m, c in magi_present(saga, tribunal, meeting)
    ]
    motion = case.kind == "motion"
    if side == FOR and not motion:
        quaesitor = saga.character(tribunal.quaesitor_id)
        if quaesitor is None:
            found.append((_SPEAKERS[QUAESITOR], QUAESITOR))
        elif quaesitor.id not in [v for _l, v in found]:
            found.append(
                (f"{escape(quaesitor.name)}, Presiding Quaesitor", quaesitor.id)
            )
    if side == AGAINST:
        special = THE_TRIBUNAL if motion else ADVOCATE
        found.append((_SPEAKERS[special], special))
    before = (case.prosecutor if side == FOR else case.defender).strip()
    if before and not any(speaker_name(saga, v) == before for _l, v in found):
        found.append((f"{escape(before)} (as entered)", AS_ENTERED + before))
    return found


def _magus_named(saga: Saga, words: str) -> Character | None:
    found = _character(saga, words)
    return found if found is not None and found.type == "magus" else None


def default_speaker(
    saga: Saga, tribunal: Tribunal, meeting: Meeting, case: Case, side: str
) -> str:
    """Who speaks unless the storyguide says otherwise: as the hearing was
    held, else the case's speaker, else the magus (or a magus of the
    covenant) the case names, else the Quaesitor prosecuting, a Guernicus
    advocate defending an absent accused, and the Tribunal opposing a
    motion; "" for a motion no one present can speak for."""
    options = [v for _l, v in speaker_options(saga, tribunal, meeting, case, side)]
    index = 0 if side == FOR else 1
    kept = (debate_of(meeting, case) or {}).get("speakers")
    if kept and kept[index] in options:
        return kept[index]
    before = (case.prosecutor if side == FOR else case.defender).strip()
    named = _character(saga, before) if before else None
    if named is not None and named.id in options:
        return named.id
    if before and AS_ENTERED + before in options:
        return AS_ENTERED + before
    words = case.brought_by if side == FOR else case.against
    here = magi_present(saga, tribunal, meeting)
    magus = _magus_named(saga, words) if words.strip() else None
    if magus is not None and magus.id in options:
        return magus.id
    if magus is None and words.strip():
        for m, c in here:
            if _party(c, words):
                return m.id
    if side == AGAINST:
        return THE_TRIBUNAL if case.kind == "motion" else ADVOCATE
    if QUAESITOR in options:
        return QUAESITOR
    return options[0] if options else ""


def unscored(saga: Saga, options: list[tuple[str, str]]) -> set[str]:
    """The speakers among `options` with no scores written down: they
    debate at a skill."""
    found = set()
    for _label, value in options:
        character = saga.character(value)
        if character is None or not debate.has_scores(character):
            found.add(value)
    return found


def _skill(value: str) -> str:
    return debate.ABLE if value in (ADVOCATE, QUAESITOR) else debate.MIDDLING


def _between_magi(saga: Saga, case: Case) -> bool:
    """Whether a case is brought by one magus of the saga against another:
    a personal charge, which certamen may decide (HoH:S p. 92)."""
    magi = {c.name.strip().casefold() for c in saga.characters if c.type == "magus"}
    by, on = case.brought_by.strip().casefold(), case.against.strip().casefold()
    return by in magi and on in magi and by != on


def _debated(values: dict[str, Any]) -> bool:
    """Whether the hearing is a debate: not settled in private, nor left to
    certamen."""
    return not values.get("settled") and values.get("heard_by") != debate.BY_CERTAMEN


def _proposal_fields(kept: dict[str, Any]) -> list[DialogField]:
    """What a motion proposes, and which body it changes."""
    return [
        DialogField(
            "proposal",
            "Proposal",
            "select",
            kept.get("proposal") or "Clarification",
            options=pairs(debate.PROPOSALS),
            required=True,
            hint="An Addition costs it 1 Argument Strength, an "
            "Alteration of the Code 3.",
        ),
        DialogField(
            "forum",
            "Changes",
            "select",
            kept.get("forum") or debate.LOCAL,
            options=[(words, value) for value, words in debate.PROPOSAL_FORUMS.items()],
            required=True,
            hint="A regional Tribunal changes only its Peripheral Code, "
            "but may recommend the proposal to the next Grand Tribunal.",
        ),
    ]


def _debate_fields(kept: dict[str, Any]) -> list[DialogField]:
    """The rounds, the defence's testimony and the levels each side lost
    (blank: rolled)."""
    entered = kept.get("entered") and not kept.get("settled")
    return [
        DialogField(
            "rounds",
            "Rounds",
            "int",
            kept.get("rounds") or debate.DEFAULT_ROUNDS,
            required=True,
            hint=f"The praeco allows 1 to {debate.MAX_ROUNDS}; a side "
            f"that loses {debate.KNOCKED_OUT} levels ends it.",
            show_if=_debated,
        ),
        DialogField(
            "defence_testimony",
            "Defence testimony",
            "area",
            kept.get("defence_testimony", ""),
            hint="One a line, as the case's Evidence is for the "
            "prosecution: a peer's +3, an apprentice's +2, any other "
            "+1, and +3 more if a Quaesitor examined it.",
            show_if=_debated,
        ),
        DialogField(
            "lost_for",
            "Levels lost (for)",
            "optint",
            kept.get("lost", [None, None])[0] if entered else None,
            hint="Leave both blank to roll the debate; for certamen on "
            "one point, the Fatigue levels each lost in it.",
            show_if=_debated,
        ),
        DialogField(
            "lost_against",
            "Levels lost (against)",
            "optint",
            kept.get("lost", [None, None])[1] if entered else None,
            show_if=_debated,
        ),
    ]


class Hearing(Step):
    """A charge or appeal debated between its prosecutor and defender, or
    a motion between one who speaks for it and one against: the speakers
    (chosen from the magi present, a Guernicus advocate, the Presiding
    Quaesitor or the Tribunal), the rounds the praeco allows, and each
    side's debate Fatigue levels lost, entered or (left blank) rolled by
    the Societates rules with the case's evidence as the prosecution's
    testimony. A charge may instead be settled at the private hearing."""

    def __init__(self, case: Case, day: int) -> None:
        motion = case.kind == "motion"
        title = f"Motion: {case.title}" if motion else case.title
        super().__init__(f"case:{case.id}", title, day)
        self.case = case
        #: Why certamen can't take the debate's place ("": it may), as the
        #: form last worked it out.
        self.certamen_bar = debate.binding_certamen_bar(
            case.kind, case.charge, between_magi=True
        )

    def fields(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        case = self.case
        kept = debate_of(meeting, case) or {}
        self.certamen_bar = debate.binding_certamen_bar(
            case.kind, case.charge, between_magi=_between_magi(saga, case)
        )
        found: list[DialogField] = []
        if case.kind != "motion":
            found += self._how_heard_fields(kept)
        found += self._speaker_fields(saga, tribunal, meeting, kept)
        if case.kind == "motion":
            found += _proposal_fields(kept)
        argued = _polemic_words(saga, tribunal, case)
        if argued:
            found.append(DialogField("polemic", "Arguments", "info", argued))
        found += _debate_fields(kept)
        return [*found, _note_field(meeting, self.key)]

    def _how_heard_fields(self, kept: dict[str, Any]) -> list[DialogField]:
        """Whether the charge is settled in private, and if not, whether it
        is debated or left to certamen (and who won it)."""
        heard_by = {
            key: label
            for key, label in debate.HEARD_BY.items()
            if key != debate.BY_CERTAMEN or not self.certamen_bar
        }
        if kept.get("heard_by") == debate.BY_CERTAMEN:
            # A hearing already decided by certamen keeps its choice.
            heard_by[debate.BY_CERTAMEN] = debate.HEARD_BY[debate.BY_CERTAMEN]
        return [
            DialogField(
                "settled",
                "Settled in private",
                "check",
                bool(kept.get("settled")),
                hint="Both sides accept the Presiding Quaesitor's ruling: "
                "it is neither debated nor voted on.",
            ),
            DialogField(
                "heard_by",
                "Heard by",
                "select",
                kept.get("heard_by") or debate.BY_DEBATE,
                options=[(label, key) for key, label in heard_by.items()],
                required=True,
                hint=(
                    "Certamen in the debate's place binds a personal charge "
                    "between two magi, however persuasive the loser"
                    if not self.certamen_bar
                    else "Not certamen in its place: " + escape(self.certamen_bar)
                )
                + " On one point of a case, certamen doesn't win the vote: "
                "enter the Fatigue levels each lost.",
                show_if=lambda v: not v.get("settled"),
            ),
            DialogField(
                "certamen",
                "Certamen won by",
                "select",
                kept.get("certamen") or None,
                options=[("The prosecution", FOR), ("The defence", AGAINST)],
                show_if=lambda v: (
                    not v.get("settled") and v.get("heard_by") == debate.BY_CERTAMEN
                ),
            ),
        ]

    def _speaker_fields(
        self, saga: Saga, tribunal: Tribunal, meeting: Meeting, kept: dict[str, Any]
    ) -> list[DialogField]:
        """For each side: who speaks, the skill they debate as (asked only
        for a speaker with no scores) and the thesis they argue."""
        case = self.case
        motion = case.kind == "motion"
        skills = kept.get("skills") or ["", ""]
        found: list[DialogField] = []
        for index, (side, key, label) in enumerate(
            (
                (FOR, "prosecutor", "Speaks for it" if motion else "Prosecutor"),
                (AGAINST, "defender", "Speaks against it" if motion else "Defender"),
            )
        ):
            options = speaker_options(saga, tribunal, meeting, case, side)
            chosen = default_speaker(saga, tribunal, meeting, case, side)
            lacking = unscored(saga, options)
            found += [
                DialogField(
                    key,
                    label,
                    "select",
                    chosen,
                    options=options,
                    required=True,
                    hint="The magi present, or "
                    + (
                        "the Presiding Quaesitor."
                        if side == FOR
                        else "the Tribunal itself."
                        if motion
                        else "a Guernicus advocate for an accused who is absent."
                    ),
                ),
                DialogField(
                    f"skill_{key}",
                    f"{label}: debates as",
                    "select",
                    skills[index] or _skill(chosen),
                    options=pairs(tuple(debate.SKILLS)),
                    required=True,
                    hint="No scores are written down for them: how well they debate.",
                    show_if=lambda v, key=key, lacking=lacking: (
                        _debated(v) and v.get(key) in lacking
                    ),
                ),
                DialogField(
                    f"thesis_{key}",
                    f"{label}: argues",
                    "select",
                    (kept.get("theses") or [debate.GOOD_FAITH] * 2)[index]
                    or debate.GOOD_FAITH,
                    options=[(words, value) for value, words in debate.THESES.items()],
                    hint="A flawed or despised thesis starts the debate levels "
                    "down; one argued knowing it false loses the speaker's "
                    "Truthful Trait from each Defence Total.",
                    show_if=_debated,
                ),
            ]
        return found

    def validate(self, meeting: Meeting, values: dict[str, Any]):
        if values.get("settled"):
            return None
        heard_by = values.get("heard_by") or debate.BY_DEBATE
        if heard_by == debate.BY_CERTAMEN:
            kept = debate_of(meeting, self.case) or {}
            if self.certamen_bar and kept.get("heard_by") != debate.BY_CERTAMEN:
                return self.certamen_bar
            if values.get("certamen") not in (FOR, AGAINST):
                return "Say who won the certamen."
            return None
        if heard_by == debate.ON_A_POINT and values.get("lost_for") is None:
            return "Enter the Fatigue levels each side lost in the certamen."
        if not 1 <= (values.get("rounds") or 0) <= debate.MAX_ROUNDS:
            return f"A debate runs 1 to {debate.MAX_ROUNDS} rounds."
        entered = [values.get("lost_for"), values.get("lost_against")]
        if (entered[0] is None) != (entered[1] is None):
            return "Enter both sides' levels lost, or neither to roll."
        if any(v is not None and not 0 <= v <= debate.KNOCKED_OUT for v in entered):
            return f"A side loses 0 to {debate.KNOCKED_OUT} levels."
        if values.get("prosecutor") and values.get("prosecutor") == values.get(
            "defender"
        ):
            return "One magus can't speak for both sides."
        return None

    def apply(
        self, saga: Saga, tribunal: Tribunal, meeting: Meeting, values: dict[str, Any]
    ):
        case = self.case
        speakers = [values.get("prosecutor") or "", values.get("defender") or ""]
        skills = [
            values.get("skill_prosecutor") or _skill(speakers[0]),
            values.get("skill_defender") or _skill(speakers[1]),
        ]
        case.prosecutor = speaker_name(saga, speakers[0]) if speakers[0] else ""
        case.defender = speaker_name(saga, speakers[1]) if speakers[1] else ""
        defence = values.get("defence_testimony", "")
        record: dict[str, Any] = {
            "speakers": speakers,
            "skills": skills,
            "rounds": values.get("rounds") or debate.DEFAULT_ROUNDS,
            "defence_testimony": defence,
            "proposal": values.get("proposal", ""),
            "forum": values.get("forum") or debate.LOCAL,
            "heard_by": values.get("heard_by") or debate.BY_DEBATE,
            "theses": [
                values.get("thesis_prosecutor") or debate.GOOD_FAITH,
                values.get("thesis_defender") or debate.GOOD_FAITH,
            ],
        }
        if values.get("settled"):
            record |= {"settled": True, "lost": [0, 0], "entered": False, "lines": []}
            record["heard_by"] = debate.BY_DEBATE
            meeting.get("votes", {}).pop(case.id, None)
        elif record["heard_by"] == debate.BY_CERTAMEN:
            record |= {
                "certamen": values.get("certamen"),
                "lost": [0, 0],
                "entered": False,
                "lines": [],
            }
            meeting.get("votes", {}).pop(case.id, None)
        elif values.get("lost_for") is not None:
            record |= {
                "lost": [values["lost_for"], values["lost_against"]],
                "entered": True,
                "lines": [],
            }
        else:
            # Played a round at a time from here (begin_debate), each
            # side's dice a roll of its own.
            record |= {
                "entered": False,
                "lines": [],
                "polemic": list(polemic.case_bonuses(saga, tribunal, case)),
            }
            begin_debate(saga, tribunal, meeting, case, record)
        meeting.setdefault("debates", {})[case.id] = record
        _keep_note(meeting, self.key, values)
        if _debating(record):
            # Held again: it isn't held until its debate ends.
            done = meeting.get("done", [])
            if self.key in done:
                done.remove(self.key)
            return Then(_resume(saga, tribunal, case))
        if not record.get("settled"):
            _record_outcome(tribunal, meeting, case)
        return None

    def under_way(self, meeting: Meeting) -> bool:
        return _debating(debate_of(meeting, self.case))

    def needs_answer(self, saga: Saga, tribunal: Tribunal, meeting: Meeting) -> bool:
        # The storyguide hears each case: its speakers, rounds and dice.
        return True

    def text(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        # The details panel names the step: the case's own heading goes.
        lines = tribunal_sheet.case_text(saga, tribunal, self.case).split("\n")
        return _join(
            debate_text(meeting, self.case),
            *lines[1:],
            _note_text(meeting, self.key),
        )

    def guide(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        motion = self.case.kind == "motion"
        certamen = (
            ""
            if motion
            else " Certamen in the debate's place decides a personal charge "
            "between two magi with no vote (not an appeal, nor a violation of "
            "the Code: DE p. 230)."
        )
        cost = (
            " A motion's proposer loses 1 of it for an Addition to the Code, "
            "3 for an Alteration, and 1 more at the Grand Tribunal."
            if motion
            else ""
        )
        settle = (
            ""
            if motion
            else " Settled at the private hearing: no debate and no vote; "
            "the ruling says how it was settled."
        )
        return (
            "Left blank, the debate is played round by round "
            "(HoH: Societates): before each round each side chooses its "
            "Attack Ability (Folk Ken, Intrigue or Artes Liberales, with "
            "Communication) and Defence Ability (Charm, Guile or Leadership, "
            "with Intelligence), and any testimony, and you may set a "
            "modifier on each side; then each side's dice are rolled for you "
            "or entered. The case's Evidence backs the prosecution and the "
            "Defence testimony the defence, each used once. End debate stops "
            "it early. The side that loses fewer levels wins, "
            "and the difference is its Argument Strength, which sways the "
            "undecided votes at the vote. A thesis argued in bad faith or "
            "despised starts behind, and a motion the Tribunal opposes is "
            "questioned by a different magus present each round." + cost,
            "The speakers' own scores count; one with none written down "
            "debates at the skill you give (Middling, Able or Formidable). "
            "More rounds give the better speaker more chances. Entering both "
            "levels lost replaces the debate." + settle + certamen,
        )

    def minutes(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        case = self.case
        if settled(meeting, case):
            return (
                f"{case.title} was settled before the Presiding Quaesitor at "
                "the private hearing, and not heard in the hall.",
                "settled",
            )
        won = certamen_winner(meeting, case)
        if won is not None:
            winner = case.prosecutor if won == FOR else case.defender
            winner = winner or ("The prosecution" if won == FOR else "The defence")
            return (
                f"{case.title} was decided by certamen in the place of a "
                f"debate, which {winner} won; its result binds the case.",
                "by certamen",
            )
        side, margin = strength(meeting, case)
        words = (
            f"{case.prosecutor or 'Its speaker'} spoke for {case.title}; "
            f"{case.defender or 'none'} against."
        )
        if side is not None:
            winner = case.prosecutor if side == FOR else case.defender
            winner = winner or ("Its side" if side == FOR else "The other side")
            words += f" {winner} carried the hall ({debate.sway(margin)[0]})."
        else:
            words += " Neither carried the hall."
        forum = (debate_of(meeting, case) or {}).get("forum")
        if case.kind == "motion" and forum == debate.RECOMMENDED:
            words += (
                " If carried, it is recommended to the Grand Tribunal of "
                f"{next_grand_tribunal(int(meeting.get('year') or saga.current_year))}."
            )
        lost = (debate_of(meeting, case) or {}).get("lost", [0, 0])
        return words, f"levels {lost[0]}–{lost[1]}"


def _lines(text: str) -> list[str]:
    return [line.strip() for line in text.splitlines() if line.strip()]


#: A hearing's sides as an argument names them.
_POLEMIC_SIDES = {FOR: "for", AGAINST: "against"}


def _polemic_words(saga: Saga, tribunal: Tribunal, case: Case) -> str:
    """The arguments circulated for and against `case` and the bonus each
    side gains from them on every Attack and Defense (Transforming Mythic
    Europe p. 31); "" for none."""
    argued = polemic.arguments_for(tribunal, case)
    if not argued:
        return ""
    bonuses = polemic.case_bonuses(saga, tribunal, case)
    names = ", ".join(escape(a.topic) for a in argued)
    return (
        f"{names}: {polemic.signed(bonuses[0])} for it, "
        f"{polemic.signed(bonuses[1])} against it, on every Attack and Defense "
        "(Transforming Mythic Europe p. 31)."
    )


def _character(saga: Saga, name: str) -> Character | None:
    wanted = name.strip().casefold()
    if not wanted:
        return None
    return next((c for c in saga.characters if c.name.casefold() == wanted), None)


def debate_text(meeting: Meeting, case: Case) -> str:
    """The debate's outcome, and each round as it went."""
    held_debate = debate_of(meeting, case)
    if held_debate is None:
        return ""
    debated = not held_debate.get("settled") and certamen_winner(meeting, case) is None
    rounds = held_debate.get("lines", []) if debated else []
    return _join(debate_outcome(meeting, case), *(escape(line) for line in rounds))


def debate_outcome(meeting: Meeting, case: Case) -> str:
    """How the debate came out, without its rounds: settled, decided by
    certamen, or the levels lost and who carries the hall ("" with no
    hearing saved)."""
    held_debate = debate_of(meeting, case)
    if held_debate is None:
        return ""
    if held_debate.get("settled"):
        return (
            "[$label]Settled at the private hearing:[/] neither debated nor voted on."
        )
    won = certamen_winner(meeting, case)
    if won is not None:
        winner = case.prosecutor if won == FOR else case.defender
        winner = winner or ("the prosecution" if won == FOR else "the defence")
        return (
            f"[$label]Decided by certamen:[/] {escape(winner)} won; the result "
            "binds the case, with no vote."
        )
    lost = held_debate.get("lost", [0, 0])
    sides = f"{case.prosecutor or 'For'} lost {lost[0]}, {case.defender or 'against'} {lost[1]}"
    side, margin = strength(meeting, case)
    if side is None:
        outcome = "neither carries the hall"
    else:
        name, neutral, hostile = debate.sway(margin)
        winner = case.prosecutor if side == FOR else case.defender
        won = f"{neutral}% of the undecided votes"
        if hostile:
            won += f" and {hostile}% of the other side's"
        outcome = (
            f"{winner or side} wins with an Argument Strength of {margin} "
            f"({name}): {won}"
        )
    argued = held_debate.get("polemic") or [0, 0]
    texts = (
        f"[$label]Polemic:[/] {polemic.signed(argued[0])} for it, "
        f"{polemic.signed(argued[1])} against it, on every Attack and Defense."
        if any(argued)
        else ""
    )
    return _join(
        f"[$label]The debate:[/] {escape(sides)} levels; {escape(outcome)}.",
        texts,
    )


# -- a debate played round by round (HoH: Societates pp. 90-92) --
#
# A small State machine: the record's "progress" (DebateProgress) says
# where the debate stands, and each command plays its next part. Before a
# round each side chooses its tactics and the storyguide may set a
# modifier on each (the round panel); then each side's dice are a roll of
# their own through the wrapper (table_rolls.rolled), so nothing an earlier
# round drew can move a later round's faces; the second roll plays the
# round. It ends at its planned rounds, at a knockout, or when the
# storyguide ends it; the hearing is held then.


def begin_debate(
    saga: Saga,
    tribunal: Tribunal,
    meeting: Meeting,
    case: Case,
    record: dict[str, Any],
) -> None:
    """Start `record`'s debate: each side's levels lost from its thesis,
    and (unless a side is beaten before it begins) its progress."""
    speaking, _ids = _speaking(saga, tribunal, meeting, case, record, 1)
    record["lost"] = [debate.starting_levels(side) for side in speaking]
    if debate.KNOCKED_OUT in record["lost"]:
        return
    progress: DebateProgress = {
        "played": 0,
        "testimony": [
            _lines(case.evidence),
            _lines(record.get("defence_testimony", "")),
        ],
        "used": [[], []],
        "chosen": False,
        "tactics": [],
        "throws": [(), ()],
    }
    record["progress"] = progress


def debate_under_way(tribunal: Tribunal) -> Case | None:
    """The case being heard whose debate is being played, round by round,
    if any."""
    meeting = tribunal.meeting
    if meeting is None:
        return None
    return next(
        (
            case
            for case in tribunal_sheet.heard_cases(tribunal)
            if _debating(debate_of(meeting, case))
        ),
        None,
    )


def _debating(record: dict[str, Any] | None) -> bool:
    """Whether `record` is a debate still being played."""
    return "progress" in (record or {})


def _round_number(record: dict[str, Any]) -> int:
    """The round the debate on `record` plays next."""
    return _progress(record)["played"] + 1


def _planned(record: dict[str, Any]) -> int:
    """The rounds the storyguide set for the debate on `record`."""
    return int(record.get("rounds") or debate.DEFAULT_ROUNDS)


def _ended_line(played: int) -> str:
    """The praeco's word ending a debate after `played` rounds."""
    return f"after round {played}" if played else "before its first round"


def debate_so_far(saga: Saga, tribunal: Tribunal) -> str:
    """The debate under way, for the case panel over its rows: the round
    next and the levels lost ("" with none under way). A motion's planned
    length is the storyguide's alone (HoH: Societates p. 92), so it isn't
    shown for one."""
    case = debate_under_way(tribunal)
    if case is None or tribunal.meeting is None:
        return ""
    record = debate_of(tribunal.meeting, case) or {}
    number = _round_number(record)
    planned = "" if case.kind == "motion" else f" of {_planned(record)}"
    lost = record.get("lost", [0, 0])
    names = [escape(speaker_name(saga, value)) for value in record["speakers"]]
    return (
        f"[$label]Next:[/] round {number}{planned}. [$label]Levels lost:[/] "
        f"{names[0]} {lost[0]}, {names[1]} {lost[1]}."
    )


def _progress(record: dict[str, Any]) -> DebateProgress:
    progress: DebateProgress = record["progress"]
    return progress


def _panel(
    saga: Saga,
    tribunal: Tribunal,
    meeting: Meeting,
    case: Case,
    speakers: list[str],
) -> list[Character]:
    """A motion opposed by the Tribunal itself: the magi present but its
    proposer, who question it in turn, a different one each round (HoH:
    Societates p. 92); none for any other hearing."""
    if case.kind != "motion" or speakers[1] != THE_TRIBUNAL:
        return []
    return [m for m, _c in magi_present(saga, tribunal, meeting) if m.id != speakers[0]]


def _speaking(
    saga: Saga,
    tribunal: Tribunal,
    meeting: Meeting,
    case: Case,
    record: dict[str, Any],
    number: int,
) -> tuple[tuple[debate.Debater, debate.Debater], tuple[str, str]]:
    """The two sides speaking in round `number`, as debaters arguing their
    theses with their polemic bonus, and the character whose dice each
    side's are ("" for none: the storyguide's). In a motion the Tribunal
    opposes, the second is that round's questioner, at the Tribunal's
    skill when no scores are written down."""
    speakers, skills, theses = record["speakers"], record["skills"], record["theses"]
    argued = record.get("polemic") or [0, 0]
    panel = _panel(saga, tribunal, meeting, case, speakers)
    who: list[tuple[str, Character | None]] = [
        (speaker_name(saga, value), saga.character(value)) for value in speakers
    ]
    if panel:
        member = panel[(number - 1) % len(panel)]
        who[1] = (member.name, member)
    sides = [
        replace(
            debate.arguing(
                debate.debater(name, character, skills[i]), theses[i], character
            ),
            polemic=argued[i],
        )
        for i, (name, character) in enumerate(who)
    ]
    ids = [character.id if character is not None else "" for _n, character in who]
    return (sides[0], sides[1]), (ids[0], ids[1])


def _testimony(record: dict[str, Any]) -> list[list[str]]:
    """Each side's testimony, as it stood when the debate began: the
    case's Evidence backs the prosecution, the Defence testimony the
    defence."""
    return _progress(record)["testimony"]


def _resume(saga: Saga, tribunal: Tribunal, case: Case) -> Command:
    """The debate's next part: the round panel, or the dice a side has
    still to throw for the round in hand."""
    assert tribunal.meeting is not None
    progress = _progress(debate_of(tribunal.meeting, case) or {})
    if not progress["chosen"]:
        return _round_form(saga, tribunal, case)
    return _side_roll(saga, tribunal, case, 0 if not progress["throws"][0] else 1)


def next_round(saga: Saga, tribunal: Tribunal) -> Command:
    """Next round: the debate under way goes on where it stands."""
    case = debate_under_way(tribunal)
    if case is None:
        return Refuse("Next round", "No debate is under way.")
    return _resume(saga, tribunal, case)


def end_debate(saga: Saga, tribunal: Tribunal) -> Command:
    """End debate: the praeco ends the debate under way after the rounds
    played (HoH: Societates p. 90); a round half thrown is not played."""
    case = debate_under_way(tribunal)
    if case is None:
        return Refuse("End debate", "No debate is under way.")
    assert tribunal.meeting is not None
    played = _progress(debate_of(tribunal.meeting, case) or {})["played"]
    return Confirm(
        f"End the debate on {escape(case.title)} {_ended_line(played)}? The "
        "side that has lost fewer levels wins it, and the case is put to the "
        "vote.",
        lambda: _ended_by_praeco(saga, tribunal, case),
        yes_label="End debate",
        title="End debate",
    )


def _ended_by_praeco(saga: Saga, tribunal: Tribunal, case: Case) -> Any:
    """The praeco ends the debate: it is finished, and the case's vote is
    in hand."""
    meeting = tribunal.meeting
    assert meeting is not None
    played = _progress(debate_of(meeting, case) or {})["played"]
    _finish(
        saga,
        tribunal,
        meeting,
        case,
        f"The praeco ends the debate {_ended_line(played)}.",
    )
    return _then_or_end(_going_on(saga, tribunal, case))


def _going_on(saga: Saga, tribunal: Tribunal, case: Case) -> Any:
    """The step after a finished debate's hearing (None after the last, or
    when the case is no longer heard)."""
    meeting = tribunal.meeting
    if meeting is None:
        return None
    hearing = _hearing_step(tribunal, meeting, case)
    following = (
        _flow.next_step(tribunal, meeting, hearing) if hearing is not None else None
    )
    return _flow.form_of(saga, tribunal, following)


def _hearing_step(tribunal: Tribunal, meeting: Meeting, case: Case) -> Step | None:
    """`case`'s hearing among the meeting's steps (None once it is no
    longer heard: ruled or withdrawn mid-debate)."""
    return next(
        (s for s in _flow.steps(tribunal, meeting) if s.key == f"case:{case.id}"), None
    )


def _record_outcome(tribunal: Tribunal, meeting: Meeting, case: Case) -> None:
    """An argument backing the winner is won, one backing the loser lost
    (Transforming Mythic Europe p. 35)."""
    won = certamen_winner(meeting, case) or strength(meeting, case)[0]
    polemic.record_outcome(tribunal, case, _POLEMIC_SIDES.get(won or ""))


def _finish(
    saga: Saga, tribunal: Tribunal, meeting: Meeting, case: Case, last: str = ""
) -> None:
    """End `case`'s debate (with `last` its closing line, if any): its
    progress taken off, its arguments won or lost, its hearing held."""
    record = debate_of(meeting, case) or {}
    record.pop("progress", None)
    if last:
        record["lines"] = [*record.get("lines", []), last]
    _record_outcome(tribunal, meeting, case)
    hearing = _hearing_step(tribunal, meeting, case)
    if hearing is not None:
        _flow.mark_held(saga, tribunal, meeting, hearing)


def _round_form(saga: Saga, tribunal: Tribunal, case: Case) -> Form:
    """The round panel: the rounds so far, and for each side its Attack
    and Defence Ability (starting on what it is best at), any testimony
    it has left and the storyguide's modifier."""
    meeting = tribunal.meeting
    assert meeting is not None
    record = debate_of(meeting, case) or {}
    number = _round_number(record)
    speaking, _ids = _speaking(saga, tribunal, meeting, case, record, number)
    testimony = _testimony(record)
    used = _progress(record)["used"]
    lost = record.get("lost", [0, 0])
    hidden = (
        " (a proposal's length is kept from the players)"
        if case.kind == "motion"
        else ""
    )
    names = [escape(side.name) for side in speaking]
    head = [
        DialogField(
            "_round",
            "",
            "info",
            f"Round {number} of {_planned(record)}{hidden}. Levels lost so far: "
            f"{names[0]} {lost[0]}, {names[1]} {lost[1]}.",
        ),
        *(
            DialogField(f"_so_far_{i}", "", "info", escape(line))
            for i, line in enumerate(record.get("lines", []))
        ),
    ]

    def side_fields(index: int) -> list[DialogField]:
        side = speaking[index]
        name = names[index]
        unused = _unused_testimony(testimony[index], used[index])
        best = _best_testimony(unused)
        left = [
            (f"{line} (+{debate.testimony_bonus(line)})", str(at))
            for at, line in unused
        ]
        found = [
            DialogField(
                f"attack_{index}",
                f"{name}: attacks with",
                "select",
                side.attack(),
                options=[
                    (f"{a} ({side.attacks.get(a, 0)})", a) for a in debate.ATTACKS
                ],
                required=True,
                hint="Communication + this Ability, and its pairing with the "
                "other side's Defence Ability: +3, 0 or -3.",
            ),
            DialogField(
                f"defence_{index}",
                f"{name}: defends with",
                "select",
                side.defence(),
                options=[
                    (f"{d} ({side.defences.get(d, 0)})", d) for d in debate.DEFENCES
                ],
                required=True,
                hint="Intelligence + this Ability.",
            ),
        ]
        if left:
            found.append(
                DialogField(
                    f"testimony_{index}",
                    f"{name}: uses testimony",
                    "select",
                    str(best) if best >= 0 else "",
                    options=[
                        ("None this round", ""),
                        *((escape(w), v) for w, v in left),
                    ],
                    hint="Each is used once, in a round of the side's choosing: "
                    + (
                        "it raises the Attack."
                        if index == 0
                        else "it raises the Defence."
                    ),
                )
            )
        found.append(
            DialogField(
                f"modifier_{index}",
                f"{name}: storyguide's modifier",
                "int",
                0,
                hint="Added to both its Attack and Defence this round, for "
                "the circumstances; shown in the round's line.",
            )
        )
        return found

    def apply(values: dict[str, Any]) -> Any:
        _choose(
            _progress(debate_of(meeting, case) or {}),
            [
                {
                    "attack": values.get(f"attack_{i}") or speaking[i].attack(),
                    "defence": values.get(f"defence_{i}") or speaking[i].defence(),
                    "testimony": int(values.get(f"testimony_{i}") or -1),
                    "modifier": int(values.get(f"modifier_{i}") or 0),
                }
                for i in (0, 1)
            ],
        )
        return Then(_side_roll(saga, tribunal, case, 0))

    return Form(
        f"Debate: {escape(case.title)}, round {number}",
        lambda: [*head, *side_fields(0), *side_fields(1)],
        apply,
        save_label="Throw the dice",
        help_id="hold-tribunal",
    )


def _unused_testimony(lines: list[str], used: list[int]) -> list[tuple[int, str]]:
    """A side's testimony not yet used, each with its place in `lines`."""
    return [(at, line) for at, line in enumerate(lines) if at not in used]


def _best_testimony(unused: list[tuple[int, str]]) -> int:
    """A side's best testimony left (_unused_testimony), the first on a
    tie (-1 with none left): the round panel's default, which "None this
    round" keeps for later."""
    best = max(unused, key=lambda pair: debate.testimony_bonus(pair[1]), default=None)
    return -1 if best is None else best[0]


def _choose(progress: DebateProgress, tactics: list[DebateTactics]) -> None:
    """The round in hand's tactics chosen: its dice are thrown next."""
    progress["tactics"] = tactics
    progress["chosen"] = True
    progress["throws"] = [(), ()]


def _choose_by_default(saga: Saga, tribunal: Tribunal, case: Case) -> None:
    """The round in hand's tactics as its panel offers them: each side on
    what it is best at, its best testimony left and no modifier."""
    meeting = tribunal.meeting
    assert meeting is not None
    record = debate_of(meeting, case) or {}
    speaking, _ids = _speaking(
        saga, tribunal, meeting, case, record, _round_number(record)
    )
    testimony, used = _testimony(record), _progress(record)["used"]
    _choose(
        _progress(record),
        [
            {
                "attack": speaking[i].attack(),
                "defence": speaking[i].defence(),
                "testimony": _best_testimony(_unused_testimony(testimony[i], used[i])),
                "modifier": 0,
            }
            for i in (0, 1)
        ],
    )


def roll_the_debate(saga: Saga, tribunal: Tribunal) -> Command:
    """Roll the debate: the case being heard debated to its end with each
    side's own dice and its best tactics each round, as its round panels
    taken as they stand would (HoH: Societates pp. 90-92). A hearing not
    yet saved is heard first as its form stands, a debate begun goes on
    from where it stands, and the meeting stays at the case: its vote is
    held from its panel."""
    debating = debate_under_way(tribunal)
    if debating is not None:
        rolled = _rolled_on(saga, tribunal, debating)
        assert rolled is not None  # a debate under way has dice to throw
        return rolled
    now = _flow.case_step(tribunal)
    meeting = tribunal.meeting
    if not isinstance(now, Hearing) or meeting is None:
        return Refuse("Roll the debate", "No case is being heard.")
    values = _as_it_stands(now.fields(saga, tribunal, meeting))
    values |= {
        "settled": False,
        "heard_by": debate.BY_DEBATE,
        "lost_for": None,
        "lost_against": None,
    }
    problem = now.validate(meeting, values)
    if problem is not None:
        return Refuse("Roll the debate", f"{escape(problem)} Edit the hearing.")

    def heard() -> Command | None:
        now.apply(saga, tribunal, meeting, values)
        if not _debating(debate_of(meeting, now.case)):
            # A side beaten before it begins: the hearing is over.
            _flow.mark_held(saga, tribunal, meeting, now)
        return _rolled_on(saga, tribunal, now.case)

    return Act(heard, title="Roll the debate")


def _as_it_stands(fields: list[DialogField]) -> dict[str, Any]:
    """A step's form as it opens, saved untouched: every field's value,
    shown or not (a case's buttons save its step's form as it stands)."""
    return {f.key: f.value for f in fields if f.kind != "info"}


def _rolled_on(saga: Saga, tribunal: Tribunal, case: Case) -> Command | None:
    """The rolled debate's next dice (None once it has ended)."""
    meeting = tribunal.meeting
    record = debate_of(meeting, case) if meeting is not None else None
    if record is None or not _debating(record):
        return None
    progress = _progress(record)
    if not progress["chosen"]:
        _choose_by_default(saga, tribunal, case)
    return _side_roll(
        saga,
        tribunal,
        case,
        0 if not progress["throws"][0] else 1,
        after=lambda _lines, _ended: _rolled_on(saga, tribunal, case),
    )


@dataclass(frozen=True)
class DebateRow:
    """One line of a debate, as the case panel shows it: the round it was
    played in (None for a line of no round, the praeco's), the side whose
    line it is (0 the prosecution or proposer, 1 the other; None for no
    round), whether its attack cost the other side levels, and the line
    without its round."""

    round: int | None
    side: int | None
    scored: bool
    text: str


_ROUND_LINE = re.compile(r"Round (\d+): (.*)")
#: A hit's end (rules.debate.play_round): "...: 3 levels lost."
_LEVELS_LOST = re.compile(r": (\d+) levels? lost\.$")


def _speaking_side(text: str, names: tuple[str, str]) -> int | None:
    """The side whose name `text` opens with, the longer name first (one
    may begin with the other); None for neither, a speaker renamed since."""
    longest = sorted(
        (side for side in (0, 1) if names[side]), key=lambda s: -len(names[s])
    )
    return next(
        (side for side in longest if text.startswith(f"{names[side]}'s ")), None
    )


def debate_rows(saga: Saga, meeting: Meeting, case: Case) -> list[DebateRow]:
    """`case`'s debate as rows, a line each, in the order played: in a
    round, the higher Initiative's attack first (rules.debate.play_round).
    A round's line opens with the name of the side speaking, and a hit
    ends with the levels it cost."""
    record = debate_of(meeting, case) or {}
    speakers = record.get("speakers") or ["", ""]
    names = (speaker_name(saga, speakers[0]), speaker_name(saga, speakers[1]))
    rows: list[DebateRow] = []
    for line in record.get("lines", []):
        found = _ROUND_LINE.fullmatch(line)
        if found is None:
            rows.append(DebateRow(None, None, False, line))
            continue
        number, text = int(found.group(1)), found.group(2)
        lost = _LEVELS_LOST.search(text)
        scored = lost is not None and int(lost.group(1)) > 0
        rows.append(DebateRow(number, _speaking_side(text, names), scored, text))
    return rows


def debate_grid(debate: list[DebateRow]) -> Grid:
    """A debate's rows (debate_rows) as the case shows them: a row a
    line, each round numbered on its first line, and an attack that cost
    levels in bold."""
    rows: list[list[str]] = []
    styles: dict[tuple[int, int], str] = {}
    last: int | None = None
    for index, row in enumerate(debate):
        number = "" if row.round is None or row.round == last else str(row.round)
        last = row.round
        rows.append([number, row.text])
        if row.scored:
            styles[(index, 0)] = styles[(index, 1)] = "b"
    return Grid(
        ["Round", "The debate"],
        rows,
        list(range(len(rows))),
        "",
        styles,
        stretch=1,
    )


def _round_tactics(record: dict[str, Any]) -> tuple[debate.Tactics, debate.Tactics]:
    """The round in hand's tactics, each testimony chosen as its bonus."""
    testimony = _testimony(record)
    chosen = _progress(record)["tactics"]

    def bonus(index: int) -> int:
        at = chosen[index]["testimony"]
        lines = testimony[index]
        return debate.testimony_bonus(lines[at]) if 0 <= at < len(lines) else 0

    found = [
        debate.Tactics(
            chosen[i]["attack"], chosen[i]["defence"], bonus(i), chosen[i]["modifier"]
        )
        for i in (0, 1)
    ]
    return found[0], found[1]


def _side_roll(
    saga: Saga,
    tribunal: Tribunal,
    case: Case,
    side: int,
    after: Callable[[list[str], bool], Any] | None = None,
) -> Command:
    """One side's dice for the round in hand: a roll of its own through
    the wrapper (its speaker's, or the storyguide's for one with no
    sheet), posted to the Chronicle as it lands. The second side's plays
    the round; `after` (given its lines and whether the debate has ended)
    is what follows, the round's result by default."""
    following = after or (
        lambda lines, ended: _round_result(saga, tribunal, case, lines, ended)
    )
    meeting = tribunal.meeting
    assert meeting is not None
    record = debate_of(meeting, case) or {}
    number = _round_number(record)
    speaking, ids = _speaking(saga, tribunal, meeting, case, record, number)
    name = speaking[side].name
    shown = f"Debate: {escape(case.title)}, round {number}: {escape(name)}'s dice"
    tribunal_id, case_id = tribunal.id, case.id

    def build(on: Saga, source: random.Random) -> Form:
        held_tribunal, held_meeting, held_case, held = _debate_on(
            on, tribunal_id, case_id
        )
        progress = _progress(held)

        def apply(_values: dict[str, Any]) -> Any:
            try:
                with table_rolls.drawing(
                    on, shown, character_id=ids[side], own=source
                ) as drawn:
                    thrown = debate.throw(drawn.dice, name, saga=on)
                    played = None
                    if side == 0:
                        drawn.lines = [f"{shown}."]
                    else:
                        before = progress["throws"][0]
                        assert before  # the first side threw first
                        played = debate.play_round(
                            number,
                            speaking,
                            _round_tactics(held),
                            (debate.Throws.kept(before), thrown),
                            (held["lost"][0], held["lost"][1]),
                        )
                        drawn.lines = list(played.lines)
            except (ValueError, table_rolls.DiceUnavailable) as problem:
                return notes(escape(f"Nothing was rolled: {problem}"))
            progress["throws"][side] = thrown.record()
            if played is None:
                return Then(_side_roll(saga, tribunal, case, 1, after))
            _keep_round(on, held_tribunal, held_meeting, held_case, held, played)
            return _then_or_end(following(played.lines, not _debating(held)))

        return Form(shown, list, apply, save_label="Roll", help_id="hold-tribunal")

    form = table_rolls.rolled(
        saga,
        build,
        character_id=ids[side],
        where=f"{name}'s dice",
        posting=table_rolls.Posting.AS_BUILT,
    )
    if not form.fields():
        return Act(lambda: form.apply({}), title=shown)
    return form


def _debate_on(
    on: Saga, tribunal_id: str, case_id: str
) -> tuple[Tribunal, Meeting, Case, dict[str, Any]]:
    """The tribunal, meeting, case and debate record still being played,
    looked up afresh on `on` (a roll's trial copy of the saga); a part
    gone stops the roll (entering.found)."""
    tribunal = entering.found(on.tribunal(tribunal_id))
    meeting = entering.found(tribunal.meeting)
    case = entering.found(next((c for c in tribunal.cases if c.id == case_id), None))
    record = entering.found(debate_of(meeting, case))
    return (
        tribunal,
        meeting,
        case,
        entering.found(record if _debating(record) else None),
    )


def _keep_round(
    saga: Saga,
    tribunal: Tribunal,
    meeting: Meeting,
    case: Case,
    record: dict[str, Any],
    played: debate.Played,
) -> None:
    """Keep the round just played on its record: the levels lost, its
    lines, the testimony used; the debate finished at a knockout or once
    its planned rounds are played."""
    progress = _progress(record)
    record["lost"] = list(played.lost)
    record["lines"] = [*record.get("lines", []), *played.lines]
    for index, chosen in enumerate(progress["tactics"]):
        if chosen["testimony"] >= 0:
            progress["used"][index].append(chosen["testimony"])
    progress["played"] += 1
    progress["chosen"] = False
    progress["throws"] = [(), ()]
    if played.ended or progress["played"] >= _planned(record):
        _finish(saga, tribunal, meeting, case)


def _round_result(
    saga: Saga, tribunal: Tribunal, case: Case, lines: list[str], ended: bool
) -> Confirm:
    """What the round did; while the debate goes on, Next round or End
    debate (cancelling stops here, to go on later), and once it has ended,
    how it stands, Go on closing it on the case's vote."""
    said = "\n".join(escape(line) for line in lines)
    if ended:
        meeting = tribunal.meeting
        standing = debate_text(meeting, case) if meeting is not None else ""
        return Confirm(
            f"{said}\n\nThe debate is over.\n{standing}",
            lambda: _going_on(saga, tribunal, case),
            yes_label="Go on",
            title=f"Debate: {escape(case.title)}",
            default="Go on",
            yes_safe=True,
        )
    return Confirm(
        said,
        lambda: _round_form(saga, tribunal, case),
        yes_label="Next round",
        title=f"Debate: {escape(case.title)}",
        others=(Answer("End debate", lambda: _ended_by_praeco(saga, tribunal, case)),),
        default="Next round",
        yes_safe=True,
    )
