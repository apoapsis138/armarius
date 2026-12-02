"""A record's Secrets: what only the storyguide should know about a
covenant, a character, a Tribunal, a neighbour or a creature, as a list.
Each secret has a short title and its words, and the season it was
revealed to the troupe, if it has been. Every one of their sheets shows
the list in a Secrets chapter of its own, under the one section id, so
the same forms edit it everywhere.

The storyguide sees every secret, each marked revealed or not in words;
anyone else (a player, or Player view: viewing.py) sees only the revealed
ones, in the record's Known section. Revealing one is the same Reveal as a
record's (forms/reveal.py), given the secret. Split breaks a secret of
several paragraphs into one secret each, after showing the parts: an
older save's Secrets come in as one untitled secret.

Pattern: the selectable list (commands.SectionOps) with a FieldsDialog
for each secret."""

from __future__ import annotations

import re
from typing import Any

from .. import record_links, story_filter, viewing, world
from ..commands import (
    Choice,
    Choose,
    Confirm,
    Form,
    Picked,
    PickerKind,
    Refuse,
    SectionOps,
    notes,
)
from ..form_spec import EMPHASIS_HINT, DialogField, ListEditor
from ..markup import add_title, escape, fit, markdown_text
from ..models import Neighbour, Saga, Secret
from ..revealing import TITLE_WIDTH as _TITLE_WIDTH
from ..revealing import title_of
from ..sections import SECRETS_SECTION

#: What a Secrets chapter says while nothing is written in it.
NONE_YET = "No secrets yet: add what only you should know, one secret at a time."
#: What a Known section says while nothing has been revealed.
NONE_KNOWN = "Nothing revealed yet."
SPLIT_TITLE = "Split by Paragraph"

_PARAGRAPH = re.compile(r"\n[ \t]*\n")


def state_text(secret: Secret) -> str:
    """ "Revealed Spring 1221", or "Not revealed"."""
    if not secret.revealed:
        return "Not revealed"
    return f"Revealed {world.when_text(secret.revealed_year, secret.revealed_season)}"


def revealed(record: Any) -> list[Secret]:
    return [s for s in record.secrets if s.revealed]


def storyguides(record: Any) -> bool:
    """Whether whoever is looking reads every secret (the storyguide), not
    just the revealed ones): among several, only its own (ADR 0015)."""
    return viewing.reads(record, part=SECRETS_SECTION)


def shown(record: Any) -> bool:
    """Whether the record's Secrets tab or chapter shows: always to the
    storyguide (titled Secrets), to anyone else (titled Known) once a
    secret is revealed."""
    return storyguides(record) or bool(revealed(record))


def tab_title(record: Any) -> str:
    return "Secrets" if storyguides(record) else "Known"


# -- the form --


PART_OF = "Part of"


def _stories(saga: Saga) -> dict[str, Neighbour]:
    """The stories whoever is looking may read, by id, A to Z."""
    found = sorted(story_filter.every(saga), key=lambda n: n.name.casefold())
    return {n.id: n for n in found}


def _part_of_field(saga: Saga, secret: Secret | None) -> DialogField:
    readable = _stories(saga)

    def name(story_id: Any) -> str:
        found = readable.get(str(story_id))
        return found.name if found is not None else str(story_id)

    def choose(_current: Any = None) -> Choose:
        return Choose(
            PART_OF,
            lambda: [Choice(escape(n.name), i) for i, n in readable.items()],
            Picked,
            empty="No stories yet: start one on the Region page.",
            kind=PickerKind.RECORD,
            picker="secret_part_of",
        )

    tied = secret.part_of if secret is not None else []
    return DialogField(
        "part_of",
        PART_OF,
        "picker",
        [t for t in tied if t in readable],
        display=lambda chosen: "; ".join(name(c) for c in chosen or []) or "(none)",
        items=ListEditor(name, choose, PART_OF),
        hint="The stories this secret is a line of: each story's page "
        "gathers its tied lines.",
    )


def _kept_ties(saga: Saga, secret: Secret) -> list[str]:
    """The Secret's ties to stories the form never offered: those whoever
    is looking may not read, which an edit keeps as they are."""
    readable = _stories(saga)
    return [
        t for t in secret.part_of if t not in readable and saga.neighbour(t) is not None
    ]


def _ties(saga: Saga, secret: Secret | None, values: dict[str, Any]) -> list[str]:
    chosen = [str(c) for c in values.get("part_of") or []]
    kept = _kept_ties(saga, secret) if secret is not None else []
    return list(dict.fromkeys([*chosen, *kept]))


