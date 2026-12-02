"""Start the terminal version, or, given one of launch's words first, the
copy of the app that word names: `seats` (the listener for Remote seats)
or `admin` (the host's chores from a plain terminal, for a host with no
window). A Build's terminal program is this script, and hosting runs it
with a word in place of `python -m` (see launch.py)."""

import sys
from collections.abc import Callable

from ars_magica_manager import launch, paths


def main() -> None:
    """The terminal app."""
    # The data folder is settled first: an older version's default folder
    # is kept as the chosen one, and if the folder can't be used, another
    # is, and the app says why. The app then keeps to that folder until
    # another is chosen.
    paths.keep_old_default_folder()
    problem = paths.settle_data_dir()
    paths.use_data_dir(paths.data_dir())
    from ars_magica_manager import updates
    from ars_magica_manager.tui.app import ArsMagicaManagerApp

    app = ArsMagicaManagerApp()
    app.show_title = True
    app.update_copy = updates.this_copy()
    # Saves made by older versions move from the repo's data/ folder to the
    # user's data folder, once.
    notes = [problem] if problem else paths.move_legacy_data()
    app.startup_notes = tuple(notes)
    app.run()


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
    """Run the word `argv` starts with, or the terminal version if it
    starts with none."""
    if argv and argv[0] in WORDS:
        WORDS[argv[0]](argv[1:])
    else:
        main()


if __name__ == "__main__":
    run(sys.argv[1:])
