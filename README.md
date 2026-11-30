# Armarius

*A saga manager for Ars Magica.*

Armarius (named for the monastery officer who kept the books and records)
is a storyguide's tool for running an **Ars Magica 5th Edition** saga: its
characters, covenants, laboratories and libraries, the world around them,
and the seasons as they pass. It works out the book's arithmetic for you
and keeps a record of what happened.

![The title page of the desktop version](docs/screenshots/gui-title.jpg)

## What it does

Each part of the app has a plain name and a name of its own;
[CHANGELOG.md](CHANGELOG.md) lists what each version added to it. The
version you have is on Help's About page, on the desktop's title page, and
in the terminal version's title bar.

| Feature | What it is |
| --- | --- |
| **Sheets** (Pagina) | Sheets for characters, covenants, laboratories and familiars, kept in full |
| **Rules engine** (Computus) | Scores from experience, Lab, Casting and Study totals, Penetration, combat, aging and Warping |
| **Seasons** (Book of Hours) | Seasons planned a year ahead and played out: study, teaching, lab work, books, enchanting, gifts, and each winter's aging and upkeep |
| **Catalogs** (Florilegium) | The catalogs of Virtues, Flaws, spells and more, checked against the books, and what a saga offers from them |
| **Creation** (Gauntlet) | Covenants, laboratories and characters built by the book, step by step, from templates if you like |
| **The saga's world** (Orbis) | Its Region, people, places, threats and what lies ahead |
| **Tribunals** (Concilium) | Tribunals, their customs and their meetings, held step by step |
| **Heraldry and artwork** (Insignia) | Coats of arms for covenants, lords, towns and factions |
| **Hedge Magic** | The non-Hermetic traditions: their Arts, chapters and rules |
| **Atlas** (Mappa Mundi) | The saga's maps and the records pinned on them |
| **Sourcebook packs** (Peregrinatio) | Sourcebooks ready to import as a new saga (below) |
| **Playing together** (Sodales) | Sharing a saga with the troupe (below) |
| **Self-hosting** (Castellum) | A saga hosted day and night on your own NAS or server, with nightly backups and a container image |
| **Printing and exports** (Folia) | Sheets printed to PDF or written as Markdown, as a Player or Storyguide copy, in a House's colours, or the whole troupe at once |
| **Desktop version** (Illuminatio) | The desktop version, drawn as a manuscript |
| **House looks** (Liveries of the Houses) | The desktop drawn in a House's own look: its colours, paper and mark |
| **Terminal version** (Scriptorum) | One key per verb, readable at any size |
| **Help** (Glossa) | Help for whatever has focus (F1 or `?`), with how-to guides |
| **Your data and upkeep** (Fundamenta) | Your sagas in a save folder of your choosing, safe saves and backups |
| **App updates** (Renovatio) | Told when a newer version is out, with its notes |

**The sourcebook packs** are summaries, in the app's own words, of the
sourcebooks' open content, with their covenants, magi, places, creatures
and stories: the Rhine, Normandy, Provence, Theban, Transylvanian,
Hibernian, Levant, Greater Alps, Stonehenge and Novgorod Tribunals; *The
Cradle and the Crescent*, *Lands of the Nile*, *Between Sand and Sea* and
*Land of Fire & Ice* with *The Icelandic Wars*; and *Through the Aegis*,
*Magi of Hermes*, *Legends of Hermes* and *Antagonists*. Each pack has a
Help page saying what it assumed where its book is silent.

**Playing together** shares a saga two ways: players join from their own
copy of Armarius over the internet (Remote seats), or you host the saga on
a private network for their browsers or SSH. Each player changes only what
is theirs, and can make their own character. To keep a saga up day and
night, host it on your own NAS or server (Self-hosting).

There are two front-ends over one shared core: a desktop version (PySide6)
and a terminal version (Textual) that can do the same things.

## A look inside

From a saga started from the Rhine Tribunal pack, and one Charter from a
saga in play.

![Murion's sheet, drawn in House Bonisagus's livery](docs/screenshots/gui-character.jpg)

*Murion of Durenmar's sheet, drawn in House Bonisagus's livery.*

