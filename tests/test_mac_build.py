"""The experimental Mac Build: its app's settings and icon, and a workflow
that publishes only from main, apart from the app's own releases."""

from __future__ import annotations

import fnmatch
import os
import re
import struct
import subprocess
import sys
from pathlib import Path

from ars_magica_manager import ROOT

SPEC = (ROOT / "armarius.spec").read_text(encoding="utf-8")
WORKFLOW = ROOT / ".github" / "workflows" / "mac.yml"


def test_the_mac_app_opens_the_desktop_and_shows_in_the_dock() -> None:
    """PyInstaller takes these from whichever program it collected last: the
    host program would make an app with no window in the Dock."""
    assert re.search(r'"CFBundleExecutable": "Armarius"', SPEC)
    assert re.search(r'"LSBackgroundOnly": False', SPEC)


def test_the_mac_icon_holds_a_png_of_each_size(tmp_path: Path) -> None:
    out = tmp_path / "armarius.icns"
    subprocess.run(
        [sys.executable, str(ROOT / "tools" / "mac_icon.py"), str(out)],
        check=True,
        env={**os.environ, "QT_QPA_PLATFORM": "offscreen"},
    )
    data = out.read_bytes()
    assert data[:4] == b"icns"
    assert struct.unpack(">I", data[4:8])[0] == len(data)
    widths, at = [], 8
    while at < len(data):
        size = struct.unpack(">I", data[at + 4 : at + 8])[0]
        png = data[at + 8 : at + size]
        assert png[:8] == b"\x89PNG\r\n\x1a\n"
        widths.append(struct.unpack(">I", png[16:20])[0])
        at += size
    assert widths == [16, 32, 128, 256, 512, 1024]


def test_the_mac_build_publishes_only_by_hand_from_main() -> None:
    build, publish = WORKFLOW.read_text(encoding="utf-8").split("\n  publish:\n")
    assert "contents: write" not in build
    assert "needs: build" in publish
    assert (
        "if: github.event_name == 'workflow_dispatch' "
        "&& github.ref == 'refs/heads/main'"
    ) in publish
    uses = re.findall(r"uses: (\S+)", build + publish)
    assert uses and all(re.search(r"@[0-9a-f]{40}$", u) for u in uses)


def test_the_mac_pre_release_is_never_taken_for_a_release() -> None:
    """The release, image and site workflows start on a v*.*.* tag, and the
    app's update check reads GitHub's latest full release."""
    text = WORKFLOW.read_text(encoding="utf-8")
    found = re.search(r'tag="([^"]+)"', text)
    assert found and not fnmatch.fnmatch(found[1], "v*.*.*")
    assert "--prerelease" in text and "--latest=false" in text
