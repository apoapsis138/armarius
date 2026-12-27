"""The experimental Mac Build: its app's settings and icon, and a workflow
that publishes only from main, apart from the app's own releases."""

from __future__ import annotations

import ast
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


def _smoke(code: str) -> subprocess.CompletedProcess[str]:
    """Run `code` beside tools/mac_smoke.py, whose probe_kit changes the
    environment of the program that imports it."""
    return subprocess.run(
        [sys.executable, "-c", f"import sys, mac_smoke as m\n{code}"],
        capture_output=True,
        text=True,
        env={**os.environ, "PYTHONPATH": str(ROOT / "tools")},
        check=False,
    )


def test_the_mac_app_opens_the_desktop_and_shows_in_the_dock() -> None:
    """The host program is collected beside the desktop, and an app that
    took its settings would open it, or have no place in the Dock."""
    block = SPEC[SPEC.index("info_plist={") :]
    pairs = re.findall(r'"(\w+)": ("[^"]+"|True|False),', block)
    plist = {key: ast.literal_eval(value) for key, value in pairs}
    assert plist["LSMinimumSystemVersion"] == "14.4"
    background = {**plist, "LSBackgroundOnly": True}
    host = {**plist, "CFBundleExecutable": "armarius-host"}
    said = _smoke(
        f"for p in {[plist, background, host]}: print(len(m.plist_faults(p)))"
    )
    assert said.stdout.split() == ["0", "1", "1"], said.stderr


def test_the_mac_check_says_whether_a_program_ended_or_never_got_ready(
    tmp_path: Path,
) -> None:
    run = (
        "m.PATIENCE = 2\n"
        "m.check('it', [sys.executable, '-c', {program!r}],"
        " lambda: {missing!r}, m.Path({log!r}))"
    )

    def check(program: str, missing: str) -> subprocess.CompletedProcess[str]:
        log = str(tmp_path / f"{len(program)}{missing}.log")
        return _smoke(run.format(program=program, missing=missing, log=log))

    crashed = check("raise SystemExit('no such saga')", "waiting")
    assert crashed.returncode == 1
    assert "exit code 1" in crashed.stderr and "no such saga" in crashed.stderr
    stuck = check("import time; time.sleep(60)", "no window")
    assert stuck.returncode == 1
    assert "not ready in 2 s" in stuck.stderr and "no window" in stuck.stderr
    ready = check("import time; time.sleep(60)", "")
    assert ready.returncode == 0, ready.stderr
    # probe_kit draws with no screen, where the app would never have a window.
    screen = check(
        "import os; raise SystemExit(os.environ.get('QT_QPA_PLATFORM', 'a screen'))",
        "waiting",
    )
    assert "a screen" in screen.stderr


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
    kinds, widths, at = [], [], 8
    while at < len(data):
        size = struct.unpack(">I", data[at + 4 : at + 8])[0]
        png = data[at + 8 : at + size]
        assert png[:8] == b"\x89PNG\r\n\x1a\n"
        kinds.append(data[at : at + 4])
        widths.append(struct.unpack(">I", png[16:20])[0])
        at += size
    assert widths == [16, 32, 128, 256, 512, 1024]
    assert kinds == [b"icp4", b"icp5", b"ic07", b"ic08", b"ic09", b"ic10"]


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