![Dammërstein's charter, its seals and its oath](docs/screenshots/gui-charter.jpg)

*Dammërstein's Founders' Covenant Accord: who has sealed it, its oath, and its clauses, three of them broken.*

![The Rhine Tribunal's meeting hall](docs/screenshots/gui-meeting.jpg)

*The Rhine Tribunal's hall: each covenant's seats, and the vote's scales.*

![The Seasons page, looking two years ahead](docs/screenshots/gui-seasons.jpg)

*Seasons: what lies ahead for the saga.*

![A covenant's sheet in the terminal version](docs/screenshots/tui-covenant.png)

*Durenmar in the terminal version.*

## Getting started

**New to this?** The [Armarius website](https://apoapsis138.github.io/armarius/)
walks through [installing it](https://apoapsis138.github.io/armarius/install/)
step by step, answers [common setup questions](https://apoapsis138.github.io/armarius/faq/),
and has the app's whole help and how-to guides.

### Download the app

Each [Release](https://github.com/apoapsis138/Armarius/releases) has a
download for Windows and one for Linux, which need no Python:

1. Download `Armarius-X.Y.Z-windows.zip` (or `-linux.zip`) and unzip it.
2. Start **Armarius** in the folder it makes for the desktop version, or
   **armarius-terminal** for the terminal version.

On Windows the first start may show **Windows protected your PC**: the
app isn't signed with a paid certificate, so Windows doesn't know it yet.
Click **More info**, then **Run anyway**. The Linux build runs on Ubuntu
22.04 and newer (or another system of that age). There's no macOS build
yet. Your sagas aren't kept in the app's folder, so a newer download
finds them.

### Run from the source

Requires Python 3.14+ and [`uv`](https://docs.astral.sh/uv/). Armarius is
tested on Windows and Linux, and should run on macOS.

```bash
uv sync
uv run python gui.py       # the desktop version (or run-gui.bat on Windows)
uv run python main.py      # the terminal version
```

Start with **New Saga**, either empty or from a pack, and the Help's
how-to guides walk through the rest. Hosting a saga for players is in
Help's guide to sharing.

Your sagas, backups, exports and settings live in your **save folder**,
by default `Armarius` in your app data folder. The saga picker shows where it is, and More (`m`) there has
**Change save folder**. The `ARMARIUS_DATA` environment variable
overrides it.

## Status

Armarius is a personal project, built with Claude Code (Anthropic's AI
coding assistant) writing much of the code. I write code too. I designed
the architecture and design patterns, the data model, how each rule is
applied (checked against the books, Definitive Edition first) and the
security model for connecting players through the app, and I arranged the
licensing with Atlas Games. I review and test every change. No generative
AI was used for any of its art (see [NOTICE.md](NOTICE.md)). Bug reports
are welcome as issues; pull requests are open to invited collaborators
only. To report a security problem, see [SECURITY.md](SECURITY.md).

## Developing

```bash
uv run python tools/story_check.py          # the tests for what changed, ruff and pyright
uv run python tools/story_check.py --full   # the whole suite (CI runs it on pull requests)
uv run --group build pyinstaller armarius.spec --noconfirm   # a Build, in dist/Armarius
```

The core (`ars_magica_manager/`) holds the models, rules, storage, sheets'
text and forms, and never imports a UI library; `ars_magica_manager/tui/`
and `ars_magica_manager/gui/` draw them. [CONTRIBUTING.md](CONTRIBUTING.md)
has the working rules, [DESIGN.md](DESIGN.md) the architecture and
[docs/adr/](docs/adr/) the reasons for each lasting decision.

Work happens on short-lived branches from `main`, and pull requests go
into `main`, which is always ready to release. Each release is a version
tag on `main`, listed on the repository's Releases page with its notes
from [CHANGELOG.md](CHANGELOG.md).

## Licence and credits

Armarius is free software under the GNU General Public License v3.0 (see
[LICENSE](LICENSE)). The Ars Magica rules text in its catalogs, packs and
code is adapted from material licensed under
[CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/):

> Based on the material for Ars Magica, ©1993–2024, licensed by Trident,
> Inc. d/b/a Atlas Games®, under Creative Commons Attribution-ShareAlike 4.0
> International license 4.0 ("CC-BY-SA 4.0").

This is an unofficial fan project, not endorsed by Atlas Games or Paradox
Interactive. See [NOTICE.md](NOTICE.md) for sources, changes made, the
artwork, icons, sounds and fonts, and trademark notices.
