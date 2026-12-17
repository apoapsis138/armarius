"""Dialog words agree: a section's Add opens a form titled "Add a/an
<kind>" whose main button says Add, its Edit a form whose button says
Save, and a refused Add is titled "Can't add a/an <kind>". Checked through
the core's table of sections (section_verbs.ops_of), with no screen. A
field's label names it; what leaving it blank means is its placeholder
or hint."""

from __future__ import annotations

import ast
from pathlib import Path

from support import everything_saga

from ars_magica_manager import actions, section_verbs
from ars_magica_manager.commands import (
    Act,
    Choose,
    Confirm,
    Form,
    PickerKind,
    Read,
    Refuse,
)
from ars_magica_manager.markup import a_or_an, add_title, cant_add_title

#: Sections whose Add is an action, not a new row of a kind: their forms
#: keep their own titles and verbs.
ACTION_ADDS: dict[str, str] = {
    "section-char-season": "plans the season",
    "section-char-ahead": "plans a season ahead",
    "section-char-petitions": "petitions the Church",
    "section-trib-library-credit": "contributes to the Great Library",
    "section-trib-library-searches": "rolls a search of the Great Library",
    "section-nb-marriages": "arranges a marriage",
    "section-cov-aegis-invited": "gives a token of the Aegis",
    # These create a whole record, as the New menu does, with its words.
    "section-bestiary": "New Creature",
    "section-region-lords": "New Neighbour",
    "section-region-church": "New Neighbour",
    "section-region-universities": "New Neighbour",
    "section-region-factions": "New Neighbour",
    "section-stories": "New Story",
    "section-region-places": "New Neighbour",
    "section-region-customs": "New Neighbour",
}

#: Sections whose Edit is an action of its own (holding the Tribunal).
ACTION_EDITS = frozenset({"section-meeting-business", "section-meeting-vote"})

#: A form that leads to another (a Feature's second step) says Next.
_STEP = "Next"


def _records(saga):
    return [
        *saga.characters,
        *saga.familiars,
        *saga.laboratories,
        *saga.covenants,
        *saga.tribunals,
        *saga.neighbours,
        *saga.creatures,
        *saga.sessions,
        saga,
    ]


def _walk():
    """Each (record, section, ops) the table hands out, once per section."""
    saga = everything_saga()
    seen: set[tuple[str, str]] = set()
    for record in _records(saga):
        for section, ops in section_verbs.ops_of(saga, record).items():
            if (type(record).__name__, section) in seen:
                continue
            seen.add((type(record).__name__, section))
            yield record, section, ops


def _first_form(step):
    """The form `step` opens: itself, or the one its first choice leads to."""
    if isinstance(step, Choose):
        choices = step.choices()
        if not choices:
            return None
        step = step.apply(choices[0].value)
    return step if isinstance(step, Form) else None


def test_the_article_follows_the_sound_not_the_letter():
    assert a_or_an("Infernal") == "an Infernal"
    assert a_or_an("Magic") == "a Magic"
    assert a_or_an("Unicorn") == "a Unicorn"
    assert a_or_an("University") == "a University"
    assert a_or_an("Usurer") == "a Usurer"
    assert a_or_an("One-Eyed Giant") == "a One-Eyed Giant"
    assert a_or_an("Hour") == "an Hour"
    assert a_or_an("Honourable Lord") == "an Honourable Lord"
    assert a_or_an("Horse") == "a Horse"
    assert a_or_an("Umbrella") == "an Umbrella"


def test_titles_name_the_kind_with_its_article():
    assert add_title("Armor") == "Add an Armor"
    assert add_title("Clause") == "Add a Clause"
    assert add_title("Effect or Item") == "Add an Effect or Item"
    # A kind with no plural is added without an article.
    assert add_title("Raw Vis") == "Add Raw Vis"
    assert add_title("Livestock") == "Add Livestock"
    assert cant_add_title("Work") == "Can't add a Work"
    assert cant_add_title("Raw Vis") == "Can't add Raw Vis"
    # A kind named in the plural takes no article either.
    assert add_title("Magus's Tokens") == "Add Magus's Tokens"


def test_every_add_names_its_kind_and_says_add():
    wrong = []
    for _record, section, ops in _walk():
        if ops.add is None:
            continue
        if section in ACTION_ADDS:
            if section in actions.SECTION_WORDS:
                wrong.append(f"{section}: an action, yet has a kind")
            continue
        words = actions.SECTION_WORDS.get(section)
        if words is None:
            wrong.append(f"{section}: no kind in actions.SECTION_WORDS")
            continue
        step = ops.add()
        if isinstance(step, Refuse):
            if step.title != cant_add_title(words.kind):
                wrong.append(f"{section}: refused as {step.title!r}")
            continue
        if isinstance(step, Form) and step.title != add_title(words.kind):
            wrong.append(f"{section}: titled {step.title!r}")
        form = _first_form(step)
        if form is not None and form.save_label not in ("Add", _STEP):
            wrong.append(f"{section}: button {form.save_label!r}")
    assert not wrong, "\n".join(wrong)


