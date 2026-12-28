"""tools/check_pr_body.py: a pull request's description follows the template
and reads as a description of the change, not a report from whoever made it."""

from __future__ import annotations

import importlib.util
import os
import re
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


check = _load("check_pr_body", ROOT / "tools" / "check_pr_body.py")

GOOD = """## Summary

The Hubris Trait gains experience by itself when a magus's pride wins a roll.

```mermaid
flowchart LR
  roll --> hubris --> experience
```

## Evidence

- **Before:** the Trait never moved.
  **After:** a won Hubris roll adds one point.
- A test rolls Hubris and sees the point.

## Merge Danger

**Door:** two-way

The rule is one function, easily reverted.

**Blast Radius:** sheet

The character sheet's Personality section.

## Armarius

### Story

STORY-2492

### Pattern

None: a plain function.

### Rules

ArM5 p. 19 (Hubris); errata p. 2.

### Help

`help/character.md`, the Personality section.

### Changelog

`changelog.d/hubris-sympathy-experience.pagina.md`

### Checks

`tools/story_check.py --full`: 9,812 passed.
"""


def _with(extra: str) -> str:
    return GOOD.replace("## Evidence\n", f"## Evidence\n\n{extra}\n", 1)


def test_a_good_body_passes():
    assert check.problems(GOOD) == []


def test_the_template_itself_has_every_heading():
    template = (ROOT / ".github" / "pull_request_template.md").read_text(
        encoding="utf-8"
    )
    missing = [p for p in check.problems(template) if "missing heading" in p]
    assert missing == []


@pytest.mark.parametrize("heading", check.REQUIRED_HEADINGS)
def test_each_missing_heading_is_named(heading: str):
    body = "\n".join(
        line for line in GOOD.splitlines() if line.lstrip("#").strip() != heading
    )
    assert any(f"missing heading: {heading}" in p for p in check.problems(body))


def test_an_empty_section_is_named_but_none_is_fine():
    empty = GOOD.replace("None: a plain function.", "")
    assert any("empty section: Pattern" in p for p in check.problems(empty))
    for word in ("None", "n/a", "N/A"):
        assert check.problems(GOOD.replace("None: a plain function.", word)) == []


def test_a_pull_request_may_list_several_stories():
    body = GOOD.replace(
        "STORY-2492\n",
        "Spec: Hubris and Sympathy experience.\n\n- STORY-2491 A Trait gains"
        " experience\n- STORY-2492 Hubris and Sympathy gain it by themselves\n",
        1,
    )
    assert "- STORY-2491" in body
    assert check.problems(body) == []


def test_a_section_may_hold_its_text_under_a_subheading():
    body = GOOD.replace("## Evidence\n", "## Evidence\n\n#### Before and after\n", 1)
    body = body.replace("## Summary\n", "## Summary\n\n#### Diagram\n", 1)
    assert check.problems(body) == []


@pytest.mark.parametrize(
    "sentence",
    [
        "I fixed the roll.",
        "I'm sure it works.",
        "I've added a test.",
        "I'd merge it first.",
        "I'll follow up.",
        "Tell me if it breaks.",
        "My test covers it.",
    ],
)
def test_first_person_narration_fails(sentence: str):
    found = check.problems(_with(sentence))
    assert found and all("first person" in p for p in found)


@pytest.mark.parametrize(
    "text",
    [
        "`I` is the index.",
        "```\nI ran it\n```",
        "> I am the storyguide's note, quoted.",
        'The button says "Tell me more".',
        "Item, image, mythic: no whole-word hits.",
        "Disk I/O stays the same.",
    ],
)
def test_first_person_inside_code_or_quotes_passes(text: str):
    assert check.problems(_with(text)) == []


@pytest.mark.parametrize(
    "text",
    [
        "Mentem (Me) and Herbam (He) guidelines, ArM5 p. 150.",
        "A Me 10 or He 15 effect.",
    ],
)
def test_art_abbreviations_pass(text: str):
    assert check.problems(_with(text)) == []


