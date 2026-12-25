"""Dependabot and CodeQL watch the repo (CONTRIBUTING.md, "Branches").

Dependabot looks at each of the repo's three kinds of dependency weekly,
waits a week before offering a release, and its pull requests skip the
description check (they write their own) in both places it runs, and no
other author does. CodeQL scans the Python source with every action pinned
by commit, like the other workflows.
"""

from __future__ import annotations

import re

import pytest

from ars_magica_manager import ROOT

GITHUB = ROOT / ".github"
WORKFLOWS = GITHUB / "workflows"
GUARD = 'if [ "$AUTHOR" = "dependabot[bot]" ]; then'


def test_dependabot_watches_each_ecosystem_weekly_with_a_cooldown() -> None:
    text = (GITHUB / "dependabot.yml").read_text(encoding="utf-8")
    entries = text.split("- package-ecosystem: ")[1:]
    assert [e.split()[0] for e in entries] == ["uv", "github-actions", "docker"]
    for entry in entries:
        assert "interval: weekly" in entry
        assert "default-days: 7" in entry


@pytest.mark.parametrize("name", ["checks.yml", "pr-description.yml"])
def test_only_dependabot_skips_the_description_check(name: str) -> None:
    text = (WORKFLOWS / name).read_text(encoding="utf-8")
    assert "AUTHOR: ${{ github.event.pull_request.user.login }}" in text
    assert text.count("$AUTHOR") == 1
    guard = text.index(GUARD)
    assert text.index("exit 0", guard) < text.index("check_pr_body.py", guard)


def test_codeql_scans_python_with_pinned_actions() -> None:
    text = (WORKFLOWS / "codeql.yml").read_text(encoding="utf-8")
    assert "languages: python" in text
    assert "security-events: write" in text
    uses = re.findall(r"uses: (\S+)", text)
    assert uses and all(re.search(r"@[0-9a-f]{40}$", u) for u in uses)


def test_codeql_reports_quality_and_skips_the_tests() -> None:
    text = (WORKFLOWS / "codeql.yml").read_text(encoding="utf-8")
    assert "queries: security-and-quality" in text
    assert re.search(r"config: \|\s*\n\s*paths-ignore:\s*\n\s*- \"?tests/?\"?\s", text)


def test_codeql_drops_the_noisy_quality_rules() -> None:
    text = (WORKFLOWS / "codeql.yml").read_text(encoding="utf-8")
    found = re.search(r"query-filters:\s*- exclude:\s*id:((?:\s*- py/\S+)+)", text)
    assert found
    assert len(re.findall(r"- (?:exclude|include):", text)) == 1
    assert re.findall(r"py/\S+", found[1]) == [
        "py/cyclic-import",
        "py/unsafe-cyclic-import",
        "py/ineffectual-statement",
        "py/unused-global-variable",
        "py/implicit-string-concatenation-in-list",
        "py/unnecessary-lambda",
        "py/empty-except",
        "py/uninitialized-local-variable",
    ]