def secret_fields(saga: Saga, secret: Secret | None) -> list[DialogField]:
    return [
        DialogField(
            "title",
            "Title",
            "text",
            secret.title if secret is not None else "",
            hint="A few words: what the list shows.",
        ),
        DialogField(
            "text",
            "Secret",
            "area",
            secret.text if secret is not None else "",
            required=True,
            hint="Only the storyguide reads this until it is revealed. "
            + EMPHASIS_HINT,
        ),
        _part_of_field(saga, secret),
    ]


def secret_form(saga: Saga, record: Any, secret: Secret | None) -> Form:
    def apply(values: dict[str, Any]) -> None:
        ties = _ties(saga, secret, values)
        if secret is None:
            record.secrets.append(Secret(values["title"], values["text"], part_of=ties))
        else:
            secret.title, secret.text = values["title"], values["text"]
            secret.part_of = ties

    return Form(
        add_title("Secret")
        if secret is None
        else f"Edit Secret of {escape(record.name)}",
        lambda: secret_fields(saga, secret),
        apply,
        help_id=SECRETS_SECTION,
    )


def secrets_ops(saga: Saga, record: Any) -> dict[str, SectionOps]:
    """The Secrets list's Add, Edit and Delete, by its section id."""
    return {
        SECRETS_SECTION: SectionOps(
            add=lambda: secret_form(saga, record, None),
            edit=lambda row: secret_form(saga, record, record.secrets[row]),
            remove=lambda row: _remove(saga, record, row),
            rows=lambda: [title_of(s) for s in record.secrets],
        )
    }


def _remove(saga: Saga, record: Any, row: int) -> Confirm:
    """Delete the secret at `row`; a stage that gives it away forgets it."""
    secret = record.secrets[row]

    def apply() -> None:
        del record.secrets[row]
        record_links.forget(saga, record_links.SECRETS, secret)

    return Confirm(f"Delete {escape(title_of(secret))}?", apply)


# -- what a sheet shows --


def secret_rows(record: Any) -> list[tuple[int | None, str]]:
    """The storyguide's list: each secret's title and whether it is
    revealed, in words."""
    return [
        (
            i,
            f"{escape(fit(title_of(s), _TITLE_WIDTH)):<{_TITLE_WIDTH}}  {state_text(s)}",
        )
        for i, s in enumerate(record.secrets)
    ]


def secret_text(secret: Secret) -> str:
    """One secret in full (markup)."""
    head = f"[b]{escape(title_of(secret))}[/]  [$label]{state_text(secret)}[/]"
    words = secret.text.strip()
    return f"{head}\n{markdown_text(words)}" if words else head


def secrets_text(record: Any) -> str:
    """Every secret in full (markup); "" for none, which the Secrets list's
    own empty sentence says (actions.EMPTY_WORDS)."""
    return "\n\n".join(secret_text(s) for s in record.secrets)


def known_text(record: Any) -> str:
    """The revealed secrets in full (markup), for the Known section."""
    shown = revealed(record)
    if not shown:
        return f"[$label]{NONE_KNOWN}[/]"
    return "\n\n".join(
        f"[b]{escape(title_of(s))}[/]  [$label]{state_text(s)}[/]\n"
        + markdown_text(s.text.strip())
        for s in shown
    )


# -- Split --


def parts(secret: Secret) -> list[str]:
    """The secret's paragraphs."""
    return [p.strip() for p in _PARAGRAPH.split(secret.text) if p.strip()]


def splits(record: Any, row: int | None) -> bool:
    """Whether Split applies to the secret at `row`: it has paragraphs."""
    return (
        row is not None
        and 0 <= row < len(record.secrets)
        and (len(parts(record.secrets[row])) > 1)
    )


def split(record: Any, row: int) -> Confirm | Refuse:
    """Split by Paragraph: the secret at `row` becomes one secret for each
    of its paragraphs, each revealed as it was; the parts are shown first."""
    if not splits(record, row):
        return Refuse(
            SPLIT_TITLE, "That secret is one paragraph: there is nothing to split."
        )
    secret = record.secrets[row]
    found = parts(secret)

    def apply() -> list[str]:
        made = [
            Secret(
                secret.title if i == 0 else "",
                words,
                secret.revealed_year,
                secret.revealed_season,
                part_of=list(secret.part_of),
            )
            for i, words in enumerate(found)
        ]
        # The first part is still the secret a stage may give away.
        made[0].id = secret.id
        record.secrets[row : row + 1] = made
        return notes(f"Split into {len(made)} secrets: give each a title with Edit.")

    preview = "\n".join(
        f"{i}. {escape(fit(' '.join(words.split()), 60))}"
        for i, words in enumerate(found, start=1)
    )
    return Confirm(
        f"Split {escape(title_of(secret))} into {len(found)} secrets, one for "
        f"each paragraph?\n\n{preview}",
        apply,
        yes_label="Split",
        title=SPLIT_TITLE,
    )