def test_a_closing_fence_takes_no_info_string():
    assert check.problems(_with("```\nshown:\n```python\nI ran it\n```")) == []


#: Stand-ins for the private BLOCKED_TERMS list.
TERMS = ("Quillpen", "scribe bot", "inkwell.example/code")


@pytest.mark.parametrize(
    "sentence",
    [
        "Quillpen wrote this.",
        "The Scribe Bot checked the diff.",
        "See inkwell.example/code for the run.",
    ],
)
def test_blocked_terms_fail_without_being_printed(sentence: str):
    found = check.problems(_with(sentence), blocked_terms=TERMS)
    assert found and all("blocked term #" in p for p in found)
    assert not any(term.lower() in p.lower() for p in found for term in TERMS)


@pytest.mark.parametrize(
    "text",
    [
        "The `quillpen` field.",
        "```\nQuillpen log\n```",
        "Quillpens and scribes are other words.",
    ],
)
def test_blocked_terms_in_code_or_inside_other_words_pass(text: str):
    assert check.problems(_with(text), blocked_terms=TERMS) == []


def test_a_heading_of_its_own_is_checked_too():
    found = check.problems(
        _with("### What I changed with Quillpen"), blocked_terms=TERMS
    )
    assert any("first person" in p for p in found)
    assert any("blocked term" in p for p in found)


@pytest.mark.parametrize(
    "line",
    [
        "Co-Authored-By: Someone <x@example.com>",
        "🤖 Generated with [Quillpen](https://inkwell.example)",
        "Generated with a tool",
    ],
)
def test_attribution_lines_fail_even_in_code(line: str):
    found = check.problems(_with(f"```\n{line}\n```"))
    assert any("attribution" in p for p in found)


def test_prose_that_says_generated_with_passes():
    assert (
        check.problems(_with("The table is generated with the Tribunal's dice.")) == []
    )


@pytest.mark.parametrize("sentence", ["The magus loses his Gift.", "She rolls."])
def test_gendered_pronouns_fail(sentence: str):
    found = check.problems(_with(sentence))
    assert found and all("pronoun" in p for p in found)


def test_pronouns_in_quoted_book_text_and_code_pass():
    assert check.problems(_with('> "He who holds the vis" (ArM5 p. 1)')) == []
    assert check.problems(_with('The book says "her familiar" here.')) == []
    assert check.problems(_with("`CrHe` and `his_gift` stay.")) == []


def test_the_pronoun_list_is_the_screen_texts_list():
    screen = _load("test_neutral_pronouns", ROOT / "tests" / "test_neutral_pronouns.py")
    assert check.PRONOUN.pattern == screen.PRONOUN.pattern
    assert check.PRONOUN.flags == screen.PRONOUN.flags


def test_a_blocked_name_fails_anywhere_without_printing_it():
    found = check.problems(
        _with("```\nThanks, Zephyrine.\n```"), ("Quill", " zephyrine ")
    )
    assert len(found) == 1
    assert "blocked name" in found[0]
    assert "zephyrine" not in found[0].lower()


def test_a_blocked_name_is_a_whole_word():
    assert check.problems(_with("Quillon guards."), ("Quill",)) == []
    assert check.problems(_with("`for_quill_only`"), ("Quill",)) != []


def test_problems_name_their_line():
    found = check.problems(_with("I fixed it."))
    line = GOOD.splitlines().index("## Evidence") + 3
    assert found == [
        f"line {line}: first person: 'I' (describe the change, not who made it)"
    ]


PAIR = "- **Before:** the Trait never moved.\n  **After:** a won Hubris roll adds one point.\n"


