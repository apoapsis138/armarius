"""A module imported first still loads: the save layer, which tools and
probes import before anything else, reaches the casting text through the
library's books, so the casting text mustn't reach back to it."""

import subprocess
import sys


def test_the_save_layer_loads_when_imported_first() -> None:
    done = subprocess.run(
        [sys.executable, "-c", "import ars_magica_manager.storage"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr.strip().splitlines()[-1:]
