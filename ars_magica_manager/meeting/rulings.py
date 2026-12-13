"""Rulings and fines step."""

from __future__ import annotations

from typing import Any

from .. import ruling_templates, world
from ..arts import ARTS
from ..blocs import FOR
from ..commands import Form
from ..form_spec import DialogField, pairs
from ..markup import escape
from ..models import Case, Covenant, Meeting, Saga, TreasuryEntry, Tribunal
from ..models.saga import RulingTemplate
from ..rules import hermetic_law
from ..sheets import tribunal as tribunal_sheet
from .base import (
    Step,
    _join,
    _keep_note,
    _note_field,
    _note_text,
    _party,
    certamen_winner,
    kept_votes,
    passes,
    settled,
    write_minutes,
)


def vote_outcome(meeting: Meeting, case: Case) -> str:
    """ "Carried, 9 to 7" or "Failed, 4 to 10", as the vote went ("" with
    no vote held); a tie says the Praeco broke it."""
    kept = meeting.get("votes", {}).get(case.id)
    if kept is None:
        return ""
    word = "Carried" if passes(kept_votes(kept), kept.get("tie", "")) else "Failed"
    tied = " on the Praeco's casting vote" if kept["for"] == kept["against"] else ""
    return f"{word}, {kept['for']} to {kept['against']}{tied}"