@pytest.mark.parametrize(
    ("evidence", "problem"),
    [
        ("Before: it never moved. After: it does.", "Evidence: no **Before:** line"),
        ("- **Before:** it never moved.", "Evidence: **After:** must follow"),
        (
            "- **Before:** it never moved.\n- **After:** it does.",
            "Evidence: **After:** must follow",
        ),
        (
            "- **Before:** it never moved.\n\n  **After:** it does.",
            "Evidence: **After:** must follow",
        ),
        (
            "| Before | After |\n| --- | --- |\n| old | new |",
            "Evidence: no **Before:** line",
        ),
        (
            "| **Before:** | **After:** |\n| --- | --- |\n| old | new |",
            "Evidence: **Before:** starts a bullet",
        ),
        (
            "**Before:** it never moved.\n**After:** it does.",
            "Evidence: **Before:** starts a bullet",
        ),
        (
            "```\n- **Before:** it never moved.\n  **After:** it does.\n```",
            "Evidence: no **Before:** line",
        ),
    ],
)
def test_evidence_needs_a_paired_before_and_after(evidence: str, problem: str):
    body = GOOD.replace(PAIR, evidence + "\n", 1)
    assert any(problem in p for p in check.problems(body))


def test_after_may_sit_on_the_before_line_or_the_next():
    one_line = "- **Before:** it never moved. **After:** it does.\n"
    assert check.problems(GOOD.replace(PAIR, one_line, 1)) == []


DOOR = "**Door:** two-way\n"
RADIUS = "**Blast Radius:** sheet\n"


@pytest.mark.parametrize(
    ("old", "new", "problem"),
    [
        (DOOR, "Two-way door.\n", "Merge Danger: no **Door:** line"),
        (DOOR, "**Door** Two-way.\n", "Merge Danger: no **Door:** line"),
        (DOOR, "**Door:** two-way, easily\n", "**Door:** is one-way or two-way"),
        (DOOR, "**Door:** <one-way or two-way>\n", "**Door:** is one-way or two-way"),
        (RADIUS, "Blast radius: the sheet.\n", "Merge Danger: no **Blast Radius:**"),
        (RADIUS, "**Blast Radius:** the sheet\n", "**Blast Radius:** is one word"),
    ],
)
def test_merge_danger_needs_a_door_and_a_one_word_blast_radius(
    old: str, new: str, problem: str
):
    assert any(problem in p for p in check.problems(GOOD.replace(old, new, 1)))


@pytest.mark.parametrize("verdict", ["One-way", "two-way", "two-way."])
def test_the_door_verdict_ignores_case_and_a_full_stop(verdict: str):
    door_line = f"**Door:** {verdict}\n"
    assert check.problems(GOOD.replace(DOOR, door_line, 1)) == []


DOOR_DETAIL = "The rule is one function, easily reverted.\n\n"
RADIUS_DETAIL = "\n\nThe character sheet's Personality section.\n"


@pytest.mark.parametrize(
    ("body", "problem"),
    [
        (
            GOOD.replace(DOOR_DETAIL, "", 1).replace(DOOR + "\n", DOOR, 1),
            "own paragraph",
        ),
        (GOOD.replace(DOOR_DETAIL, "", 1), "a paragraph of detail after **Door:**"),
        (GOOD.replace(RADIUS_DETAIL, "\n", 1), "a paragraph of detail after **Blast"),
        (
            GOOD.replace(DOOR, "@@", 1).replace(RADIUS, DOOR, 1).replace("@@", RADIUS),
            "**Door:** comes before **Blast Radius:**",
        ),
        (GOOD.replace(DOOR, DOOR + "\n" + DOOR, 1), "one **Door:** line"),
    ],
    ids=["run-on", "no door detail", "no radius detail", "order", "two doors"],
)
def test_merge_danger_is_door_detail_radius_detail(body: str, problem: str):
    assert any(problem in p for p in check.problems(body))


def test_a_door_inside_code_is_not_the_door():
    fenced = "```\n**Door:** maybe\n```\n\n" + DOOR
    assert check.problems(GOOD.replace(DOOR, fenced, 1)) == []


@pytest.mark.parametrize(
    "word", ["None", "n/a", "None.", "n/a (docs only)", "None: nothing is saved."]
)
def test_evidence_and_merge_danger_may_say_none(word: str):
    body = GOOD.replace(PAIR + "- A test rolls Hubris and sees the point.\n", word, 1)
    start = body.index("## Merge Danger\n") + len("## Merge Danger\n")
    end = body.index("## Armarius")
    body = body[:start] + f"\n{word}\n\n" + body[end:]
    assert check.problems(body) == []


