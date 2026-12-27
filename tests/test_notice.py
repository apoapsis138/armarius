"""Every asset the app ships is credited in NOTICE.md.

An asset is credited by its file name, in NOTICE.md itself or in the
`LICENSE.txt` beside it that NOTICE.md points to. A font is credited by its
family. A set that is all one work is credited by its folder, in `SETS`.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path

from ast_kit import REPO, tracked_files

ASSETS = ("armarius/assets", "armarius/style/assets")
#: Each folder that is one set, and the folder NOTICE.md credits it by.
SETS: Mapping[str, str] = {
    "armarius/assets/app": "armarius/assets/app/",
    "armarius/assets/icons": "armarius/assets/icons/",
    "armarius/assets/symbols/arts": "armarius/assets/symbols/",
    "armarius/assets/symbols/houses": "armarius/assets/symbols/",
    "armarius/assets/symbols/traditions": "armarius/assets/symbols/traditions/",
}


def _names(text: str, file_name: str) -> bool:
    return re.search(rf"(?<![\w-]){re.escape(file_name)}(?!\w)", text) is not None


def uncredited(
    assets: list[str], sets: Mapping[str, str], root: Path = REPO
) -> list[str]:
    """The files of `assets` that NOTICE.md doesn't credit, then the entries
    of `sets` that no file needs."""
    notice = (root / "NOTICE.md").read_text(encoding="utf-8")
    families = re.sub(r"\s", "", notice)
    unused = set(sets)
    bad: list[str] = []
    for asset in assets:
        path = Path(asset)
        folder = path.parent.as_posix()
        if path.name == "LICENSE.txt" or path.name.endswith("-OFL.txt"):
            continue
        if folder in sets:
            unused.discard(folder)
            credited = f"`{sets[folder]}`" in notice
        elif path.suffix == ".ttf":
            credited = f"**{path.stem.partition('-')[0]}**" in families
        else:
            licence = path.parent / "LICENSE.txt"
            credited = _names(notice, path.name) or (
                licence.as_posix().removeprefix("armarius/") in notice
                and licence.as_posix() in assets
                and _names((root / licence).read_text(encoding="utf-8"), path.name)
            )
        if not credited:
            bad.append(asset)
    return bad + [f"remove SETS[{folder!r}]" for folder in sorted(unused)]


def test_every_asset_is_credited():
    assets = tracked_files(REPO, *ASSETS)
    assert assets
    bad = uncredited(assets, SETS)
    assert not bad, (
        "Credit each of these in NOTICE.md by its file name, with its source and "
        "licence:\n" + "\n".join(bad)
    )


def test_the_scan_finds_an_asset_without_a_credit(tmp_path: Path):
    files = {
        "NOTICE.md": "The icons in `armarius/icons/`. `armarius/drawn/map.svg`, "
        "`book_page.wav`.\nThe charges (`charges/LICENSE.txt`).\n"
        "- **EB\n  Garamond**, © 2017\n",
        "armarius/icons/any.svg": "",
        "armarius/drawn/map.svg": "",
        "armarius/drawn/ruin.svg": "",
        "armarius/drawn/page.wav": "",
        "armarius/charges/LICENSE.txt": "lion.svg\nPublic domain.\n",
        "armarius/charges/lion.svg": "",
        "armarius/charges/bear.svg": "",
        "armarius/other/LICENSE.txt": "owl.svg\n",
        "armarius/other/owl.svg": "",
        "armarius/fonts/EBGaramond-OFL.txt": "",
        "armarius/fonts/EBGaramond-Bold.ttf": "",
        "armarius/fonts/Cinzel-Bold.ttf": "",
    }
    for name, text in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    sets = {"armarius/icons": "armarius/icons/", "armarius/gone": "armarius/gone/"}
    assert uncredited([name for name in files if "/" in name], sets, tmp_path) == [
        "armarius/drawn/ruin.svg",
        "armarius/drawn/page.wav",
        "armarius/charges/bear.svg",
        "armarius/other/owl.svg",
        "armarius/fonts/Cinzel-Bold.ttf",
        "remove SETS['armarius/gone']",
    ]
