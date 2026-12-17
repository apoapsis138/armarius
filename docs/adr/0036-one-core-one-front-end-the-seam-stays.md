---
status: accepted (supersedes ADR 0001 and ADR 0025, and the terminal parts of ADR 0017)
---

# One core, one front-end; the seam stays

The terminal app (Textual) is removed, and with it browser and SSH hosting,
which served the terminal app to players. The desktop app (PySide6) is the
one front-end, and players join only through Remote seats. The seam ADR
0001 drew stays where it was: everything outside `gui/` is the core, the
core never imports a UI library or the front-end, and the desktop only
draws what the core describes (sheets as rows, forms as fields, lists as
cells, what can be done where). This is still Ports and Adapters, with one
adapter. We keep the seam because it is what makes a later front-end (a
web one, say) cheap: it would only have to draw. `tests/test_core_boundary.py`
still enforces the line, and also that nothing imports Textual or Rich.

The terminal app was where the app began, but nobody was known to use it,
while it touched about one commit in six, took most of the suite's running
time, and had every open flaky test, and a second half to every UI feature and
its help.

A Build's console program stays, for the Remote seats listener and the
host's chores, renamed from `armarius-terminal` to `armarius-host`. Its
words are `seats` and `admin` (ADR 0017's table, without `play`); started
with no word it points to the desktop app, and a word it doesn't know is
refused by name, so a script still asking for the terminal fails plainly.

## Considered options

- **Keep the terminal app:** every feature built twice, for no known user.
- **Fold the core into the desktop once the seam has one side:** less to
  name, but the core would start importing Qt where it was convenient,
  and a second front-end would mean prising them apart again.
- **Keep browser hosting without the terminal app:** it served the
  terminal app, so there would be nothing to serve.

## Consequences

- Logic a screen needs that isn't about drawing still belongs in the
  core, even though only the desktop uses it.
- Help has no front-end markers; the help parser refuses them.
- `hosting.Host` starts only the Remote seats listener; the hosting
  protocol, a Strategy with two implementations, became a plain class
  over `RemotePlan`.
- A settings file that saved the old browser host is read as no host
  chosen.
- ADR 0025 described the terminal's screens, which are gone with it.

## Amendment: a command's hints state intent only

With one adapter left, a command could start telling the desktop how to
draw it, and the seam would turn into a Qt protocol by small steps. So a
command's hints (a Form's `cards` or `inspector`, a menu's `anchor`) say
what a step means and carry only core values: never a widget, a size or a
position. Each front-end decides how to show that meaning, and a later one
still only has to draw. `tests/test_command_hints.py` reads `commands.py`,
where the hints are declared, and refuses Qt module or class names and
pixel or point sizes in its code and strings; its docstrings and comments
may still speak of the desktop. The modules that fill the hints in are
held by review, not by the test.