def test_an_empty_evidence_section_is_named_once():
    body = GOOD.replace(PAIR + "- A test rolls Hubris and sees the point.\n", "", 1)
    assert [p for p in check.problems(body) if "Evidence" in p] == [
        "empty section: Evidence (write None or n/a if it doesn't apply)"
    ]


@pytest.mark.parametrize(
    "line",
    ["The <one word> detail.", "**After:** <what it does now, and how that was seen>"],
)
def test_a_placeholder_left_in_fails(line: str):
    assert any("placeholder" in p for p in check.problems(_with(line)))


@pytest.mark.parametrize(
    "text",
    [
        "`<one word>` in code.",
        "Press <Enter>.",
        "x < y and y > z.",
        "<details open>",
        "A dict<str, int> here.",
        "Raised on <function foo at 0x7f>.",
        "<https://example.com/a b>",
    ],
)
def test_angle_brackets_that_are_not_placeholders_pass(text: str):
    assert check.problems(_with(text)) == []


def test_placeholders_are_the_templates_own():
    assert "<one word>" in check.PLACEHOLDERS
    assert "<one-way or two-way>" in check.PLACEHOLDERS
    assert all(p.startswith("<") and p.endswith(">") for p in check.PLACEHOLDERS)


def test_the_template_filled_in_passes():
    template = (ROOT / ".github" / "pull_request_template.md").read_text(
        encoding="utf-8"
    )
    unfilled = check.problems(template)
    assert any("placeholder" in p for p in unfilled)
    filled = template.replace("<one-way or two-way>", "two-way").replace(
        "<one word>", "sheet"
    )
    filled = re.sub(r"<[a-z][^<>\n]*>", "Filled in.", filled)
    filled = re.sub(
        r"(### \w+\n\n<!--.*?-->\n)", r"\1\nNone\n", filled, flags=re.DOTALL
    )
    filled = re.sub(
        r"(## Summary\n\n<!--.*?-->\n)", r"\1\nA change.\n", filled, flags=re.DOTALL
    )
    assert check.problems(filled) == []


def _run(
    body: str = "",
    env_names: str = "",
    path: Path | None = None,
    env_terms: str = "",
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(ROOT / "tools" / "check_pr_body.py")]
        + ([str(path)] if path else []),
        input=body,
        capture_output=True,
        text=True,
        encoding="utf-8",
        env={**os.environ, "BLOCKED_NAMES": env_names, "BLOCKED_TERMS": env_terms},
        check=False,
    )


def test_the_script_reads_stdin_and_the_env():
    assert _run(GOOD).returncode == 0
    bad = _run(_with("Thanks, Zephyrine."), "Quill\r\nZephyrine\nOrrin,Vex")
    assert bad.returncode == 1
    assert "blocked name #2 from BLOCKED_NAMES" in bad.stdout
    assert "Zephyrine" not in bad.stdout + bad.stderr
    assert "blocked name #4" in _run(_with("Vex."), "Quill\nZed\nOrrin,Vex").stdout


def test_the_script_reads_blocked_terms_from_the_env():
    bad = _run(_with("Quillpen wrote it."), env_terms="scribe bot\nink,Quillpen")
    assert bad.returncode == 1
    assert "blocked term #3 from BLOCKED_TERMS" in bad.stdout
    assert "Quillpen" not in bad.stdout + bad.stderr


def test_the_script_reads_a_file(tmp_path: Path):
    path = tmp_path / "body.md"
    path.write_text(_with("I fixed it."), encoding="utf-8")
    result = _run(path=path)
    assert result.returncode == 1
    assert "first person" in result.stdout


