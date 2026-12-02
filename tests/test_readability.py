"""The sheets' text: a ladder of emphasis, scores in columns, and glyphs
for problems and to-dos."""


# -- A ladder of emphasis -------------------------------------


def test_aligned_labels_recede_and_values_stay_plain():
    from ars_magica_manager.markup import aligned

    text = aligned([("Age", "25"), ("Covenant", "Dammerstein")])
    assert text.splitlines() == [
        "[$label]Age:     [/] 25",
        "[$label]Covenant:[/] Dammerstein",
    ]


def test_inherited_values_are_italic_and_quiet():
    from ars_magica_manager.markup import inherited

    assert inherited("1220") == "[i $label]1220[/]"


# -- Scores in columns ------------------------------------------


def test_ability_scores_and_xp_line_up_in_columns():
    from support import strip_markup

    from ars_magica_manager import sheet_text
    from ars_magica_manager.models import Ability, VirtueFlawInstance
    from ars_magica_manager.rules.xp import ability_xp

    abilities = [
        Ability(name="Brawl", category="Martial", xp=50),
        Ability(name="Charm", category="General", xp=ability_xp(2)),
        Ability(
            name="Magic Theory",
            category="Arcane",
            xp=ability_xp(10),
            specialty="Experimentation",
        ),
        Ability(name="[Odd] Lore", category="General", xp=5),
    ]
    puissant = [
        VirtueFlawInstance(vf_id="vf_puissant_ability", params={"ability": "Brawl"})
    ]
    rows = sheet_text.ability_rows(abilities, puissant)
    plain = [strip_markup(label).replace(r"\[", "[") for _, label in rows]
    header = plain[0]
    scored = [line for (index, _), line in zip(rows, plain) if index is not None]
    # each score's last digit under the end of "Score"; each xp ends under
    # "XP" -- shown, a row has a 2-column marker ("○ ") a header doesn't
    score_end = header.index("Score") + len("Score") - 2
    xp_end = header.index("XP") + len("XP") - 2
    for line in scored:
        assert line[score_end - 1].isdigit() and line[score_end] in " ", line
        assert len(line.rstrip()) == xp_end, line
    assert "4 (6)" in next(line for line in scored if line.startswith("Brawl"))
    # only the first header names the columns
    headers = [line for (index, _), line in zip(rows, plain) if index is None]
    assert all("Score" not in line for line in headers[1:])


# -- Glyphs for problems and to-dos -----------------------------


def test_problems_and_todos_lead_with_their_glyph_and_colour():
    from ars_magica_manager.markup import problem, todo

    assert problem("Over capacity by 1.") == "[$text-error]✘ Over capacity by 1.[/]"
    assert todo("1 point to allocate") == "[$text-warning]☞ 1 point to allocate[/]"