class Rulings(Step):
    """The ruling on each case heard (starting from how its vote went),
    written out or from a template whose blanks are asked next; any fine
    and who pays it; whether the ruling goes into the Peripheral Code; a
    term after which it is debated again; and how a party covenant's
    attitude toward a troupe covenant on the other side moves. All of it
    is written when the meeting closes."""

    def needs_answer(self, saga: Saga, tribunal: Tribunal, meeting: Meeting) -> bool:
        # Each ruling's words, fine and term are the storyguide's.
        return bool(tribunal_sheet.heard_cases(tribunal))

    def fields(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        cases = tribunal_sheet.heard_cases(tribunal)
        found: list[DialogField] = []
        offered = ruling_templates.templates(saga)
        termed = {
            t["name"]
            for t in offered
            if ruling_templates.YEARS in ruling_templates.blanks(t["text"])
        }
        for c in cases:
            kept = ruling_of(meeting, c)
            short = _short(c.title)
            won = certamen_winner(meeting, c)
            start = (
                "Settled at the private hearing."
                if settled(meeting, c)
                else f"Decided by certamen for the {'prosecution' if won == FOR else 'defence'}."
                if won is not None
                else vote_outcome(meeting, c)
            )
            found += [
                DialogField(
                    f"template_{c.id}",
                    f"{short}: written from",
                    "select",
                    kept.get("template", ""),
                    options=[
                        ("Written out", ""),
                        *((t["name"], t["name"]) for t in offered),
                    ],
                    hint="A template's blanks are asked next (The saga's settings keep "
                    "the templates).",
                ),
                DialogField(
                    f"outcome_{c.id}",
                    f"{short}: the ruling",
                    "text",
                    kept.get("outcome") or c.outcome or start,
                    show_if=lambda v, cid=c.id: not v.get(f"template_{cid}"),
                ),
                DialogField(
                    f"fine_{c.id}",
                    f"{short}: fine",
                    "optfloat",
                    kept.get("fine"),
                    hint="Pawns of vis, or pounds of silver with no Art.",
                ),
                DialogField(
                    f"art_{c.id}",
                    f"{short}: fine in",
                    "select",
                    kept.get("art") or "",
                    options=pairs(ARTS),
                    allow_blank=True,
                    show_if=lambda v, cid=c.id: v.get(f"fine_{cid}") is not None,
                ),
                DialogField(
                    f"who_{c.id}",
                    f"{short}: fined",
                    "text",
                    kept.get("who", c.against),
                    show_if=lambda v, cid=c.id: v.get(f"fine_{cid}") is not None,
                ),
                DialogField(
                    f"code_{c.id}",
                    f"{short}: into the Code",
                    "check",
                    kept.get("code", c.kind == "motion"),
                ),
                DialogField(
                    f"term_{c.id}",
                    f"{short}: term",
                    "optint",
                    kept.get("term"),
                    hint="Years until it comes back to be debated again (blank: "
                    "never). A notice comes the season before and when it "
                    "ends, and it goes back on the docket.",
                    show_if=lambda v, cid=c.id: v.get(f"template_{cid}") not in termed,
                ),
                *_march_fields(c, kept),
            ]
            pair = parties(saga, c)
            if pair is not None:
                other, player = pair
                found.append(
                    DialogField(
                        f"attitude_{c.id}",
                        f"{short}: {other.name}",
                        "select",
                        kept.get("attitude", default_attitude(meeting, c, other)),
                        options=[(a, a) for a in ATTITUDE_CHANGES],
                        required=True,
                        hint=f"How {other.name}'s attitude toward {player.name} moves.",
                    )
                )
        if not cases:
            found.append(DialogField("none", "", "info", "No case was heard."))
        return [*found, _note_field(meeting, self.key)]

    def validate(self, meeting: Meeting, values: dict[str, Any]):
        for key, value in values.items():
            if key.startswith("fine_") and value is not None and value <= 0:
                return "A fine is more than nothing; leave it blank for none."
            if key.startswith("term_") and value is not None and value < 1:
                return "A term is a year or more; leave it blank for none."
            if key.startswith("refused_"):
                problem = hermetic_law.refusals_problem(value)
                if problem:
                    return problem
        return None

    def apply(
        self, saga: Saga, tribunal: Tribunal, meeting: Meeting, values: dict[str, Any]
    ):
        kept = meeting.setdefault("rulings", {})
        asked: list[Case] = []
        for case in tribunal_sheet.heard_cases(tribunal):
            if f"template_{case.id}" not in values:
                continue
            before = kept.get(case.id, {})
            name = values.get(f"template_{case.id}") or ""
            template = ruling_templates.named(saga, name) if name else None
            record = {
                "template": name if template is not None else "",
                "fine": values.get(f"fine_{case.id}"),
                "art": values.get(f"art_{case.id}") or "",
                "who": values.get(f"who_{case.id}", ""),
                "code": bool(values.get(f"code_{case.id}")),
                "attitude": values.get(f"attitude_{case.id}", "0"),
                "term": values.get(f"term_{case.id}"),
                "marched": hermetic_law.marched(
                    bool(values.get(f"march_{case.id}")),
                    values.get(f"refused_{case.id}"),
                ),
                "refused": values.get(f"refused_{case.id}"),
            }
            if template is None:
                case.outcome = values.get(f"outcome_{case.id}", "")
            else:
                blanks = _blanks(case, template, before, record["term"])
                record["blanks"] = blanks
                record["term"] = _years(blanks) or record["term"]
                case.outcome = ruling_templates.fill(template["text"], blanks)
                asked.append(case)
            record["outcome"] = case.outcome
            kept[case.id] = record
        _keep_note(meeting, self.key, values)
        return _ask_blanks(saga, tribunal, meeting, self, asked)

    def text(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        lines = []
        for c in tribunal_sheet.heard_cases(tribunal):
            kept = ruling_of(meeting, c)
            line = f"[b]{escape(c.title)}:[/] {escape(c.outcome or '(no ruling yet)')}"
            if kept.get("fine"):
                line += f" · fine {escape(fine_text(kept))}"
            if kept.get("term"):
                line += f" · debated again in {kept['term']} years"
            if kept.get("marched"):
                line += " · Marched: cast out when the Tribunal closes"
            lines.append(line)
        return _join(*lines, _note_text(meeting, self.key))

    def guide(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        return (
            "Each ruling starts from how its vote went. Closing the meeting "
            "writes them: each case decided, a fine owed to the treasury, the "
            "ruling into the Peripheral Code if ticked, the party's attitude "
            "moved, and a term's end set to come due.",
            "Choose a template and its blanks are asked next, making the "
            "ruling's words. A {years} blank, or the term given a written-out "
            "ruling, sets a term in years: a notice comes the season before it ends and when it does, "
            "and the matter goes back on the docket. Written out, the words "
            "are yours.",
        )

    def minutes(self, saga: Saga, tribunal: Tribunal, meeting: Meeting):
        lines = []
        fines = []
        for c in tribunal_sheet.heard_cases(tribunal):
            if not c.outcome.strip():
                continue
            lines.append(f"{c.title}: {c.outcome.rstrip('.')}.")
            kept = ruling_of(meeting, c)
            if kept.get("fine"):
                fines.append(f"fine {fine_text(kept)}")
        return " ".join(lines), "; ".join(fines)


def _march_fields(case: Case, kept: dict[str, Any]) -> list[DialogField]:
    """A conviction's Wizard's March (rules.hermetic_law): called and
    carried for a high crime, or the lesser penalty refused three times."""
    short = _short(case.title)
    found = []
    if hermetic_law.may_march(case):
        found.append(
            DialogField(
                f"march_{case.id}",
                f"{short}: Marched",
                "check",
                bool(kept.get("marched", case.kind == hermetic_law.MARCH)),
                hint="The prosecution called for a March and a majority carried "
                "it (a tie defeats it), or the Tribunal ratified a Quaesitor's "
                "(HoH: TL pp. 58, 63).",
            )
        )
    if case.kind == "charge":
        found.append(
            DialogField(
                f"refused_{case.id}",
                f"{short}: penalty refused",
                "optint",
                kept.get("refused"),
                hint=f"Times the convicted magus refused a lesser penalty: at "
                f"{hermetic_law.REFUSALS} they're Marched (HoH: TL p. 59).",
            )
        )
    return found


def _years(blanks: dict[str, str]) -> int | None:
    years = str(blanks.get(ruling_templates.YEARS) or "").strip()
    return int(years) if years.isdigit() and int(years) > 0 else None


def _blanks(
    case: Case, template: RulingTemplate, before: dict[str, Any], term: int | None
) -> dict[str, str]:
    """A template's blanks as they stand: as last filled for this template,
    else suggested from the case."""
    same = before.get("template") == template["name"]
    kept = before.get("blanks", {}) if same else {}
    return {
        blank: kept.get(blank) or ruling_templates.suggested(case, blank, term)
        for blank in ruling_templates.blanks(template["text"])
    }


def _ask_blanks(
    saga: Saga,
    tribunal: Tribunal,
    meeting: Meeting,
    step: Step,
    cases: list[Case],
) -> Form | None:
    """The blanks of each case's template, a form a case: each makes its
    ruling's words (and a {years} blank its term), and the minutes are
    written again."""
    if not cases:
        return None
    case, rest = cases[0], cases[1:]
    kept = ruling_of(meeting, case)
    template = ruling_templates.named(saga, kept.get("template", ""))
    if template is None:
        return _ask_blanks(saga, tribunal, meeting, step, rest)

    def fields() -> list[DialogField]:
        found = [
            DialogField("_says", "", "info", escape(template["text"])),
        ]
        for blank in ruling_templates.blanks(template["text"]):
            value = kept.get("blanks", {}).get(blank, "")
            if blank == ruling_templates.YEARS:
                found.append(
                    DialogField(
                        f"blank_{blank}",
                        "Years",
                        "optint",
                        int(value) if str(value).isdigit() else None,
                        hint="Until it is debated again.",
                    )
                )
            else:
                found.append(
                    DialogField(f"blank_{blank}", blank.capitalize(), "text", value)
                )
        return found

    def filled(values: dict[str, Any]) -> dict[str, str]:
        return {
            k.removeprefix("blank_"): "" if v is None else str(v)
            for k, v in values.items()
            if k.startswith("blank_")
        }

    def live(values: dict[str, Any]) -> str:
        return escape(ruling_templates.fill(template["text"], filled(values)))

    def apply(values: dict[str, Any]) -> Form | None:
        blanks = filled(values)
        kept["blanks"] = blanks
        kept["term"] = _years(blanks) or kept.get("term")
        case.outcome = kept["outcome"] = ruling_templates.fill(template["text"], blanks)
        write_minutes(saga, tribunal, meeting, step)
        return _ask_blanks(saga, tribunal, meeting, step, rest)

    return Form(
        f"Ruling: {escape(case.title)} ({escape(template['name'])})",
        fields,
        apply,
        live=live,
        save_label="Rule",
        help_id="hold-tribunal",
    )


#: The attitude moves a ruling can make, as the yearly step offers them.
ATTITUDE_CHANGES = ("0", "+1", "+2", "-1", "-2", "-3")


def _short(title: str) -> str:
    """A case's title cut to fit beside a field's own words."""
    return title if len(title) <= 18 else title[:17] + "…"


def ruling_of(meeting: Meeting, case: Case) -> dict[str, Any]:
    return meeting.get("rulings", {}).get(case.id, {})


def fine_text(kept: dict[str, Any]) -> str:
    """ "3 pawns of Corpus" or "10 pounds of silver"."""
    entry = TreasuryEntry("fine", kept.get("fine") or 0, art=kept.get("art") or "")
    if not entry.art:
        entry.kind = "silver"
    return tribunal_sheet.amount_text(entry)


def parties(saga: Saga, case: Case) -> tuple[Covenant, Covenant] | None:
    """A case between a troupe covenant and another recorded covenant:
    (the other, the troupe's); None otherwise."""
    played = world.player_covenants(saga)
    for player in played:
        for words, other_words in (
            (case.brought_by, case.against),
            (case.against, case.brought_by),
        ):
            if not _party(player, words):
                continue
            other = next(
                (
                    c
                    for c in saga.covenants
                    if c is not player and not c.played and _party(c, other_words)
                ),
                None,
            )
            if other is not None:
                return other, player
    return None


def default_attitude(meeting: Meeting, case: Case, other: Covenant) -> str:
    """A party that lost its case takes it ill (-1); otherwise no move."""
    kept = meeting.get("votes", {}).get(case.id)
    if kept is None:
        return "0"
    carried = bool(passes(kept_votes(kept), kept.get("tie", "")))
    brought = _party(other, case.brought_by)
    return "0" if carried == brought else "-1"