BODY_WITH_DIFF_DIAGRAM_AND_INLINE_FIXES = """## Summary

Gather the Essence of the Beast now shows its level, Rego Vim 15, in the spell picker, and the book packs that list it rebuild with level 15. Every other catalog spell without a level has no base level either (the Vim wards and guidelines whose level the caster sets), so none needed a fix.

```diff
 spell_gather_the_essence_of_the_beast
   technique: Rego, form: Vim, base_level: 10
-  level: null
+  level: 15      # Base 10, +1 Touch
```

## Evidence

- **Before:** `test_a_spell_with_a_fixed_base_has_its_level` fails: `['spell_gather_the_essence_of_the_beast']`.
  **After:** the same test passes, and `test_every_shipped_pack_is_what_its_module_builds` passes on the rebuilt packs.

## Merge Danger

**Door:** two-way

The change is a catalog value and regenerated packs, so reverting the commit restores both.

**Blast Radius:** Catalog

A saved spell reads its level from the catalog, so characters that list this spell now show 15 instead of a blank. Eleven pack files are re-serialised by the pack build, so their diffs are large but hold the same content plus this level.

## Armarius

### Story

STORY-3482. Fixes #641.

### Pattern

None: a data fix and a plain data check.

### Rules

- Gather the Essence of the Beast, ReVi 15 (Base 10, +1 Touch): Definitive Edition p. 372.

### Help

None.

### Changelog

`changelog.d/gather-essence-beast-level.fundamenta.md`

### Checks

`story_check --full`: 16229 passed, 13 skipped.
"""


def test_a_diff_diagram_and_inline_fixes_fail():
    found = check.problems(BODY_WITH_DIFF_DIAGRAM_AND_INLINE_FIXES)
    assert any("Summary" in p and "diff" in p for p in found)
    assert any("Story" in p and "own line" in p for p in found)


SUMMARY_PROSE = (
    "The Hubris Trait gains experience by itself when a magus's pride wins a roll."
)
MERMAID = "```mermaid\nflowchart LR\n  roll --> hubris --> experience\n```"


def test_a_summary_opens_with_prose():
    body = GOOD.replace(
        f"{SUMMARY_PROSE}\n\n{MERMAID}", f"{MERMAID}\n\n{SUMMARY_PROSE}"
    )
    assert any("Summary: open with" in p for p in check.problems(body))


@pytest.mark.parametrize(
    "diagram",
    [
        "| | Before | After |\n| --- | --- | --- |\n| Level | none | 15 |",
        MERMAID,
        "None.",
    ],
)
def test_a_summary_diagram_is_a_table_or_mermaid(diagram: str):
    assert check.problems(GOOD.replace(MERMAID, diagram)) == []


@pytest.mark.parametrize("fence", ["diff", "text", ""])
def test_a_summary_diagram_is_not_another_code_block(fence: str):
    body = GOOD.replace(MERMAID, f"```{fence}\n roll\n+ hubris\n```")
    assert any("Summary: the diagram" in p for p in check.problems(body))


RULES = "ArM5 p. 19 (Hubris); errata p. 2."


@pytest.mark.parametrize(
    "rules",
    [
        "- Hubris gains experience: ArM5 p. 19; errata p. 2.\n- Sympathy: ArM5 pp. 18-19.",
        "None: tooling.",
        "- A spell's level: Definitive Edition p. 372.\n\nAlso checked: pp. 319-372.",
    ],
)
def test_each_rule_line_with_a_page_passes(rules: str):
    assert check.problems(GOOD.replace(RULES, rules)) == []


@pytest.mark.parametrize(
    "rules",
    [
        "- Hubris gains experience: ArM5 p. 19.\n- Sympathy works the same way.",
        "Hubris and Sympathy, from the core book.",
    ],
)
def test_a_rule_line_without_a_page_is_named(rules: str):
    assert any(
        "Rules:" in p and "page" in p
        for p in check.problems(GOOD.replace(RULES, rules))
    )


@pytest.mark.parametrize(
    "story",
    [
        "STORY-2492\n\nFixes #684\n\nPart of #641",
        "STORY-2492\nFixes #684",
        "- STORY-2491\n- STORY-2492\n\nPart of #641",
    ],
)
def test_issue_lines_on_their_own_pass(story: str):
    assert check.problems(GOOD.replace("STORY-2492\n", story + "\n", 1)) == []


