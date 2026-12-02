"""Every colour the app shows comes from the active theme, so
switching themes never leaves text unreadable. Markup and CSS use the
theme's variables ($text-error, $text-success, $text-muted, ...); named and
hex colours appear only in themes.py and style/palettes.py, where the
palettes are defined."""

import re
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent.parent / "ars_magica_manager"

#: A hex or rgb() colour anywhere.
_LITERAL_COLOUR = re.compile(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b|\brgba?\(")


def _source_lines():
    for path in sorted(PACKAGE.rglob("*.py")):
        if path.name in ("themes.py", "palettes.py", "style.py"):
            continue
        for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            yield f"{path.relative_to(PACKAGE)}:{number}: {line.strip()}", line


def test_hex_and_rgb_colours_live_only_in_themes():
    offences = [
        where for where, line in _source_lines() if _LITERAL_COLOUR.search(line)
    ]
    assert offences == []
