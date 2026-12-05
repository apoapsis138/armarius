"""The storyguide's Players says when a self-hosted saga's server runs an
older version than the newest release the App update check found."""

from __future__ import annotations

import json
from collections.abc import Mapping

import pytest

from ars_magica_manager import updates


def _github(tag: str) -> updates.Fetch:
    def fetch(url: str, headers: Mapping[str, str], timeout: float) -> bytes:
        return json.dumps({"tag_name": tag, "body": ""}).encode()

    return fetch


@pytest.fixture
def checking(monkeypatch: pytest.MonkeyPatch) -> updates.Copy:
    """A copy that checks: the suite turns checks off everywhere else."""
    monkeypatch.delenv(updates.ENV_VAR, raising=False)
    return updates.Build()


def _found(copy: updates.Copy, tag: str) -> None:
    updates.check(copy, now_asked=True, fetch=_github(tag))


def test_a_server_behind_the_newest_release_is_named_with_both_versions(
    checking: updates.Copy,
) -> None:
    _found(checking, "v5.4.0")
    behind = updates.server_behind("5.3.0", checking)
    assert behind == updates.ServerBehind((5, 3, 0), (5, 4, 0))
    assert not behind.new_major
    assert behind.words == (
        "The server runs 5.3.0, and 5.4.0 is out. "
        "Update it in your server's Docker app."
    )


def test_a_server_held_at_an_older_major_hears_of_the_new_major(
    checking: updates.Copy,
) -> None:
    _found(checking, "v6.0.0")
    behind = updates.server_behind("5.3.0", checking)
    assert behind is not None and behind.new_major and behind.newest == (6, 0, 0)
    # It may be held at 5 (ARMARIUS_VERSION=5): not told to click Update.
    assert behind.words == (
        "The server runs 5.3.0, and 6.0.0 is out, a new major version: every "
        "player moves to 6 with it. A server held at 5 stays there until you "
        "change it."
    )


@pytest.mark.parametrize("host", ["5.4.0", "5.5.0", "", "latest", "5.4"])
def test_no_line_for_a_current_server_or_an_unknown_version(
    checking: updates.Copy, host: str
) -> None:
    _found(checking, "v5.4.0")
    assert updates.server_behind(host, checking) is None


def test_no_line_before_any_check_has_found_a_release(checking: updates.Copy) -> None:
    assert updates.server_behind("5.3.0", checking) is None


def test_no_line_with_checks_turned_off_on_this_computer(
    checking: updates.Copy, monkeypatch: pytest.MonkeyPatch
) -> None:
    _found(checking, "v5.4.0")
    monkeypatch.setenv(updates.ENV_VAR, "off")
    assert updates.server_behind("5.3.0", updates.this_copy()) is None


def test_no_line_with_the_check_at_start_unticked(checking: updates.Copy) -> None:
    _found(checking, "v5.4.0")
    updates.set_check_at_start(False)
    assert updates.server_behind("5.3.0", checking) is None
