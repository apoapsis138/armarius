"""One Characteristic of a character, familiar or creature set to a new
score, as its card's in-place edit does: saved through the record's own
Characteristics form, so whatever that form does on saving happens here
too."""

from __future__ import annotations

from ..commands import Act, Command, Confirm, Form
from ..models import Character, Creature, Familiar, Saga
from ..rules import bjornaer as bj
from ..rules.characteristics import shown_name, signed
from . import character as character_forms
from . import creature as creature_forms
from . import familiar as familiar_forms


def characteristics_form(saga: Saga, record: Character | Familiar | Creature) -> Form:
    """The record's all-in-one Characteristics form."""
    if isinstance(record, Character):
        return character_forms.characteristics_form(saga, record)
    if isinstance(record, Familiar):
        return familiar_forms.edits(record)["Characteristics"]
    return creature_forms.characteristics_form(record)


def set_characteristic(
    saga: Saga, record: Character | Familiar | Creature, name: str, score: int
) -> Command | None:
    """Set one Characteristic (`name`, a field of Characteristics) of a
    character, familiar or creature to `score`: the record's
    Characteristics form saved with its fields as they are and `name` at
    `score`. None for an unchanged score. Characteristics are fixed for
    most characters, changed only by a storyguide's ruling on drastic
    events or by powerful magic (Ars Magica Definitive Edition p. 27), so
    an In Play character's change, and a familiar's always, asks first;
    an In Creation character's and a creature's (a storyguide's stat
    block) doesn't. Any whole number is taken: beasts go well below -3
    (DE p. 436)."""
    before = getattr(record.characteristics, name)
    bonus = bj.epitome_bonus(record, name) if isinstance(record, Character) else 0
    saved_score = score - bonus
    if saved_score == before:
        return None
    form = characteristics_form(saga, record)

    def apply() -> None:
        values = {field.key: field.value for field in form.fields()}
        form.apply(values | {name: saved_score})

    act = Act(apply)
    if isinstance(record, Creature) or (
        isinstance(record, Character) and record.in_creation
    ):
        return act
    cunning = isinstance(record, Character) and bool(record.animal)
    caption = shown_name(name, cunning).title()
    return Confirm(
        f"Change {caption} from {signed(before + bonus)} to {signed(score)}?",
        lambda: act,
        yes_label="Change",
        title=f"Change {caption}",
    )
