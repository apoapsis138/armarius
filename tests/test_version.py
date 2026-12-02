"""The app's version: one source (pyproject.toml), shown in the app and
recorded in every save."""

import json
import re
import tomllib

from ars_magica_manager import ROOT, __version__, storage
from ars_magica_manager.models import Saga


def test_the_version_comes_from_pyproject_and_is_major_minor_patch():
    pyproject = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    assert __version__ == pyproject["project"]["version"]
    assert re.fullmatch(r"\d+\.\d+\.\d+", __version__)


def test_the_changelog_has_an_entry_for_this_version():
    # Its newest versioned heading, below any "## Unreleased" section, is
    # this version.
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    newest = re.search(r"^## (\d+\.\d+\.\d+) ", changelog, flags=re.MULTILINE)
    assert newest and newest.group(1) == __version__


def test_a_save_records_the_version_that_wrote_it():
    path = storage.save_saga(Saga(id="s", name="S")).path
    assert json.loads(path.read_text(encoding="utf-8"))["app_version"] == __version__
    assert storage.load_saga("s").app_version == __version__
