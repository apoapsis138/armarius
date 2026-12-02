"""Run the copy of the app one of launch's words names: `seats` (the
listener for Remote seats) or `admin` (the host's chores from a plain
terminal, for a host with no window). A Build's console program,
`armarius-host`, is this script, and hosting runs it with a word in place
of `python -m` (see launch.py). With no word it only points to the
desktop app; a word it doesn't know is refused."""

import sys
from collections.abc import Callable

from ars_magica_manager import launch


def main() -> None:
    """No word given: Armarius itself is the desktop app."""
    print(
        "Armarius is the desktop app: open Armarius (from the source, run gui.py). "
        f"This program only hosts: {_words()}."
    )


def _words() -> str:
    """The words in the table, as `seats or admin`."""
    return " or ".join(WORDS)


def _refuse(word: str) -> None:
    """A word that isn't in the table: say so and stop with an error, so a
    script still naming an old word fails rather than seeming to work."""
    print(f"No word {word!r} here: this program runs {_words()}.", file=sys.stderr)
    raise SystemExit(2)


def _seats(argv: list[str]) -> None:
    # Imported here, not at the top, to keep start-up quick.
    from ars_magica_manager.remote import serve

    serve.main(argv)


def _admin(argv: list[str]) -> None:
    # Imported here to keep start-up quick, as in _seats.
    from ars_magica_manager import admin

    admin.main(argv)


#: What each word runs, given the arguments after it (Command: one
#: function per word, looked up by name).
WORDS: dict[str, Callable[[list[str]], None]] = {
    launch.SEATS: _seats,
    launch.ADMIN: _admin,
}


def run(argv: list[str]) -> None:
    """Run the word `argv` starts with, point to the desktop app if it
    starts with none, or refuse a word not in the table."""
    if not argv:
        main()
    elif argv[0] in WORDS:
        WORDS[argv[0]](argv[1:])
    else:
        _refuse(argv[0])


if __name__ == "__main__":
    run(sys.argv[1:])