def test_every_edit_says_save():
    wrong = []
    for _record, section, ops in _walk():
        if ops.edit is None or not ops.rows() or section in ACTION_EDITS:
            continue
        form = _first_form(ops.edit(0))
        if form is not None and form.save_label not in ("Save", _STEP):
            wrong.append(f"{section}: button {form.save_label!r}")
    assert not wrong, "\n".join(wrong)


def _form(label: str, then=None) -> Form:
    return Form("A form", list, lambda _values: then, save_label=label)


def test_the_word_reaches_every_form_the_add_leads_to():
    last = _form("Save")
    first = _form(_STEP, Confirm("Add the Virtue too?", lambda: last))
    worded = section_verbs.worded(first, "Add")
    assert worded.save_label == _STEP
    question = worded.apply({})
    assert isinstance(question, Confirm)
    assert question.apply().save_label == "Add"
    chooser = Choose(
        "Which?", list, lambda _value: _form("Confirm"), kind=PickerKind.RECORD
    )
    assert section_verbs.worded(chooser, "Add").apply(None).save_label == "Add"


def test_a_form_reached_through_a_step_done_at_once_takes_the_verb():
    done_first = Act(lambda: _form("Save"))
    assert section_verbs.worded(done_first, "Add").apply().save_label == "Add"


def test_a_form_reached_through_a_page_read_takes_the_verb():
    read = Read("A letter", "words", lambda _values: _form("Save"))
    assert section_verbs.worded(read, "Add").apply({}).save_label == "Add"


def test_an_action_keeps_its_own_verb():
    assert section_verbs.worded(_form("Roll"), "Add").save_label == "Roll"


def _field_labels():
    """Each DialogField's label written as a literal in the package: (file,
    line, label)."""
    package = Path(actions.__file__).parent
    for path in package.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not (
                isinstance(node, ast.Call)
                and getattr(node.func, "id", getattr(node.func, "attr", ""))
                == "DialogField"
            ):
                continue
            label = node.args[1] if len(node.args) > 1 else None
            for keyword in node.keywords:
                if keyword.arg == "label":
                    label = keyword.value
            if isinstance(label, ast.Constant) and isinstance(label.value, str):
                yield path.name, node.lineno, label.value


def test_no_label_says_what_blank_means():
    """What a blank field means is its placeholder or hint, not its label."""
    wordy = [
        f"{name}:{line} {label!r}"
        for name, line, label in _field_labels()
        if "(blank" in label.lower()
    ]
    assert not wordy, "\n".join(wordy)


def test_an_add_opened_from_more_says_add_too():
    """More's Adds reach the same forms without the table's wording."""
    from ars_magica_manager import (
        hermetic_projects,
        menagerie,
        mobile_covenants,
        staged_projects,
    )
    from ars_magica_manager.models import HermeticProject

    saga = everything_saga()
    covenant = saga.covenants[0]
    project = HermeticProject()
    forms = [
        mobile_covenants.add_stop(saga, covenant),
        menagerie.beast_form(saga, project, None),
        staged_projects.stage_form(project, None),
        staged_projects.work_form(saga, covenant, project, None),
        hermetic_projects.work_form(saga, covenant, project, None),
        hermetic_projects.device_form(project, None),
    ]
    wrong = [f"{f.title}: {f.save_label}" for f in forms if f.save_label != "Add"]
    assert not wrong, wrong
    edits = [
        menagerie.beast_form(saga, project, menagerie.Beast()),
        staged_projects.stage_form(project, staged_projects.ProjectStage()),
    ]
    assert all(f.save_label == "Save" for f in edits)


def test_an_attack_names_its_name_and_its_total_apart():
    """With "(blank …)" gone, the attack's name and its Attack total
    can't share a label."""
    from ars_magica_manager.forms.creature import attack_fields

    labels = [f.label for f in attack_fields(None)]
    assert len(labels) == len(set(labels)), labels


def test_the_table_of_kinds_names_only_sections_with_an_add():
    offered = {section for _r, section, ops in _walk() if ops.add is not None}
    stale = sorted(set(actions.SECTION_WORDS) - offered)
    assert not stale, stale
