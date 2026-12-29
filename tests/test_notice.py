"""Every asset the app ships is credited in NOTICE.md.

An asset is credited by its path or its file name in NOTICE.md, or by its file
name in the `LICENSE.txt` beside it that NOTICE.md points to. Two assets with
one file name need the path. A font is credited by its family, with that
family's licence beside it. A set that is all one work is credited by its
folder, in `SETS`, so a file added to one has to be part of that work.

Each `LICENSE.txt` that NOTICE.md points to has to be there.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Mapping
from pathlib import Path

from ast_kit import REPO, tracked_files

ASSETS = ("armarius/assets", "armarius/style/assets")
#: Each folder that is one set, and the folder NOTICE.md credits it by.
SETS: Mapping[str, str] = {
    "armarius/assets/icons": "armarius/assets/icons/",
    "armarius/assets/symbols/arts": "armarius/assets/symbols/",
    "armarius/assets/symbols/houses": "armarius/assets/symbols/",
    "armarius/assets/symbols/signs": "armarius/assets/symbols/",
    "armarius/assets/symbols/traditions": "armarius/assets/symbols/traditions/",
}


def _names(text: str, file_name: str) -> bool:
    return re.search(rf"(?<![\w-]){re.escape(file_name)}(?!\w)", text) is not None


def uncredited(
    assets: list[str], sets: Mapping[str, str], root: Path = REPO
) -> list[str]:
    """The files of `assets` that NOTICE.md doesn't credit, then the licences
    it points to that aren't there, then the entries of `sets` that no file
    needs."""
    notice = (root / "NOTICE.md").read_text(encoding="utf-8")
    families = re.sub(r"\s", "", notice)
    names = Counter(Path(asset).name for asset in assets)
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
            family = path.stem.partition("-")[0]
            credited = (
                f"**{family}**" in families and f"{folder}/{family}-OFL.txt" in assets
            )
        else:
            licence = path.parent / "LICENSE.txt"
            credited = (
                asset.removeprefix("armarius/") in notice
                or (names[path.name] == 1 and _names(notice, path.name))
                or (
                    licence.as_posix().removeprefix("armarius/") in notice
                    and licence.as_posix() in assets
                    and _names((root / licence).read_text(encoding="utf-8"), path.name)
                )
            )
        if not credited:
            bad.append(asset)
    pointed = set(re.findall(r"`(?:armarius/)?([\w/]+/LICENSE\.txt)`", notice))
    gone = [each for each in sorted(pointed) if f"armarius/{each}" not in assets]
    return [
        *bad,
        *(f"NOTICE.md points to {each}, which isn't there" for each in gone),
        *(f"remove SETS[{folder!r}]" for folder in sorted(unused)),
    ]


def test_every_asset_is_credited():
    assets = tracked_files(REPO, *ASSETS)
    assert assets
    bad = uncredited(assets, SETS)
    assert not bad, (
        "Credit each of these in NOTICE.md by its file name, with its source and "
        "licence, and put a font's licence beside it:\n" + "\n".join(bad)
    )


def test_the_scan_finds_an_asset_without_a_credit(tmp_path: Path):
    files = {
        "NOTICE.md": "The icons in `armarius/icons/`. `armarius/drawn/map.svg`, "
        "`key.svg`, `book_page.wav`.\nThe charges (`charges/LICENSE.txt`).\n"
        "The words (`words/LICENSE.txt`).\n"
        "- **EB\n  Garamond**, © 2017\n- **Lato**\n",
        "armarius/icons/any.svg": "",
        "armarius/drawn/map.svg": "",
        "armarius/drawn/key.svg": "",
        "armarius/drawn/ruin.svg": "",
        "armarius/drawn/page.wav": "",
        "armarius/imported/map.svg": "",
        "armarius/charges/LICENSE.txt": "lion.svg\nPublic domain.\n",
        "armarius/charges/lion.svg": "",
        "armarius/charges/bear.svg": "",
        "armarius/other/LICENSE.txt": "owl.svg\n",
        "armarius/other/owl.svg": "",
        "armarius/fonts/EBGaramond-OFL.txt": "",
        "armarius/fonts/EBGaramond-Bold.ttf": "",
        "armarius/fonts/Cinzel-Bold.ttf": "",
        "armarius/fonts/Lato-Bold.ttf": "",
    }
    for name, text in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    sets = {"armarius/icons": "armarius/icons/", "armarius/gone": "armarius/gone/"}
    assert uncredited([name for name in files if "/" in name], sets, tmp_path) == [
        "armarius/drawn/ruin.svg",
        "armarius/drawn/page.wav",
        "armarius/imported/map.svg",
        "armarius/charges/bear.svg",
        "armarius/other/owl.svg",
        "armarius/fonts/Cinzel-Bold.ttf",
        "armarius/fonts/Lato-Bold.ttf",
        "NOTICE.md points to words/LICENSE.txt, which isn't there",
        "remove SETS['armarius/gone']",
    ]
