# Armarius

*A saga manager for Ars Magica.*

Armarius is a storyguide's tool for running an **Ars Magica 5th Edition**
saga: its characters, covenants, laboratories and libraries, the world
around them, and the seasons as they pass. It does the book's arithmetic
and keeps a record of what happened.

![The title page](docs/screenshots/gui-title.jpg)

## What it does

- **Sheets** for characters, covenants, laboratories and familiars, with
  every total worked out: Lab, Casting, Study, Penetration, combat, aging
  and Warping.
- **Creation by the book**, step by step, from templates if you like.
- **Seasons** planned a year ahead and played out: study, teaching, lab
  work, books, enchanting, Ritual spells and the Aegis of the Hearth, and
  each winter's aging and upkeep.
- **Catalogs** of Virtues, Flaws, spells, creatures, traditions and more,
  drawn from over 40 5th Edition sourcebooks and checked against them.
- **The saga's world**: its Region, people, places, threats and stories,
  Tribunals and their meetings, maps, and heraldry.
- **Sourcebook packs**: 18 of them, the Tribunal books and more, each a
  ready-made saga to start from.
- **Playing together**: players join from their own copy over the internet
  and change only what is theirs. Host a saga day and night on your own
  NAS or server, from a container image.
- **Virtual Tabletop (preview)**: run the evening in the app, with
  Scenes, rolls, Handouts, a Chronicle to type and roll in, and an
  account of the session afterwards. Off by default.
- **Printing**: sheets to PDF or Markdown, as a Player or Storyguide copy.
- **Help** for whatever has focus (F1 or `?`), with how-to guides, and a desktop
  drawn as a manuscript, in any House's livery.

[CHANGELOG.md](CHANGELOG.md) has what each version added.

![Murion's sheet, in House Bonisagus's livery](docs/screenshots/gui-character.jpg)

![The Seasons page, two years ahead](docs/screenshots/gui-seasons.jpg)

## Getting started

Download the zip for Windows or Linux (Ubuntu 22.04 or newer) from the
[latest Release](https://github.com/apoapsis138/Armarius/releases), unzip
it and start **Armarius**. There's no macOS build yet. The
[website](https://armarius.apoapsis.me/) shows what it does, with the
walkthrough guides, and the [docs](https://docs.armarius.apoapsis.me/)
have the [install guide](https://docs.armarius.apoapsis.me/install/), the
[FAQ](https://docs.armarius.apoapsis.me/faq/) and the whole Help.

There's also
[an Obsidian theme in Armarius's style](https://community.obsidian.md/themes/armarius),
for notes that match the app.

To run from the source, you need an up-to-date [`uv`](https://docs.astral.sh/uv/),
which fetches the Python it needs (3.14.5 or a later 3.14). Before updating
Armarius, [update uv](https://docs.armarius.apoapsis.me/install/#update-uv).
Check out the latest release's tag rather than running `main`, which has
work not yet released (the
[install guide](https://docs.armarius.apoapsis.me/install/#run-from-the-source)
has the steps):

```bash
git clone https://github.com/apoapsis138/armarius.git
cd armarius
git checkout vX.Y.Z   # the latest release's version
uv sync
uv run python armarius.py
```

## Status

Armarius is a personal project, built with Claude Code (Anthropic's AI
coding assistant) writing much of the code. I write code too. I designed
the architecture and design patterns, the data model, how each rule is
applied (checked against the books, Definitive Edition first) and the
security model for connecting players through the app. The Ars Magica
material is used under Atlas Games' open licence (see below). I review
and test every change. No generative AI was used for any of its art (see
[NOTICE.md](NOTICE.md)). Bug reports are welcome as issues; pull requests
are open to invited collaborators only. To report a security problem, see
[SECURITY.md](SECURITY.md).

## Developing

```bash
uv run python tools/story_check.py          # tests for what changed, ruff and pyright
uv run python tools/story_check.py --full   # the whole suite
uv run python -m tools.fixture_saga Matrix.armarius   # a small saga to look at pages with
uv run --group build pyinstaller armarius.spec --noconfirm   # a Build, in dist/Armarius
```

[CONTRIBUTING.md](CONTRIBUTING.md) has the working rules,
[DESIGN.md](DESIGN.md) the architecture and [docs/adr/](docs/adr/) the
reasons for each lasting decision.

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
