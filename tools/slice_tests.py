"""Run the tests for a slice of work: the fast tier plus the screen tests
of the area the working tree touches.

    uv run python tools/slice_tests.py [--dry-run] [pytest args...]

The fast tier is every test file that isn't a screen test (tiers.py says
which are): the rules, data and form tests, a few seconds in all.
Screen tests (Qt) are most of the suite's time, so a
slice runs only those that match what changed since the last commit
(tracked and untracked files):

* a changed test file runs itself;
* a changed source or help file runs the screen tests whose file names
  share a word with its own name, or the name of the folder it is in
  (``forms/covenant.py`` and ``gui/covenant.py`` both pick
  ``test_gui_edit_covenant.py``);
* `AREA_TESTS` adds the tests a cross-cutting file needs whatever its name
  says (the help, the shared form pieces, the window frame);
* a change to what every test stands on (`EVERYTHING`: the shared test
  fixtures, the dependencies) runs every screen test.

This narrows what runs during a story, not what runs before one is handed
over: the full suite still runs once, before handing over (CONTRIBUTING.md).
The run takes a slice's share of the cores (runner_turns.SLICE_WORKERS),
never `-n auto`.
"""

from __future__ import annotations

import itertools
import subprocess
import sys
from pathlib import Path

import runner_turns
from tiers import is_screen_test_file, test_files

ROOT = Path(__file__).resolve().parent.parent

# Words too common in file names to say which area a file belongs to.
GENERIC_WORDS = {
    "ars",
    "magica",
    "manager",
    "test",
    "tests",
    "screens",
    "screen",
    "sheet",
    "sheets",
    "forms",
    "form",
    "gui",
    "edit",
    "base",
    "init",
    "app",
    "text",
    "widgets",
    "workspace",
    "help",
    "md",
    "py",
}

# Files every screen test depends on.
EVERYTHING = {
    "tests/conftest.py",
    "tests/support.py",
    "tests/sagas.py",
    "tools/tiers.py",
    "uv.lock",
}