@pytest.mark.parametrize(
    "story",
    [
        "STORY-2492. Fixes #641.",
        "STORY-2492, part of #641",
        "Fixes #684 and part of #641",
    ],
)
def test_an_issue_sharing_a_line_is_named(story: str):
    found = check.problems(GOOD.replace("STORY-2492\n", story + "\n", 1))
    assert any("Story:" in p and "own line" in p for p in found)


@pytest.mark.parametrize(
    "detail", ["None.", "n/a", "TBD", "...", "<the saves it touches>", "-"]
)
@pytest.mark.parametrize(
    "paragraph",
    [
        "The rule is one function, easily reverted.",
        "The character sheet's Personality section.",
    ],
)
def test_merge_danger_detail_says_something(paragraph: str, detail: str):
    found = check.problems(GOOD.replace(paragraph, detail))
    assert any("Merge Danger:" in p and "detail" in p for p in found)


@pytest.mark.parametrize(
    "line",
    [
        "- Errata: nothing on spell botches.",
        "- The errata change none of these budgets.",
    ],
)
def test_a_line_saying_the_errata_have_nothing_needs_no_page(line: str):
    rules = f"- Hubris gains experience: ArM5 p. 19.\n{line}"
    assert check.problems(GOOD.replace(RULES, rules)) == []


@pytest.mark.parametrize(
    "path", sorted((ROOT / "tests" / "pr_bodies").glob("*.md")), ids=lambda p: p.stem
)
def test_merged_bodies_that_follow_the_template_pass(path: Path):
    assert check.problems(path.read_text(encoding="utf-8")) == []


@pytest.mark.parametrize(
    "line",
    [
        "- Hubris gains experience (errata: nothing)",
        "- Twilight scars follow the errata, no book page",
    ],
)
def test_naming_the_errata_does_not_excuse_a_rule_its_page(line: str):
    found = check.problems(GOOD.replace(RULES, line))
    assert any("Rules:" in p and "page" in p for p in found)


@pytest.mark.parametrize(
    "rules",
    [
        "- A spell's level: Definitive Edition page 372.",
        "- Hubris, ArM5 p. 19, as\nthe core book has it.",
    ],
)
def test_a_page_written_out_or_a_wrapped_rule_passes(rules: str):
    assert check.problems(GOOD.replace(RULES, rules)) == []


def test_detail_written_in_html_passes():
    detail = "<details>\n<summary>Saves touched</summary>\n\nThe sheet.\n\n</details>"
    body = GOOD.replace("The character sheet's Personality section.", detail)
    assert check.problems(body) == []


@pytest.mark.parametrize(
    "story", ["Fixes #641. STORY-2492.", "STORY-2492. Closes #684.", "Resolves #9 too"]
)
def test_any_closing_word_sharing_a_line_is_named(story: str):
    found = check.problems(GOOD.replace("STORY-2492\n", story + "\n", 1))
    assert any("Story:" in p and "own line" in p for p in found)


@pytest.mark.parametrize(
    "story", ["STORY-2492 prefixes #3", "STORY-2492\nCloses #684."]
)
def test_a_closing_word_on_its_own_or_inside_a_word_passes(story: str):
    assert check.problems(GOOD.replace("STORY-2492\n", story + "\n", 1)) == []


def test_a_summary_opening_with_the_word_none_is_still_checked():
    body = GOOD.replace(
        f"{SUMMARY_PROSE}\n\n{MERMAID}",
        "None of the saves change shape.\n\n```diff\n- old\n+ new\n```",
    )
    assert any("Summary: the diagram" in p for p in check.problems(body))


def test_a_longer_fence_holds_a_shorter_one():
    outer = "````mermaid\nflowchart LR\n  a --> b\n```\n  b --> c\n````"
    assert check.problems(GOOD.replace(MERMAID, outer)) == []


def test_a_text_tree_outside_a_fence_is_not_a_diagram():
    tree = "saves/\n├── saga.json\n└── players/"
    found = check.problems(GOOD.replace(MERMAID, tree))
    assert any("Summary: the diagram" in p for p in found)
