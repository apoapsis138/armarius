"""Case vote step."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import replace
from typing import Any

from .. import tribunal_packages
from ..blocs import AGAINST, FOR, UNDECIDED
from ..commands import Answer, Confirm, Form, followed
from ..form_spec import DialogField, pairs
from ..markup import escape
from ..models import Case, Character, Meeting, Saga, Tribunal
from ..sigil_casting import Cast
from .base import (
    Step,
    _join,
    _keep_note,
    _note_field,
    _note_text,
    _then_or_end,
    call_the_vote,
    kept_votes,
    leaning_why,
    leanings,
    passes,
    seat_casts,
    tally,
    voters,
)

LEANINGS = (FOR, AGAINST, UNDECIDED)


def tally_text(votes: tuple[int, int, int], tie: str = "") -> str:
    """ "For 9, against 10, 4 abstaining: it fails"; on a tie, as the
    Praeco breaks it."""
    yes, no, abstain = votes
    outcome = passes(votes, tie)
    if yes == no and outcome is None:
        verdict = "a tie, for the Praeco to break"
    elif yes == no:
        verdict = f"a tie: the Praeco casts {'for' if outcome else 'against'} it, and {'it is carried' if outcome else 'it fails'}"
    else:
        verdict = "it is carried" if outcome else "it fails"
    rest = f", {abstain} abstaining" if abstain else ""
    return f"For {yes}, against {no}{rest}: {verdict}"


class Vote(Step):
    """The vote on a case: each covenant's leaning (from its attitude to
    the parties, which the storyguide can change), the votes the debate
    swayed, the tally as each covenant is called, and on a tie the
    Praeco's casting vote."""

    def __init__(self, case: Case, day: int) -> None:
        super().__init__(f"vote:{case.id}", f"The vote: {case.title}", day)
        self.case = case

    def needs_answer(self, saga: Saga, tribunal: Tribunal, meeting: Meeting) -> bool:
        # As Hold holds it (hold_the_vote): a tie asks how the Praeco
        # casts, and a betrayed direction whether to open a case.
        lean = leanings(saga, tribunal, meeting, self.case)
        yes, no, _abstain = tally(saga, tribunal, meeting, self.case, lean)
        if yes == no:
            return True
        if not CASE_FORM:
            return False
        casts = [
            c
            for _voter, _seats, each in seat_casts(saga, tribunal, meeting, self.case)
            for c in each
        ]
        return bool(betrayals(saga, casts))

    def fields(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        lean = leanings(saga, tribunal, meeting, self.case)
        kept = meeting.get("votes", {}).get(self.case.id, {})

        def tied(values: dict[str, Any]) -> bool:
            yes, no, _abstain = tally(
                saga,
                tribunal,
                unheld(meeting, self.case),
                self.case,
                self._leaning(saga, tribunal, meeting, values),
            )
            return yes == no

        return [
            *(
                DialogField(
                    f"lean_{c.id}",
                    f"{c.name}: leans",
                    "select",
                    lean[c.id],
                    options=pairs(LEANINGS),
                    required=True,
                    hint=f"Of itself: {why}.",
                )
                for c in voters(saga, tribunal, meeting)
                for _lean, why in [leaning_why(saga, self.case, c)]
            ),
            DialogField(
                "tie",
                "The Praeco casts",
                "select",
                kept.get("tie") or AGAINST,
                options=pairs((FOR, AGAINST)),
                required=True,
                hint="The votes are tied: the Praeco breaks the tie. On a "
                "call for a Wizard's March a tie defeats it.",
                show_if=tied,
            ),
            _note_field(meeting, self.key),
        ]

    def _leaning(
        self, saga: Saga, tribunal: Tribunal, meeting: Meeting, values: dict[str, Any]
    ) -> dict[str, str]:
        return {
            c.id: values.get(f"lean_{c.id}") or UNDECIDED
            for c in voters(saga, tribunal, meeting)
        }

    def live(
        self, saga: Saga, tribunal: Tribunal, meeting: Meeting, values: dict[str, Any]
    ) -> str:
        votes = tally(
            saga,
            tribunal,
            unheld(meeting, self.case),
            self.case,
            self._leaning(saga, tribunal, meeting, values),
        )
        return escape(tally_text(votes, values.get("tie") or ""))

    def apply(
        self, saga: Saga, tribunal: Tribunal, meeting: Meeting, values: dict[str, Any]
    ):
        lean = self._leaning(saga, tribunal, meeting, values)
        before = unheld(meeting, self.case)
        # The count as hold_the_vote saw it, so a tie it asked about stays one.
        yes, no, abstain = tally(saga, tribunal, before, self.case, lean)
        called = call_the_vote(saga, tribunal, before, self.case, lean)
        casts = [c for each in called for c in each.casts]
        meeting.setdefault("votes", {})[self.case.id] = {
            "leanings": lean,
            "for": yes,
            "against": no,
            "abstain": abstain,
            "tie": (values.get("tie") or AGAINST) if yes == no else "",
            "casts": {c.key: c.side for c in casts},
            "swayed": [c.key for c in casts if c.swayed],
        }
        _keep_note(meeting, self.key, values)
        offer = _betrayal_offers(saga, tribunal, self.case, betrayals(saga, casts))
        return _then_or_end(offer)

    def text(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        kept = meeting.get("votes", {}).get(self.case.id)
        if kept is None:
            return ""
        return _join(
            f"[$label]The vote:[/] "
            f"{escape(tally_text(kept_votes(kept), kept.get('tie', '')))}.",
            _note_text(meeting, self.key),
        )

    def guide(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        return (
            "Each covenant starts leaning by its attitude to the parties (said "
            "under it). The debate's victor wins a share of the undecided votes "
            "(10% from an Edge up to 60% from a Landslide) and, from a "
            "Triumphant Victory, some of the other side's. The covenants are "
            "called in the order of the roll; the undecided abstain.",
            "Change a leaning and the tally under the form follows it. On a "
            "tie, choose how the Praeco casts. The vote is the ruling's "
            "starting point.",
        )

    def minutes(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        kept = meeting.get("votes", {}).get(self.case.id)
        if kept is None:
            return "", ""
        votes = kept_votes(kept)
        margin = f"{votes[0]}–{votes[1]}"
        if votes[2]:
            margin += f", {votes[2]} abst."
        casts = [
            c
            for _voter, _seats, each in seat_casts(saga, tribunal, meeting, self.case)
            for c in each
        ]
        # The minutes reach every seat: a secret ballot's keep the tally
        # alone, never how a sigil was cast.
        crimes = [
            f"{holder.name} cast {owner.name}'s sigil against {owner.name}'s "
            "directions, a high crime (HoH: TL p. 48)."
            for owner, holder in betrayals(saga, casts)
            if not tribunal_packages.secret_ballot(tribunal)
        ]
        return (
            " ".join(
                [
                    f"The vote on {self.case.title}: "
                    f"{tally_text(votes, kept.get('tie', ''))}.",
                    *crimes,
                ]
            ),
            margin,
        )


def unheld(meeting: Meeting, case: Case) -> Meeting:
    """`meeting` as it was before the vote on `case` was held: each seat
    cast afresh, as the Vote's form changes it (sigil_casting.cast), from
    the leanings it was held with."""
    kept = meeting.get("votes", {}).get(case.id)
    if kept is None:
        return meeting
    found: Meeting = {**meeting}
    found["votes"] = {
        **meeting.get("votes", {}),
        case.id: {"leanings": kept.get("leanings", {})},
    }
    return found


def betrayals(saga: Saga, casts: Sequence[Cast]) -> list[tuple[Character, Character]]:
    """Each holder who cast a sigil against its owner's directions, with
    its owner: (owner, holder)."""
    found = []
    for each in casts:
        owner = saga.character(each.owner_id or None)
        holder = saga.character(each.holder_id or None)
        if each.betrayed and owner is not None and holder is not None:
            found.append((owner, holder))
    return found


#: The form that opens a case on the docket from a draft (the Tribunal's
#: case form, forms.tribunal, which registers itself: it imports this
#: module, so this one can't import it). A registry, as a list.
CASE_FORM: list[Callable[[Saga, Tribunal, Case], Form]] = []


def _betrayal_offers(
    saga: Saga,
    tribunal: Tribunal,
    case: Case,
    found: list[tuple[Character, Character]],
) -> Confirm | None:
    """After a vote, an offer for each betrayed direction to open a case
    against its holder: betraying a proxy's directions is a high crime
    (HoH: TL p. 48). None with none, or no case form."""
    if not found or not CASE_FORM:
        return None
    (owner, holder), rest = found[0], found[1:]

    def onward() -> Confirm | None:
        return _betrayal_offers(saga, tribunal, case, rest)

    def open_case() -> Form:
        draft = Case(
            f"{owner.name} v. {holder.name}",
            kind="charge",
            brought_by=owner.name,
            against=holder.name,
            charge=f"Casting {owner.name}'s sigil against their directions on "
            f"{case.title}, a high crime (HoH: TL p. 48).",
        )
        before = len(tribunal.cases)

        def filed(_done: Any) -> Confirm | None:
            # Kept off this meeting's agenda, for the next Tribunal.
            record = tribunal.meeting
            if record is not None:
                later = record.setdefault("later", [])
                later += [c.id for c in tribunal.cases[before:]]
            return onward()

        # Closed unsaved, the next betrayal is asked about all the same.
        form = replace(CASE_FORM[0](saga, tribunal, draft), closed=lambda: None)
        return followed(form, filed)

    return Confirm(
        f"{escape(holder.name)} cast {escape(owner.name)}'s sigil against "
        f"{escape(owner.name)}'s directions on {escape(case.title)}: a high crime "
        "(HoH: TL p. 48). Open a case against them for the next Tribunal?",
        open_case,
        yes_label="Open a case",
        title="A betrayed proxy",
        others=(Answer("Not now", onward, safe=True),),
        default="Not now",
    )