# Files whose effects reach well past their name, and the screen tests
# that check them. Keys are paths relative to the repo, or a folder ending
# in "/" for everything under it.
AREA_TESTS: dict[str, tuple[str, ...]] = {
    # A storyguide seat's line saying the server is behind, on Players.
    "ars_magica_manager/gui/server_behind.py": (
        "test_gui_join.py",
        "test_gui_updates.py",
    ),
    # The Conditions section's rows and its Edit and End.
    "ars_magica_manager/forms/condition.py": ("test_gui_conditions.py",),
    # Every ruled table (RuledRows), across the pages swapped in turn, and
    # the chip rows (chip_row) that wrap on the pages showing them.
    "ars_magica_manager/gui/widgets.py": (
        "test_gui_bestiary_filters.py",
        "test_gui_ruled_rows.py",
        "test_gui_chip_rows.py",
        "test_gui_mark_colour.py",
    ),
    # Where Tab goes in every window: the main window's pages and forms.
    "ars_magica_manager/gui/style/tab_order.py": (
        "test_gui_focus.py",
        "test_gui_frame.py",
    ),
    # The App update notice: the title page, the Settings window, the
    # join windows' Version mismatch and the saga's status row.
    "ars_magica_manager/updates.py": (
        "test_gui_updates.py",
        "test_gui_title.py",
        "test_title_page.py",
        "test_gui_settings_window.py",
        "test_gui_join.py",
    ),
    # Revealing a Secret: a record's Reveal, Tied lines' and a stage's.
    "ars_magica_manager/revealing.py": (
        "test_gui_tied_lines.py",
        "test_gui_gives_away.py",
    ),
    # Cast from a Known Spells row, and the settled form it opens.
    "ars_magica_manager/forms/row_cast.py": ("test_gui_edit_character.py",),
    "ars_magica_manager/forms/settled.py": ("test_gui_edit_character.py",),
    # The Wizard's Twilight question a botched casting asks next.
    "ars_magica_manager/forms/warping_response.py": ("test_gui_edit_character.py",),
    # The Target Cast a Spell and Cast a Ritual share.
    "ars_magica_manager/forms/spell_target.py": ("test_gui_edit_character.py",),
    # A story's stages and what they give away.
    "ars_magica_manager/stories.py": ("test_gui_gives_away.py",),
    # A record's Overview, worked out: the pages that draw a story's and
    # every other neighbour's (its own tests are in the fast tier).
    "ars_magica_manager/overviews.py": (
        "test_gui_neighbour_overview.py",
        "test_gui_stories.py",
    ),
    # The Armarium and the Custodia Mirabilium: their pages and Find.
    "ars_magica_manager/stores.py": (
        "test_gui_stores.py",
        "test_gui_finder.py",
    ),
    "ars_magica_manager/forms/stores.py": ("test_gui_stores.py",),
    "ars_magica_manager/gui/stores.py": (
        "test_gui_stores.py",
        "test_gui_finder.py",
    ),
    # My sheet and the trail's switcher: the title bar's chip, the switcher
    # dropped from the last crumb, and the keys and seats around them.
    "ars_magica_manager/gui/seat_chip.py": (
        "test_gui_my_sheet.py",
        "test_gui_seat.py",
        "test_gui_join.py",
    ),
    "ars_magica_manager/gui/finder.py": (
        "test_gui_finder.py",
        "test_gui_my_sheet.py",
    ),
    # Direct edits: the Health sections' clicks on the three pages that
    # draw them, and a player's seat, where nothing is clickable.
    "ars_magica_manager/gui/direct_edits.py": (
        "test_gui_sheet.py",
        "test_gui_edit_familiar.py",
        "test_gui_bestiary.py",
        "test_gui_seat_pages.py",
    ),
    "ars_magica_manager/hotkeys.py": (
        "test_gui_hotkeys.py",
        "test_gui_my_sheet.py",
    ),
    # Remote seats: the desktop's Host for Players window draws them.
    "ars_magica_manager/forms/remote_seats.py": ("test_gui_hosting.py",),
    "ars_magica_manager/remote/": ("test_gui_hosting.py",),
    "ars_magica_manager/lockout.py": ("test_players.py",),
    # Merge Doubled Records: the Region's More and the desktop's button.
    "ars_magica_manager/merges.py": (
        "test_gui_menus.py",
        "test_menu_items.py",
    ),
    # A shield painted: the arms sections, the Hall's banners, a battle's
    # sides and the Atlas's lords.
    "ars_magica_manager/gui/shields.py": (
        "test_arms.py",
        "test_hall.py",
        "test_gui_conflicts.py",
        "test_gui_atlas.py",
    ),
    # A covenant on the move: its sheet.
    "ars_magica_manager/mobile_covenants.py": ("test_gui_mobile.py",),
    "ars_magica_manager/tribunal_packages/grand.py": (
        "test_help.py",
        "test_tribunals.py",
    ),
    "ars_magica_manager/lineage.py": (
        "test_help.py",
        "test_gui_sheet.py",
    ),
    "ars_magica_manager/gui/choices.py": ("test_gui_sheet.py", "test_gui_states.py"),
    # The sheets' header: its own tests, and the sheets that draw it or its
    # cards.
    "ars_magica_manager/gui/sheet_header.py": (
        "test_gui_sheet_header.py",
        "test_gui_sheet.py",
        "test_portraits.py",
        "test_gui_edit_character.py",
        "test_gui_edit_familiar.py",
        "test_gui_bestiary.py",
    ),
    "ars_magica_manager/gui/familiar.py": (
        "test_gui_mark_colour.py",
        "test_gui_badge_words.py",
        "test_gui_sheet_header.py",
        "test_gui_edit_familiar.py",
        "test_gui_sheet.py",
        "test_gui_edit_shared.py",
        "test_gui_manage.py",
    ),
    "ars_magica_manager/gui/bestiary.py": (
        "test_gui_sheet_header.py",
        "test_gui_bestiary.py",
        "test_neighbours.py",
        "test_gui_manage.py",
    ),
    "ars_magica_manager/gui/medallions.py": (
        "test_gui_conflicts.py",
        "test_gui_medallion_placements.py",
    ),
    "ars_magica_manager/medallions.py": (
        "test_gui_conflicts.py",
        "test_gui_medallion_placements.py",
    ),
    # What each page offers: the desktop's button rows.
    "ars_magica_manager/actions.py": (
        "test_gui_edit_seasons.py",
        "test_gui_sheet.py",
        "test_index_locorum.py",
    ),
    "ars_magica_manager/forms/more/": ("test_index_locorum.py",),
    # The shared form pieces every desktop form is drawn from.
    "ars_magica_manager/form_spec.py": (
        "test_gui_edit_shared.py",
        "test_gui_filter_bar.py",
        "test_gui_roll_form.py",
    ),
    # Fights, sieges and battles: the conflict pages.
    "ars_magica_manager/fights.py": ("test_gui_conflicts.py",),
    "ars_magica_manager/sieges.py": ("test_gui_conflicts.py",),
    "ars_magica_manager/battles.py": ("test_gui_conflicts.py",),
    "ars_magica_manager/battle_leader.py": ("test_gui_conflicts.py",),
    "ars_magica_manager/forms/menu.py": (
        "test_gui_edit_seasons.py",
        "test_gui_sheet.py",
        "test_gui_menus.py",
    ),
    "ars_magica_manager/sections.py": ("test_help.py",),
    "ars_magica_manager/forms/agents.py": ("test_gui_agents.py",),
    "ars_magica_manager/forms/craft_magic.py": ("test_gui_edit_character.py",),
    "ars_magica_manager/research_text.py": (
        "test_research.py",
        "test_gui_research.py",
    ),
    "ars_magica_manager/help/": (
        "test_help.py",
        "test_gui_help.py",
        "test_index_locorum.py",
    ),
    "ars_magica_manager/help_text.py": (
        "test_help.py",
        "test_gui_help.py",
    ),
    "ars_magica_manager/gui/forms.py": (
        "test_gui_edit_shared.py",
        "test_activity_picker.py",
        "test_gui_filter_bar.py",
        "test_gui_roll_form.py",
    ),
    # A form's Die tiles, and the die drawn on them and in the Chronicle.
    "ars_magica_manager/gui/form_tiles.py": ("test_gui_roll_form.py",),
    # The fold both the Chronicle pane and every Inspector use.
    "ars_magica_manager/gui/fold.py": (
        "test_gui_inspector_fold.py",
        "test_gui_chronicle_pane.py",
        "test_chronicle_wiring.py",
    ),
    "ars_magica_manager/gui/drawn_die.py": (
        "test_gui_chronicle_pane.py",
        "test_gui_roll_form.py",
    ),
    # The filter bar over every picker with filters.
    "ars_magica_manager/catalog_filters.py": (
        "test_catalog_filters.py",
        "test_gui_filter_bar.py",
        "test_activity_picker.py",
    ),
    "ars_magica_manager/filter_state.py": (
        "test_catalog_filters.py",
        "test_page_lists.py",
        "test_gui_filter_bar.py",
        "test_activity_picker.py",
    ),
    "ars_magica_manager/gui/filter_bar.py": (
        "test_gui_filter_bar.py",
        "test_gui_bestiary_filters.py",
        "test_activity_picker.py",
    ),
    # The type and spacing scale, and the font pieces that ask for it.
    "ars_magica_manager/gui/style/tokens.py": (
        "test_type_tokens.py",
        "test_gui_type_roles.py",
    ),
    "ars_magica_manager/gui/style/pieces.py": (
        "test_type_tokens.py",
        "test_gui_type_roles.py",
        "test_gui_states.py",
        "test_gui_badge_words.py",
    ),
    # How chosen, disabled and status things look.
    "ars_magica_manager/gui/style/sheet.py": (
        "test_gui_states.py",
        "test_gui_mark_colour.py",
    ),
    "ars_magica_manager/gui/pictures.py": ("test_gui_states.py",),
    "ars_magica_manager/style/palettes.py": (
        "test_contrast_tokens.py",
        "test_gui_states.py",
        "test_gui_mark_colour.py",
        "test_gui_badge_words.py",
    ),
    # The marks that carry meaning, drawn in the mark colour.
    **dict.fromkeys(
        (
            f"ars_magica_manager/gui/{name}.py"
            for name in (
                "atlas",
                "character_sheet",
                "conflicts",
                "hall",
                "season_panel",
                "title",
                "updates",
                "worksheet",
                "style/ornaments",
            )
        ),
        ("test_gui_mark_colour.py",),
    ),
    # The pages that also draw a solid badge, and the words on it.
    **dict.fromkeys(
        (f"ars_magica_manager/gui/{name}.py" for name in ("figures", "saga_content")),
        ("test_gui_mark_colour.py", "test_gui_badge_words.py"),
    ),
    # The frame every window wears: the frame tests, and the forms on it.
    "ars_magica_manager/gui/style/window_frame.py": (
        "test_gui_frame.py",
        "test_gui_edit_shared.py",
    ),
    # Every window in the desktop package wears that frame, whatever file
    # a new one is in.
    # The Index Locorum reads every page's tabs and dialogs.
    "ars_magica_manager/gui/": ("test_gui_window_guard.py", "test_index_locorum.py"),
    "ars_magica_manager/commands.py": ("test_activity_picker.py",),
    "ars_magica_manager/forms/lab_plan.py": ("test_spell_template.py",),
    "ars_magica_manager/spell_parameters.py": ("test_spell_template.py",),
    "ars_magica_manager/grog_templates.py": ("test_character_templates.py",),
    "ars_magica_manager/choice_templates.py": ("test_gui_menus.py",),
    "ars_magica_manager/forms/choice_templates.py": ("test_gui_menus.py",),
    "ars_magica_manager/forms/grog_templates.py": (
        "test_character_templates.py",
        "test_gui_menus.py",
    ),
    "ars_magica_manager/rules/animal_grogs.py": ("test_character_templates.py",),
    "ars_magica_manager/rules/animal_aging.py": ("test_seasons.py",),
    "ars_magica_manager/seasons/animal_aging.py": ("test_seasons.py",),
    "data/animal_template_catalog.json": ("test_character_templates.py",),
    "ars_magica_manager/seasons/plans.py": ("test_seasons_ahead.py",),
    "ars_magica_manager/gui/editing.py": ("test_gui_edit_shared.py",),
    "ars_magica_manager/gui/research.py": (
        "test_gui_research.py",
        "test_gui_mark_colour.py",
        "test_gui_badge_words.py",
    ),
    "tests/gui_steps.py": ("test_gui_edit_shared.py",),
    "pyproject.toml": (
        "test_version.py",
        "test_changelog.py",
    ),
    "CHANGELOG.md": (
        "test_version.py",
        "test_help.py",
        "test_title_page.py",
        "test_changelog.py",
    ),
    # The changelog's fragments and the template a release builds them with.
    "changelog.d/": ("test_changelog.py",),
    "tools/release.py": ("test_release_script.py",),
    "ars_magica_manager/changelog.py": (
        "test_help.py",
        "test_title_page.py",
    ),
    # Breakthroughs: Hermetic Viresculture's seasons on the season form.
    "ars_magica_manager/forms/viresculture_seasons.py": ("test_season_forms.py",),
    # Arithmetic magic's seasons on the season form (TMRE).
    "ars_magica_manager/forms/arithmetic_seasons.py": ("test_season_forms.py",),
    "ars_magica_manager/forms/alchemy_seasons.py": ("test_season_forms.py",),
    # The spell design's Guideline picker (HoH:S, MoH guidelines).
    "ars_magica_manager/forms/spell_guideline.py": (
        "test_spell_guidelines.py",
        "test_spell_template.py",
    ),
    "ars_magica_manager/gui/ships.py": ("test_gui_ships.py",),
    # The Rhine's Great Library tab (Guardians of the Forests).
    "ars_magica_manager/tribunal_packages/rhine_library.py": ("test_great_library.py",),
    "ars_magica_manager/gui/ledger_rows.py": ("test_tribunals.py",),
    # The saga page's chapters: the Region must fit a laptop's window.
    "ars_magica_manager/gui/pages.py": (
        "test_gui_bestiary_filters.py",
        "test_gui_region_layout.py",
        "test_gui_menus.py",
        "test_gui_seat_pages.py",
    ),
    # The saga's Stories chapter: Story due, its title and its list.
    "ars_magica_manager/sheets/stories.py": (
        "test_stories.py",
        "test_told_stories.py",
        "test_neighbours.py",
    ),
    # A cleric's career: the Church tab, its forms and lists (The Church).
    "ars_magica_manager/forms/church.py": (
        "test_clergy.py",
        "test_gui_church.py",
    ),
    "ars_magica_manager/rules/clergy.py": ("test_clergy.py",),
    "ars_magica_manager/gui/church.py": ("test_gui_church.py",),
    # A covenant's Hermetic Projects: the Projects tab, its forms and lists,
    # and Open a Tunnel (Hermetic Projects).
    "ars_magica_manager/hermetic_projects.py": (
        "test_hermetic_projects.py",
        "test_gui_projects.py",
    ),
    "ars_magica_manager/forms/tunnel.py": ("test_hermetic_projects.py",),
    "ars_magica_manager/forms/tower_seasons.py": ("test_hermetic_projects.py",),
    # A covenant's History tab: its timeline and eras, and the covenant
    # sheets.
    "ars_magica_manager/forms/covenant_history.py": (
        "test_covenant_history.py",
        "test_screens_covenant.py",
        "test_gui_sheet.py",
    ),
    # Saga Content's Mystery Cults: their tests and the Saga Content pages.
    "ars_magica_manager/mystery_cults.py": ("test_own_cults.py",),
    "ars_magica_manager/forms/mystery_cults.py": (
        "test_own_cults.py",
        "test_saga_content.py",
    ),
    "ars_magica_manager/gui/mystery_cults.py": ("test_gui_sheet.py",),
    "ars_magica_manager/models/mystery_cults.py": ("test_own_cults.py",),
    # Fleet battles (Tales of Power): the Battle forms at sea.
    "ars_magica_manager/fleet_battles.py": ("test_gui_conflicts.py",),
    # A covenant's staged Hermetic Project: its tests and the Projects tab.
    "ars_magica_manager/staged_projects.py": (
        "test_staged_projects.py",
        "test_gui_projects.py",
    ),
    "ars_magica_manager/rules/staged_projects.py": ("test_staged_projects.py",),
    # A covenant's Menagerie (Hermetic Projects): its tests and the
    # Projects tab.
    "ars_magica_manager/menagerie.py": (
        "test_menagerie.py",
        "test_gui_projects.py",
    ),
    # A lord's marriages (Lords of Men): the Marriages tab.
    "ars_magica_manager/marriages.py": (
        "test_marriage.py",
        "test_gui_marriage.py",
    ),
    "ars_magica_manager/rules/marriage.py": ("test_marriage.py",),
    "ars_magica_manager/models/marriage.py": ("test_marriage.py",),
    # A Criamon magus's The Enigma tab, its forms and lists (HoH:MC).
    "ars_magica_manager/forms/criamon.py": (
        "test_criamon.py",
        "test_gui_criamon.py",
    ),
    "ars_magica_manager/rules/criamon.py": ("test_criamon.py",),
    "ars_magica_manager/models/criamon.py": (
        "test_criamon.py",
        "test_storage.py",
    ),
    # Polemic and Charter Strength (Transforming Mythic Europe): the
    # Arguments tab, its forms and lists, and the charter
    # lords' Draft the Charter and Seek a Loophole.
    "ars_magica_manager/forms/polemic.py": (
        "test_polemic.py",
        "test_tribunals.py",
    ),
    "ars_magica_manager/gui/polemic.py": (
        "test_polemic.py",
        "test_tribunals.py",
    ),
    "ars_magica_manager/polemic.py": (
        "test_polemic.py",
        "test_meeting.py",
    ),
    "ars_magica_manager/rules/polemic.py": ("test_polemic.py",),
    "ars_magica_manager/models/polemic.py": (
        "test_polemic.py",
        "test_storage.py",
    ),
    "ars_magica_manager/forms/charter_strength.py": (
        "test_polemic.py",
        "test_town_charter.py",
    ),
    # A Tribunal debate played round by round (HoH: Societates): the
    # meeting's round panel and the Meeting chapter's case panel, whose
    # hits pulse the speakers in the Hall.
    # Its steps' needs_answer and unattended answers, which Quick hold
    # and Hold unattended run on; the step bar's buttons for them.
    "ars_magica_manager/meeting.py": (
        "test_gui_debate_rounds.py",
        "test_meeting_run.py",
        "test_gui_meeting_run.py",
    ),
    "ars_magica_manager/meeting_run.py": ("test_gui_meeting_run.py",),
    "ars_magica_manager/gui/tribunal.py": (
        "test_gui_debate_rounds.py",
        "test_gui_meeting_run.py",
    ),
    "ars_magica_manager/gui/hall.py": ("test_gui_debate_rounds.py",),
}


