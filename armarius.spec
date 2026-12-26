# PyInstaller spec for a Build of Armarius: one folder holding two programs
# over one set of files. `Armarius` is the desktop (no console window);
# `armarius-host` is the console program, which hosting runs with a word
# (seats, admin) in place of Python (docs/adr/0017). Started with no word,
# it points to the desktop.
#
#     uv run --group build pyinstaller armarius.spec --noconfirm
#
# makes dist/Armarius/, and on a Mac dist/Armarius.app too. The files the app reads from its own folder are
# listed in APP_FILES; tests/test_build_spec.py fails if the app reads one
# that isn't.

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

#: The app's own files outside the package, kept at the same place in the
#: Build as in the repo (ars_magica_manager.ROOT finds them in either).
APP_FILES = [
    ("pyproject.toml", "."),
    ("CHANGELOG.md", "."),
    ("NOTICE.md", "."),
    ("LICENSE", "."),
    ("README.md", "."),
]
#: data/ whole, but for sagas/: saves were once kept there, and a Build
#: never has any.
DATA_FOLDERS = ["book_packages", "packs", "saga_starters", "tutorials"]

import glob
import os
import subprocess
import sys
import tomllib

# The package is found from the repo, not installed: put the repo first on
# the path the hooks below search, or they find nothing and say only a
# warning.
sys.path.insert(0, SPECPATH)

datas = list(APP_FILES)
datas += [(os.path.join("data", name), os.path.join("data", name)) for name in DATA_FOLDERS]
datas += [(path, "data") for path in glob.glob(os.path.join("data", "*.json"))]
# The package's own files: help pages, fonts, art, sounds, word lists and
# their licences.
package_files = collect_data_files("ars_magica_manager")

binaries = []
# The packs' builders import their parts by name, so every module is listed.
hiddenimports = collect_submodules("ars_magica_manager")
if not package_files or not hiddenimports:
    raise SystemExit("armarius.spec: the ars_magica_manager package wasn't found")
datas += package_files

#: What neither program needs: the tests' and tools' libraries.
EXCLUDES = ["pytest", "pyright", "ruff", "_pytest", "tkinter"]


def analysis(script):
    return Analysis(
        [script],
        pathex=["."],
        binaries=binaries,
        datas=datas,
        hiddenimports=hiddenimports,
        excludes=EXCLUDES,
        noarchive=False,
    )


desktop = analysis("gui.py")
host = analysis("main.py")

desktop_exe = EXE(
    PYZ(desktop.pure),
    desktop.scripts,
    [],
    exclude_binaries=True,
    name="Armarius",
    console=False,
    upx=False,
)
host_exe = EXE(
    PYZ(host.pure),
    host.scripts,
    [],
    exclude_binaries=True,
    name="armarius-host",
    console=True,
    upx=False,
)

folder = COLLECT(
    desktop_exe,
    desktop.binaries,
    desktop.datas,
    host_exe,
    host.binaries,
    host.datas,
    name="Armarius",
    upx=False,
)

if sys.platform == "darwin":
    icon = os.path.join(SPECPATH, "build", "armarius.icns")
    subprocess.run(
        [sys.executable, os.path.join(SPECPATH, "tools", "mac_icon.py"), icon],
        check=True,
    )
    with open(os.path.join(SPECPATH, "pyproject.toml"), "rb") as project:
        version = tomllib.load(project)["project"]["version"]
    BUNDLE(
        folder,
        name="Armarius.app",
        icon=icon,
        version=version,
        bundle_identifier="me.apoapsis.armarius",
        info_plist={
            # PyInstaller reads whether the app runs in the background from
            # the last program collected, the host: a console one, which
            # would leave the desktop out of the Dock.
            "CFBundleExecutable": "Armarius",
            "LSBackgroundOnly": False,
            "NSHighResolutionCapable": True,
            # The oldest macOS that Qt 6.12 supports.
            "LSMinimumSystemVersion": "14.4",
        },
    )