def changed_files() -> list[str]:
    def git(*args: str) -> list[str]:
        out = subprocess.run(
            ["git", *args], cwd=ROOT, capture_output=True, text=True, check=True
        ).stdout
        return [line for line in out.splitlines() if line]

    return sorted(
        set(git("diff", "--name-only", "HEAD"))
        | set(git("ls-files", "--others", "--exclude-standard"))
    )


def _words(name: str) -> set[str]:
    return {w for w in name.lower().replace("-", "_").split("_") if w} - GENERIC_WORDS


def _area_words(path: str) -> set[str]:
    parts = Path(path).with_suffix("").parts
    words = _words(parts[-1])
    # A source folder names an area (gui/...); a folder under tests/ only
    # groups test files, so its name picks nothing.
    if len(parts) > 1 and parts[0] != "tests":
        words |= _words(parts[-2])
    return words


def screen_tests_for(changed: list[str]) -> list[Path]:
    screens = [p for p in test_files() if is_screen_test_file(p)]
    if EVERYTHING.intersection(changed):
        return screens
    # AREA_TESTS names test files at the top of tests/.
    by_name = {p.name: p for p in screens if p.parent.name == "tests"}
    by_path = {p.relative_to(ROOT).as_posix(): p for p in screens}
    chosen: set[Path] = set()
    for path in changed:
        if path in by_path:
            chosen.add(by_path[path])
            continue
        for key, tests in AREA_TESTS.items():
            if path == key or (key.endswith("/") and path.startswith(key)):
                chosen.update(by_name[t] for t in tests if t in by_name)
        if path.startswith(("ars_magica_manager/", "tests/")):
            words = _area_words(path)
            chosen.update(p for p in screens if words & _words(p.stem))
    return sorted(chosen)


def _own_workers(extra: list[str]) -> bool:
    """Whether `extra` says how to spread the run itself: a worker count
    (`-n 3`, `-n3`, `--numprocesses=3`) or no workers (`-p no:xdist`)."""
    return any(
        arg.startswith(("-n", "--numprocesses"))
        or arg == "-pno:xdist"
        or (arg, after) == ("-p", "no:xdist")
        for arg, after in itertools.pairwise([*extra, ""])
    )


def pytest_command(extra: list[str], files: list[str]) -> list[str]:
    """The slice's pytest run: on a slice's share of the cores
    (runner_turns.SLICE_WORKERS), unless `extra` says how to spread it."""
    spread = (
        [] if _own_workers(extra) else runner_turns.parallel(runner_turns.SLICE_WORKERS)
    )
    return [sys.executable, "-m", "pytest", "-q", *spread, *extra, *files]


def main(argv: list[str]) -> int:
    dry_run = "--dry-run" in argv
    extra = [a for a in argv if a != "--dry-run"]
    changed = changed_files()
    fast = [p for p in test_files() if not is_screen_test_file(p)]
    screens = screen_tests_for(changed)
    print(f"{len(changed)} changed files; fast tier: {len(fast)} test files")
    print(f"screen tests for this slice ({len(screens)}):")
    for p in screens:
        print(f"  {p.relative_to(ROOT).as_posix()}")
    command = pytest_command(extra, [str(p.relative_to(ROOT)) for p in fast + screens])
    if dry_run:
        return 0
    return subprocess.run(command, cwd=ROOT, check=False).returncode


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
